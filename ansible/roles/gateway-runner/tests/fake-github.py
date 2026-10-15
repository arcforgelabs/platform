#!/usr/bin/python3 -I
"""A stand-in for the parts of GitHub that platform-plan-gate talks to. Test
only (tests/plan-gate-attack.sh). It signs OIDC tokens with a throwaway key
the way GitHub's token service does, and answers the few API calls the gate
makes from fixed data.

    fake-github.py serve <dir>               serve on 127.0.0.1:8765
    fake-github.py mint <dir> <scenario> [json overrides] [--key other|--alg none]
                                             print a token

<dir> holds oidc.pem (GitHub's signing key here), other.pem (an attacker's
key), and the workflow files that the fake commits hold:
main.yml (main and the honest pull request) and branch.yml (the branch's edit).
"""
import base64
import hashlib
import json
import subprocess
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

REPO = "arcforgelabs/platform"
WORKFLOW = ".github/workflows/plan.yml"
ISSUER = "https://token.actions.githubusercontent.com"
REQUEST_TOKEN = "test-request-token"
APP_TOKEN = "ghs_test-installation-token"
KID = "test-kid"
OUR_RUNNER = 77

COMMITS = {  # commit -> the workflow file in it
    "a" * 40: "main.yml",    # main
    "b" * 40: "main.yml",    # an honest pull request's merge commit
    "e" * 40: "branch.yml",  # a branch that edits the plan workflow
    "c" * 40: "main.yml",    # an older commit on main
}
MAIN = "a" * 40

