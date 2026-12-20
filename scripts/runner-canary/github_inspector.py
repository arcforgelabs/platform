"""Read back exactly the two first-install policies from an independent GitHub job."""
from hashlib import sha256
import json
import os
import re
from urllib.request import ProxyHandler, build_opener
from uuid import UUID

from first_install import policies, temporary_name
from github_plan import AUTH_MOUNT, RUN_ID, metadata, oidc_url
from github_plan_role import REPOSITORY, SUBJECT, WORKFLOW
from install_service import QUALIFIED_VERSION, api, require
from recovery import NoRedirect
from writer_release import PILOT


AUDIENCE = "arcforge-runner-canary-policy-readback"


def configuration(run, commit):
    """Used only after binding a protected, verification-only dispatch."""
    require(RUN_ID.fullmatch(run) and re.fullmatch("[0-9a-f]{40}", commit))
    name = temporary_name("runner-pilot-inspector", run)
    role = dict(
        role_type="jwt", user_claim="run_id", bound_subject=SUBJECT, bound_audiences=[AUDIENCE],
        bound_claims_type="string", bound_claims={
            "repository_id": "1409878220", "repository_owner_id": "283047083",
            "workflow_ref": f"{REPOSITORY}/{WORKFLOW}@refs/heads/main",
            "workflow_sha": commit, "sha": commit, "ref": "refs/heads/main",
            "event_name": "workflow_dispatch", "run_id": run, "run_attempt": "1",
            "runner_environment": "github-hosted",
        },
        token_policies=[name], token_no_default_policy=True, token_type="batch",
        token_ttl=60, token_explicit_max_ttl=60, clock_skew_leeway=-1,
        expiration_leeway=-1, not_before_leeway=-1,
    )
    acl = "".join('path "' + path + '" { capabilities = ["read"] }\n' for path in policies())
    return name, role, acl


def inspect(environment):
    run, commit = environment["GITHUB_RUN_ID"], environment["GITHUB_SHA"]
    name, role, _ = configuration(run, commit)
    require(environment["GITHUB_WORKFLOW_SHA"] == commit and environment["GITHUB_REPOSITORY"] == REPOSITORY
            and environment["GITHUB_WORKFLOW_REF"] == f"{REPOSITORY}/{WORKFLOW}@refs/heads/main"
            and environment["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and environment["GITHUB_REF"] == "refs/heads/main" and environment["GITHUB_RUN_ATTEMPT"] == "1"
            and environment["GITHUB_JOB"] == "verify-policies" and environment["GRANT"] == PILOT)
    target = re.fullmatch(r"([1-9][0-9]{0,9})-([1-5])-([a-f0-9]{64})", environment["VERIFY_TARGET"])
    require(target)
    deploy, voter, cluster = target.groups()
    node = int(voter)

    def healthy():
        code, data = api(node, "GET", "sys/health", None)
        require(code == 200 and data["version"] == QUALIFIED_VERSION and data["initialized"] is True
                and data["standby"] is False and data["sealed"] is False
                and UUID(data["cluster_id"]).int and str(UUID(data["cluster_id"])) == data["cluster_id"]
                and sha256(data["cluster_id"].encode()).hexdigest() == cluster)

    healthy()
    opener = build_opener(ProxyHandler({}), NoRedirect())
    jwt = metadata(opener, oidc_url(environment["ACTIONS_ID_TOKEN_REQUEST_URL"], AUDIENCE),
                   "GitHub identity", headers={"Authorization": "Bearer " +
                                               environment["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})["value"]
    code, result = api(node, "POST", "auth/" + AUTH_MOUNT + "/login", None, {"role": name, "jwt": jwt})
    require(code == 200)
    auth = result["auth"]
    require(auth["token_type"] == "batch" and auth["renewable"] is False
            and auth["policies"] == auth["token_policies"] == role["token_policies"]
            and not auth.get("identity_policies") and type(auth["lease_duration"]) is int
            and 0 < auth["lease_duration"] <= 60 and auth["client_token"])
    hashes = {}
    for path, expected in policies().items():
        code, result = api(node, "GET", path, auth["client_token"])
        require(code == 200)
        data = result["data"]
        require(data["name"] == path.rsplit("/", 1)[1] and data["policy"] == expected
                and type(data["version"]) is int and data["version"] == 1
                and data["allow_slashes_in_identity_templates"] is False
                and data["allow_wildcards_in_identity_templates"] is False and data["cas_required"] is False)
        hashes[path] = sha256(expected.encode()).hexdigest()
    healthy()
    return dict(run=run, commit=commit, grant=PILOT, deploy=int(deploy), node=node,
                cluster_sha256=cluster, policy_sha256=hashes, version=1)


if __name__ == "__main__":
    try:
        receipt = inspect(os.environ)
    except Exception:
        raise SystemExit("Policy readback unconfirmed. Reconcile the installation without replay.") from None
    print(json.dumps(receipt, sort_keys=True))
