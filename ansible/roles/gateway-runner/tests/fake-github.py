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

For platform-plan-source it also answers the compare, git commit, tree,
blob and tarball calls: each pull request commit in CHANGED changes the files listed, and
main's tarball (MAIN_TREE) is served from /codeload/, where the tarball API
redirects. Flag files in <dir> change that: redirect-elsewhere (the
redirect points to another host) and tarball-unsafe (a member climbs out of
the top directory). codeload-auth records only presence of an Authorization
header sent to /codeload/, never its value.

Release inspection reuses older main commit c as independent tooling P,
customer commit d as frozen C=Q, and b as its admitted release base.
Flag files release-moved and release-unprotected alter its release branch.
Exact PR 787 reuses merge b, head 1, protected base a and tree f. Flags
exact-moved, exact-move-on-download and exact-no-pr-permission exercise
stale metadata, movement after codeload and token-scope refusal.
"""
import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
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
    "d" * 40: "main.yml",    # a pull request that changes customer files only
    "f" * 40: "main.yml",    # one that changes a customer file and code
    "1" * 40: "main.yml",    # one that changes code only
    "2" * 40: "main.yml",    # one that changes a customer file and a bad name
    "3" * 40: "main.yml",    # one whose customer file is a symlink
    **{c * 40: "main.yml" for c in "456789"},  # more customer-file pull requests (CHANGED)
    **{"0" * 39 + c: "main.yml" for c in "abcd"},
}
MAIN = "a" * 40
EXACT_MERGE, EXACT_HEAD, EXACT_TREE = (char * 40 for char in "b1f")

# main's tree, as its tarball holds it
MAIN_TREE = {
    "AGENTS.md": b"rules\n",
    "CLAUDE.md": ("symlink", "AGENTS.md"),
    "tofu/customers/main.tf": b"# MAIN-CODE\n",
    "customers/README.md": b"format\n",
    "customers/cacme0.yaml": b"id: cacme0 # MAIN-ACME\n",
    "customers/old.yaml": b"name: old\n",
}
# pull request commit -> its changes against main: (file, status, content,
# tree mode, old name). The compare reply, the commit's tree for customers/
# and the blobs all come from this.
CHANGED = {
    "d" * 40: [("customers/cacme0.yaml", "modified", b"id: cacme0\ndisplay_name: Acme\nlogin: email_code\nstaff:\n  email_domain: acme.com.au\nsupport_email: support@arcforge.au\nagent_name: Acme\n# PR-ACME\n", "100644", None),
               ("customers/czed00.yaml", "added", b"id: czed00\ndisplay_name: Zed\nlogin: email_code\nstaff:\n  email_domain: zed.com.au\nsupport_email: support@arcforge.au\nagent_name: Zed\n# PR-ZED\n", "100644", None)],
    "f" * 40: [("customers/cacme0.yaml", "modified", b"id: cacme0\ndisplay_name: Acme\n", "100644", None),
               ("tofu/customers/main.tf", "modified", b"# BRANCH\n", "100644", None)],
    "1" * 40: [("customers/README.md", "modified", b"more\n", "100644", None)],
    "2" * 40: [("customers/cacme0.yaml", "modified", b"id: cacme0\ndisplay_name: Acme\n", "100644", None),
               ("customers/Acme.yaml", "added", b"name: x\n", "100644", None)],
    "3" * 40: [("customers/link.yaml", "added", b"/etc/shadow", "120000", None)],
    "4" * 40: [("customers/czed00.yaml", "renamed", b"name: old\n", "100644", "customers/old.yaml")],
    "5" * 40: [("customers/old.yaml", "removed", None, None, None)],
    "6" * 40: [("customers/run.yaml", "added", b"name: run\n", "100755", None)],
    "7" * 40: [("customers/../x.yaml", "added", b"name: x\n", "100644", None)],
    "8" * 40: [("customers/cacme0.yaml", "modified", b"id: [cacme0\n", "100644", None)],
    "0" * 39 + "a": [("customers/cacme0.yaml", "modified", b"id: cacme0\ndisplay_name: Acme\nlogin: email_code\nstaff:\n  email_domain: acme.com.au\nsupport_email: support@arcforge.au\nagent_name: Acme\nextra: 1\n# x\n", "100644", None)],
    "0" * 39 + "b": [("customers/cacme0.yaml", "modified", b"id: cacme0\ndisplay_name: Acme\nlogin: email_code\nstaff:\n  email_domain: acme.com.au\nsupport_email: x@evil.example/../\nagent_name: Acme\n# x\n", "100644", None)],
    "0" * 39 + "c": [("customers/cacme0.yaml", "modified", b"id: czed00\ndisplay_name: Zed\nlogin: email_code\nstaff:\n  email_domain: zed.com.au\nsupport_email: support@arcforge.au\nagent_name: Zed\n# x\n", "100644", None)],
    "0" * 39 + "d": [("customers/cacme0.yaml", "modified", b"id: cacme0\ndisplay_name: Acme\nlogin: email_code\nstaff: &s\n  email_domain: acme.com.au\nsupport_email: support@arcforge.au\nagent_name: Acme\n", "100644", None)],
    "9" * 40: [("customers/cacme0.yaml", "modified", b"id: cacme0\ndisplay_name: Acme\nlogin: email_code\nstaff:\n  email_domain: acme.com.au\nsupport_email: support@arcforge.au\nagent_name: Acme\n# PR-ACME\n", "100644", None)],
}
# Commit 9's tree holds other bytes than the compare names.
TREE_OVERRIDE = {"9" * 40: {"cacme0.yaml": b"id: cacme0\ndisplay_name: Acme\nlogin: email_code\nstaff:\n  email_domain: acme.com.au\nsupport_email: support@arcforge.au\nagent_name: Acme\n# SWAPPED\n"}}


def git_sha(kind: str, data: bytes) -> str:
    return hashlib.sha1(kind.encode() + b" %d\0" % len(data) + data).hexdigest()


BLOBS = {}
for _changes in list(CHANGED.values()) + [[(None, None, b, None, None) for b in o.values()] for o in TREE_OVERRIDE.values()]:
    for _change in _changes:
        if _change[2] is not None:
            BLOBS[git_sha("blob", _change[2])] = _change[2]


def compare_files(commit: str) -> list:
    out = []
    for name, status, body, _mode, old in CHANGED[commit]:
        item = {"filename": name, "status": status, "sha": git_sha("blob", body) if body is not None else "0" * 40}
        if old:
            item["previous_filename"] = old
        out.append(item)
    return out


def customers_tree(commit: str) -> list:
    entries = {}
    for name, body in MAIN_TREE.items():
        if name.startswith("customers/") and not isinstance(body, tuple):
            entries[name.split("/", 1)[1]] = ("100644", body)
    for name, status, body, mode, old in CHANGED[commit]:
        if old and old.startswith("customers/"):
            entries.pop(old.split("/", 1)[1], None)
        if name.startswith("customers/") and "/" not in name.split("/", 1)[1]:
            if body is None:
                entries.pop(name.split("/", 1)[1], None)
            else:
                entries[name.split("/", 1)[1]] = (mode, body)
    for name, body in TREE_OVERRIDE.get(commit, {}).items():
        entries[name] = ("100644", body)
    return [{"path": n, "mode": m, "type": "blob", "sha": git_sha("blob", b), "size": len(b)} for n, (m, b) in sorted(entries.items())]

# check run (job) id -> job, as /repos/{repo}/actions/jobs/{id} returns it
JOBS = {
    5001: {"run_id": 1001, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
    5002: {"run_id": 1002, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
    5003: {"run_id": 1001, "run_attempt": 1, "name": "static", "status": "in_progress", "runner_id": 3},
    5004: {"run_id": 1000, "run_attempt": 1, "name": "plan", "status": "completed", "runner_id": 70},
    5005: {"run_id": 1005, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
    5006: {"run_id": 1005, "run_attempt": 1, "name": "apply", "status": "in_progress", "runner_id": OUR_RUNNER},
    5007: {"run_id": 1006, "run_attempt": 1, "name": "apply", "status": "in_progress", "runner_id": OUR_RUNNER},
    # GitHub lags the runner: 5008 reads as queued with no runner once, 5010
    # as in_progress with no runner once, then right; 5009 stays queued.
    5008: {"run_id": 1008, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
    5009: {"run_id": 1009, "run_attempt": 1, "name": "plan", "status": "queued", "runner_id": None},
    5010: {"run_id": 1010, "run_attempt": 1, "name": "plan", "status": "in_progress", "runner_id": OUR_RUNNER},
}
LAGGING = {5008: {"status": "queued", "runner_id": None}, 5010: {"runner_id": None}}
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
    commits = {"data": "d", "mixed": "f", "code": "1", "badname": "2", "symlink": "3", "rename": "4",
               "delete": "5", "exec": "6", "climb": "7", "badyaml": "8", "swapped": "9"}
    schema = {"extrakey": "a", "bademail": "b", "namemismatch": "c", "anchor": "d"}
    if name in commits:    # main's workflow on a customer-file pull request
        return pr_claims(commits[name] * 40, 1001, 5001)
    if name in schema:     # one whose customer file breaks the schema
        return pr_claims("0" * 39 + schema[name], 1001, 5001)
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


def main_tarball(directory: str, commit: str = MAIN) -> bytes:
    top = f"arcforgelabs-platform-{commit}"  # GitHub names the top directory by the full commit
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz", format=tarfile.PAX_FORMAT) as tar:
        tar.pax_headers = {"comment": commit}
        tree = {**MAIN_TREE, "tofu/github/exact-pr.tf": b"# EXACT-PR-MERGE-CODE\n"} if commit == EXACT_MERGE else MAIN_TREE
        dirs = sorted({"/".join(p.split("/")[:i]) for p in tree for i in range(1, p.count("/") + 1)})
        for name in [""] + dirs:
            info = tarfile.TarInfo(f"{top}/{name}".rstrip("/") + "/")
            info.type, info.mode = tarfile.DIRTYPE, 0o775
            tar.addfile(info)
        for name, body in tree.items():
            info = tarfile.TarInfo(f"{top}/{name}")
            if isinstance(body, tuple):
                info.type, info.linkname = tarfile.SYMTYPE, body[1]
                tar.addfile(info)
            else:
                info.size, info.mode = len(body), 0o664
                tar.addfile(info, io.BytesIO(body))
        if os.path.exists(f"{directory}/tarball-unsafe"):
            info = tarfile.TarInfo(f"{top}/../escape")
            info.size = 3
            tar.addfile(info, io.BytesIO(b"bad"))
    return out.getvalue()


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
            if url.path in (f"/codeload/{REPO}/legacy.tar.gz/{commit}" for commit in (MAIN, EXACT_MERGE)):  # where the tarball redirects
                if self.headers.get("Authorization"):
                    with open(f"{directory}/codeload-auth", "a") as f:
                        f.write("authorization-present\n")
                commit = parts[-1]
                data = main_tarball(directory, commit)
                if commit == EXACT_MERGE and os.path.exists(f"{directory}/exact-move-on-download"):
                    open(f"{directory}/exact-moved", "w").close()
                self.send_response(200)
                self.send_header("Content-Type", "application/x-gzip")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return None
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
            if url.path in (f"/repos/{REPO}/tarball/{commit}" for commit in (MAIN, EXACT_MERGE)):
                commit = parts[-1]
                host = "127.0.0.2:8765" if os.path.exists(f"{directory}/redirect-elsewhere") else "127.0.0.1:8765"
                self.send_response(302)
                target = f"{REPO}/legacy.tar.gz/{'c' * 40 if os.path.exists(f'{directory}/redirect-other-commit') else commit}"
                self.send_header("Location", f"http://{host}/codeload/{target}?token=t")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            if url.path == f"/repos/{REPO}/pulls/787":
                head = "e" * 40 if os.path.exists(f"{directory}/exact-moved") else EXACT_HEAD
                return self.reply(200, {"number": 787, "state": "open", "draft": False,
                                        "merge_commit_sha": EXACT_MERGE,
                                        "head": {"sha": head, "repo": {"full_name": REPO}},
                                        "base": {"sha": MAIN, "ref": "main", "repo": {"full_name": REPO}}})
            if url.path == f"/repos/{REPO}/git/ref/pull/787/merge":
                return self.reply(200, {"ref": "refs/pull/787/merge",
                                        "object": {"type": "commit", "sha": EXACT_MERGE}})
            if url.path == f"/repos/{REPO}/git/commits/{EXACT_MERGE}":
                return self.reply(200, {"sha": EXACT_MERGE, "tree": {"sha": EXACT_TREE},
                                        "parents": [{"sha": MAIN}, {"sha": EXACT_HEAD}]})
            if url.path.startswith(f"/repos/{REPO}/compare/{MAIN}..."):
                commit = url.path.rsplit("...", 1)[1]
                if commit not in CHANGED:
                    return self.reply(404, {"message": "Not Found"})
                return self.reply(200, {"status": "ahead", "files": compare_files(commit)})
            release_history = {
                f"{'c' * 40}...{MAIN}": "ahead",  # P remains in advancing main
                f"{'b' * 40}...{'d' * 40}": "ahead",  # admitted base -> C
                f"{'d' * 40}...{MAIN}": "diverged",  # C need not be on main
            }
            if url.path.startswith(f"/repos/{REPO}/compare/"):
                status = release_history.get(parts[-1])
                if status is not None:
                    return self.reply(200, {"status": status})
            if url.path.startswith(f"/repos/{REPO}/git/commits/"):
                commit = parts[-1]
                if commit not in CHANGED:
                    return self.reply(404, {"message": "Not Found"})
                return self.reply(200, {"sha": commit, "tree": {"sha": git_sha("root", commit.encode())}})
            if url.path.startswith(f"/repos/{REPO}/git/trees/"):
                tree = parts[-1]
                for commit in CHANGED:
                    if tree == git_sha("root", commit.encode()):
                        return self.reply(200, {"sha": tree, "truncated": False, "tree": [
                            {"path": "customers", "mode": "040000", "type": "tree", "sha": git_sha("customers", commit.encode())},
                            {"path": "tofu", "mode": "040000", "type": "tree", "sha": "5" * 40}]})
                    if tree == git_sha("customers", commit.encode()):
                        return self.reply(200, {"sha": tree, "truncated": False, "tree": customers_tree(commit)})
                return self.reply(404, {"message": "Not Found"})
            if url.path.startswith(f"/repos/{REPO}/git/blobs/"):
                body = BLOBS.get(parts[-1])
                if body is None:
                    return self.reply(404, {"message": "Not Found"})
                return self.reply(200, {"sha": parts[-1], "size": len(body), "encoding": "base64",
                                        "content": base64.encodebytes(body).decode()})
            if url.path == f"/repos/{REPO}/branches/main":
                return self.reply(200, {"name": "main", "protected": True, "commit": {"sha": MAIN}})
            if url.path == f"/repos/{REPO}/branches/release%2F2026.11.10":
                return self.reply(200, {
                    "name": "release/2026.11.10",
                    "protected": not os.path.exists(f"{directory}/release-unprotected"),
                    "commit": {"sha": ("f" if os.path.exists(f"{directory}/release-moved") else "d") * 40},
                })
            if url.path.startswith(f"/repos/{REPO}/actions/jobs/"):
                job = JOBS.get(int(parts[-1]))
                if job and job["id"] in LAGGING:
                    job = {**job, **LAGGING.pop(job["id"])}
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
                if body.get("permissions", {}).get("pull_requests") == "read" and os.path.exists(f"{directory}/exact-no-pr-permission"):
                    return self.reply(403, {"message": "pull_requests read unavailable"})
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