# check run (job) id -> job, as /repos/{repo}/actions/jobs/{id} returns it
JOBS = {
    5001: {"run_id": 1001, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
    5002: {"run_id": 1002, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
    5003: {"run_id": 1001, "run_attempt": 1, "name": "static", "status": "in_progress", "runner_id": 3},
    5004: {"run_id": 1000, "run_attempt": 1, "name": "plan", "status": "completed", "runner_id": 70},
    5005: {"run_id": 1005, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
    5006: {"run_id": 1005, "run_attempt": 1, "name": "apply", "status": "in_progress", "runner_id": OUR_RUNNER},
    5007: {"run_id": 1006, "run_attempt": 1, "name": "apply", "status": "in_progress", "runner_id": OUR_RUNNER},
}
for job_id, job in JOBS.items():
    job["id"] = job_id


def pr_claims(commit: str, run: int, check: int) -> dict:
    ref = "refs/pull/7/merge"
    return {
        "repository": REPO, "repository_owner": "arcforgelabs", "repository_id": "1",
        "runner_environment": "self-hosted", "event_name": "pull_request",
        "ref": ref, "ref_type": "branch", "base_ref": "main", "head_ref": "attack",
        "sha": commit, "workflow_ref": f"{REPO}/{WORKFLOW}@{ref}", "workflow_sha": commit,
        "job_workflow_ref": f"{REPO}/{WORKFLOW}@{ref}", "job_workflow_sha": commit,
        "run_id": str(run), "run_attempt": "1", "check_run_id": str(check),
    }


def scenario(name: str) -> dict:
    if name == "honest":   # main's workflow on an honest pull request
        return pr_claims("b" * 40, 1001, 5001)
    if name == "branch":   # the branch's edited workflow, on our runner
        return pr_claims("e" * 40, 1002, 5002)
    if name == "push":     # main's workflow on a push to main
        c = pr_claims(MAIN, 1005, 5005)
        c.update(event_name="push", ref="refs/heads/main", base_ref="", head_ref="",
                 workflow_ref=f"{REPO}/{WORKFLOW}@refs/heads/main",
                 job_workflow_ref=f"{REPO}/{WORKFLOW}@refs/heads/main")
        return c
    if name == "apply":    # the apply job of that same run, on main's head
        c = scenario("push")
        c.update(check_run_id="5006")
        return c
    if name == "apply-stale":  # an apply job of an older run on main, re-run
        c = scenario("push")
        c.update(sha="c" * 40, workflow_sha="c" * 40, job_workflow_sha="c" * 40, run_id="1006", check_run_id="5007")
        return c
    raise SystemExit(f"unknown scenario {name}")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def mint(directory: str, claims: dict, key: str = "oidc", alg: str = "RS256", audience: str = "arcforge-platform-tofu") -> str:
    now = int(time.time())
    body = {"iss": ISSUER, "aud": audience, "iat": now, "nbf": now, "exp": now + 300, "jti": str(now)}
    body.update(claims)
    body = {k: v for k, v in body.items() if v is not None}
    header = b64url(json.dumps({"alg": alg, "typ": "JWT", "kid": KID}).encode())
    payload = b64url(json.dumps(body).encode())
    if alg == "none":
        return f"{header}.{payload}."
    signature = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", f"{directory}/{key}.pem"],
        input=f"{header}.{payload}".encode(), capture_output=True, check=True,
    ).stdout
    return f"{header}.{payload}.{b64url(signature)}"


def jwks(directory: str) -> dict:
    modulus = subprocess.run(
        ["openssl", "rsa", "-in", f"{directory}/oidc.pem", "-noout", "-modulus"],
        capture_output=True, check=True, text=True,
    ).stdout.strip().split("=", 1)[1]
    n = bytes.fromhex(modulus)
    return {"keys": [{"kty": "RSA", "alg": "RS256", "use": "sig", "kid": KID, "n": b64url(n), "e": b64url((65537).to_bytes(3, "big"))}]}


def blob_sha(path: str) -> str:
    data = open(path, "rb").read()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def serve(directory: str) -> None:
    keys = jwks(directory)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # quiet
            pass

        def reply(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def app_token_ok(self) -> bool:
            return self.headers.get("Authorization") == f"Bearer {APP_TOKEN}"

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            query = dict(urllib.parse.parse_qsl(url.query))
            parts = url.path.strip("/").split("/")
            if url.path == "/jwks":
                return self.reply(200, keys)
            if url.path == "/oidc":  # ACTIONS_ID_TOKEN_REQUEST_URL
                if self.headers.get("Authorization", "").lower() != f"bearer {REQUEST_TOKEN}":
                    return self.reply(401, {"message": "bad request token"})
                token = mint(directory, scenario(query["scenario"]), audience=query.get("audience"))
                return self.reply(200, {"value": token})
            if not self.app_token_ok():
                return self.reply(401, {"message": "Bad credentials"})
            if url.path == f"/repos/{REPO}/contents/{WORKFLOW}":
                ref = query.get("ref", "")
                # A tag named main holds the branch's edit: the gate must
                # never ask for ref=main.
                name = "branch.yml" if ref == "main" else COMMITS.get(ref)
                if name is None:
                    return self.reply(404, {"message": "No commit found"})
                return self.reply(200, {"type": "file", "path": WORKFLOW, "sha": blob_sha(f"{directory}/{name}")})
            if url.path == f"/repos/{REPO}/branches/main":
                return self.reply(200, {"name": "main", "commit": {"sha": MAIN}})
            if url.path.startswith(f"/repos/{REPO}/actions/jobs/"):
                job = JOBS.get(int(parts[-1]))
                return self.reply(200, job) if job else self.reply(404, {"message": "Not Found"})
            if url.path.startswith(f"/repos/{REPO}/actions/runs/") and parts[-1] == "jobs":
                run, attempt = int(parts[-4]), int(parts[-2])
                jobs = [j for j in JOBS.values() if j["run_id"] == run and j["run_attempt"] == attempt]
                return self.reply(200, {"total_count": len(jobs), "jobs": jobs})
            return self.reply(404, {"message": "Not Found"})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path.startswith("/app/installations/") and self.path.endswith("/access_tokens"):
                with open(f"{directory}/app-token-requests", "a") as f:
                    f.write(json.dumps(body, sort_keys=True) + "\n")
                return self.reply(201, {"token": APP_TOKEN})
            return self.reply(404, {"message": "Not Found"})

    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()


def main() -> None:
    if sys.argv[1] == "serve":
        serve(sys.argv[2])
        return
    if sys.argv[1] == "mint":
        directory, name = sys.argv[2], sys.argv[3]
        rest = sys.argv[4:]
        options = {"key": "oidc", "alg": "RS256", "audience": "arcforge-platform-tofu"}
        claims = scenario(name)
        while rest:
            item = rest.pop(0)
            if item.startswith("--"):
                options[item[2:]] = rest.pop(0)
            else:
                claims.update(json.loads(item))
        print(mint(directory, claims, **options))
        return
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
