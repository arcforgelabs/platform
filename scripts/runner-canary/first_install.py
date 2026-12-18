"""Fixed pilot configuration for an already authorized deployment adapter.

No root generation, new login, provider credentials or gateway policy edits.
The adapter owns exclusive placement, session checks and durable reservations.
"""
from hashlib import sha256
from pathlib import Path

from writer_release import PILOT


def policies():
    base = Path(__file__).parent / "openbao"
    requester = (base / "requester.hcl.tmpl").read_text().replace("CANARY_GRANT_UUID", PILOT)
    approver = (base / "approver.hcl").read_text()
    if (sha256(requester.encode()).hexdigest() != "7379e39961c2d0629f5816de648fab5033e19b7b28efd419f9a702c6051316ab"
            or sha256(approver.encode()).hexdigest() != "806769d086a4f564a2df218969c0a78c572ea5581ba7d37c46ef4d04872c9035"):
        raise ValueError("Unexpected pilot policy content")
    return {"sys/policies/acl/runner-canary-requester-" + PILOT: requester,
            "sys/policies/acl/runner-canary-approver": approver}


def install(adapter):
    """Install only absent policies under the reviewed owner's exclusive lock.

    read_policy returns text or None for a confirmed missing policy, raising
    on all other responses. reserve must persist before the first write.
    """
    rules = policies()
    digests = {path: sha256(text.encode()).hexdigest() for path, text in rules.items()}
    with adapter.exclusive("prod-forge-openbao", PILOT):
        writer, reader = adapter.verified_entities()
        if not writer or not reader or writer == reader:
            raise PermissionError("Independent installer and verifier required")
        missing = []
        for path, text in rules.items():
            if (adapter.capabilities(writer, path) != {"update"}
                    or adapter.capabilities(reader, path) != {"read"}):
                raise PermissionError("Wrong policy scope")
            current = adapter.read_policy(reader, path)
            if current is None:
                missing.append(path)
            elif current != text:
                raise PermissionError("Existing policy differs")
        if missing:
            if adapter.reserve(PILOT, digests.copy()) is not True:
                raise PermissionError("No fresh reservation")
            for path in missing:
                if adapter.read_policy(reader, path) is not None:
                    raise RuntimeError("Concurrent change")
                if adapter.put_policy(writer, path, rules[path]) is not True:
                    raise RuntimeError("Reconcile uncertain installation")
        for path, text in rules.items():
            if adapter.read_policy(reader, path) != text:
                raise RuntimeError("Independent readback failed")
        return {"policy_sha256": digests, "installed": missing}
