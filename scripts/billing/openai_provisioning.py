"""First verified funding -> dedicated OpenAI identity. Private gateway library only.

No CLI, scheduler, network transport or authority to bootstrap accounts. The
trusted gateway supplies authenticated readers and a single-attempt writer.
Acquire host/role locks first. Callbacks must never reacquire the grant lock.
"""
import fcntl
import json
import os
import re
import stat
import tempfile
import approved_credit
from contextlib import contextmanager
from pathlib import Path

STATE = Path("/var/lib/platform-clawrouter")
PRIVATE = Path("/etc/arcforge/secrets/platform/billing/openai-tenants")
ACCOUNT = re.compile(r"c[0-9a-hjkmnp-tv-z]{5}")
IDENTIFIER = re.compile(r"(?!sk-)[A-Za-z0-9_-]{1,180}")
LIMIT = 4 * 1024 * 1024
MAX_VERSION = 9007199254740991


class Held(Exception):
    """Operator must reconcile uncertain effects before proceeding."""


def require(ok):
    if not ok:
        raise Held("dedicated OpenAI setup held")


def directory(path):
    for parent in (path, *path.parents):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0)
        require(stat.S_IMODE(info.st_mode) & (0o077 if path == parent else 0o022) == 0)


@contextmanager
def private_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= LIMIT)
        yield fd
    finally:
        os.close(fd)


