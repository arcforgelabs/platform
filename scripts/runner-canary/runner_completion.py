"""Disabled Runner B completion inside the original create fence.

Installation supplies a sealed initialized workspace, authenticated controller,
independent observer, cleanup timer and finite credentials. The observer must
derive statements independently, including successful Staff/admission binding,
original session retirement, exact DB row and lease, and grant-free read access.
Only nonsecret commitments cross the journal. No dispatch, apply or repair.
"""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from dispatch_fence import private
import github_writer as worker
import github_writer_dispatch as gh
from github_evidence import _deadline, _unique
from install_service import record, require
import planetscale_job as db
from recovery import Recovery, Observation
from supervised_install import canonical, digest
from writer import PostgresPermit, backend_fingerprint, configuration_fingerprint, runner_bindings
import writer_release as release


@dataclass(frozen=True)
class Installation:
    journal: Path
    workspace: Path
    tofu: Path
    database: tuple  # pinned host, branch and original writer
    observer_key: bytes
    cleanup_key: bytes
    load: object
    current: object
    get: object
    observe: object
    watchdog: object
    acquire: object


INSTALLATION = None
_DOMAIN = b"writer-2059/completion/v1\0"


def _attest(cfg, phase, order, evidence=None, *, cleanup=False):
    # Never send a digest for blind signing. Both peers reconstruct the message.
    nonce = secrets.token_hex(32)
    peer, key = ((cfg.watchdog, cfg.cleanup_key) if cleanup else (cfg.observe, cfg.observer_key))
    message = canonical(dict(nonce=nonce, phase=phase, order=digest(order), evidence=digest(evidence)))
    start = time.monotonic()
    with _deadline():
        signature = peer(phase, order["run"], nonce)
    require(time.monotonic() - start < 5 and INSTALLATION is cfg)
    Ed25519PublicKey.from_public_bytes(key).verify(signature, _DOMAIN + message)


def _success(get, job):
    run = get("actions/runs/" + str(job.run))
    require(type(run["id"]) is int and run["id"] == job.run and run["head_sha"] == job.source
            and run["head_branch"] == "main" and run["path"] == gh.WORKFLOW_PATH
            and run["event"] == "workflow_dispatch" and gh.platform_repository(run["repository"])
            and gh.platform_repository(run["head_repository"]) and type(run["run_attempt"]) is int
            and run["run_attempt"] == 1 and run["status"] == "completed" and run["conclusion"] == "success")


