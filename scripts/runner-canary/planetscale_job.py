"""Disabled PlanetScale job custody. No role creation, grants, resets or SQL writes.

Installed private sources must independently reconstruct the exact approved
order and issue finite credentials preserving session_user. A new inherited
role does not meet that contract. The watchdog must own expiry and revocation
before any issuance, even if this process never gets a reply.
"""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from github_evidence import _deadline, _unique
from github_plan import RUN_ID, SHA256
from github_writer import PSQL, database_identity, pg_environment
from github_writer_dispatch import Dispatch, WriterInputs, SOURCE
from install_service import record, require
from job_delegation import proposal_for, verify_window
from supervised_install import canonical, digest
from writer_release import PILOT


@dataclass(frozen=True)
class Installation:
    directory: Path
    host: str
    branch: str
    runner_a: str
    runner_b: str
    writer: str
    admitter: str
    cleanup_key: bytes
    load: object
    get: object
    acquire: object
    observe: object


INSTALLATION = None
_DOMAIN = b"writer-2059/planet-job/v1\0"
_CLAIM = ("claim(uuid)",)
_WRITE = (
    "reserve_create(uuid,name,bigint,text,text,text,uuid,integer,integer,bigint,text)",
    "record_provider_receipt(uuid,name,bigint,uuid,bigint)",
    "record_create_exit(uuid,name,bigint,uuid)",
    "can_reconcile(uuid,name,bigint,uuid)",
    "finish(uuid,name,bigint,uuid,bigint,bigint,uuid)",
)
_REMOVE = "reserve_removal(uuid,uuid,text)"
_WRITER = _WRITE + (_REMOVE,)
# SHA-256 of the exact dollar-quoted SQL body in removal.sql.
_BODY = "fd300068fe9cd45ee9f8bd908edb72a17ef9b029cb75d110ee2a72c99706d1ab"


def _probe(db, expected, branch, host, functions):
    """Catalog-only primary check using the same verify-full path as the writer."""
    require(db["host"] == host and database_identity(db["user"]) == (expected, branch)
            and functions in (_CLAIM, _WRITER))
    # All SQL constants below are module-owned, including function signatures.
    allowed = ",".join("'runner_canary." + name + "'::regprocedure::oid" for name in functions)
    sql = f"""SELECT session_user, current_user, current_database(),
        current_setting('transaction_read_only'), NOT pg_is_in_recovery()
        AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
        AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolcreaterole OR r.rolcreatedb
            OR r.rolreplication OR r.rolbypassrls)
        AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
        AND has_database_privilege(current_database(), 'CONNECT')
        AND NOT has_database_privilege(current_database(), 'CREATE,TEMPORARY')
        AND has_schema_privilege('runner_canary','USAGE')
        AND NOT has_schema_privilege('runner_canary','CREATE')
        AND EXISTS (SELECT FROM pg_namespace n JOIN pg_roles owner_role ON owner_role.oid=n.nspowner
                    WHERE n.nspname='runner_canary' AND owner_role.rolname='runner_canary_owner'
                    AND NOT owner_role.rolcanlogin)
        AND (SELECT count(*)=2 AND bool_and(c.relowner='runner_canary_owner'::regrole AND c.relkind='r')
             FROM pg_class c WHERE c.relnamespace='runner_canary'::regnamespace
             AND c.relname IN ('admission','removal'))
        AND (SELECT count(*)=1 AND bool_and(p.oid='runner_canary.reserve_removal(uuid,uuid,text)'::regprocedure
             AND p.proowner='runner_canary_owner'::regrole AND p.prorettype='boolean'::regtype
             AND p.prolang=(SELECT oid FROM pg_language WHERE lanname='sql')
             AND encode(sha256(convert_to(p.prosrc,'UTF8')),'hex')='{_BODY}'
             AND p.prosecdef AND NOT p.proretset AND p.proconfig=ARRAY['search_path=pg_catalog, pg_temp'])
             FROM pg_proc p WHERE p.pronamespace='runner_canary'::regnamespace AND p.proname='reserve_removal')
        AND NOT EXISTS (SELECT FROM pg_proc p WHERE p.oid=ANY(ARRAY[{allowed}])
            AND (p.proowner<>'runner_canary_owner'::regrole OR NOT p.prosecdef))
        AND NOT EXISTS (SELECT FROM pg_class c WHERE c.relnamespace='runner_canary'::regnamespace
            AND c.relkind IN ('r','p','v','m','f')
            AND (has_table_privilege(c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
                 OR has_any_column_privilege(c.oid,'SELECT,INSERT,UPDATE,REFERENCES')))
        AND ARRAY(SELECT p.oid FROM pg_proc p WHERE p.pronamespace='runner_canary'::regnamespace
                  AND has_function_privilege(p.oid,'EXECUTE') ORDER BY p.oid)
            = ARRAY(SELECT id FROM unnest(ARRAY[{allowed}]) id ORDER BY id)
        FROM pg_roles r WHERE r.rolname=session_user"""
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        env = pg_environment(db, Path(folder), "pilot")
        env.update(PGGSSENCMODE="disable", PGSSLMINPROTOCOLVERSION="TLSv1.2",
                   PGOPTIONS="-c default_transaction_read_only=on -c search_path=pg_catalog")
        result = subprocess.run([str(PSQL), "-XAtw", "-v", "ON_ERROR_STOP=1", "-c", sql],
                                stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=8, env=env)
        require(result.stdout == f"{expected}|{expected}|runner_canary|on|t\n".encode())


