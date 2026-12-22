"""Loopback-only delegation proof with disposable identities and OpenBao 2.7.4."""
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
import secrets
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
import jwt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import job_delegation as jobs
import pilot_owner as owner
from first_install import policies
import install_service

fixtures = runpy.run_path(str(HERE / "test-pilot-owner.py"))
refused = fixtures["refused"]


def exercise(call, root, port):
    with TemporaryDirectory() as folder, fixtures["discovery"]() as staff, fixtures["discovery"]() as github, \
            patch.object(owner, "STAFF_ISSUER", staff), patch.object(owner, "DISCOVERY", github), \
            patch.object(install_service, "HTTPSConnection", lambda host, remote, timeout:
                         HTTPConnection("127.0.0.1", port, timeout=timeout)):
        check(Path(folder), call, root)


def check(journal, call, root):
    def api(key):
        return lambda method, path, body: install_service.api(1, method, path, key, body)

    from cryptography.hazmat.primitives.asymmetric import rsa
    private = {k: rsa.generate_private_key(65537, 3072) for k in jobs.LANES}
    public = {k: value.public_key().public_bytes(serialization.Encoding.PEM,
              serialization.PublicFormat.SubjectPublicKeyInfo).decode() for k, value in private.items()}
    # Only the fixture substitutes the GitHub discovery keys.
    actual = jobs.config
    def test_config(lane, keys):
        if lane == "github":
            return dict(jwt_validation_pubkeys=[public[lane]], bound_issuer=jobs.DISCOVERY,
                        jwt_supported_algs=["RS256"])
        return actual(lane, keys)

    call("POST", "sys/" + owner.GITHUB, root, {"type": "jwt"}, 204)
    call("POST", owner.GITHUB + "/config", root, dict(oidc_discovery_url=owner.DISCOVERY,
         bound_issuer=owner.DISCOVERY, jwt_supported_algs=["RS256"]), 204)
    for path, text in policies().items():
        call("POST", path, root, {"cas": 0, "policy": text}, 204)
    now = int(time.time())
    plan = dict(cluster=call("GET", "sys/health", None)["cluster_id"], subject=str(uuid4()),
                deploy=2059, source="a" * 40, start=now - 1, end=now + 270, inventory="b" * 64)
    staff = plan | {"new_store": True}
    entity = owner.bind_staff(staff, owner.digest(staff), journal, api(root), secrets.token_urlsafe(24))
    keys = {lane: public[lane] for lane in jobs.SERVICES}
    plan.update(keys=keys, entity=entity, store=owner.check_store(api(root)))
    approval = jobs.digest(plan)
    bad = plan | {"keys": keys | {"cleanup": keys["publisher"]}}
    refused(lambda: jobs.install(bad, jobs.digest(bad), journal, api(root)))
    refused(lambda: jobs.install(plan, "0" * 64, journal, api(root)))
    with patch.object(jobs, "config", test_config):
        proof, accessors, store = jobs.install(plan, approval, journal, api(root))
        refused(lambda: jobs.install(plan, approval, journal, api(root)))
        call("POST", "auth/token/revoke-self", root, {}, 204)
        call("GET", "auth/token/lookup-self", root, None, 403)
        print("Temporary admin revoked and denied.")
        test_jobs(api, private, keys, proof, approval, journal, plan | {"store": store}, accessors)