def _bind(cfg):
    job, raw = cfg.load()
    require(type(job) is gh.Dispatch and gh.positive_int(job.run) and gh.matches(gh.SOURCE, job.source)
            and type(job.inputs) is gh.WriterInputs and job.inputs.grant == release.PILOT
            and job.inputs.operation == "create" and job.inputs.compute == "github"
            and type(raw) is bytes and len(raw) <= 262144)
    data = json.loads(raw, object_pairs_hook=_unique)
    require(raw == canonical(data) and set(data) == {"key", "receipt", "admission", "staff_proof",
                                                     "plan_receipt", "expires", "delegation"})
    key, receipt, row = data["key"], data["receipt"], data["admission"]
    pin, run = data["delegation"], str(job.run)
    scope = digest(dict(source=job.source, delegation=pin, inputs=asdict(job.inputs)))
    require(gh.matches(gh.SHA256, pin) and pin == release.DELEGATION_SHA256
            and gh.matches(gh.SHA256, release.ISSUER_QUALIFICATION)
            and set(key) == {"scope", "fence", "pause_id", "generation"} and key["scope"] == scope
            and gh.matches(gh.SHA256, key["fence"]) and gh.positive_int(key["generation"])
            and str(UUID(key["pause_id"])) == key["pause_id"] and UUID(key["pause_id"]).int
            and receipt["run"] == run and receipt["operation"] == "create" and receipt["source"] == job.source
            and type(receipt["end"]) is int and type(row["lease_until"]) is int
            and max(receipt["end"] + 10, row["lease_until"]) <= time.time()
            and type(data["expires"]) is int and time.time() < data["expires"] <= time.time() + 300)
    # Validate the original immutable Staff receipt, not a renewed create approval.
    custody = dict(operation="reconcile", run=run, source=job.source, expires_at=data["expires"],
                   staff_proof=data["staff_proof"], plan_receipt=data["plan_receipt"])
    staff, approval = worker.authorization(custody, "reconcile", run, job.source,
                                           release.PILOT, job.inputs.plan_sha256, time.time())
    require(canonical(staff).decode() == data["staff_proof"] and staff["github_run_id"] == run
            and type(staff["github_run_attempt"]) is int and staff["github_run_attempt"] == 1
            and staff["github_workflow"] == gh.WORKFLOW_PATH and staff["github_workflow_sha"] == job.source
            and staff["github_operation"] == "create" and staff["github_compute"] == "github"
            and staff["github_environment_id"] == job.environment.id
            and staff["github_environment_revision"] == job.environment.updated_at
            and staff["expires_at"] <= receipt["end"] and staff["source"] == data["plan_receipt"]["source"])
    host, branch, writer = cfg.database
    (_, a), (_, b) = runner_bindings(staff["runners"])
    require(re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.psdb\.cloud", host)
            and re.fullmatch("[a-z0-9]{12}", branch) and len({a, b, writer}) == 3
            and all(worker.database_identity(user + "." + branch) == (user, branch) for user in (a, b, writer)))
    expected = dict(grant_id=release.PILOT, account_id=approval.account, slot=approval.slot,
                    effect_id=str(approval.effect), plan_sha256=job.inputs.plan_sha256,
                    staff_approval_sha256=approval.staff_approval_sha256, expected_state_lineage=staff["state_lineage"],
                    runner_a=a, runner_b=b, writer=writer, holder=a, generation=row["intent_generation"],
                    provider_id=None, state_lineage=None, completion_generation=None, create_exited=True)
    require(canonical({name: row[name] for name in expected}) == canonical(expected)
            and gh.positive_int(row["intent_generation"]) and gh.positive_int(row["provider_receipt_id"]))
    order = dict(run=run, dispatch=digest(asdict(job)), evidence=digest(data), database=digest(cfg.database))
    return job, order, data, staff, approval


def _execute(cfg, job, order, data, staff, approval, check):
    row = data["admission"]
    with _deadline():
        bundle = cfg.acquire(order["run"])
    require(type(bundle) is dict and set(bundle) == {"runner_db", "writer_db", "plan_env", "read_env"})
    bundle = json.loads(canonical(bundle))
    _attest(cfg, "fresh-runner-b-and-writer-read-only-providers", order, bundle)
    check()
    host, branch, writer = cfg.database
    runner = row["runner_b"]
    require(bundle["runner_db"]["password"] != bundle["writer_db"]["password"])
    for name, role, functions in (("runner_db", runner, db._CLAIM), ("writer_db", writer, db._WRITER)):
        db._probe(bundle[name], role, branch, host, functions)
    inputs = worker.inputs(bundle["plan_env"], worker.PLAN_INPUTS - {"TF_VAR_customers_dir"},
                           {"TF_VAR_runner_canary_access", "TF_VAR_state_passphrase"})
    worker.require_pilot_access(json.loads(inputs["TF_VAR_runner_canary_access"], object_pairs_hook=_unique),
                                approval.account, approval.slot, release.PILOT)
    allowed = worker.PROVIDER_ENV | {worker.LINODE_INPUT, worker.TAILSCALE_INPUT}
    read = worker.inputs(bundle["read_env"], allowed, allowed)
    with tempfile.TemporaryDirectory(dir="/dev/shm") as private_dir:
        home = Path(private_dir)
        env = dict(PATH="/usr/bin:/bin", HOME=private_dir, TF_WORKSPACE="box-" + approval.slot,
                   AWS_EC2_METADATA_DISABLED="true", TF_IN_AUTOMATION="1") | inputs | read

        def verify():
            check()
            require(backend_fingerprint(cfg.workspace, approval.state_endpoint, approval.slot, env)
                    == staff["backend_sha256"]
                    and configuration_fingerprint(cfg.workspace, env) == staff["configuration_sha256"])

        def login(name):
            return worker.pg_environment(bundle[name], home, name) | {
                "PGGSSENCMODE": "disable", "PGSSLMINPROTOCOLVERSION": "TLSv1.2"}

        permit = PostgresPermit(worker.PSQL, login("writer_db"))
        recovery = Recovery(tofu=cfg.tofu, workspace=cfg.workspace, environment=env, slot=approval.slot,
                            lineage=UUID(staff["state_lineage"]), label=staff["linode_label"],
                            region=staff["linode_region"], size=staff["linode_size"],
                            read_token=read[worker.LINODE_INPUT], creates=staff["creates"])
        verify()
        _success(cfg.get, job)
        _attest(cfg, "original-retired-lease-expired", order)
        check()
        generation = worker.claim(login("runner_db"), release.PILOT)
        require(type(generation) is int and generation == row["intent_generation"] + 1)
        check()
        require(permit.can_reconcile(approval, runner, generation))
        verify()
        observed = recovery.observe()
        require(type(observed) is Observation and observed.provider_id == observed.state_id == row["provider_receipt_id"]
                and str(observed.lineage) == row["expected_state_lineage"])
        result = dict(provider_id=observed.provider_id, lineage=str(observed.lineage), generation=generation)
        verify()
        _success(cfg.get, job)
        _attest(cfg, "confirmed-claim-and-observation", order, result)
        check()
        require(permit.finish(approval, runner, generation, observed))
        _attest(cfg, "completed-row-readback", order, result)
        check()
        return result