def distinct(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def read(path):
    with private_file(path) as fd, os.fdopen(fd, "rb", closefd=False) as stream:
        data = stream.read(LIMIT + 1)
    require(len(data) <= LIMIT)
    return json.loads(data.decode("utf-8"), object_pairs_hook=distinct)


def save(path, data, *, create=False):
    raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
    require(len(raw) <= LIMIT)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            os.fchmod(out.fileno(), 0o600)
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        if create:
            os.link(tmp, path)
            os.unlink(tmp)
        else:
            os.replace(tmp, path)
        parent = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def inventory():
    data = read(STATE / "openai-grants.json")
    require(type(data) is dict and set(data) == {"schema", "accounts"}
            and type(data["schema"]) is int and data["schema"] == 1
            and type(data["accounts"]) is dict)
    for account, row in data["accounts"].items():
        require(ACCOUNT.fullmatch(account))
        if row == {"mode": "legacy"}:
            continue
        require(type(row) is dict and set(row) == {"mode", "state", "version"}
                and row["mode"] == "dedicated" and type(row["version"]) is int
                and 1 <= row["version"] <= MAX_VERSION
                and row["state"] in ("pending", "active", "revoked", "blocked"))
    return data


def first_credit(services, account, *, rotate_from=None):
    """Replay reads the current receipt. Rotation requires the exact prior key ID."""
    try:
        require(os.geteuid() == 0 and ACCOUNT.fullmatch(account) and account != "c8g5zq")
        directory(STATE)
        directory(PRIVATE)
        lock = STATE / "openai-grants.lock"
        with private_file(lock) as fd:
            fcntl.flock(fd, fcntl.LOCK_EX)
            require(os.path.samestat(os.fstat(fd), lock.lstat()))
            return _locked(services, account, rotate_from)
    except Exception:
        # Upstream exceptions can include bodies or headers. Never forward them.
        pass
    raise Held("dedicated OpenAI setup held for reconciliation")


def _locked(s, account, rotate_from):
    data = inventory()
    row = data["accounts"][account]
    project = s.project
    require(IDENTIFIER.fullmatch(project) and project.startswith("proj_"))
    # The server's funding selector can return an approved CREDIT as well
    # as a paid commit. Never synthesize a Stripe session for a gift.
    paid = dict(s.first_paid(account))
    def funding_valid():
        if paid["purchase"].startswith("award_"):
            return (paid.get("source") == "credit" and "session" not in paid
                    and "paid" not in paid
                    and approved_credit.verified_award(s.awards, paid, paid["cents"]) is not None)
        return (paid.get("source", "stripe") == "stripe"
                and re.fullmatch(r"cs_live_[A-Za-z0-9]+", paid["session"])
                and paid["paid"] is True and paid["refunded"] is False and paid["disputed"] is False)

    require(paid["account"] == account and paid["project"] == project
            and paid["environment"] == "prod" and paid["currency"] == "AUD"
            and type(paid["cents"]) is int and paid["cents"] > 0
            and all(paid[k] is True for k in ("verified", "eligible", "grantConfirmed"))
            and funding_valid())
    owner = {k: paid[k] for k in ("account", "customer", "contract", "grantId", "purchase", "project")}
    require(all(IDENTIFIER.fullmatch(v) for v in owner.values()))

    frozen = False

    def eligible():
        require(s.guard_installed() is True and s.exclusive_payer(dict(owner)) is True
                and s.first_paid(account) == paid and funding_valid() and inventory() == data)
        if frozen:
            require(s.frozen_and_drained(account) is True)

    def transition(state):
        eligible()
        data["accounts"][account] = {"mode": "dedicated", "state": state, "version": version}
        save(STATE / "openai-grants.json", data)
        require(inventory() == data)

    def verify(job):
        eligible()
        require(s.responses_only(project, job["serviceAccountId"]) is True)
        require(s.identity_verified(dict(job)) is True)
        require(s.installed_exclusively(dict(job)) is True)
        eligible()

    def custody(v):
        return PRIVATE / f"{account}-v{v}.json"

    def binding(v, service, key):
        require(IDENTIFIER.fullmatch(service) and IDENTIFIER.fullmatch(key))
        return dict(owner, serviceAccountId=service, keyRef=key,
                    secretRef=f"prod/openai/{account}/v{v}", version=v, provider="openai")

    eligible()
    name = "af-prod-" + account
    previous = None
    if row["mode"] == "dedicated":
        require(row["state"] == "active")
        current = row["version"]
        prior = read(custody(current))
        previous = prior["binding"]
        service = previous["serviceAccountId"]
        require(type(previous["version"]) is int and previous == binding(current, service, previous["keyRef"]))
        require(valid_key(prior.pop("value")))
        verify(previous)
        receipt = read(PRIVATE / f"{account}-v{current}.receipt")
        last = receipt["installedRevision"]
        require(type(last) is int and 0 < last <= MAX_VERSION
                and receipt["phase"] == "installed"
                and all(receipt[k] == v for k, v in previous.items())
                and s.attested_revision(account, dict(previous)) == last)
        if rotate_from is None:
            return previous
        require(rotate_from == previous["keyRef"] and current < MAX_VERSION)
        version = current + 1
    else:
        require(rotate_from is None and s.name_unused(project, name) is True)
        version = 1

    require(not os.path.lexists(custody(version)))
    eligible()
    # Requires a persistent runtime fence, independent of this process. A
    # separate release must verify current eligibility again before resume.
    s.freeze_and_drain(account)
    frozen = True
    eligible()
    revision = s.attested_revision(account, dict(previous) if previous else None)
    require(type(revision) is int and 0 <= revision < MAX_VERSION)
    require(previous is None or revision == last)
    transition("pending")  # Durable claim. A crash or lost response never reissues.
    journal = PRIVATE / f"{account}-v{version}.receipt"
    save(journal, dict(owner, version=version, phase="claimed"), create=True)
    if previous is None:
        eligible()
        result = s.create_without_key(project, name)
        service = result["id"]
        require(IDENTIFIER.fullmatch(service) and result["name"] == name and not result.get("api_key"))
        save(journal, dict(owner, version=version, serviceAccountId=service, phase="created"))
        eligible()
        s.authorize(project, service)
    require(s.responses_only(project, service) is True)
    eligible()
    key = s.issue_restricted(project, service, f"{name}-v{version:02}")
    try:
        job = binding(version, service, key["id"])
        require(job["keyRef"] != rotate_from and valid_key(key["value"]))
        save(journal, dict(job, phase="issued"))
        eligible()
        require(s.unused_key_id(job["keyRef"]) is True)
        require(s.identity_verified(dict(job)) is True)
        eligible()
        save(custody(version), {"binding": job, "value": key["value"]}, create=True)
        require(read(custody(version)) == {"binding": job, "value": key["value"]})
        eligible()
        require(s.attested_revision(account, dict(previous) if previous else None) == revision)
        s.replace_exclusively(dict(job), key["value"], expected_revision=revision)
    finally:
        key.clear()
    verify(job)
    installed = s.attested_revision(account, dict(job))
    require(type(installed) is int and revision < installed <= MAX_VERSION)
    receipt = dict(job, priorRevision=revision, installedRevision=installed)
    save(journal, dict(receipt, phase="verified"))
    if previous is not None:
        # Retire only the attested prior version after replacement readback.
        s.retire_prior(dict(previous), dict(job))
        require(s.revoked(dict(previous)) is True)
        verify(job)
    require(s.attested_revision(account, dict(job)) == installed)
    save(journal, dict(receipt, phase="installed"))
    transition("active")
    return job


def valid_key(value):
    return isinstance(value, str) and re.fullmatch(r"sk-proj-[A-Za-z0-9_-]{20,512}", value)
