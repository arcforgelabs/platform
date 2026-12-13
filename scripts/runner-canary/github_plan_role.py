"""Render the OpenBao role and read-only policy for one reviewed workflow run."""

import argparse
import json
import re

from github_plan import AUDIENCE, RUN_ID


REPOSITORY = "arcforgelabs/platform"
WORKFLOW = ".github/workflows/runner-canary-plan.yml"
ENVIRONMENT = "runner-canary-production"
SUBJECT = f"repo:arcforgelabs@283047083/platform@1409878220:environment:{ENVIRONMENT}"
RUNNERS = {"github": "github-hosted", "blacksmith": "self-hosted"}


def configurations(run, commit, compute):
    if not RUN_ID.fullmatch(run) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Provide an exact GitHub run ID and workflow commit")
    policy_name = f"runner-canary-plan-{run}"
    path = f"runner-canary/data/github-plans/{run}"
    role = {
        "role_type": "jwt",
        "user_claim": "run_id",
        "bound_audiences": [AUDIENCE],
        "bound_subject": SUBJECT,
        "bound_claims": {
            "repository_id": "1409878220",
            "repository_owner_id": "283047083",
            "workflow_ref": f"{REPOSITORY}/{WORKFLOW}@refs/heads/main",
            "workflow_sha": commit,
            "ref": "refs/heads/main",
            "event_name": "workflow_dispatch",
            "run_id": run,
            "run_attempt": "1",
            "runner_environment": RUNNERS[compute],
        },
        "token_policies": [policy_name],
        "token_no_default_policy": True,
        "token_type": "batch",
        "token_explicit_max_ttl": 60,
        "token_ttl": 60,
    }
    policy = f'path "{path}" {{\n  capabilities = ["read"]\n}}\n'
    return role, policy


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("role", "policy"))
    parser.add_argument("run")
    parser.add_argument("commit")
    parser.add_argument("compute", choices=RUNNERS)
    args = parser.parse_args()
    try:
        role, policy = configurations(args.run, args.commit, args.compute)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(role, indent=2) if args.kind == "role" else policy, end="\n" if args.kind == "role" else "")