def _complete(binding=None):
    cfg = INSTALLATION
    require(type(cfg) is Installation and os.getuid() == os.geteuid() > 0
            and cfg.workspace.is_absolute() and cfg.workspace.resolve(strict=True) == cfg.workspace
            and cfg.workspace.is_dir() and cfg.tofu.is_absolute() and cfg.tofu.is_file()
            and cfg.tofu.resolve(strict=True) == cfg.tofu and worker.PSQL.is_file()
            and cfg.cleanup_key != cfg.observer_key
            and all(type(k) is bytes and len(k) == 32 and any(k) for k in (cfg.cleanup_key, cfg.observer_key))
            and not set(os.environ).intersection({"SSL_CERT_DIR", "SSL_CERT_FILE", "SSLKEYLOGFILE"}))
    private(cfg.journal)
    job, order, data, staff, approval = _bind(cfg)

    if binding is not None:
        expected = dict(key=data["key"], run=order["run"], dispatch=order["dispatch"],
                        receipt=digest(data["receipt"]))
        require(type(binding) is bytes and binding == canonical(expected))

    def check():
        require(INSTALLATION is cfg and cfg.current(dict(data["key"])) is True
                and time.time() < data["expires"] and digest(data) == order["evidence"]
                and release.DELEGATION_SHA256 == data["delegation"])

    check()
    _success(cfg.get, job)
    _attest(cfg, "original-retired-lease-expired", order)
    check()
    record(cfg.journal, "completion-intent", order)
    try:
        _attest(cfg, "watchdog-armed", order, cleanup=True)
        check()
        result = _execute(cfg, job, order, data, staff, approval, check)
    finally:
        _attest(cfg, "credentials-denied-no-sessions", order, cleanup=True)
        record(cfg.journal, "completion-retired", order)
    check()
    record(cfg.journal, "completion-confirmed", dict(order, result=result))
    confirmed = digest(dict(order, result=result))
    if binding is None:
        return confirmed
    return dict(binding=digest(expected), confirmed=confirmed, provider_id=result["provider_id"],
                lineage=result["lineage"], effect=staff["effect"], created=digest(data["plan_receipt"]),
                generation=result["generation"], evidence=order["evidence"], database=order["database"])


def bound(binding):
    """Authenticated private Runner B ingress only. No caller-selected evidence."""
    try:
        require(type(binding) is bytes and 0 < len(binding) <= 1024)
        return _complete(binding)
    except Exception:
        pass
    raise RuntimeError("Bound completion held. Reconcile without replay.")


def complete():
    try:
        return _complete()
    except Exception:
        pass
    raise RuntimeError("Completion held. Reconcile without replay.")
