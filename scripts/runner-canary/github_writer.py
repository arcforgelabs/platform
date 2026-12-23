"""Execute one hosted canary step using its private, run-bound custody record."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import time
from urllib.request import ProxyHandler, build_opener
from uuid import UUID

from github_plan import (
    AUTH_MOUNT, BAO, GRANT_ID, MAX_PLAN_BYTES, R2_HOST, RUN_ID, SHA256, check_pointer,
    fetch, metadata, oidc_url,
)
from recovery import NoRedirect, Recovery
from reply_drop import INSTANCE, Relay, _object, listen
from runner_client import CLAIM
from service import LINODE_INPUT, PROVIDER_ENV, PROVIDER_IDENTITIES, TAILSCALE_INPUT
from staff_approval import OPERATION, SCOPE_FIELDS, verify_plan_receipt
from writer import Approval, PLAN_INPUTS, PostgresPermit, Refused, Writer, require_pilot_access, runner_bindings


AUDIENCE = "arcforge-runner-canary-writer"
WRITER = "github-actions:arcforgelabs/platform"
OPERATIONS = {"create": "a", "reconcile": "b"}
SOURCE = re.compile(r"[0-9a-f]{40}")
DB_USER = re.compile(r"[a-z][a-z0-9_]{0,47}")
PSQL = Path("/usr/bin/psql")
CA_FILE = "/etc/ssl/certs/ca-certificates.crt"


def job_identity(env):
    if (env["GITHUB_REPOSITORY"], env["GITHUB_REF"], env["GITHUB_EVENT_NAME"], env["GITHUB_RUN_ATTEMPT"]) != (
        "arcforgelabs/platform", "refs/heads/main", "workflow_dispatch", "1",
    ):
        raise Refused("ineligible writer workflow")
    run, sha = env["GITHUB_RUN_ID"], env["GITHUB_SHA"]
    if not RUN_ID.fullmatch(run) or not SOURCE.fullmatch(sha):
        raise Refused("invalid writer workflow identity")
    return run, sha


def reviewed_create(env, run, grant, plan):
    import writer_release
    import github_release
    if github_release.static_mode():
        if (env["OPERATION"], env["GRANT"], env["PLAN_SHA256"]) != ("create", grant, plan):
            raise Refused("Static release differs from this create")
        github_release.static_check(env)
        return None
    worker = writer_release.current(env["GITHUB_SHA"])
    if (getattr(worker, "github", False) is not True or env["GITHUB_JOB"] != "writer"
            or str(worker.job.run) != run or job_identity(env)[0] != run):
        raise Refused("Missing GitHub release")
    worker.check(grant, plan, "create", "github", time.time())
    return worker


def custody(opener, env, run, operation):
    if operation == "create":
        reviewed_create(env, run, env["GRANT"], env["PLAN_SHA256"])
    identity = metadata(
        opener, oidc_url(env["ACTIONS_ID_TOKEN_REQUEST_URL"], AUDIENCE), "GitHub writer identity",
        headers={"Authorization": f"Bearer {env['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"},
    )["value"]
    import writer_release
    if writer_release.DELEGATION_SHA256 is not None:
        import job_delegation
        if env["COMPUTE"] != "github" or operation != "create" or job_identity(env)[0] != run or env["GITHUB_WORKFLOW_SHA"] != env["GITHUB_SHA"]:
            raise Refused("unexpected delegated writer")

        def checked_fetch(*args, **kwargs):
            reviewed_create(env, run, env["GRANT"], env["PLAN_SHA256"])
            return metadata(*args, **kwargs)

        return job_delegation.custody(opener, identity, run, env["GITHUB_SHA"], checked_fetch)
    if operation == "create":
        if reviewed_create(env, run, env["GRANT"], env["PLAN_SHA256"]) is not None:
            raise Refused("Missing delegated writer")
    elif operation != "reconcile":
        raise Refused("Unexpected writer")
    login = metadata(
        opener, f"{BAO}/v1/auth/{AUTH_MOUNT}/login", "OpenBao writer login",
        headers={"Content-Type": "application/json"},
        payload=json.dumps({"role": f"writer-{operation}-{run}", "jwt": identity}).encode(),
    )
    return metadata(
        opener, f"{BAO}/v1/runner-canary/data/github-writes/{operation}/{run}", "OpenBao writer custody",
        headers={"X-Vault-Token": login["auth"]["client_token"]},
    )["data"]["data"]


def authorization(record, operation, run, sha, grant, digest, now):
    if (record["operation"] != operation or record["run"] != run or record["source"] != sha
            or type(record["expires_at"]) is not int or not now < record["expires_at"] <= now + 600):
        raise Refused("writer custody does not match this run or has expired")
    # Preserve the exact hash of the attended Staff receipt used by admission.
    proof = record["staff_proof"].encode()
    scope = json.loads(proof)
    if (scope["operation"] != OPERATION or scope["writer"] != WRITER or not SOURCE.fullmatch(scope["source"])
            or scope["grant"] != grant or scope["plan_sha256"] != digest
            or not SHA256.fullmatch(scope["request_sha256"])
            or any(field not in scope for field in SCOPE_FIELDS)
            or scope["state_endpoint"] != f"https://{R2_HOST}"):
        raise Refused("Staff approval does not match the protected writer")
    if operation == "create" and not now < scope["expires_at"] <= record["expires_at"]:
        # The existing database permit checks the Staff deadline when reserving.
        # Custody must last at least that long, even if a row lock delays it.
        raise Refused("the Staff create deadline is expired or outlives writer custody")
    verify_plan_receipt(record["plan_receipt"], scope)
    approval = Approval(
        UUID(grant), scope["account"], scope["slot"], digest, UUID(scope["effect"]),
        scope["monthly_quote_cents"], scope["state_endpoint"], scope["monthly_cap_cents"],
        scope["expires_at"], hashlib.sha256(proof).hexdigest(),
    )
    return scope, approval


def database_identity(login):
    """Keep PlanetScale routing out of PostgreSQL session_user comparisons."""
    if not isinstance(login, str):
        return None
    role, dot, branch = login.partition(".")
    if not DB_USER.fullmatch(role):
        return None
    if not dot:
        return role, None
    if re.fullmatch(r"pscale_api_[a-z0-9]+", role) and re.fullmatch(r"[a-z0-9]{12}", branch):
        return role, branch
    return None


def pg_environment(connection, directory, name):
    user, host, password = (connection[k] for k in ("user", "host", "password"))
    if (set(connection) != {"user", "host", "password"} or database_identity(user) is None
            or not re.fullmatch(r"[a-z0-9.-]+\.psdb\.cloud", host)
            or not re.fullmatch(r"[\x21-\x7e]{1,1024}", password)):
        raise Refused("unexpected hosted Postgres connection")
    service = directory / f"{name}-service"
    passwd = directory / f"{name}-password"
    put_private(service, (
        f"[canary]\nhost={host}\nport=5432\ndbname=runner_canary\nuser={user}\n"
        f"sslmode=verify-full\nsslrootcert={CA_FILE}\nconnect_timeout=5\n"
    ).encode())
    escaped = password.replace("\\", "\\\\").replace(":", "\\:")
    put_private(passwd, f"{host}:5432:runner_canary:{user}:{escaped}\n".encode())
    return {"PATH": "/usr/bin:/bin", "PGSERVICE": "canary",
            "PGSERVICEFILE": str(service), "PGPASSFILE": str(passwd)}


def put_private(path, payload):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as result:
        result.write(payload)


def claim(database, grant):
    result = subprocess.run(
        [PSQL, "-XqAt", "-v", "ON_ERROR_STOP=1", "-v", f"grant_id={grant}"],
        input=CLAIM, text=True, capture_output=True, env=database, timeout=15, check=True,
    ).stdout.strip()
    if not result:
        return None
    if not re.fullmatch(r"[1-9][0-9]{0,18}", result) or int(result) >= 2**63:
        raise Refused("invalid hosted claim generation")
    return int(result)


def inputs(values, allowed, required):
    if (not isinstance(values, dict) or set(values) - allowed or required - set(values)
            or any(not isinstance(v, str) or not v or "\0" in v for v in values.values())):
        raise Refused("unexpected hosted OpenTofu inputs")
    return values


def unpack_workspace(checkout, directory, plan_source, runtime_source):
    def git(*args, **options):
        return subprocess.run(["/usr/bin/git", *args], cwd=checkout, timeout=40, check=True, **options)

    if git("rev-parse", "HEAD", capture_output=True, text=True).stdout.strip() != runtime_source:
        raise Refused("writer checkout does not match the authenticated runtime source")
    git("merge-base", "--is-ancestor", plan_source, runtime_source, capture_output=True)
    archive = directory / "reviewed-source.tar"
    git("archive", "--format=tar", f"--output={archive}", plan_source,
        "tofu/customers", "tofu/modules", "customers", capture_output=True)
    tree = directory / "checkout"
    tree.mkdir(mode=0o700)
    with tarfile.open(archive) as bundle:
        bundle.extractall(tree, filter="data")
    return tree / "tofu/customers"


def prepare_workspace(workspace, tofu, environment):
    for source, target in (
        (workspace / "runner-canary-credentials.tfoverride", workspace / "runner-canary-credentials_override.tf"),
        (workspace.parent / "modules/gateway-edge/runner-canary-r2.tfoverride",
         workspace.parent / "modules/gateway-edge/runner-canary-r2_override.tf"),
    ):
        if target.exists() or source.is_symlink():
            raise Refused("unexpected canary override")
        shutil.copyfile(source, target)
    # Initializing an existing box workspace reads its backend and installs only
    # locked providers. A missing workspace must stop, never be created here.
    subprocess.run(
        [tofu, "init", "-input=false", "-no-color", "-lockfile=readonly",
         "-backend-config=runner-canary.s3.tfbackend"], cwd=workspace, env=environment,
        stdin=subprocess.DEVNULL, capture_output=True, timeout=180, check=True,
    )


def _create_relay(env, run_id, grant, digest, worker, token, scope, commit):
    # Capture only the already checked binding. The loopback thread cannot
    # acquire or refresh a GitHub release or select a response mode.
    if reviewed_create(env, run_id, grant, digest) is not worker or time.time() >= scope["expires_at"]:
        raise Refused("Create approval expired or changed before apply")

    def receipt(identity):
        if commit(identity) is not True:
            raise Refused("provider receipt did not match the reserved create")

    settings = dict(label=scope["linode_label"], region=scope["linode_region"],
                    size=scope["linode_size"], record=receipt)
    if worker is None:
        return Relay(token, **settings)

    class Production(Relay):
        acknowledged = None
        uncertain = False

        def _active(self):
            if (self.uncertain or worker.open is not True
                    or time.time() >= min(worker.release.end, scope["expires_at"])):
                raise Refused("Create authorization is no longer available")

        def route(self, *args, **kwargs):
            try:
                self._active()
                return super().route(*args, **kwargs)
            except Exception:
                self.uncertain = True
                raise

        def _created(self, identity, status, body):
            if status not in (200, 201):
                raise Refused("Uncertain provider create status")
            self.record(identity)
            self._active()
            self.acknowledged = identity
            return status, body

        def _read_instance(self, path, headers):
            if self.acknowledged is None or path != f"{INSTANCE}/{self.acknowledged}":
                return 403, b""
            status, body = self.forward("GET", path, None, headers)
            row = _object(body)
            if (status != 200 or type(row["id"]) is not int or row["id"] != self.acknowledged
                    or any(row.get(key) != value for key, value in self.expected.items())):
                raise Refused("Provider readback differs from the recorded instance")
            self._active()
            return status, body

    return Production(token, **settings)


def run(operation, grant, digest, directory, checkout, tofu, *, env=os.environ, opener=None):
    if not GRANT_ID.fullmatch(grant) or not SHA256.fullmatch(digest):
        raise Refused("an exact grant and saved-plan digest are required")
    run_id, sha = job_identity(env)
    if (directory.stat().st_mode & 0o077 or directory.stat().st_uid != os.geteuid()
            or directory.is_symlink() or not tofu.is_file() or not PSQL.is_file()):
        raise Refused("the hosted workspace or toolchain is unavailable")
    opener = opener or build_opener(ProxyHandler({}), NoRedirect())
    if operation == "create":
        reviewed_create(env, run_id, grant, digest)
    record = custody(opener, env, run_id, operation)
    scope, approval = authorization(record, operation, run_id, sha, grant, digest, time.time())
    if operation == "create" and (worker := reviewed_create(env, run_id, grant, digest)) is not None:
        gate = worker.job.environment
        if (type(scope["deploy"]) is not int or scope["deploy"] != worker.release.deploy
                or scope["github_run_id"] != run_id or type(scope["github_run_attempt"]) is not int
                or scope["github_run_attempt"] != 1 or scope["github_workflow_sha"] != sha
                or scope["github_workflow"] != ".github/workflows/runner-canary-write.yml"
                or scope["github_compute"] != "github" or scope["github_operation"] != operation
                or scope["github_environment_id"] != gate.id or scope["github_environment_revision"] != gate.updated_at
                or record["expires_at"] > worker.release.end):
            raise Refused("Staff receipt differs from the reviewed dispatch")
    workspace = unpack_workspace(checkout, directory, scope["source"], sha)

    runner = runner_bindings(scope["runners"])[0 if operation == "create" else 1][1]
    runner_login = database_identity(record["runner_db"]["user"])
    writer_login = database_identity(record["writer_db"]["user"])
    if not runner_login or not writer_login or runner_login[1] != writer_login[1]:
        raise Refused("unexpected hosted database routing")
    if runner_login[0] != runner or writer_login[0] in {
        config["db_user"] for config in scope["runners"].values()
    } or record["writer_db"]["host"] != env["RUNNER_CANARY_JOBS_HOST"] or (
        record["runner_db"]["host"] != env["RUNNER_CANARY_JOBS_HOST"]
    ):
        raise Refused("hosted database roles differ from the reviewed canary")
    runner_env = pg_environment(record["runner_db"], directory, "runner")
    permit = PostgresPermit(PSQL, pg_environment(record["writer_db"], directory, "writer"))

    common = {"PATH": "/usr/bin:/bin", "HOME": str(directory), "TF_WORKSPACE": f"box-{approval.slot}",
              "AWS_EC2_METADATA_DISABLED": "true", "TF_IN_AUTOMATION": "1"}
    definitions = inputs(
        record["plan_env"], PLAN_INPUTS - {"TF_VAR_customers_dir"},
        {"TF_VAR_state_passphrase", "TF_VAR_runner_canary_access"},
    )
    require_pilot_access(json.loads(definitions["TF_VAR_runner_canary_access"]),
                         approval.account, approval.slot, grant)
    required = PROVIDER_IDENTITIES | {LINODE_INPUT, TAILSCALE_INPUT}
    allowed = PROVIDER_ENV | {LINODE_INPUT, TAILSCALE_INPUT}
    readonly = inputs(record["read_env"], allowed, required)
    writable = inputs(record["write_env"], allowed, required) if operation == "create" else readonly
    if operation == "create" and any(readonly[key] == writable[key] for key in required):
        raise Refused("recovery requires distinct provider credentials")
    if operation == "reconcile" and "write_env" in record:
        raise Refused("a reconciliation job must not carry provider write credentials")
    read_environment = common | definitions | readonly
    apply_environment = common | definitions | writable

    plan = directory / "exact.tfplan"
    if operation == "create":
        pointer = record["plan_pointer"]
        if pointer["expires_at"] > record["expires_at"]:
            raise Refused("saved-plan access outlives writer custody")
        payload = fetch(opener, check_pointer(pointer, grant, digest), "R2 saved plan", limit=MAX_PLAN_BYTES)
        if hashlib.sha256(payload).hexdigest() != digest or time.time() >= pointer["expires_at"]:
            raise Refused("saved plan digest or pointer lifetime differs")
        put_private(plan, payload)

    prepare_workspace(workspace, tofu, read_environment)
    recovery = Recovery(
        tofu=tofu, workspace=workspace, environment=read_environment, slot=approval.slot,
        lineage=UUID(scope["state_lineage"]), label=scope["linode_label"], region=scope["linode_region"],
        size=scope["linode_size"], read_token=readonly[LINODE_INPUT], creates=scope["creates"],
    )

    active_relay = None

    def relay(holder, generation):
        nonlocal active_relay
        if active_relay is not None:
            raise Refused("Create relay already used")
        active_relay = _create_relay(env, run_id, grant, digest, worker, writable[LINODE_INPUT], scope,
            lambda identity: permit.record_provider_receipt(approval, holder, generation, identity))
        return listen(active_relay)

    writer = Writer(
        approval, permit, tofu, workspace, plan, apply_environment, recovery,
        reply_drop=relay, approved_backend=scope["backend_sha256"], approved_configuration=scope["configuration_sha256"],
    )
    writer.verify_backend()
    if time.time() >= record["expires_at"]:
        raise Refused("writer custody expired before a database claim")
    if operation == "create":
        reviewed_create(env, run_id, grant, digest)
        if time.time() >= scope["expires_at"]:
            raise Refused("Staff approval expired before claim")
    generation = claim(runner_env, grant)
    if generation is None:
        return "waiting"
    if operation != "create":
        return writer.reconcile(runner, generation)
    result = writer.create(runner, generation)
    if worker is not None and result == "verify":
        if (active_relay is None or active_relay.acknowledged is None or active_relay.uncertain
                or reviewed_create(env, run_id, grant, digest) is not worker):
            return "hold"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=OPERATIONS)
    parser.add_argument("grant")
    parser.add_argument("digest")
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--tofu", type=Path, required=True)
    args = parser.parse_args()
    try:
        from contextlib import nullcontext
        from github_release import bind, configure_job
        if args.operation == "create":
            configure_job(os.environ)
        with bind(os.environ, "writer") if args.operation == "create" else nullcontext():
            status = run(args.operation, args.grant, args.digest, args.directory, args.checkout, args.tofu)
    except Exception:
        # Provider, custody and subprocess errors can contain sensitive material.
        print('{"status":"held"}')
        return 1
    print(json.dumps({"status": status}))
    return 0 if status in {"verify", "completed"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
