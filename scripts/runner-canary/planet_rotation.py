"""Disabled #2059 provider boundary. No fallback credentials, role discovery or CLI."""
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import tempfile
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from dispatch_fence import private
from github_evidence import _deadline, _unique
from github_plan import RUN_ID, SHA256
from github_writer import CA_FILE, PSQL, database_identity, pg_environment
from install_service import record, require
from supervised_install import canonical, digest

API = "api.planetscale.com"
BASE = "/v1/organizations/samuel-arcforge/databases/arcforge-runner-jobs/branches/main/roles/"
LABELS = ("claim", "check", "writer", "approver")
SLOTS = {
    ("create", "writer"): (("runner_db", "claim"), ("writer_db", "writer")),
    ("remove", "writer"): (("database", "writer"),),
    ("create", "admission"): (("database", "approver"),),
    ("remove", "admission"): (("database", "approver"),),
    ("create", "completion"): (("runner_db", "check"), ("writer_db", "writer")),
}


@dataclass(frozen=True)
class Role:
    label: str
    provider_id: str
    user: str  # base PostgreSQL role
    oid: int
    expiry: int  # epoch, whole seconds from the original provider metadata


@dataclass(frozen=True)
class Order:
    run: str
    operation: str
    lane: str
    authorization: str
    installation: str
    start: int
    end: int


@dataclass(frozen=True)
class Config:
    directory: Path
    host: str
    branch: str
    roles: tuple
    installation: str  # independently pinned digest of approved role + endpoint metadata
    token: object       # private provider-only service token reader
    authorize: object   # authenticated, lane-specific, durable watchdog reservation
    retain: object      # independent watchdog, private one-time deposit
    recover: object     # independent watchdog, exact private readback
    witness: object = None  # isolated credential-bound login probe, no bearer


CONFIG = None
TOKEN_DOMAIN = b"writer-2059/planet-token/v1\0"


class VerifiedReader:
    """Process-private, pair-bound capability. Never serialize this object."""
    def __init__(self, pin, ref, key, read, attest, armed):
        require(SHA256.fullmatch(pin) and SHA256.fullmatch(ref))
        self.pin, self.ref = pin, ref
        self.key = Ed25519PublicKey.from_public_bytes(key)
        self.read, self.attest, self.armed = read, attest, armed
        self.first = None

    def __call__(self):
        require(self.armed() is True)
        nonce = secrets.token_hex(32)
        start = time.monotonic()
        identity, token = self.read(self.pin, self.ref)
        require(type(identity) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", identity)
                and sha256(identity.encode()).hexdigest() == self.ref
                and type(token) is str and re.fullmatch(r"[A-Za-z0-9._~+/=-]{16,2048}", token))
        # The observer independently inspects the original protected credential
        # and service-token ID. No token or commitment is sent to it for signing.
        signature = self.attest(self.pin, self.ref, nonce)
        message = canonical(dict(pair=self.pin, token_ref=self.ref, nonce=nonce,
                                 challenge=digest([nonce,token])))
        self.key.verify(signature, TOKEN_DOMAIN + message)
        value = sha256(token.encode()).digest()
        require(self.first is None or secrets.compare_digest(self.first, value))
        require(time.monotonic() - start < 5 and self.armed() is True)
        self.first = value
        return token


