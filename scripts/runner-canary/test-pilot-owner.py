"""Disposable OpenBao only. Run in a network namespace with loopback only."""
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import runpy
import secrets
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from unittest.mock import patch
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pilot_owner as owner
import install_service
from github_writer_dispatch import WriterInputs, bind_dispatch, protected_environment
from github_custody import paths
from first_install import policies
import writer_release

fixtures = runpy.run_path(str(HERE / "test-github-writer-dispatch.py"))
fixture = runpy.run_path(str(HERE.parent / "openbao/test-reef-support-approval.py"))["fixture"]


@contextmanager
def discovery():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.path == "/.well-known/openid-configuration"
            body = json.dumps(dict(issuer=issuer, authorization_endpoint=issuer + "/authorize",
                token_endpoint=issuer + "/token", jwks_uri=issuer + "/keys",
                response_types_supported=["code"], subject_types_supported=["public"],
                id_token_signing_alg_values_supported=["ES256", "RS256"])).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        issuer = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield issuer
        finally:
            server.shutdown()
            thread.join()


def refused(fn):
    try:
        fn()
    except (RuntimeError, ValueError, FileExistsError):
        return
    raise AssertionError("unexpected acceptance")


def exercise(call, root, port, scenario):
    with TemporaryDirectory() as tmp, discovery() as staff, discovery() as github, \
            patch.object(owner, "STAFF_ISSUER", staff), patch.object(owner, "DISCOVERY", github), \
            patch.object(install_service, "HTTPSConnection", lambda host, remote, timeout:
                         HTTPConnection("127.0.0.1", port, timeout=timeout)):
        check(Path(tmp), call, root, scenario)


