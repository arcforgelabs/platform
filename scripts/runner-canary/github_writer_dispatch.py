"""Read and verify a pending hosted writer run before Staff custody is issued.

Call bind_dispatch with the request and response from the same trusted dispatch
call. GitHub's run readback does not attest its dispatch inputs. This module
does not dispatch a run, approve it, or send credentials.
"""

from dataclasses import dataclass, asdict
import hashlib
import json
import os
import re
import stat
import subprocess
import time

from github_plan import GRANT_ID, MAX_PLAN_BYTES, R2_HOST, RUN_ID, SHA256, Refused
from github_plan_role import REPOSITORY, RUNNERS
from staff_approval import checked_scope, verify_plan_receipt
from writer import Refused as StaffRefused


WORKFLOW = "runner-canary-write.yml"
WORKFLOW_PATH = f".github/workflows/{WORKFLOW}"
DISPATCH_PATH = f"actions/workflows/{WORKFLOW}/dispatches"
REPOSITORY_ID = 1409878220
OWNER_ID = 283047083
REVIEWER = ("Team", 17535378, "production-deployers")
MAIN = "main"
ENVIRONMENT = "runner-canary-writer-production"
ENVIRONMENT_PATH = f"environments/{ENVIRONMENT}"
SOURCE = re.compile(r"[0-9a-f]{40}")
REVISION = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
OPERATIONS = ("create", "reconcile", "verify", "remove")
HOSTED_WRITER = f"github-actions:{REPOSITORY}"


@dataclass(frozen=True)
class WriterInputs:
    grant: str
    plan_sha256: str
    operation: str
    compute: str
    probe_sha256: str = ""
    probe_end: str = ""

    def __post_init__(self):
        if self.operation == "remove" and self.compute != "github":
            raise Refused("removal requires the protected GitHub runner")
        if self.operation == "verify":
            if (self.compute != "github" or not matches(SHA256, self.probe_sha256)
                    or not matches(re.compile("[1-9][0-9]{9}"), self.probe_end)):
                raise Refused("exact probe login required")
        elif self.probe_sha256 != "" or self.probe_end != "":
            raise Refused("unexpected probe outside verification")
        if (not matches(GRANT_ID, self.grant) or not matches(SHA256, self.plan_sha256)
                or self.operation not in OPERATIONS or self.compute not in tuple(RUNNERS)):
            raise Refused("invalid exact writer inputs")

    def dispatch_body(self):
        inputs = asdict(self)
        if self.operation != "verify":
            del inputs["probe_sha256"], inputs["probe_end"]
        return {"ref": MAIN, "inputs": inputs}


@dataclass(frozen=True)
class ProtectedEnvironment:
    id: int
    updated_at: str


@dataclass(frozen=True)
class Dispatch:
    run: int
    source: str
    inputs: WriterInputs
    environment: ProtectedEnvironment


def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def positive_int(value):
    return type(value) is int and matches(RUN_ID, str(value))


def require(condition, message):
    if not condition:
        raise Refused(message)


def exact_reviewers(reviewers):
    if not isinstance(reviewers, list) or len(reviewers) != 1:
        return False
    try:
        entry = reviewers[0]
        reviewer = entry["reviewer"]
        return (entry["type"], reviewer["id"], reviewer["slug"]) == REVIEWER
    except (KeyError, TypeError):
        return False


def protected_environment(get):
    """Pin the protected environment before and after the trusted dispatch."""
    try:
        env = get(ENVIRONMENT_PATH)
        require(env["name"] == ENVIRONMENT and positive_int(env["id"])
                and matches(REVISION, env["updated_at"])
                and env["can_admins_bypass"] is False, "writer environment is not protected")
        require(env["deployment_branch_policy"] == {
            "protected_branches": False, "custom_branch_policies": True,
        }, "writer environment does not use an explicit branch policy")
        rules = env["protection_rules"]
        require(len(rules) == 2 and {rule["type"] for rule in rules} == {
            "branch_policy", "required_reviewers",
        }, "unexpected writer environment rules")
        reviewer_rule = next(rule for rule in rules if rule["type"] == "required_reviewers")
        require(exact_reviewers(reviewer_rule["reviewers"]), "writer environment has different reviewers")
        branches = get(f"{ENVIRONMENT_PATH}/deployment-branch-policies?per_page=100")
        require(branches["total_count"] == 1 and len(branches["branch_policies"]) == 1
                and branches["branch_policies"][0]["name"] == MAIN
                and branches["branch_policies"][0]["type"] == "branch",
                "writer environment admits a different branch")
        return ProtectedEnvironment(env["id"], env["updated_at"])
    except (KeyError, TypeError, AttributeError):
        raise Refused("incomplete writer environment evidence") from None


def bind_dispatch(request, response, *, expected, source, environment):
    """Bind reviewed terms to a response from POST DISPATCH_PATH on REPOSITORY."""
    require(matches(SOURCE, source) and isinstance(environment, ProtectedEnvironment)
            and positive_int(environment.id) and matches(REVISION, environment.updated_at),
            "a reviewed source and protected environment are required")
    require(isinstance(expected, WriterInputs) and request == expected.dispatch_body(),
            "dispatch inputs differ from the reviewed writer terms")
    try:
        run = response["workflow_run_id"]
        require(positive_int(run)
                and response["run_url"] == f"https://api.github.com/repos/{REPOSITORY}/actions/runs/{run}"
                and response["html_url"] == f"https://github.com/{REPOSITORY}/actions/runs/{run}",
                "dispatch response does not identify an exact Platform run")
    except (KeyError, TypeError):
        raise Refused("trusted dispatch response lacks an exact run ID") from None
    return Dispatch(run, source, expected, environment)