def test_jobs(api, private, keys, proof, approval, journal, plan, accessors):
    def login(lane, run, source, *, override=None, signer=None, expect=200, signed=None):
        role = jobs.role(lane)
        claims = dict(iss=jobs.PREFIX + lane, sub=role["bound_subject"], aud=role["bound_audiences"][0],
                      exp=int(time.time()) + 20, iat=int(time.time()), jti=str(uuid4()), **role["bound_claims"])
        if lane == "github":
            claims.update(iss=jobs.DISCOVERY, run_id=run, sha=source, workflow_sha=source)
        else:
            claims["job"] = jobs.paths(run, source)[0].split("/")[-1]
        token = jwt.encode(signed or claims | (override or {}), private[signer or lane], algorithm="RS256")
        nonlocal github_token
        if lane == "github" and expect == 200:
            github_token = token
        code, result = api(None)("POST", jobs.mount(lane) + "/login", dict(role="job", jwt=token))
        assert code == expect, (lane, code, expect)
        if code == 200:
            auth = result["auth"]
            assert auth["policies"] == auth["token_policies"] == role["token_policies"]
            assert not auth["renewable"] and auth["token_type"] == "batch"
            assert 0 < auth["lease_duration"] <= jobs.TTL[lane]
            return api(jobs.session(lane, result))

    import writer_release
    fx = fixtures["fixtures"]
    github_token = None
    previous = None
    for index, scenario in enumerate(("normal", "second", "verify-first", "verify-second", "changed", "interrupted", "failed-delete", "lost", "late-uncertainty", "too-long", "too-late", "expiry")):
        run, source = str(58103 + index), "bcddef123456"[index] * 40
        pages = fx["Fixture"]()
        pages.pages["commits/main"] = {"sha": source}
        path = "actions/runs/" + run
        original = fx["RUN_PATH"]
        pages.pages[path] = pages.pages.pop(original) | {"id": int(run), "head_sha": source}
        pages.pages[path + "/pending_deployments"] = pages.pages.pop(original + "/pending_deployments")
        response = json.loads(json.dumps(pages.response).replace("58103", run))
        operation = "verify" if scenario.startswith("verify-") else "create"
        now = int(time.time())
        probes = ("1"*64, "2"*64)
        terms = fixtures["WriterInputs"](jobs.PILOT, "a" * 64, operation, "github",
                                         probes[index-2] if operation == "verify" else "",
                                         str(now+295) if operation == "verify" else "")
        job = fixtures["bind_dispatch"](terms.dispatch_body(), response, expected=terms, source=source,
                                      environment=fixtures["protected_environment"](pages.get))
        window = {k: plan[k] for k in ("inventory", "deploy", "cluster", "subject", "entity")}
        window.update(start=now-1, end=now+295)
        released = (terms.grant, terms.plan_sha256, operation, "github", 2059, "e"*64, now-5, now+300)
        installed = {k: plan[k] for k in ("store", "cluster", "entity", "subject")}
        installed.update(qualification=released[5], proof=proof, accessors=accessors, keys=keys, approval=approval)
        approved = jobs.digest([jobs.proposal_for(job, pages.get, installed), window, installed])
        encoded = {"delegation.json": jobs.canonical({k: v for k, v in installed.items() if k != "keys"}),
                   "delegation-keys.json": jobs.canonical(installed["keys"])}
        assert all(0 < len(part) <= 4096 for part in encoded.values())
        assert jobs.read_installation(lambda name: json.loads(encoded[name]), jobs.digest(installed)) == installed
        refused(lambda: jobs.read_installation(lambda name: json.loads(encoded[name]), "0" * 64))
        calls = {}
        watch = {}

        def exchange(lane, claims, receipt):
            assert claims["approval"] == approved and claims["purpose"] == operation and lane not in calls
            calls[lane] = login(lane, run, source, signed=claims)
            if lane == "inspector":
                observed = jobs.inspect(calls[lane], keys, jobs.PREFIX + approval, accessors)
                assert observed == proof
                return jobs.digest([receipt, observed])
            if scenario == "interrupted" and lane == "publisher":
                raise RuntimeError("delivery lost")
            return jobs.digest(receipt)

        def arm(claims, receipt):
            watch["receipt"] = receipt
            exchange("cleanup", claims, receipt)
            return jobs.arm_cleanup(receipt, journal, calls["cleanup"])

        def stage():
            return jobs.stage(job, pages.get, window, installed, approved, journal, arm, exchange)

        refused(stage)
        assert not calls
        with patch.object(writer_release, "VERIFY_LOGINS", probes if operation == "verify" else ()), \
                patch.object(writer_release, "DELEGATION_SHA256", jobs.digest(installed)), \
                patch.object(writer_release, "ISSUER_QUALIFICATION", released[5]), \
                patch.object(writer_release, "RELEASES", (released,)):
            old = window["end"]
            window["end"] = window["start"] + 180
            refused(lambda: jobs.stage(job, pages.get, window, installed,
                    jobs.digest([jobs.proposal_for(job, pages.get, installed), window, installed]),
                    journal, arm, exchange))
            window["end"] = old
            assert not calls
            if scenario == "verify-second":
                for conflict in ("uncertain-", "reconcile-"):
                    marker = journal / (conflict + str(int(run)-1))
                    marker.write_text("{}")
                    refused(stage)
                    assert not calls and not (journal / ("probe-" + terms.probe_sha256)).exists()
                    marker.unlink()
            if scenario == "verify-first":
                with patch.object(writer_release, "VERIFY_LOGINS", probes[::-1]):
                    refused(stage)
                assert not calls
            if scenario == "interrupted":
                refused(stage)
                assert (journal / ("uncertain-" + run)).exists() and "requester" in calls
            else:
                assert stage() == watch["receipt"]
                if operation == "create":
                    assert list(calls).index("requester") < list(calls).index("verifier") < list(calls).index("publisher")
                assert len(jobs.canonical(watch["receipt"])) <= 4096

                def read(method, path, token):
                    return calls["inspector"](method, path, None)[1]

                refused(lambda: jobs.verify_admission(job, pages.get, installed, watch["receipt"] | {"end": now+299},
                                                       "fixture", read, time.time()))
                assert jobs.verify_admission(job, pages.get, installed, watch["receipt"], "fixture", read,
                                             time.time()) == jobs.paths(run, source)
            refused(stage)

        for change in (dict(run_attempt="2"), dict(ref="refs/heads/other"), dict(runner_environment="self-hosted"),
                       dict(repository_id="123"), dict(aud="wrong"), dict(exp=int(time.time())-2)):
            login("github", run, source, override=change, expect=400)
        login("cleanup", run, source, signer="publisher", expect=400)
        calls["github"] = login("github", run, source)
        admission, custody = jobs.paths(run, source)
        data = {"options": {"cas": 0}, "data": {"run": run, "source": source, "operation": operation}}
        for lane, request in calls.items():
            for path in ("sys/policies/acl/default", jobs.mount(lane) + "/role/job", "auth/token/create"):
                assert request("POST", path, {})[0] == 403
            if lane != "verifier":
                assert request("POST", admission, data)[0] == 403
            if lane != "publisher":
                assert request("POST", custody, data)[0] == 403
        assert calls["verifier"]("POST", admission, data)[0] == 200
        assert jobs.read(calls["publisher"], admission)["data"] == data["data"]
        assert calls["publisher"]("POST", custody, data)[0] == 200
        assert calls["publisher"]("POST", custody, data)[0] == 403
        assert jobs.read(calls["github"], custody)["data"] == data["data"]
        for field in ("sha", "workflow_sha"):
            wrong = login("github", run, source, override={field: "0"*40})
            assert wrong("GET", custody, None)[0] == 403
        calls["github"] = login("github", run, source)
        from github_plan import BAO

        def fetch(opener, url, label, headers, payload=None):
            assert url.startswith(BAO + "/v1/")
            path = url[len(BAO + "/v1/"):]
            if payload:
                code, body = api(None)("POST", path, json.loads(payload))
            else:
                code, body = api(headers["X-Vault-Token"])("GET", path, None)
            assert code == 200
            return body

        assert jobs.custody(None, github_token, run, source, fetch, operation=operation, recheck=lambda: None) == data["data"]
        if operation == "verify":
            refused(lambda: jobs.custody(None, github_token, run, source, fetch))
        for lane, request in calls.items():
            if lane != "github":
                assert request("GET", custody, None)[0] == 403
            if lane != "publisher":
                assert request("GET", admission, None)[0] == 403
        if previous:
            assert previous["github"]("GET", custody, None)[0] == 403
            assert previous["cleanup"]("DELETE", custody.replace("/data/", "/metadata/"), None)[0] == 403
        previous = calls
        if scenario == "expiry":
            if "--expiry" in sys.argv:
                time.sleep(93)
                new = login("github", run, source)
                assert new("GET", custody, None)[0] == 404
                meta = jobs.read(calls["cleanup"], custody.replace("/data/", "/metadata/"))
                assert not meta["versions"]["1"]["destroyed"]
                print("Retained data inaccessible after real expiry without cleanup.")
            continue
        with patch.object(jobs, "time") as clock, patch.object(owner, "time") as owner_clock:
            clock.time.return_value = owner_clock.time.return_value = now
            deleted = []
            reads = []

            def limited(method, path, body):
                if method == "DELETE":
                    assert clock.time() >= window["start"] + 310
                    deleted.append(path)
                    if scenario == "failed-delete" and len(deleted) == 2:
                        return 500, None
                code, result = calls["cleanup"](method, path, body)
                if method == "GET" and "/metadata/" in path:
                    reads.append(path)
                    if scenario == "late-uncertainty" and len(reads) == 5:
                        jobs.record(journal, "uncertain-" + run, watch["receipt"])
                if method == "GET" and "/metadata/" in path and code == 200 and scenario in ("too-long", "too-late"):
                    from datetime import datetime, timedelta
                    v = result["data"]["versions"]["1"]
                    expiry = datetime.fromisoformat(v["deletion_time"])
                    if scenario == "too-late":
                        v["created_time"] = (datetime.fromisoformat(v["created_time"]) + timedelta(seconds=220)).isoformat()
                    v["deletion_time"] = (expiry + timedelta(seconds=220)).isoformat()
                if path == "sys/health":
                    result["server_time_utc"] = int(clock.time())
                return code, result

            def ready(ack):
                assert ack == jobs.digest(watch["receipt"])
                if scenario == "lost":
                    raise RuntimeError("issuer disconnected")

            def finish():
                # The fixture arms synchronously before handing out any service login.
                # Resume the same independent watchdog at its acknowledgement.
                with patch.object(jobs, "arm_cleanup", return_value=jobs.digest(watch["receipt"])):
                    jobs.supervise(watch["receipt"], journal, limited, ready, evidence)

            def sleep(delay):
                clock.time.return_value = owner_clock.time.return_value = now + delay
            clock.sleep.side_effect = sleep

            def evidence(receipt):
                meta = {}
                for path in (admission, custody):
                    path = path.replace("/data/", "/metadata/")
                    meta[path] = jobs.digest(jobs.read(limited, path))
                if scenario == "changed":
                    meta[path] = "0" * 64
                return dict(receipt=jobs.digest(receipt), metadata=meta, store=plan["store"],
                            providers_revoked=True, closed=True)

            if scenario in ("changed", "interrupted", "failed-delete", "late-uncertainty", "too-long", "too-late"):
                try:
                    refused(finish)
                except FileNotFoundError:
                    assert scenario == 'interrupted'
                assert (journal / ("reconcile-" + run)).exists()
                assert len(deleted) == (2 if scenario == "failed-delete" else 0)
            else:
                finish()
                assert (journal / ("retired-" + run)).exists()
                jobs.absent(calls["github"], custody)
        print("Delegation passed", scenario)


if __name__ == "__main__":
    fixtures["fixture"](sys.argv[1], checks=exercise, with_port=True)
