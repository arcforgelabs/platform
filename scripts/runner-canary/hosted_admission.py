"""Attended create admission. Never approve a GitHub deployment or retry a POST."""

import re
import os
import runpy
import sys
import json
import secrets
import subprocess
import time
from pathlib import Path

from admit import admit, reviewed_inputs
from first_install import APPROVER_POLICY
from github_writer_dispatch import (
    DISPATCH_PATH,
    HOSTED_WRITER,
    REPOSITORY,
    SOURCE,
    WriterInputs,
    bind_dispatch,
    hosted_create_request,
    matches,
    protected_environment,
    require,
)
from staff_approval import CONFIG, NATIVE, REQUESTER, retain, verify_plan_receipt
from github_custody import create_once, paths, verified_admission
from github_plan import BAO, check_pointer
from github_writer import authorization
from writer import require_pilot_access
from writer_permissions import verify_installed
import writer_release


class PlatformAPI:
    def _request(self, path, body=None):
        args = [
            "/usr/bin/gh",
            "api",
            "--hostname",
            "github.com",
            "-H",
            "X-GitHub-Api-Version: 2026-03-10",
            f"repos/{REPOSITORY}/{path}",
        ]
        if body is not None:
            require(path == DISPATCH_PATH, "unexpected GitHub write")
            args += ["--method", "POST", "--input", "-"]
        result = subprocess.run(
            args,
            input=json.dumps(body).encode() if body else None,
            env={"PATH": "/usr/bin:/bin", "HOME": "/root", "GH_PROMPT_DISABLED": "1"},
            capture_output=True,
            timeout=30,
            check=True,
        )
        return json.loads(result.stdout)

    def get(self, path):
        return self._request(path)

    def post(self, path, body):
        return self._request(path, body)


def check_pilot(manifest, receipt, settings):
    access = {key: manifest[key] for key in ("account", "slot", "grant")}
    require_pilot_access(access, **access)
    verify_plan_receipt(receipt, manifest)
    require(
        manifest["source"] == receipt["source"]
        and manifest["writer"] == HOSTED_WRITER
        and settings["openbao_address"] == BAO
        and settings["deploy"] == manifest["deploy"]
        and settings["plan_sha256"] == manifest["plan_sha256"]
        and 0
        < settings["quote"]
        == manifest["monthly_quote_cents"]
        <= manifest["monthly_cap_cents"]
        == settings["cap"]
        <= 3000
        and manifest["linode_label"] == "prod-gw-bgav8q-01"
        and manifest["linode_region"] == "ap-southeast"
        and manifest["linode_size"] == "g6-standard-2",
        "pilot differs from the reviewed Deploy",
    )


def dispatch_create(api, source, manifest, receipt, settings):
    """api is authenticated against the fixed Platform repository. Never retry POST."""
    check_pilot(manifest, receipt, settings)
    terms = WriterInputs(manifest["grant"], manifest["plan_sha256"], "create", "github")
    require(matches(SOURCE, source) and api.get("commits/main")["sha"] == source, "reviewed main changed")
    environment = protected_environment(api.get)
    body = terms.dispatch_body()
    response = api.post(DISPATCH_PATH, body)
    return bind_dispatch(body, response, expected=terms, source=source, environment=environment)


