"""Synthetic supplier and private HTTP boundary only."""
import json
import unittest
from unittest.mock import Mock, patch

import test_key_day
from metronome_delivery import Delivery, Held


class TestDelivery(unittest.TestCase):
    def setUp(self):
        d = test_key_day.Daily("test_two_holds_one_actual_one_delivery")
        self.addCleanup(d.doCleanups)
        d.setUp()
        d.call(1)
        d.close()
        self.wallet = d.w
        self.tx, body = self.wallet.db.execute("SELECT transaction_id,body FROM prepaid_outbox").fetchone()
        self.event = json.loads(body)
        self.record = dict(self.event, is_duplicate=False, id="event",
                           processed_at="1970-01-03T00:00:00Z",
                           matched_customer={"id": self.event["customer_id"]},
                           matched_billable_metrics=[{"id": "metric"}])
        self.authority = Mock()
        self.authority.production_token.side_effect = lambda role, metric: role * 4
        self.delivery = Delivery(self.wallet, self.authority, "metric")
        patcher = patch("metronome_delivery.http.client.HTTPSConnection")
        self.addCleanup(patcher.stop)
        self.https = patcher.start()
        self.conn = self.https.return_value
        self.answers = []
        self.conn.getresponse.side_effect = self.answers

    def answer(self, data, status=200):
        response = Mock(status=status, length=0)
        response.read.return_value = data if isinstance(data, bytes) else json.dumps(data).encode()
        response.headers.get_content_type.return_value = "application/json"
        self.answers.append(response)

    def check(self, state, sends):
        row = self.wallet.db.execute("""SELECT state, reflected, outstanding FROM prepaid_outbox
            JOIN holds ON reservation=transaction_id""").fetchone()
        self.assertEqual(tuple(row), (state, 0, 15000))
        count = 0
        for call in self.conn.request.call_args_list:
            method, path, body, headers = call.args
            self.assertEqual(method, "POST")
            if path == "/v1/ingest":
                self.assertEqual(json.loads(body), [self.event])
                role = "ingest"
                count += 1
            else:
                self.assertEqual(path, "/v1/events/search")
                self.assertEqual(json.loads(body), {"transactionIds": [self.tx]})
                role = "reader"
            self.assertEqual(headers["Authorization"], "Bearer " + role * 4)
        self.assertEqual(count, sends)

    def test_accepted_is_not_reflected(self):
        self.answer([])
        self.answer(b"")
        self.delivery.send(self.tx)
        self.https.assert_called_with("api.metronome.com", timeout=15)
        self.answer([])
        self.assertFalse(self.delivery.readback(self.tx))
        self.answer([self.record])
        self.assertTrue(self.delivery.readback(self.tx))
        self.assertRaises(Held, self.delivery.send, self.tx)
        self.check("accepted", 1)

    def test_lost_reply_never_retries(self):
        self.answer([])
        self.answers.append(TimeoutError("private detail"))
        with self.assertRaises(Held) as caught:
            self.delivery.send(self.tx)
        self.assertNotIn("private", str(caught.exception))
        fresh = Delivery(self.wallet, self.authority, "metric")
        self.assertRaises(Held, fresh.send, self.tx)
        self.answer([])
        self.assertFalse(fresh.readback(self.tx))
        self.check("claimed", 1)
        self.answer([self.record])
        self.assertTrue(fresh.readback(self.tx))
        self.check("accepted", 1)

    def test_preexisting_exact_event(self):
        self.answer([self.record])
        self.delivery.send(self.tx)
        self.check("accepted", 0)

    def test_either_metric_field_name_but_never_a_conflict(self):
        self.answer([])
        self.answer(b"")
        self.delivery.send(self.tx)
        metrics = self.record.pop("matched_billable_metrics")
        for fields in ({}, dict(billable_metrics=[]), dict(billable_metrics=[{"id": "other"}]),
                       dict(billable_metrics=metrics * 2), dict(billable_metrics=None),
                       dict(billable_metrics=metrics, matched_billable_metrics=[{"id": "other"}]),
                       dict(billable_metrics=[{"id": "other"}], matched_billable_metrics=metrics)):
            with self.subTest(fields):
                self.answer([dict(self.record, **fields)])
                self.assertRaises(Held, self.delivery.readback, self.tx)
        for fields in (dict(billable_metrics=metrics), dict(matched_billable_metrics=metrics),
                       dict(billable_metrics=metrics, matched_billable_metrics=metrics)):
            with self.subTest(fields):
                self.answer([dict(self.record, **fields)])
                self.assertTrue(self.delivery.readback(self.tx))
        self.check("accepted", 1)

    def test_uncertain_history_stops_before_ingest(self):
        self.answer([dict(self.record, customer_id="other")])
        self.assertRaises(Held, self.delivery.send, self.tx)
        for change in (dict(is_duplicate=True), dict(processed_at=None), dict(matched_customer=None),
                       dict(matched_billable_metrics=[{"id": "other"}]), dict(properties={}),
                       dict(transaction_id="other"), dict(timestamp="1970-01-01T00:00:00Z")):
            self.answer([dict(self.record, **change)])
            self.assertRaises(Held, self.delivery.readback, self.tx)
        for bad in ([self.record, self.record], b'[{"id":"a","id":"b"}]', {"data": []}):
            self.answer(bad)
            self.assertRaises(Held, self.delivery.readback, self.tx)
        self.check("claimed", 0)

    def test_redirect_does_not_forward_token(self):
        self.answer([])
        self.answer(b"", 307)
        self.assertRaises(Held, self.delivery.send, self.tx)
        self.check("claimed", 1)
        self.assertEqual(self.https.call_count, 2)

    def test_scope_and_historical_authority_required(self):
        self.authority.production_token.side_effect = lambda *_: "same" * 4
        self.assertRaises(Held, self.delivery.send, self.tx)
        self.authority.production_token.side_effect = lambda role, metric: role * 4
        self.wallet.readers.delivery_verified.return_value = False
        self.assertRaises(Held, self.delivery.send, self.tx)
        self.check("queued", 0)

    def test_window_closed_during_search(self):
        self.wallet.readers.delivery_verified.side_effect = [True, False]
        self.answer([])
        self.assertRaises(Held, self.delivery.send, self.tx)
        self.check("claimed", 0)

    def test_non_200_success_is_ambiguous(self):
        self.answer([])
        self.answer(b"", 202)
        self.assertRaises(Held, self.delivery.send, self.tx)
        self.check("claimed", 1)
