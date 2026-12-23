"""Isolated generated test identities only. No service or remote access."""
from unittest.mock import patch
from uuid import uuid4
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from admin_observer import _events, digest, policy
from admin_projection import Projection, QUALIFIED_VERSION, SOURCE, EXPECTED
from test_admin_retirement import signed


def check(fault):
    source, observer, owner, supervisor = [Ed25519PrivateKey.generate() for _ in range(4)]
    sk, ak, ok, ck = [k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
                      for k in (source, observer, owner, supervisor)]
    bind = dict(cluster=str(uuid4()), approval=digest(1), attempt=digest(2), subject=digest(3),
                nonce=digest(4), fence=digest(5), retirement_pin=digest(6), node=1,
                version=QUALIFIED_VERSION, policy=digest(policy()), reserved=980)
    events = [dict(id=digest(10+i), at=990+i, subject=bind["subject"], operation=op, response=reply)
              for i, (op,reply) in enumerate(EXPECTED.items())]
    calls, signs = [], []
    lock = [True]

    def collect(challenge):
        calls.append(1)
        assert set(challenge) == set(bind) | {"since","through","collection"}
        assert challenge["since"] == 980 and challenge["through"] == 1000
        for n in (4,2,3,1,5):
            if fault == "missing" and n == 4:
                continue
            subset = [dict(v) for v in events] if n == 1 else []
            row = dict(challenge, voter=n, complete=True, no_gaps=True, correlated=True, events=subset)
            if n == 1:
                if fault == "raw":
                    row["log"] = "unexpected"
                if fault == "subject":
                    subset[0]["subject"] = digest(12)
                if fault == "extra":
                    subset[0]["unrelated"] = "unexpected"
                if fault == "operation":
                    subset[0]["operation"] = "unapproved"
                if fault == "id":
                    subset[0]["id"] = events[2]["id"]
                if fault == "outside":
                    subset[0]["at"] = 950
                if fault == "order":
                    subset[0]["at"] = 992
                if fault == "replay":
                    row["collection"] = digest(9)
                if fault == "duplicate":
                    row["voter"] = 2
                if fault == "gap":
                    row["no_gaps"] = False
                if fault == "correlation":
                    row["correlated"] = False
                if fault == "unlocked":
                    lock[0] = False
            yield signed(owner if fault == "source" else source, SOURCE, row)

    def sign(raw):
        signs.append(1)
        assert raw.startswith(b"writer-2059/admin-matching-events\0")
        return observer.sign(raw)

    producer = Projection(bind, deadline=1050, source_key=sk, observer_key=ak, owner_key=ok,
                          supervisor_key=ck, collect=collect, sign=sign, current=lambda: lock[0])
    try:
        if fault == "index":
            producer.matching(True)
        elif fault == "tamper":
            producer.matching(1)
            producer.rows[2] = b"{}"
            producer.matching(2)
        else:
            assert _events(producer, ak, bind, [{"at":995}], lambda: None) == events
    except (RuntimeError, InvalidSignature):
        assert fault and len(signs) == int(fault == "tamper")
    else:
        assert not fault and len(signs) == 5 and len(calls) == 1
    try:
        producer.matching(1)
    except RuntimeError:
        return
    raise AssertionError("reused projection")


if __name__ == "__main__":
    with patch("admin_projection.time", return_value=1000):
        for fault in ("", "missing", "raw", "subject", "extra", "operation", "id", "outside", "order",
                      "replay", "duplicate", "gap", "correlation", "unlocked", "source", "index", "tamper"):
            check(fault)
    print("PASS signed five-voter projection, matching client, 16 refusals and sticky replay denial")
