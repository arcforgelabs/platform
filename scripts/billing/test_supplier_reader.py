import json
import unittest
from unittest.mock import Mock, patch

from openai_reconciliation import DAY, supplier
from supplier_reader import Reports


class Matched(unittest.TestCase):
    def setUp(self):
        self.a = Mock()
        self.a.now_ms.return_value = DAY
        self.a.authoritative_time.return_value = self.a.exclusive_text_key.return_value = True
        self.a.verified_reporting_token.return_value = object()
        self.r = Reports(self.a)
        self.calls = [dict(project="proj_a", keyRef="key", supplier="openai", at=10, model="text",
                           input=50, output=3, cached=4)] * 2
        self.args = ("proj_a", "key", 0, self.calls)
        self.row = dict(object="organization.usage.completions.result", api_key_id="key",
                        project_id="proj_a", model="text", batch=False, num_model_requests=2,
                        input_tokens=100, input_cached_tokens=8, output_tokens=6)
        self.cost = dict(object="organization.costs.result", project_id="proj_a", api_key_id="key",
                         line_item="input", amount=dict(currency="usd", value=0.000000233))
        p = patch("supplier_reader._get", side_effect=self.fetch)
        self.get = p.start()
        self.addCleanup(p.stop)

    def fetch(self, token, path):
        self.assertIs(token, self.a.verified_reporting_token.return_value)
        self.assertIn("api_key_ids=key", path)
        self.assertIn("project_ids=proj_a", path)
        result = self.row if "/usage/completions?" in path else self.cost
        bucket = dict(object="bucket", start_time=0, end_time=86400, results=[result])
        return json.dumps(dict(object="page", has_more=False, data=[bucket]))

    def test_actual_cost_once(self):
        self.assertTrue(self.r.complete_key_day(*self.args))
        self.assertEqual(supplier(self.r.read_costs, *self.args[:3]), {"input": 233})
        self.assertRaises(ValueError, supplier, self.r.read_costs, *self.args[:3])
        self.assertEqual(self.get.call_count, 2)

    def test_unmatched(self):
        for k, value in dict(input_tokens=92, input_cached_tokens=0, num_model_requests=3,
                             model="other", batch=True, input_audio_tokens=1, project_id="other",
                             input_cached_image_tokens=8, input_cached_audio_tokens=8,
                             input_cached_text_tokens=7,
                             api_key_id="old", output_tokens=True).items():
            with self.subTest(field=k), patch.dict(self.row, {k: value}):
                self.assertFalse(self.r.complete_key_day(*self.args))
        self.assertEqual(self.get.call_count, 12)
        self.a.exclusive_text_key.return_value = False
        self.assertFalse(self.r.complete_key_day(*self.args))
        self.assertEqual(self.get.call_count, 12)

    def test_report_drift_or_expiry(self):
        self.assertTrue(self.r.complete_key_day(*self.args))
        self.a.now_ms.return_value += 60000
        self.assertRaises(ValueError, supplier, self.r.read_costs, *self.args[:3])
        self.cost.update(api_key_id="other")
        self.assertFalse(self.r.complete_key_day(*self.args))
        self.assertIsNone(self.r.pending)


class Transport(unittest.TestCase):
    def test_truncated_report(self):
        from supplier_reader import _get
        with patch("supplier_reader.http.client.HTTPSConnection") as factory:
            conn = factory.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.headers.get_content_type.return_value = "application/json"
            response.read.return_value = b"{}"
            response.length = 1
            self.assertRaises(ValueError, _get, "sk-admin-" + "x"*13, "/v1/organization/costs")
            conn.close.assert_called_once()
