"""One attended restore on the independent host. No installed entry point or pins."""
import json
import os
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from install_service import record, require
from job_delegation import SERVICES
from restore_barrier import Barrier
from supervised_install import canonical, digest

CHANNELS = ("github", "issuer", *SERVICES)


def authenticated(key, purpose, reply):
    """Verify the exact canonical bytes before interpreting the signed statement."""
    raw, signature = reply
    require(type(raw) is bytes and 0 < len(raw) <= 16384 and type(signature) is bytes)
    Ed25519PublicKey.from_public_bytes(key).verify(signature, b"writer-2059/" + purpose + b"\0" + raw)
    row = json.loads(raw)
    require(type(row) is dict and canonical(row) == raw)
    return row


class Observer:
    """A pinned independent auditor certifies the entire interval on each challenge."""

    def __init__(self, key, fetch, fence):
        self.identity = fence.identity
        self.pause_id = fence.pause_id
        require(type(self.pause_id) is str and self.pause_id)
        self.key, self.fetch, self.fence = key, fetch, fence

    def __call__(self, pin, nonce):
        require(self.fence.check() is True)
        row = authenticated(self.key, b"isolation", self.fetch(pin, nonce, self.identity))
        require(set(row) == {"installation", "nonce", "fence", "pause_id", "since", "as_of",
                             "coverage", "policy_absent", "pending", "uncertain", "last_expiry"})
        require(row.pop("fence") == self.fence.identity == self.identity)
        require(type(row["pause_id"]) is str and row["pause_id"] == self.pause_id)
        coverage = row.pop("coverage")
        # Each interval includes pending activity and any resumption, even between polls.
        interval = dict(since=row["since"], through=row["as_of"], paused=True, complete=True)
        require(canonical(coverage) == canonical({name: interval for name in CHANNELS}))
        require(self.fence.check() is True)
        require(self.fence.identity == self.identity and self.fence.pause_id == self.pause_id)
        return dict(row, github_paused=True, issuer_paused=True, signers_paused=True, complete=True)


def reserve(root, pause):
    """Private durable root under the global fence. An unfinished attempt requires reconciliation."""
    for previous in root.iterdir():
        require(previous.is_dir() and not previous.is_symlink())
        complete = previous / "complete"
        require(complete.is_file() and not complete.is_symlink())
        attempt = json.loads((previous / "attempt").read_bytes())
        require(json.loads(complete.read_bytes()) == {"approval": attempt["approval"]})
    directory = root / digest(pause)
    directory.mkdir(mode=0o700)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return directory


def restore(plan, pin, audit_key, approval_key, root, service):
    """Trusted host wiring only. The fence must exclude dispatch until explicit handback."""
    require(type(audit_key) is bytes and type(approval_key) is bytes and audit_key != approval_key
            and len(audit_key) == len(approval_key) == 32)
    with service.exclusive(pin) as fence:
        require(type(fence.identity) is str and fence.identity)
        audit = Observer(audit_key, service.audit, fence)
        gate = Barrier(plan, pin, service.address, audit)
        evidence = gate.wait()
        challenge = dict(installation=pin, evidence=evidence, ready_at=gate.ready_at,
                         nonce=str(uuid4()), fence=audit.identity)
        reply = authenticated(approval_key, b"approval", service.approve(dict(challenge)))
        require(set(reply) == {"challenge", "event"} and canonical(reply["challenge"]) == canonical(challenge))
        event = reply["event"]
        approved = digest(event)
        require(gate.sample())
        directory = reserve(root, [pin, gate.pause_id])
        record(directory, "attempt", dict(challenge=challenge, approval=approved))
        gate.restore(event, approved, directory, service.read, service.display)
        require(fence.check() is True)
        for name in ("reserved", "changed", "signed-out"):
            require(json.loads((directory / name).read_bytes()) == {"approval": approved})
        check = dict(installation=pin, approval=approved, fence=audit.identity, nonce=str(uuid4()))
        receipt = authenticated(audit_key, b"retirement", service.confirm(dict(check)))
        expected = dict(check, policy_verified=True, session_denied=True, unrelated_preserved=True,
                        dispatch_held=True, pending=[], uncertain=[])
        require(canonical(receipt) == canonical(expected))
        record(directory, "retirement", receipt)
        require(fence.check() is True)
        require(fence.identity == audit.identity and fence.pause_id == audit.pause_id)
        record(directory, "complete", dict(approval=approved))
        return approved
