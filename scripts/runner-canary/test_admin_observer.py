"""Isolated synthetic calls only. No API clients, production keys or records."""
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from test_admin_retirement import signed
import admin_observer as worker
from admin_observer import digest


def fixture(fault, temporary=False):
    owner, observer, supervisor = (Ed25519PrivateKey.generate() for _ in range(3))
    ok, ak, sk = [x.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
                  for x in (owner, observer, supervisor)]
    if temporary:
        from receipt_identity import ReceiptIdentity
        owner,observer,supervisor=(ReceiptIdentity(role,digest(1),digest(2),1050,lambda: True)
                                   for role in ("owner","observer","cleanup"))
        ok,ak,sk=[k.public for k in (owner,observer,supervisor)]
    source=Ed25519PrivateKey.generate()
    fk=source.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    originals=[]
    plan = dict(attempt=digest(1), fence=digest(2), cluster=str(uuid4()), node=1,
                source="a"*40, deploy=1, start=970, end=1050, inventory=digest(3),
                backup=digest(4), installer=digest(5), rollback=digest(6),
                owner_key=digest(ok.hex()), observer_key=digest(ak.hex()),supervisor_key=digest(sk.hex()),source_key=digest(fk.hex()))
    ctx = dict(worker._context(plan, digest(plan), ok, ak, sk, fk), nonce=digest(7), reserved=990)
    subject = digest("temporary")
    binding = dict(ctx, subject=subject, policy=digest(worker.policy()), retirement_pin=digest(digest(8)))
    if temporary:
        for key in (owner,observer,supervisor):
            key.bind(ctx,subject,digest(8),plan)
    admin = dict(accessor="temporary", policies=["root"])
    other = dict(accessor="other", policies=["unrelated"])
    events = [dict(operation=op, response=reply, subject=subject, id=digest(20+i), at=1000)
              for i, (op, reply) in enumerate([("issued", "known"), ("POST auth/token/revoke-self", [204, None]),
                                              ("GET auth/token/lookup-self", [403, {"errors": ["permission denied"]}])])]
    state = SimpleNamespace(after=False, held=True, retired=False, denial=False, calls=[], nodes=[])

    def channel(method, path, body):
        state.calls.append((method,path))
        if fault == "timeout":
            raise TimeoutError()
        if fault == "lock":
            state.held = False
        if method == "LIST":
            assert path == "auth/token/accessors" and body is None
            keys = ["other"]
            if not state.after or fault == "retained":
                keys.append("temporary")
            if fault == "duplicate":
                keys.append("other")
            return 200, {"data":{"keys":keys}}
        assert method == "POST" and path == "auth/token/lookup-accessor"
        assert body in ({"accessor":"other"}, {"accessor":"temporary"})
        row = admin if body["accessor"] == "temporary" else other
        if fault == "id":
            row = dict(row, id="unexpected")
        if fault == "mismatch":
            row = dict(row, accessor="mismatch")
        if state.after and fault == "changed":
            row = dict(row, policies=["unexpected"])
        return 200, {"data":dict(row, ttl=100-len(state.calls))}

    def admission():
        return signed(supervisor, b"admin-inventory-admitted", dict(binding, active_node=1, single_use=True,
                      independent_cutoff=True, exclusive=True, orphan=True,default_policy=False,no_inheritance=True, exact_grant=fault!="grant",
                      matching_events_only=True))

    def owner_receipt():
        state.after = True
        return signed(owner, b"admin-self-retirement", dict(ctx, events=events, subject=subject))

    def matching(node):
        assert node in range(1,6) and node not in state.nodes
        state.nodes.append(node)
        data = list(events) if node == 1 else []
        if node == 1 and fault == "foreign":
            data[0] = dict(events[0], subject=digest("other"))
        if node == 1 and fault == "other_event":
            data[0] = dict(events[0], operation="GET unrelated/path")
        if node == 5 and fault == "extra":
            data.append(events[0])
        row = dict(binding, voter=node, since=990, through=1000, complete=True,
                   no_gaps=fault!="gap", events=data)
        if fault == "replay":
            row["nonce"] = digest(11)
        if fault == "raw":
            row["log"] = []
        original=dict(row,correlated=True,collection=digest(90))
        if fault=="wrong_filter" and node==5:
            original["collection"]=digest(91)
        originals.append(signed(source,b"admin-matched-source",original))
        return signed(observer, b"admin-matching-events", row)

    def attest(views_pin, events_pin):
        views = []
        for i in range(3):
            row = dict(at=1000, roots=[subject] if i==0 else [], unrelated=digest([digest(other)]),
                       other_count=1, complete=True)
            views.append(dict(row, id=digest([ctx,i,row])))
        assert digest(views) == views_pin and digest(events) == events_pin
        return signed(observer, b"admin-independent-retirement",
                      dict(ctx, events=events, subject=subject, inventories=views, continuous_lock=True,
                           leader_unchanged=True, audit_complete=True, single_issuance=True,
                           no_other_revocations=True, no_outstanding_admin=True,
                           admission_paused=True, rollback_armed=True))

    close = dict(approval=digest(plan), context=digest(ctx), nonce=digest(8), policy=digest(worker.policy()),
                 reader_revoked=True, policy_removed=True, no_reissue=True, projection_closed=True)
    def retire(nonce):
        assert nonce == digest(8)
        state.retired = True
        if fault == "retire":
            raise TimeoutError()
        return signed(supervisor, b"admin-inventory-retired", close)

    def denial(nonce):
        assert state.retired and nonce == digest(8)
        state.denial = True
        return signed(observer, b"admin-inventory-denial",
                      dict(close, list_denied=True, lookup_denied=fault!="denial", unrelated_intact=True))

    kwargs = dict(approval=digest(plan), subject=subject, owner_key=ok, observer_key=ak, supervisor_key=sk, source_key=fk,
                  channel=channel, retirement_nonce=digest(8),
                  supervisor=SimpleNamespace(current=lambda: state.held, admission=admission,
                     owner_receipt=owner_receipt, retire=retire),
                  observer=SimpleNamespace(matching=matching,originals=lambda:tuple(originals), attest=attest, denial=denial))
    try:
        worker.observe(plan, ctx, **kwargs)
    except worker.RetirementUnproven:
        assert fault in ("retire", "denial")
    except (RuntimeError, TimeoutError, ValueError):
        assert fault and fault not in ("retire", "denial")
    else:
        assert not fault and state.nodes == [1,2,3,4,5] and len(state.calls) == 10
    assert state.retired and state.denial
    if fault == "grant":
        assert not state.calls


if __name__ == "__main__":
    assert worker.policy() == ('path "auth/token/accessors" { capabilities = ["list", "sudo"] }\n'
                               'path "auth/token/lookup-accessor" { capabilities = ["update"] }\n')
    with patch.object(worker.time, "time", return_value=1000):
        fixture("",True)
        for failure in ("", "wrong_filter", "timeout", "lock", "grant", "retained", "duplicate", "id", "mismatch",
                        "changed", "foreign", "other_event", "extra", "gap", "replay", "raw", "retire", "denial"):
            fixture(failure)
    print("PASS restricted inventory, all five signed projections, 17 refusals, retirement on every exit")