def _binding(cfg, order):
    require(type(cfg) is Config and cfg is CONFIG and type(order) is Order
            and RUN_ID.fullmatch(order.run) and SHA256.fullmatch(order.authorization)
            and (order.operation, order.lane) in SLOTS
            and type(order.start) is type(order.end) is int and 0 < order.end-order.start <= 300
            and os.getuid() == os.geteuid() > 0)
    private(cfg.directory)
    require(re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.psdb\.cloud", cfg.host)
            and re.fullmatch("[a-z0-9]{12}", cfg.branch)
            and type(cfg.roles) is tuple and tuple(r.label for r in cfg.roles) == LABELS
            and all(len({getattr(r, field) for r in cfg.roles}) == 4
                    for field in ("provider_id", "user", "oid")))
    require(cfg.installation == order.installation ==
            digest([BASE, cfg.host, cfg.branch, [asdict(r) for r in cfg.roles]]))
    for r in cfg.roles:
        require(type(r) is Role and re.fullmatch("[a-zA-Z0-9_-]{1,100}", r.provider_id)
                and database_identity(r.user + "." + cfg.branch) == (r.user, cfg.branch)
                and type(r.oid) is int and 0 < r.oid < 2**32 and type(r.expiry) is int
                and order.end + 120 < r.expiry <= order.start + 604890)
    return {k: next(r for r in cfg.roles if r.label == label)
            for k, label in SLOTS[order.operation, order.lane]}


def _api(cfg, role, reset):
    require(cfg is CONFIG and role in cfg.roles and type(reset) is bool and type(cfg.token) is VerifiedReader)
    require("SSLKEYLOGFILE" not in os.environ)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_verify_locations(cafile=str(CA_FILE))
    require(ctx.check_hostname and ctx.verify_mode == ssl.CERT_REQUIRED
            and getattr(ctx, "keylog_filename", None) is None)
    token = cfg.token()
    conn = HTTPSConnection(API, port=443, timeout=3, context=ctx)
    try:
        require(conn.debuglevel == 0)
        conn.request("POST" if reset else "GET", BASE + role.provider_id + ("/reset" if reset else ""),
                     headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                              "User-Agent": "arcforge-runner-2059", "Connection": "close"})
        response = conn.getresponse()
        require(response.status == 200 and response.headers.get_content_type() == "application/json"
                and response.getheader("Content-Encoding") is None and response.getheader("Location") is None)
        data = response.read(65537)
        require(0 < len(data) <= 65536 and response.length in (0, None))
        row = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
    finally:
        conn.close()
    expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
    require(expiry.tzinfo and int(expiry.timestamp()) == role.expiry
            and row["id"] == role.provider_id and row["name"] == "pilot-2059-" + role.label
            and row["base_username"] == role.user and row["username"] == role.user + "." + cfg.branch
            and row["access_host_url"] == cfg.host and row["branch"]["id"] == cfg.branch
            and row["branch"]["name"] == "main" and row["branch"]["deleted_at"] is None
            and row["inherited_roles"] == [] and row["with_replication"] is False
            and row["default"] is False and row["expired"] is False and row["ready"] is True
            and all(row[k] is None for k in ("deleted_at", "dropped_at", "disabled_at", "drop_failed")))
    if reset:
        require(re.fullmatch(r"[\x21-\x7e]{1,1024}", row["password"]))
        return dict(user=row["username"], host=cfg.host, password=row["password"])
    require(row.get("password") is None)


def _login(cfg, role, db, *, stale):
    require(set(db) == {"host", "user", "password"} and db["host"] == cfg.host
            and db["user"] == role.user + "." + cfg.branch)
    query = """SELECT session_user, current_user, current_database(),
       session_user::regrole::oid, NOT pg_is_in_recovery()
       AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
       AND NOT EXISTS (SELECT FROM pg_stat_activity
                       WHERE usesysid=session_user::regrole::oid AND pid<>pg_backend_pid())"""
    with tempfile.TemporaryDirectory(dir="/dev/shm") as path:
        env = pg_environment(db, Path(path), "pilot")
        env.update(LC_ALL="C", PGGSSENCMODE="disable", PGSSLMINPROTOCOLVERSION="TLSv1.2",
                   PGOPTIONS="-c default_transaction_read_only=on -c search_path=pg_catalog")
        result = subprocess.run([str(PSQL), "-XAtw", "-v", "ON_ERROR_STOP=1", "-c", query],
                                env=env, capture_output=True, timeout=7, stdin=subprocess.DEVNULL)
    if stale:
        # A timeout, TLS error, denied CONNECT or mixed endpoint result is inconclusive.
        msg = (r'psql: error: connection to server at "' + re.escape(cfg.host)
               + r'" \([0-9a-fA-F:.]+\), port 5432 failed: FATAL: +password authentication failed for user "'
               + re.escape(role.user) + r'(?:\.' + cfg.branch + r')?"\n')
        require(result.returncode == 2 and result.stdout == b"" and re.fullmatch(msg, result.stderr.decode()))
    else:
        require(result.returncode == 0 and result.stderr == b"" and result.stdout ==
                f"{role.user}|{role.user}|runner_canary|{role.oid}|t\n".encode())


