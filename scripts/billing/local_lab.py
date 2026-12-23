"""Disposable stdin/stdout integration fixture. No provider clients or credentials."""
import json
from unittest.mock import patch

import key_day
import test_key_day as fixture
from router_dispatch import Dispatch
from openai_provisioning import Held
from prepaid_wallet import Insufficient

ACCOUNT = "c7k2mq"
DAY = fixture.DAY


def emit(**data):
    print(json.dumps(data), flush=True)


class Loopback:
    def __init__(self, a):
        self.a = a

    def send_once(self, claim):
        emit(claim=claim)
        if input() != "one synthetic send":
            raise Held()
        event = dict(self.a.f.event(self.a.job),
                     ceilingMicros=80000)
        return dict(usage=fixture.router.sign(event))


def run(case):
    a, wallet = case.a, case.w
    case.assertEqual(a.job["account"], ACCOUNT)
    dispatch = Dispatch(wallet, Loopback(a))
    q = dict(a.quote(maximum=12000000), ceilingMicros=80000)
    a.g.update(remaining=5000000000)
    case.line["amount"]["value"] = 0.04

    def snapshot(stage, available, held=0, unposted=0):
        case.assertEqual(available, a.g["remaining"] - held - unposted)
        emit(stage=stage, account=ACCOUNT, availableE8=available, prepaidE8=a.g["remaining"],
             heldE8=held, settledNotPostedE8=unposted)

    def balance():
        return wallet.available_e8(a.job, 1, "ai")

    snapshot("start", balance())
    key_day.reserve_openai(wallet, a.job, 1, q)
    snapshot("reserved", balance(), held=12000000)
    case.assertRaises(Held, key_day.reserve_openai, wallet, a.job, 1, q)
    case.assertRaises(Insufficient, a.reserve, 2, "compute", 5000000000)
    case.assertEqual(dispatch.send(a.job, 1, q), "awaiting-cost")
    case.assertRaises(Held, dispatch.send, a.job, 1, q)
    case.r.usage_ceiling_micros.return_value = 60000
    key_day.update_pending(wallet, "hold1")
    snapshot("usage", balance(), held=9000000)
    case.assertTrue(case.close())
    case.assertFalse(case.close())
    events = []
    event_id, = wallet.db.execute("SELECT transaction_id FROM prepaid_outbox").fetchone()
    def send(batch):
        events.extend(batch)
        return True

    key_day.deliver(wallet, event_id, send)
    case.assertRaises(Held, key_day.deliver, wallet, event_id, send)
    case.assertEqual(len(events), 1)
    event = events[0]
    case.assertEqual(event["customer_id"], a.job["customer"])
    case.assertEqual(event["properties"], dict(service="ai", amount_aud_1e8="6000000"))
    m = fixture.mapping
    span = m.Period(0, 172801)
    target = m.Resource("vultr", "tenant", "instance", "box1")
    owner = m.Ownership(ACCOUNT, target, span, "installed", True)
    case.r.inventory.return_value = m.Inventory(span, (owner,), a.b.inventory(172801).payers, True)
    a.b.payment["expires"] = 2 * DAY + 1000
    a.g.update(expires=2 * DAY + 1000)

    def shared():
        return wallet.available_e8(a.infra, 1, "compute", "box1")

    snapshot("accepted", shared(), unposted=6000000)
    a.g.update(observedAt=2 * DAY, remaining=4994000000, reflectedIds=[event_id], evidence="posted")
    snapshot("reflected", shared())


if __name__ == "__main__":
    with patch.object(fixture.router.fixture.Provisioning, "account", ACCOUNT), \
            patch.object(fixture.admission.billing.Evidence, "account", ACCOUNT):
        lab = fixture.Daily("test_two_holds_one_actual_one_delivery")
        try:
            lab.setUp()
            run(lab)
        finally:
            lab.doCleanups()