def check(journal, call, root, scenario):
    def api(method, path, body):
        return install_service.api(1, method, path, root, body)

    call("POST", "sys/" + owner.GITHUB, root, {"type": "jwt"}, 204)
    call("POST", owner.GITHUB + "/config", root, dict(oidc_discovery_url=owner.DISCOVERY,
         bound_issuer=owner.DISCOVERY, jwt_supported_algs=["RS256"]), 204)
    for path, text in policies().items():
        call("POST", path, root, {"cas": 0, "policy": text}, 204)
    now = int(time.time())
    source = fixtures["SOURCE"]
    plan = dict(cluster=call("GET", "sys/health", None)["cluster_id"], subject=str(uuid4()),
                deploy=2059, source=source, start=now - 1, end=now + 270, inventory="b" * 64)
    secret = secrets.token_urlsafe(24)
    plan["new_store"] = scenario != "existing"
    if not plan["new_store"]:
        call("POST", "sys/mounts/runner-canary", root, {"type": "kv", "options": {"version": "2"}}, 204)
    approval = owner.digest(plan)
    refused(lambda: owner.bind_staff(plan | {"subject": str(uuid4())}, approval, journal, api, secret))
    if scenario == "existing":
        previous = owner.read(api, owner.KV + "config")
        refused(lambda: owner.bind_staff(plan, approval, journal, api, secret))
        assert owner.read(api, owner.KV + "config") == previous
        assert owner.STAFF[5:] + "/" not in owner.read(api, "sys/auth")
        return
    entity = owner.bind_staff(plan, approval, journal, api, secret)
    refused(lambda: owner.bind_staff(plan, approval, journal, api, secret))
    refused(lambda: owner.confirm_staff(api, str(uuid4()), entity, True))
    role = owner.staff_role(plan["subject"])
    session = call("POST", owner.STAFF + "/oidc/auth_url", None, dict(role=owner.NAME,
                   redirect_uri=role["allowed_redirect_uris"][0], client_nonce=secrets.token_hex(32)))["data"]
    assert "max_age=1" in session["auth_url"]
    fx = fixtures["Fixture"]()
    fx.pages["commits/main"] = {"sha": source}
    terms = WriterInputs(writer_release.PILOT, "a" * 64, "create", "github")
    job = bind_dispatch(terms.dispatch_body(), fx.response, expected=terms, source=source,
                        environment=protected_environment(fx.get))
    proposal = owner.preview(job, fx.get)
    window = dict(plan, entity=entity)
    del window["source"], window["new_store"]
    approved = owner.digest([proposal, window])
    held = {}
    staged = {}

    def arm(token, receipt):
        held.update(token=token, receipt=receipt)
        if scenario == "lost":
            raise RuntimeError("handoff lost")
        return owner.digest(receipt)

    def deliver(recipient, token, proof):
        assert proof == approved and recipient not in staged and token not in staged.values()
        staged[recipient] = token
        return True

    def issue():
        owner.issue(job, fx.get, window, approved, journal, api, arm, deliver)

    refused(issue)
    assert not held and not (journal / "job-reserved").exists()
    release = (terms.grant, terms.plan_sha256, "create", "github", 2059, "e" * 64, now-2, now+295)
    with patch.object(writer_release, "RELEASES", (release,)), \
            patch.object(writer_release, "ISSUER_QUALIFICATION", release[5]):
        if scenario == "late":
            with patch.object(owner, "time") as clock:
                clock.time.return_value = now
                def slow(method, path, body):
                    if method == "POST" and path == "auth/token/create-orphan":
                        raise AssertionError("expired window minted a credential")
                    code, result = api(method, path, body)
                    if path == "sys/health":
                        result["server_time_utc"] = int(clock.time())
                    if method == "GET" and "runner-canary-retire-" in path and code == 200:
                        clock.time.return_value = window["end"]
                    return code, result
                refused(lambda: owner.issue(job, fx.get, window, approved, journal, slow, arm, deliver))
                assert not held and not staged and (journal / "issue-uncertain").exists()
                return
        if scenario == "lost":
            refused(issue)
            assert not staged and (journal / "issue-uncertain").exists()
        else:
            issue()
            assert set(staged) == {"requester", "publisher", "verifier", "inspector"}
            refused(issue)
    key, bundle = paths(str(job.run))
    role_path, = proposal["job_role"]

    def limited(method, path, body):
        return install_service.api(1, method, path, held["token"], body)

    for path in [*policies(), owner.ROLE, "sys/policies/acl/default", key, bundle]:
        call("GET", path, held["token"], None, 403)
        call("DELETE", path, held["token"], None, 403)
    if staged:
        call("GET", role_path, staged["inspector"])
        for token in staged.values():
            call("DELETE", role_path, token, None, 403)
            call("POST", "auth/token/create", token, {}, 403)
        body = {"options": {"cas": 0}, "data": {"test": True}}
        call("POST", key, staged["verifier"], body)
        call("POST", key, staged["verifier"], body, 403)
        call("GET", key, staged["publisher"])
        call("POST", bundle, staged["publisher"], body)
        for token in staged.values():
            call("GET", bundle, token, None, 403)
        if scenario == "changed":
            call("POST", role_path, root, proposal["job_role"][role_path] | {"token_ttl": 30}, 204)

    evidence = None
    if scenario in ("normal", "changed", "bad-second", "missing", "delete-error", "full", "evidence-loss"):
        meta = [p.replace("/data/", "/metadata/") for p in (key, bundle)]
        evidence = dict(approval=approved, store=held["receipt"]["store"],
                        metadata={p: owner.digest(call("GET", p, root)["data"]) for p in meta})

    if scenario == "bad-second":
        evidence["metadata"][meta[1]] = "0" * 64

    if scenario == "missing":
        call("DELETE", meta[1], root, None, 204)

    if scenario == "full":
        # Simulate a failed durable write after acknowledgement.
        (journal / "retirement-started").touch()
    with patch.object(owner, "time") as clock:
        clock.time.return_value = now
        clock.sleep.side_effect = lambda t: setattr(clock.time, "return_value", now + t)
        def timed(method, path, body):
            if scenario == "delete-error" and method == "DELETE" and path == meta[0]:
                return 503, {}
            code, row = limited(method, path, body)
            if path == "sys/health":
                row["server_time_utc"] = int(clock.time())
            return code, row
        def finish():
            def ready(value):
                assert value == owner.digest(held["receipt"])
                raise TimeoutError if scenario == "normal" else BrokenPipeError
            def proof(receipt):
                if scenario == "evidence-loss":
                    (journal / "staged").write_text("{}")
                return evidence
            owner.supervise(held["receipt"], journal, timed, ready, proof)
        if scenario in ("changed", "uncertain", "bad-second", "missing", "delete-error", "full", "evidence-loss"):
            refused(finish)
            assert (journal / "reconcile").exists()
        else:
            finish()
            assert (journal / "retired").exists()
    call("GET", role_path, root, None, 200 if scenario == "changed" else 404)
    for name in proposal["policies"]:
        call("GET", owner.ACL + name, root, None, 404)
    for path in (key, bundle):
        present = scenario not in ("normal", "lost") and not (scenario == "missing" and path == bundle)
        call("GET", path.replace("/data/", "/metadata/"), root, None, 200 if present else 404)
    for path, text in policies().items():
        assert call("GET", path, root)["data"]["policy"] == text
    assert secret not in "".join(p.read_text() for p in journal.iterdir())
    owner.confirm_staff(api, plan["subject"], entity, True)


if __name__ == "__main__":
    for scenario in ("normal", "lost", "changed", "uncertain", "bad-second", "late", "existing", "missing", "delete-error", "full", "evidence-loss"):
        fixture(sys.argv[1], checks=lambda *args: exercise(*args, scenario), with_port=True)
        print("Pilot owner", scenario, "passed.")
