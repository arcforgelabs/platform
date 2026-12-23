"""Offline generated identities and synthetic receipts only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
import admin_retirement as worker
from admin_retirement import canonical, digest


def signed(key, purpose, row):
    raw = canonical(row)
    return raw, key.sign(b"writer-2059/" + purpose + b"\0" + raw)


def trial(root, fault):
    s, o = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    sk, ok = [k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for k in (s, o)]
    now = int(time.time())
    ck,fk=[Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for _ in range(2)]
    plan = dict(attempt=digest(1), fence=digest(2), cluster=str(uuid4()), node=1,
                source="b"*40, deploy=1, start=now-90, end=now+30, inventory=digest(3),
                backup=digest(4), installer=digest(5), rollback=digest(6),
                owner_key=digest(sk.hex()), observer_key=digest(ok.hex()),supervisor_key=digest(ck.hex()),source_key=digest(fk.hex()))
    pins = dict(approval=digest(plan), owner_key=sk, observer_key=ok, supervisor_key=ck, source_key=fk)
    for field in ("source_key","supervisor_key"):
        with TemporaryDirectory() as temp:
            try:
                worker.reserve(Path(temp),plan,**dict(pins,**{field:sk}))
            except RuntimeError:
                pass
            else:
                raise AssertionError("substituted receipt identity")
    with patch.object(worker.time, "time", return_value=now-75):
        ctx = worker.reserve(root, plan, **pins)
    try:
        worker.reserve(root, plan, **pins)
    except FileExistsError:
        pass
    else:
        raise AssertionError("repeated reservation accepted")
    subject = digest("test")
    events = [
        dict(id=digest("issued"), subject=subject, operation="issued", at=now-67, response="known"),
        dict(id=digest("revoke"), subject=subject, operation="POST auth/token/revoke-self",
             at=now-53, response=[204, None]),
        dict(id=digest("deny"), subject=subject, operation="GET auth/token/lookup-self",
             at=now-48, response=[403, {"errors": ["permission denied"]}])]
    views = [dict(id=digest(10+i), at=now-delta, roots=[] if i else [subject], complete=True,
                  unrelated=digest(["unrelated"]), other_count=1)
             for i, delta in enumerate((60, 39, 4))]
    for i,v in enumerate(views):
        v["id"]=digest([ctx,i,{k:n for k,n in v.items() if k!="id"}])
    owner = dict(ctx, subject=subject, events=events)
    audit = dict(ctx, subject=subject, events=events, inventories=views, continuous_lock=True,
                 leader_unchanged=True, audit_complete=True, single_issuance=True,
                 no_other_revocations=True, no_outstanding_admin=True, admission_paused=True,
                 rollback_armed=True)
    if fault == "no_ack":
        events[1]["response"] = None
    if fault == "bad_deny":
        events[2]["response"] = [403, {"errors": []}]
    if fault == "other_subject":
        events[2]["subject"] = digest("different")
    if fault == "same_view":
        views[2]["id"] = views[1]["id"]
    if fault == "stale":
        views[2]["at"] = now-33
    if fault == "bad_order":
        views[0]["at"] = now-11
    if fault == "other_lost":
        views[1]["unrelated"] = digest([])
    if fault == "root_retained":
        views[2]["roots"] = [subject]
    if fault == "gap":
        audit["audit_complete"] = False
    if fault == "nonce":
        owner["nonce"] = digest(9)
    if fault == "fence":
        audit["fence"] = digest(9)
    if fault == "other_leader":
        audit["leader_unchanged"] = False
    if fault == "missing":
        views.pop()
    own = signed(s, b"admin-self-retirement", owner)
    independent = signed(s if fault == "impersonation" else o, b"admin-independent-retirement", audit)
    def run():
        return worker.verify(root, plan, **pins, owner_receipt=own, independent_receipt=independent)
    try:
        result = run()
        assert not fault and result["owner"] == digest(owner) and result["observer"] == digest(audit)
    except worker.Unresolved:
        assert fault and not (root / "admin-retirement-verified").exists()
    assert (root / "admin-retirement-submitted").is_file()
    try:
        run()
    except worker.Unresolved:
        return
    raise AssertionError("replay accepted")


if __name__ == "__main__":
    for fault in ("", "no_ack", "bad_deny", "other_subject", "same_view", "stale", "bad_order",
                  "other_lost", "root_retained", "gap", "nonce", "fence", "other_leader", "missing",
                  "impersonation"):
        with TemporaryDirectory() as d:
            trial(Path(d), fault)
    print("Synthetic retirement check passed. No live service or approval.")
