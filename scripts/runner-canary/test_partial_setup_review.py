"""Synthetic prefix packets and isolated signing identities. No network."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from owner_witness import _steps, _stored, delegate
from partial_setup_review import jobs, review
from test_owner_witness import fixture, Observer


def sign(key, purpose, data):
    raw = jobs.canonical(data)
    return raw, key.sign(b"writer-2059/" + purpose + b"\0" + raw)


def main():
    s, o = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    sk, ok = [k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for k in (s, o)]
    data, request, _ = fixture()
    plan, approval, attempt = data["plan"], data["approval"], "a"*64
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        delegate(plan, approval, root, request, Observer(), attempt)
        log = {p.name: _stored(root, p.name) for p in root.iterdir()}
    steps = list(_steps(plan, approval))

    def resolve(count, fault=None):
        paths = [p for p, _, _ in steps[:count:2]]
        journal = {p: log[p] for p in ("owner-attempt", "delegate-reserved")}
        current = {}
        for i, (_, _, path) in enumerate(steps[:count]):
            stem = f"owner-delegate-{i:02d}-"
            journal.update({k: deepcopy(v) for k, v in log.items() if k.startswith(stem)})
            audit = journal[stem + "pending"]["audit"]
            journal["owner-audit-" + audit] = log["owner-audit-" + audit]
            row = data["observations"][path][1]["data"]
            current[path] = deepcopy(row if i else row[jobs.STORE + "/"])
        if fault == "tail":
            journal["owner-delegate-06-pending"] = log["owner-delegate-06-pending"]
        if fault == "gap":
            del journal["owner-delegate-03-ack"]
        if fault == "wrong_row":
            current[steps[2][2]]["accessor"] = "auth_jwt_drift"
        if fault == "extra":
            current["auth/other"] = {}
        if fault == "altered":
            current[steps[2][2]]["extra"] = True
        if fault == "history":
            journal["owner-delegate-01-reserved"]["attempt"] = "0"*64
        observed = int(time()) - (31 if fault == "expired" else 0)
        packet = dict(count=count, plan=plan, current=current, journal=journal, observed=observed)
        common = dict(packet=jobs.digest(packet), approval=approval, attempt=attempt, fence="c"*64,
                      nonce="b"*64, observed=observed, count=count)
        sr = sign(s, b"partial-setup-journal",
                  dict(common, complete_journal=True, no_pending_writes=fault != "uncertain", exclusive=True,
                       installer_retired=True, issuance_paused=True, single_use=True))
        evidence = dict(common, created=paths, absent_before=paths, unchanged=paths, continuous_lock=True,
                        audit_complete=True, no_other_changes=True, no_unseen_targets=True, active_cluster=True,
                        no_roles_or_aliases=True, no_dependents=True, no_sessions=True, empty_store=True,
                        no_store_history=True, no_store_metadata=True, unrelated_intact=True)
        if fault in evidence:
            evidence[fault] = False
        obs = sign(s if fault == "wrong_signer" else o, b"partial-setup-inventory", evidence)
        out = review(packet, approval=approval, attempt=attempt, fence="c"*64,
                     nonce="d"*64 if fault == "replay" else "b"*64, supervisor_key=sk, observer_key=ok,
                     supervisor_receipt=sr, observer_receipt=obs)
        assert out["automatic_action"] is False
        if fault or count % 2:
            assert out["reconciliation_required"] and out["review_only"] == [], (count, fault)
            if not fault:
                assert out["reason"] == "mount_configuration_unwitnessed"
        else:
            assert not out["reconciliation_required"] and out["review_only"] == paths[::-1]

    for i in range(1, 14):
        resolve(i)
    for fault in ("tail", "gap", "wrong_row", "extra", "altered", "history", "expired", "wrong_signer",
                  "replay", "uncertain", "absent_before", "unchanged", "empty_store", "no_store_history",
                  "no_store_metadata", "no_roles_or_aliases", "continuous_lock"):
        resolve(6, fault)
    print("PASS 6 complete-pair prefixes, 7 unconfigured holds, 17 reconciliation holds")


if __name__ == "__main__":
    main()