def platform_repository(repository):
    return (repository["id"], repository["full_name"], repository["owner"]["id"]) == (
        REPOSITORY_ID, REPOSITORY, OWNER_ID,
    )


def verify_pending(dispatch, get):
    """Verify the immutable dispatch terms against fresh GitHub readback.

    `get` accepts repository-relative REST paths and returns authenticated,
    decoded responses. Call again before issuing custody if Staff was asked
    to approve between observations.
    """
    try:
        require(positive_int(dispatch.run) and matches(SOURCE, dispatch.source),
                "invalid trusted dispatch evidence")
        path = f"actions/runs/{dispatch.run}"
        workflow = get(f"actions/workflows/{WORKFLOW}")
        require(workflow["path"] == WORKFLOW_PATH and workflow["state"] == "active"
                and positive_int(workflow["id"]), "writer workflow is not the reviewed path")
        run = get(path)
        require(run["id"] == dispatch.run and run["workflow_id"] == workflow["id"]
                and platform_repository(run["repository"]) and platform_repository(run["head_repository"])
                and run["path"] == WORKFLOW_PATH and run["head_sha"] == dispatch.source
                and run["head_branch"] == MAIN and run["event"] == "workflow_dispatch"
                and type(run["run_attempt"]) is int and run["run_attempt"] == 1,
                "pending run differs from the exact writer dispatch")
        require(run["status"] == "waiting" and run["conclusion"] is None,
                "writer run is not waiting for environment approval")
        require(protected_environment(get) == dispatch.environment,
                "writer environment changed after dispatch")
        pending = get(f"{path}/pending_deployments")
        require(isinstance(pending, list) and len(pending) == 1,
                "exactly one pending writer approval is required")
        gate = pending[0]
        require(gate["environment"]["id"] == dispatch.environment.id
                and gate["environment"]["name"] == ENVIRONMENT
                and exact_reviewers(gate["reviewers"]),
                "pending approval is for a different environment or reviewer")
    except (KeyError, TypeError, AttributeError):
        raise Refused("incomplete pending writer run evidence") from None
    return dispatch


def hosted_create_request(dispatch, get, manifest, plan_receipt, plan_path, entity, *, checkout, nonce, clock=time.time):
    """Build the single create request shown to Staff in the attended issuer."""
    if dispatch.inputs.operation != "create" or not matches(SHA256, nonce):
        raise Refused("the attended request must be for a fresh create")
    request = hosted_create_terms(dispatch, get, manifest, plan_receipt, plan_path, entity,
                                  checkout=checkout, clock=clock)
    canonical = json.dumps(request | {"nonce": nonce}, sort_keys=True, separators=(",", ":")).encode()
    return request | {"request_sha256": hashlib.sha256(canonical).hexdigest()}


def hosted_create_terms(dispatch, get, manifest, plan_receipt, plan_path, entity, *, checkout, clock=time.time):
    """Rebuild public terms without creating a second Staff challenge."""
    verify_pending(dispatch, get)
    require(dispatch.inputs.operation == "create", "create terms required")
    try:
        request = checked_scope(manifest, entity, hostname=HOSTED_WRITER, now=int(clock()))
        verify_plan_receipt(plan_receipt, request)
    except (StaffRefused, ValueError, TypeError, KeyError):
        raise Refused("the reviewed Staff scope or plan receipt is invalid") from None
    if (request["grant"] != dispatch.inputs.grant or request["plan_sha256"] != dispatch.inputs.plan_sha256
            or request["state_endpoint"] != f"https://{R2_HOST}"):
        raise Refused("Staff scope differs from the exact GitHub dispatch")
    # The attended issuer supplies its trusted Platform checkout and a plan
    # receipt from its approved planner, including the original source SHA.
    if plan_receipt.get("source") != request["source"]:
        raise Refused("the original source is missing from the planning receipt")
    try:
        result = subprocess.run(
            ["git", "-C", checkout, "merge-base", "--is-ancestor", request["source"], dispatch.source],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise Refused("the source ancestry could not be verified") from None
    if result.returncode != 0:
        raise Refused("the reviewed plan source is outside the writer history")
    try:
        with os.fdopen(os.open(plan_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as saved:
            storage = os.fstat(saved.fileno())
            if not stat.S_ISREG(storage.st_mode) or storage.st_mode & 0o077:
                raise Refused("saved plan is not a private regular file")
            content = saved.read(MAX_PLAN_BYTES + 1)
    except OSError:
        raise Refused("saved plan could not be read privately") from None
    if not 0 < len(content) <= MAX_PLAN_BYTES or hashlib.sha256(content).hexdigest() != request["plan_sha256"]:
        raise Refused("saved plan differs from the Staff request")
    if clock() >= request["expires_at"]:
        raise Refused("Staff request expired while checking the saved plan")
    request.update(
        github_run_id=str(dispatch.run),
        github_run_attempt=1,
        github_workflow=WORKFLOW_PATH,
        github_workflow_sha=dispatch.source,
        github_environment_id=dispatch.environment.id,
        github_environment_revision=dispatch.environment.updated_at,
        github_compute=dispatch.inputs.compute,
        github_operation=dispatch.inputs.operation,
    )
    return request
