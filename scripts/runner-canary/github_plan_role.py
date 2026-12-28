"""Render the OpenBao role and read-only policy for one reviewed workflow run."""

import argparse
import json
import re

from github_plan import AUDIENCE, RUN_ID


REPOSITORY = "arcforgelabs/platform"
WORKFLOW = ".github/workflows/runner-canary-plan.yml"
ENVIRONMENT = "runner-canary-production"
SUBJECT = f"repo:arcforgelabs@283047083/platform@1409878220:environment:{ENVIRONMENT}"
RUNNERS = {"github": "github-hosted"}


def configurations(run, commit, compute, *, operation=None):
    if compute not in RUNNERS:
        raise ValueError("Unverified runner identity")
    if not RUN_ID.fullmatch(run) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Provide an exact GitHub run ID and workflow commit")
    policy_name = f"runner-canary-plan-{run}"
    path = f"runner-canary/data/github-plans/{run}"
    workflow, subject, audience = WORKFLOW, SUBJECT, AUDIENCE
    if operation is not None:
        from github_writer import AUDIENCE as writer_audience, OPERATIONS

        if operation not in OPERATIONS:
            raise ValueError("Provide an exact writer operation")
        policy_name = f"runner-canary-writer-{operation}-{run}"
        path = f"runner-canary/data/github-writes/{operation}/{run}"
        workflow = ".github/workflows/runner-canary-write.yml"
        subject = "repo:arcforgelabs@283047083/platform@1409878220:environment:runner-canary-writer-production"
        audience = writer_audience
    role = {
        "role_type": "jwt",
        "user_claim": "run_id",
        "bound_audiences": [audience],
        "bound_subject": subject,
        "bound_claims": {
            "repository_id": "1409878220",
            "repository_owner_id": "283047083",
            "workflow_ref": f"{REPOSITORY}/{workflow}@refs/heads/main",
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
    parser.add_argument("--operation", choices=("create", "reconcile"))
    args = parser.parse_args()
    try:
        role, policy = configurations(args.run, args.commit, args.compute, operation=args.operation)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(role, indent=2) if args.kind == "role" else policy, end="\n" if args.kind == "role" else "")