def _config():
    cfg = INSTALLATION
    require(type(cfg) is Installation and type(cfg.cleanup_key) is bytes and len(cfg.cleanup_key) == 32
            and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.psdb\.cloud", cfg.host)
            and re.fullmatch("[a-z0-9]{12}", cfg.branch))
    roles = {cfg.runner_a, cfg.runner_b, cfg.writer, cfg.admitter}
    require(len(roles) == 4 and all(database_identity(role + "." + cfg.branch) == (role, cfg.branch)
                                    for role in roles))
    info = cfg.directory.lstat()
    require(cfg.directory.is_absolute() and cfg.directory.resolve(strict=True) == cfg.directory
            and stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
            and info.st_uid == os.geteuid() == os.getuid() > 0)
    return cfg


def _attest(cfg, phase, order, bundle=None):
    # The independent observer must derive this commitment from its own
    # provider, admission and cleanup evidence, never sign a supplied digest.
    nonce = secrets.token_hex(32)
    start = time.monotonic()
    with _deadline():
        signature = cfg.observe(phase, order["run"], nonce)
    require(time.monotonic() - start < 5 and cfg is INSTALLATION)
    body = dict(phase=phase, order=digest(order), nonce=nonce, bundle=digest(bundle))
    Ed25519PublicKey.from_public_bytes(cfg.cleanup_key).verify(signature, _DOMAIN + canonical(body))


def _issue():
    cfg = _config()
    job, installed, receipt, admission = cfg.load()
    require(type(job) is Dispatch and type(job.inputs) is WriterInputs and type(job.run) is int
            and RUN_ID.fullmatch(str(job.run)) and SOURCE.fullmatch(job.source)
            and job.inputs.grant == PILOT and job.inputs.compute == "github"
            and job.inputs.operation in ("create", "remove") and SHA256.fullmatch(admission))
    run, op = str(job.run), job.inputs.operation
    order = dict(run=run, operation=op, job=digest(asdict(job)), admission=admission,
                 receipt=digest(receipt), end=receipt["end"], delegation=digest(installed),
                 database=digest([cfg.host, cfg.branch, cfg.runner_a, cfg.runner_b, cfg.writer, cfg.admitter]))

    def check():
        window = receipt["window"]
        proposal = proposal_for(job, cfg.get, installed)
        verify_window(job, cfg.get, installed, window, proposal)
        require(cfg is INSTALLATION and order["receipt"] == digest(receipt)
                and digest(installed) == order["delegation"] and digest(asdict(job)) == order["job"]
                and receipt["approval"] == digest([proposal, window, installed])
                and receipt["run"] == run and receipt["source"] == job.source and receipt["operation"] == op
                and receipt["start"] == window["start"] and receipt["end"] == window["end"]
                and 290 <= receipt["end"] - receipt["start"] <= 300
                and receipt["start"] <= time.time() < receipt["start"] + 45)

    check()
    if op == "remove":
        previous = _read(cfg, "retired-create")
        require(previous["operation"] == "create" and previous["run"] != run
                and all(previous[k] == order[k] for k in ("database", "delegation")))
    record(cfg.directory, "planet-" + op, order)
    record(cfg.directory, "planet-run-" + run, order)
    _attest(cfg, "admitted-cleanup-armed", order)
    check()
    # One installed, private, non-retrying source. No credentials in the journal.
    with _deadline():
        bundle = cfg.acquire(run)
    require(type(bundle) is dict)
    bundle = json.loads(canonical(bundle))
    bindings = ({"runner_db": (cfg.runner_a, _CLAIM), "writer_db": (cfg.writer, _WRITER)}
                if op == "create" else {"database": (cfg.writer, _WRITER)})
    require(set(bundle) == set(bindings))
    require(len({db["password"] for db in bundle.values()}) == len(bindings))
    _attest(cfg, "finite-fresh-credentials", order, bundle)
    for key, (role, functions) in bindings.items():
        check()
        _probe(bundle[key], role, cfg.branch, cfg.host, functions)
    check()
    record(cfg.directory, "planet-issued-" + run, order)
    return bundle


def issue():
    try:
        return _issue()
    except Exception:
        pass
    raise RuntimeError("Database custody incomplete. Reconcile before continuing.")


def _read(cfg, suffix):
    path = cfg.directory / ("planet-" + suffix)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= 4096)
    return json.loads(path.read_bytes(), object_pairs_hook=_unique)


def retirement(run):
    """The watchdog must independently retire every issuance including lost replies."""
    try:
        cfg = _config()
        require(RUN_ID.fullmatch(run))
        order = _read(cfg, "run-" + run)
        op = order["operation"]
        require(op in ("create", "remove") and order["run"] == run
                and _read(cfg, op) == order and time.time() >= order["end"] + 10)
        _attest(cfg, "all-logins-denied-no-sessions", order)
        record(cfg.directory, "planet-retired-" + run, order)
        if _read(cfg, "issued-" + run) == order:
            record(cfg.directory, "planet-retired-" + op, order)
            return digest(order)
    except Exception:
        pass
    raise RuntimeError("Database completion unconfirmed. Reconcile before continuing.")