def _one(cfg, order, role, action):
    # Observer derives the order from the real approval and watchdog, never caller inputs.
    require(cfg is CONFIG and cfg.authorize(order.run, action, role.label) == order)
    now = time.time()
    require(order.start <= now < role.expiry)
    if action == "issue":
        require(now < min(order.start + 45, order.end))
    prefix = "-".join(("rotate", order.run, order.lane, role.label))
    marker = dict(order=digest(asdict(order)), installation=cfg.installation)
    if action == "cleanup":
        for suffix in ("-issue","-issue-returned"):
            require(json.loads((cfg.directory / (prefix + suffix)).read_bytes(),
                               object_pairs_hook=_unique) == marker)
    else:
        require(action == "issue")
    _api(cfg, role, False)
    require(cfg.authorize(order.run, action, role.label) == order)
    if action == "issue":
        require(time.time() < min(order.start + 45, order.end))
    record(cfg.directory, prefix + "-" + action, marker)
    db = _api(cfg, role, True)
    # A validated TLS response for this exact principal settles the mutation
    # independently of custody and the later SQL login. No secret in the journal.
    record(cfg.directory, prefix + "-" + action + "-returned", marker)
    if action == "issue":
        require(cfg.retain(order, role.label, dict(db)) is True)
        # Bind the later denial test to the exact credential issued. No secret
        # or password-derived identifier goes in a receipt.
        require(cfg.recover(order, role.label) == db)
        if cfg.witness is not None:
            require(cfg.witness(order,role.label,dict(db),None) is True)
    return db


def acquire(run):
    """Install as planetscale_job.acquire in a separate protected provider service."""
    try:
        cfg = CONFIG
        require(RUN_ID.fullmatch(run))
        order = cfg.authorize(run, "issue", None)
        require(order.run == run)
        slots = _binding(cfg, order)
        bundle = {key: _one(cfg, order, role, "issue") for key, role in slots.items()}
        require(time.time() < min(order.start + 45, order.end)
                and cfg.authorize(run, "issue", None) == order
                and len({row["password"] for row in bundle.values()}) == len(bundle))
        return bundle
    except Exception:
        pass
    raise RuntimeError("Provider issuance held. Reconcile without replay.")


def cleanup(run, label):
    """One independently armed watchdog call per attempted role, even on lost reply."""
    try:
        cfg = CONFIG
        require(RUN_ID.fullmatch(run))
        order = cfg.authorize(run, "cleanup", label)
        require(order.run == run)
        slots = _binding(cfg, order)
        role = next(r for r in slots.values() if r.label == label)
        with _deadline():
            replacement = _one(cfg, order, role, "cleanup")
        # An acknowledged reset can outlive escrow. Never certify without denial.
        with _deadline():
            stale = cfg.recover(order, role.label)
        require(stale is not None and replacement["password"] != stale["password"])
        _login(cfg, role, stale, stale=True)
        _login(cfg, role, replacement, stale=False)
        if cfg.witness is not None:
            require(cfg.witness(order,label,dict(stale),dict(replacement)) is True)
        require(cfg.authorize(run, "cleanup", label) == order)
        record(cfg.directory, "-".join(("rotate", run, order.lane, label, "checked")),
               dict(order=digest(asdict(order)), installation=cfg.installation))
        return True
    except Exception:
        pass
    raise RuntimeError("Provider cleanup held. Reconcile without replay.")