def approve_and_admit(
    dispatch,
    get,
    manifest,
    receipt,
    settings,
    requester,
    native,
    checkout,
    deliver,
    verify,
    bundle,
    publisher,
    *,
    inspector,
    delegation=None,
    clock=time.time,
):
    """Run inside the trusted attended terminal with private, verified inputs."""
    require(writer_release._active.get() is None, "combined admission is unavailable to delegated contexts")
    check_pilot(manifest, receipt, settings)
    proof_path = CONFIG / "staff-approval.json"
    require(not proof_path.exists(), "review the retained approval first")
    require(
        dispatch.inputs.compute == "github" and dispatch.inputs.operation == "create",
        "only the primary create job is admitted",
    )
    entity = settings["staff_entity_id"]
    address = settings["openbao_address"]
    nonce = secrets.token_hex(32)
    encode = native["encode"]

    def current():
        return hosted_create_request(
            dispatch,
            get,
            manifest,
            receipt,
            manifest["plan"],
            entity,
            checkout=checkout,
            nonce=nonce,
            clock=clock,
        )

    request = current()
    original = encode(request)
    scope = native["ApprovalScope"](
        "openbao-runner-canary",
        "auth/oidc-runner-canary/oidc",
        "runner-canary-approver",
        APPROVER_POLICY,
    )
    bao = native["make_api"](address, scope=scope)

    require(inspector and inspector not in (requester, publisher), "distinct metadata reader required")

    def check_permissions():
        if writer_release.DELEGATION_SHA256 is not None:
            import job_delegation as jobs
            installed, staged = delegation
            require(jobs.digest(installed) == writer_release.DELEGATION_SHA256
                    and installed["entity"] == entity and staged["window"]["deploy"] == manifest["deploy"]
                    and manifest["expires_at"] <= staged["end"],
                    "unexpected installed delegation or approval deadline")
            return jobs.verify_admission(dispatch, get, installed, staged, inspector, bao, clock())
        require(delegation is None, "delegation has not been qualified")
        verify_installed(dispatch, get, lambda path: bao("GET", path, inspector))
        return paths(str(dispatch.run))

    check_permissions()

    def authorize(terms, accessor):
        require(encode(terms) == original, "approval terms changed")
        native["authorize_staff"](
            bao, address, entity, terms, accessor, deliver, now=clock, sleep=time.sleep, scope=scope
        )

    proof = native["wait_for_approval"](
        bao,
        requester,
        entity,
        request,
        authorize,
        now=clock,
        path_prefix=f"runner-canary/data/jobs/{request['grant']}",
    )
    payload = encode(proof)
    require(payload == original, "Staff proof changed")
    retain(proof_path, payload)
    require(encode(current()) == original, "run or plan changed during approval")
    fields = reviewed_inputs(manifest, payload, settings, hostname=HOSTED_WRITER, now=int(clock()))
    verify(
        bao,
        str(dispatch.run),
        {
            "proof_sha256": fields["proof_sha256"],
            "deploy": manifest["deploy"],
            "request_sha256": proof["request_sha256"],
        },
    )
    require(encode(current()) == original, "run or plan changed during verification")
    check_permissions()
    record = validated_record(dispatch, payload, receipt, settings, bundle)
    environment = {
        "PATH": "/usr/bin:/bin",
        "PGSERVICE": "canary_admitter",
        "PGSERVICEFILE": str(CONFIG / "admitter-pg-service"),
        "PGPASSFILE": str(CONFIG / "admitter-pg-pass"),
    }
    require(admit(Path("/usr/bin/psql"), environment, fields), "database admission refused")
    require(encode(current()) == original, "run or plan changed after admission")
    _, target = check_permissions()
    check_pointer(record["plan_pointer"], dispatch.inputs.grant, dispatch.inputs.plan_sha256)
    require(clock() < manifest["expires_at"], "Staff approval elapsed")
    create_once(bao, publisher, target, record)
    return payload


def validated_record(dispatch, proof, receipt, settings, bundle):
    """Use only operator-qualified, revocable credentials for this create."""
    from github_writer import LINODE_INPUT, TAILSCALE_INPUT, PROVIDER_ENV, database_identity, inputs

    run = str(dispatch.run)
    terms = dispatch.inputs
    require(
        set(bundle)
        == {"runner_db", "writer_db", "plan_env", "read_env", "write_env", "plan_pointer", "expires_at"},
        "unexpected custody input",
    )
    record = dict(
        bundle,
        staff_proof=proof.decode(),
        plan_receipt=receipt,
        run=run,
        operation="create",
        source=dispatch.source,
    )
    scope, _ = authorization(
        record, "create", run, dispatch.source, terms.grant, terms.plan_sha256, time.time()
    )
    require(
        scope["github_run_id"] == run
        and scope["github_workflow_sha"] == dispatch.source
        and scope["github_operation"] == terms.operation == "create"
        and scope["github_compute"] == terms.compute == "github"
        and scope["github_environment_id"] == dispatch.environment.id
        and scope["github_environment_revision"] == dispatch.environment.updated_at,
        "wrong approval for dispatch",
    )
    pointer = record["plan_pointer"]
    check_pointer(pointer, terms.grant, terms.plan_sha256)
    require(scope["expires_at"] <= pointer["expires_at"] <= record["expires_at"], "plan outlives custody")
    for key, user in (("runner_db", scope["runners"]["a"]["db_user"]), ("writer_db", settings["db_writer"])):
        db = bundle[key]
        require(
            set(db) == {"user", "password", "host"}
            and database_identity(db["user"]) == (user, settings.get("jobs_branch"))
            and re.fullmatch(r"[a-z0-9.-]+\.psdb\.cloud", db["host"])
            and re.fullmatch(r"[!-~]{1,1024}", db["password"])
            and db["host"] == settings["jobs_host"],
            "wrong database identity",
        )
    allowed = PROVIDER_ENV | {LINODE_INPUT, TAILSCALE_INPUT}
    read, write = (inputs(bundle[key], allowed, allowed) for key in ("read_env", "write_env"))
    require(all(read[k] != write[k] for k in allowed), "separate short-lived credentials required")
    plan = inputs(
        bundle["plan_env"],
        {
            "TF_VAR_runner_canary_access",
            "TF_VAR_state_passphrase",
            "TF_VAR_gateway_ssh_public_key",
            "TF_VAR_account_id",
            "TF_VAR_zone_name",
            "TF_VAR_team_name",
        },
        {"TF_VAR_runner_canary_access", "TF_VAR_state_passphrase"},
    )
    require_pilot_access(
        json.loads(plan["TF_VAR_runner_canary_access"]), scope["account"], scope["slot"], terms.grant
    )
    return record


