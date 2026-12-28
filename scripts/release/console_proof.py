"""Check a protected Console job's proof. No provider inputs or write operation."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.request import ProxyHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runner-canary"))
from github_plan import BAO, RUN_ID, SHA256, NoRedirect, fetch, oidc_url

REPO = "arcforgelabs/platform"
WORKFLOW = f"{REPO}/.github/workflows/console-delivery.yml@refs/heads/main"
AUDIENCE = "arcforge-console-delivery-2059"


def require(ok):
    if not ok:
        raise ValueError("Console proof refused")


def unique(items):
    result = dict(items)
    require(len(result) == len(items))
    return result


def check(env):
    run, commit, scope = env["GITHUB_RUN_ID"], env["GITHUB_SHA"], env["ORDER"]
    require(RUN_ID.fullmatch(run) and re.fullmatch("[0-9a-f]{40}", commit)
            and env["GITHUB_WORKFLOW_SHA"] == commit and env["GITHUB_WORKFLOW_REF"] == WORKFLOW
            and env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REPOSITORY_ID"] == "1409878220"
            and env["GITHUB_REPOSITORY_OWNER_ID"] == "283047083" and env["GITHUB_JOB"] == "authorize"
            and env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_REF"] == "refs/heads/main" and env["RUNNER_ENVIRONMENT"] == "github-hosted"
            and SHA256.fullmatch(scope) and scope == env["EXPECTED_ORDER"])
    require(re.fullmatch("[1-9][0-9]{9}", env["DEADLINE"]) and time.time() < int(env["DEADLINE"]))
    deadline = int(env["DEADLINE"])
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def read(url, **kwargs):
        return json.loads(fetch(opener, url, "proof", **kwargs), object_pairs_hook=unique)

    jwt = read(oidc_url(env["ACTIONS_ID_TOKEN_REQUEST_URL"], AUDIENCE),
               headers={"Authorization": "Bearer " + env["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})["value"]
    require(type(jwt) is str and jwt)
    name = "job-" + run
    started = time.monotonic()
    login = read(BAO + "/v1/auth/jwt-console-delivery/login",
                 payload=json.dumps(dict(role=name, jwt=jwt)).encode(),
                 headers={"Content-Type": "application/json"})["auth"]
    token = login["client_token"]
    # OpenBao 2.7.4 PopulateTokenAuth marks service logins renewable even
    # without renewal rights. The issuer must verify the one-use role and ACL.
    require(type(token) is str and token and type(login["renewable"]) is bool
            and login["token_type"] == "service" and not login.get("identity_policies")
            and login["policies"] == login["token_policies"] == ["console-delivery-2059-" + run]
            and type(login["lease_duration"]) is int and 0 < login["lease_duration"] <= 60)
    document = read(BAO + "/v1/console-delivery-2059/data/" + run + "?version=1",
                    headers={"X-Vault-Token": token})["data"]
    meta, proof = document["metadata"], document["data"]
    require(type(meta["version"]) is int and meta["version"] == 1 and meta["destroyed"] is False
            and meta["deletion_time"] == "" and type(proof) is dict
            and set(proof) == {"scope_sha256", "workflow_sha", "run_id", "challenge_sha256", "expires_at"}
            and all(type(value) is str for value in proof.values())
            and proof["scope_sha256"] == scope and proof["run_id"] == run
            and proof["workflow_sha"] == commit and SHA256.fullmatch(proof["challenge_sha256"])
            and re.fullmatch("[1-9][0-9]{9}", proof["expires_at"])
            and int(proof["expires_at"]) <= deadline
            and 0 < int(proof["expires_at"]) - time.time() <= 60
            and 0 <= time.monotonic() - started < login["lease_duration"])
    return sha256(json.dumps(proof, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


if __name__ == "__main__":
    try:
        print("Console proof SHA-256 " + check(os.environ))
    except Exception:
        sys.exit("Console proof unavailable. Reconcile this run before further action.")
