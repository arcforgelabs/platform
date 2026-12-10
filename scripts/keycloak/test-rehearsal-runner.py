import importlib.util
import io
import time
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import Mock
from urllib.request import Request


def load(file):
    spec = importlib.util.spec_from_file_location(file, Path(__file__).with_name(file))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load("rehearsal-runner.py")
oidc = load("rehearsal-oidc.py")


class LeaseTest(unittest.TestCase):
    def test_cost_checks_sydney_override(self):
        seed = {"price": {"hourly": 0.036}, "region_prices": []}
        self.assertEqual(str(runner.check_cost(seed)), "0.036")
        seed["region_prices"].append({"id": "ap-southeast", "hourly": 0.045})
        with self.assertRaisesRegex(ValueError, "US\\$2"):
            runner.check_cost(seed)

    def test_saved_plan_requires_exact_creation_and_disallows_other_deletes(self):
        def plan(addresses, action):
            return {"resource_changes": [{"mode": "managed", "address": a, "change": {"actions": [action]}}
                                         for a in addresses]}

        self.assertTrue(runner.check_plan(plan(runner.CREATE_ADDRESSES, "create"), "create"))
        self.assertTrue(runner.check_plan(plan(["linode_instance.node[\"a\"]"], "delete"), "delete"))
        with self.assertRaises(ValueError):
            runner.check_plan(plan(["linode_instance.node[\"a\"]"], "create"), "create")
        with self.assertRaises(ValueError):
            runner.check_plan(plan(["linode_instance.production"], "delete"), "delete")
        with self.assertRaises(ValueError):
            runner.check_plan(plan(runner.CREATE_ADDRESSES, "update"), "create")

    def test_cleanup_keeps_foreign_hosts_and_tries_b_after_failure_deleting_a(self):
        lease = runner.Lease.__new__(runner.Lease)
        lease.tag = "keycloak-ha-rehearsal-0123456789ab"
        lease.record = {"linodes": {"a": 17, "b": 18}}
        base = {"region": runner.REGION, "type": runner.PLAN}
        a = {**base, "id": 17, "label": f"{runner.NAME}-a", "tags": [lease.tag]}
        b = {**base, "id": 18, "label": f"{runner.NAME}-b", "tags": [lease.tag]}
        foreign = {**a, "id": 99, "tags": ["different-lease"]}
        lease.linodes = Mock(return_value=[a, b, foreign])
        lease.linode = Mock(side_effect=[RuntimeError("temporarily unavailable"), {}])
        with self.assertRaisesRegex(RuntimeError, "needs reconciliation"):
            lease.clean_linodes()
        self.assertEqual([call.args[0] for call in lease.linode.call_args_list], [
            "/linode/instances/17", "/linode/instances/18"])

    def test_only_confirmed_provider_absence_finishes_linode_cleanup(self):
        lease = runner.Lease.__new__(runner.Lease)
        lease.tag = "keycloak-ha-rehearsal-0123456789ab"
        lease.record = {"linodes": {"b": 18}}
        lease.linodes = Mock(return_value=[])
        lease.linode = Mock(return_value={"id": 18})
        with self.assertRaisesRegex(RuntimeError, "still|remains"):
            lease.clean_linodes()
        lease.linode.return_value = None
        lease.clean_linodes()


class ProbeTest(unittest.TestCase):
    def test_redirect_allows_only_the_synthetic_realm_and_intercepts_callback(self):
        probe = oidc.Probe(runner.ISSUER)
        handler = oidc.SameIssuerRedirect(probe.issuer, probe.callback)
        origin = Request(f"{probe.issuer}/login-actions/authenticate")
        headers = Message()
        headers["Location"] = f"{probe.callback}?code=fixture"
        with handler.http_error_302(origin, io.BytesIO(), 302, "Found", headers) as reply:
            self.assertEqual(reply.url, f"{probe.callback}?code=fixture")
        with self.assertRaisesRegex(oidc.CheckFailed, "left"):
            handler.redirect_request(origin, io.BytesIO(), 302, "Found", Message(), "https://other.invalid/")

    def test_failover_requires_preserving_the_existing_refresh_session(self):
        probe = oidc.Probe(runner.ISSUER)
        probe.keys = {"keys": ["fixture"]}
        probe.session = {"session_state": "session-a", "refresh_token": "fixture-refresh"}
        probe.discover = Mock(return_value=True)
        probe.json = Mock(side_effect=[(probe.keys, "b"), ({"session_state": "session-next"}, "b")])
        with self.assertRaisesRegex(oidc.CheckFailed, "pre-outage session"):
            probe.after_outage("fixture-password", time.monotonic())


if __name__ == "__main__":
    unittest.main()