def main():
    require(
        os.geteuid() == 0 and sys.stdin.isatty() and sys.stdout.isatty(),
        "private attended Linux terminal required",
    )
    native = runpy.run_path(str(NATIVE))
    read = native["private_read"]

    def load(name):
        return json.loads(read(CONFIG / name), object_pairs_hook=native["exact_json"])

    settings = load("staff-approval-settings.json")
    manifest = load("approval.json")
    receipt = load("plan-receipt.json")
    delegated = writer_release.DELEGATION_SHA256 is not None
    delegation = None
    if delegated:
        import job_delegation as jobs
        installed = jobs.read_installation(load, writer_release.DELEGATION_SHA256)
        writer_release.check(manifest["grant"], settings["plan_sha256"], "create", "github", time.time())
    else:
        requester = read(REQUESTER).decode("ascii").strip()
    require(
        (delegated or native["ACCESSOR"].fullmatch(requester)) and not (CONFIG / "staff-approval.json").exists(),
        "requester unavailable or prior approval retained",
    )
    client = PlatformAPI()
    dispatch = dispatch_create(client, settings["runtime_sha"], manifest, receipt, settings)
    run = str(dispatch.run)
    print("Waiting run", run, "must remain pending.")
    input("Press Enter when the independent grants and cleanup are verified. ")
    if delegated:
        delegation = installed, load(f"staged-{run}.json")
        requester = read(CONFIG / f"requester-{run}").decode("ascii").strip()
        require(native["ACCESSOR"].fullmatch(requester), "invalid delegated requester")
    publisher = read(CONFIG / f"publisher-{run}").decode("ascii").strip()
    require(native["ACCESSOR"].fullmatch(publisher) and publisher != requester, "separate publisher required")
    inspector = read(CONFIG / f"inspector-{run}").decode("ascii").strip()
    require(native["ACCESSOR"].fullmatch(inspector), "invalid metadata reader")
    refreshed = load("approval.json")
    require(refreshed == dict(manifest, expires_at=refreshed["expires_at"]), "manifest changed")
    manifest = refreshed

    def verify(api, number, expected):
        print("Separate verifier must confirm the retained native receipt for run", number, expected)
        input("Press Enter after independent verification in OpenBao. ")
        if delegated:
            row = api("GET", jobs.paths(number, dispatch.source)[0], publisher)["data"]
            require(row["metadata"]["version"] == 1 and row["data"] == expected, "wrong admission receipt")
        else:
            verified_admission(api, publisher, number, expected)

    def deliver(terms, link):
        print(json.dumps(terms, indent=2))
        print("Check the exact Staff request before touching the YubiKey.", link, flush=True)

    bundle = {
        part: load(f"{part}-{run}.json")
        for part in (
            "runner_db",
            "writer_db",
            "plan_env",
            "read_env",
            "write_env",
            "plan_pointer",
            "expires_at",
        )
    }
    approve_and_admit(
        dispatch,
        client.get,
        manifest,
        receipt,
        settings,
        requester,
        native,
        CONFIG / "platform",
        deliver,
        verify,
        bundle,
        publisher,
        inspector=inspector,
        delegation=delegation,
    )
    print("First custody version published. GitHub approval remains separate.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Stopped. Reconcile the run, approval, database and custody before any retry.")
