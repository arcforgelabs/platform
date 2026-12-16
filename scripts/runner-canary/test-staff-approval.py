"""Check the canary scope and native receipt matching with disposable proof."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

from admit import reviewed_inputs
from staff_approval import OPERATION, request_for, retain, verify_plan_receipt
from writer import Refused


NATIVE = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                            "ansible/roles/gateway-runner/files/platform-reef-native-approval"))
ENTITY = "20000000-0000-0000-0000-000000000001"
NOW = 1797000000


class StaffApproval(unittest.TestCase):
    def setUp(self):
        self.manifest = {
            "grant": "20000000-0000-0000-0000-000000000002", "account": "c7k2mq",
            "slot": "b4m6qz", "plan_sha256": "a" * 64, "effect": "20000000-0000-0000-0000-000000000003",
            "monthly_quote_cents": 2000, "monthly_cap_cents": 3000, "state_endpoint": "https://fixture.invalid",
            "state_lineage": "20000000-0000-0000-0000-000000000004", "expires_at": NOW + 90,
            "linode_label": "fixture", "linode_region": "ap-southeast", "linode_size": "g6-standard-2",
            "writer": "canary-fixture", "source": "b" * 40, "deploy": 781, "resource_changes_sha256": "d" * 64,
            "backend_sha256": "e" * 64, "creates": ['module.gateway["b4m6qz"].module.host.linode_instance.gateway'],
            "configuration_sha256": "f" * 64,
            "runners": {"a": {"uid": 41001, "db_user": "fixture_z"}, "b": {"uid": 41002, "db_user": "fixture_a"}},
        }

    def request(self, nonce="fixture-1", **changes):
        return request_for(self.manifest | changes, ENTITY, hostname="canary-fixture", now=NOW, nonce=nonce)

    def test_request_binds_cost_plan_writer_and_fresh_attempt(self):
        exact = self.request()
        self.assertEqual(exact["operation"], OPERATION)
        self.assertEqual(exact["staff_entity_id"], ENTITY)
        self.assertNotEqual(exact["request_sha256"], self.request(nonce="fixture-2")["request_sha256"])
        self.assertNotEqual(exact["request_sha256"], self.request(monthly_cap_cents=2500)["request_sha256"])
        self.assertNotEqual(exact["request_sha256"], self.request(plan_sha256="c" * 64)["request_sha256"])
        for changes in ({"expires_at": NOW}, {"expires_at": NOW + 241}, {"writer": "elsewhere"},
                        {"monthly_cap_cents": 1999}, {"deploy": 0}):
            with self.subTest(changes=changes), self.assertRaises(Refused):
                self.request(**changes)

    def test_native_unwrap_rejects_changed_terms(self):
        request = self.request()
        prefix = f'runner-canary/data/jobs/{request["grant"]}'
        path = f'{prefix}/{request["request_sha256"]}'
        accessor = "fixture-accessor"
        wrapper = "fixture-wrapper"

        def check(changed):
            approved = False
            removed = False

            def authorize(terms, waiting_accessor):
                nonlocal approved
                self.assertEqual(terms, request)
                self.assertEqual(waiting_accessor, accessor)
                approved = True

            def api(method, endpoint, token, body=None):
                nonlocal removed
                if (method, endpoint) == ("POST", path):
                    self.assertEqual(body, {"options": {"cas": 0}, "data": request})
                    return {}
                if (method, endpoint) == ("GET", path):
                    return {"wrap_info": {"creation_path": path, "ttl": 240, "accessor": accessor, "token": wrapper}}
                if endpoint == "sys/control-group/request":
                    self.assertEqual(body, {"accessor": accessor})
                    return {"data": {"request_path": path, "request_operation": "read", "approved": approved,
                                     "authorizations": [{"entity_id": ENTITY}] if approved else []}}
                if endpoint == "sys/wrapping/unwrap":
                    self.assertEqual(token, wrapper)
                    return {"data": {"data": request | changed}}
                if (method, endpoint) == ("DELETE", path.replace("/data/", "/metadata/")):
                    removed = True
                    return {}
                self.fail(f"Unexpected native operation {method} {endpoint}")

            try:
                return NATIVE["wait_for_approval"](
                    api, "fixture-requester", ENTITY, request, authorize, now=lambda: NOW, path_prefix=prefix,
                )
            finally:
                self.assertTrue(removed)

        self.assertEqual(check({}), request)
        with self.assertRaisesRegex(ValueError, "changed or expired"):
            check({"monthly_cap_cents": 3100})

    def test_proof_cannot_replace_a_prior_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.json"
            original = json.dumps(self.request()).encode()
            retain(path, original)
            with self.assertRaises(FileExistsError):
                retain(path, b"changed")
            self.assertEqual(path.read_bytes(), original)

    def test_admission_preserves_explicit_a_and_b(self):
        settings = {"staff_entity_id": ENTITY, "db_writer": "fixture_writer"}
        terms = reviewed_inputs(self.manifest, json.dumps(self.request()).encode(), settings,
                                hostname="canary-fixture", now=NOW)
        self.assertEqual((terms["runner_a"], terms["runner_b"]), ("fixture_z", "fixture_a"))

    def test_staff_refuses_provider_or_lineage_not_in_the_plan_receipt(self):
        request = self.request()
        verify_plan_receipt(request, request)
        for changed in ({"grant": "00000000-0000-0000-0000-000000000000"},
                        {"linode_size": "g6-standard-4"}, {"linode_region": "other-region"},
                        {"state_lineage": "20000000-0000-0000-0000-000000000009"}):
            with self.subTest(changed=changed), self.assertRaisesRegex(Refused, "trusted plan receipt"):
                verify_plan_receipt(request, request | changed)


if __name__ == "__main__":
    unittest.main()
