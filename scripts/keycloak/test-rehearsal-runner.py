import importlib.util
import base64
import io
import json
import subprocess
import tempfile
import time
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch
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
        self.assertEqual(str(runner.check_cost(seed)), "0.045")
        seed["region_prices"][0]["hourly"] = 0
        with self.assertRaisesRegex(ValueError, "Sydney compute rate"):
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

    def test_saved_delete_refuses_foreign_lease_ownership(self):
        change = {"mode": "managed", "type": "linode_instance", "address": 'linode_instance.node["a"]',
                  "change": {"actions": ["delete"], "before": {"tags": ["another-lease"]}}}
        with self.assertRaisesRegex(ValueError, "another lease"):
            runner.check_plan({"resource_changes": [change]}, "delete", "fixture-lease")
        change["change"]["before"]["tags"] = ["fixture-lease"]
        self.assertTrue(runner.check_plan({"resource_changes": [change]}, "delete", "fixture-lease"))

    def test_public_review_receipt_omits_the_tunnel_secret(self):
        firewall = {"label": "fixture-a", "inbound_policy": "DROP", "outbound_policy": "ACCEPT", "inbound": []}
        tunnel = {"name": "fixture-lease", "account_id": runner.ACCOUNT, "tunnel_secret": "fixture-not-for-review"}
        plan = {"resource_changes": [{"type": kind, "address": f'{kind}.rehearsal["a"]', "change": {"after": value}} for kind, value in (
            ("linode_firewall", firewall), ("cloudflare_zero_trust_tunnel_cloudflared", tunnel))]}
        result = runner.plan_settings(plan, "fixture-lease")
        self.assertEqual(result["firewalls"], [firewall])
        self.assertNotIn("tunnel_secret", result["tunnel"])
        firewall["inbound"] = [{"protocol": "TCP", "ports": "2222", "ipv6": ["::/0"]}]
        with self.assertRaisesRegex(ValueError, "drop all inbound"):
            runner.plan_settings(plan, "fixture-lease")
        firewall["inbound"] = []
        change = plan["resource_changes"][0]["change"]
        change["after_unknown"] = {"inbound": [{"ipv4": [False], "ipv6": []}]}
        self.assertEqual(runner.plan_settings(plan, "fixture-lease")["firewalls"], [firewall])
        change["after_unknown"] = {"inbound": [{"ipv6": True}]}
        with self.assertRaisesRegex(ValueError, "drop all inbound"):
            runner.plan_settings(plan, "fixture-lease")

    def test_review_rejects_linode_without_the_firewall_reference(self):
        node = {"label": "rehearsal-a", "region": runner.REGION, "type": runner.PLAN,
                "image": "linode/ubuntu26.04", "backups_enabled": False, "tags": ["fixture-lease"]}
        config = {"address": "linode_instance.node", "expressions": {}}
        firewall = {"label": "fixture-a", "id": "123", "inbound_policy": "DROP", "outbound_policy": "ACCEPT", "inbound": []}
        address = 'linode_firewall.rehearsal["a"]'
        plan = {"configuration": {"root_module": {"resources": [config]}},
                "resource_changes": [{"type": "linode_instance", "index": "a", "change": {"after": node}},
                                     {"type": "linode_firewall", "address": address, "change": {"after": firewall}}]}
        with self.assertRaisesRegex(ValueError, "attach"):
            runner.plan_settings(plan, "fixture-lease")
        config["expressions"]["firewall_id"] = {"references": ["linode_firewall.rehearsal", "each.key"]}
        for identifier in (None, 124):
            node["firewall_id"] = identifier
            with self.assertRaisesRegex(ValueError, "attach"):
                runner.plan_settings(plan, "fixture-lease")
        node["firewall_id"] = 123
        result = runner.plan_settings(plan, "fixture-lease")
        self.assertEqual(result["nodes"][0]["firewall"], address)
        del node["firewall_id"], firewall["id"]
        plan["resource_changes"][0]["change"]["after_unknown"] = {"firewall_id": True}
        plan["resource_changes"][1]["change"]["after_unknown"] = {"id": True}
        self.assertEqual(runner.plan_settings(plan, "fixture-lease")["nodes"][0]["firewall"], address)

    def test_source_firewall_binding_is_a_direct_assignment(self):
        resource = 'resource "linode_instance" "node" {\n  firewall_id = linode_firewall.rehearsal[each.key].id\n}\n'
        runner.source_firewall_binding(resource)
        with self.assertRaisesRegex(ValueError, "directly assign"):
            runner.source_firewall_binding(resource.replace(".id", ".id + 1"))

    def test_identity_must_match_the_advertised_rehearsal_peer(self):
        lease = runner.Lease.__new__(runner.Lease)
        nodes = {"a": {"hostname": "rehearsal-a"}}
        peer = {"DNSName": "rehearsal-a.fixture.ts.net.", "Online": True,
                "Tags": ["tag:keycloak"], "TailscaleIPs": ["100.64.0.55"]}
        status = {"BackendState": "Running", "Self": {"Online": True}, "CurrentTailnet": {}, "Peer": {"node": peer}}
        with patch.object(runner, "command") as command:
            command.side_effect = lambda *args, **kwargs: Mock(stdout=json.dumps(status).encode())
            self.assertFalse(lease.tailnet_addresses(nodes))
            peer["Tags"] = [runner.TAILNET_TAG]
            self.assertFalse(lease.tailnet_addresses(nodes))
            status["CurrentTailnet"]["MagicDNSSuffix"] = "fixture.ts.net"
            self.assertTrue(lease.tailnet_addresses(nodes))
        self.assertEqual(nodes["a"]["ipv4"], "100.64.0.55")

    def test_disconnected_gateway_cannot_verify_absence_from_a_cached_map(self):
        lease = runner.Lease.__new__(runner.Lease)
        lease.tag = "fixture-lease"
        status = {"BackendState": "Running", "Self": {"Online": False},
                  "CurrentTailnet": {"MagicDNSSuffix": "fixture.ts.net"}, "Peer": {}}
        with patch.object(runner, "command") as command:
            command.side_effect = lambda *args, **kwargs: Mock(stdout=json.dumps(status).encode())
            with self.assertRaisesRegex(RuntimeError, "live gateway tailnet status"):
                lease.verify_tailnet_removal()
            status["Self"]["Online"] = True
            lease.verify_tailnet_removal()

    def test_ephemeral_peer_must_disappear_even_if_already_offline(self):
        lease = runner.Lease.__new__(runner.Lease)
        lease.tag = "fixture-lease"
        lease.tailnet_status = Mock(return_value=("fixture.ts.net", [{"DNSName": "fixture-lease-a.fixture.ts.net.", "Online": False}]))
        with self.assertRaisesRegex(RuntimeError, "expire"):
            lease.verify_tailnet_removal()
        lease.tailnet_status.return_value = ("fixture.ts.net", [{"DNSName": "old-lease-a.fixture.ts.net.", "Online": False}])
        lease.verify_tailnet_removal()

    def test_second_firewall_cleanup_runs_after_first_firewall_fails(self):
        lease = runner.Lease.__new__(runner.Lease)
        lease.record = {"id": "abcdef123456"}
        lease.tag = "fixture-lease"
        lease.linode_filtered = Mock(side_effect=[RuntimeError("first firewall unavailable"),
                                                  [{"id": 18, "tags": [lease.tag]}], []])
        lease.linode = Mock()
        with self.assertRaisesRegex(RuntimeError, "pending for a"):
            lease.clean_firewall()
        lease.linode.assert_called_once_with("/networking/firewalls/18", "DELETE", True)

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

    def test_linode_error_cannot_skip_public_route_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            lease = runner.Lease.__new__(runner.Lease)
            lease.root = Path(directory)
            (lease.root / "write-attempted").touch()
            lease.clean_linodes = Mock(side_effect=RuntimeError("temporary Linode error"), __name__="linodes")
            lease.clean_cloudflare = Mock(__name__="cloudflare")
            lease.clean_firewall = Mock(__name__="firewall")
            with self.assertRaisesRegex(RuntimeError, "linodes"):
                lease.clean()
            lease.clean_cloudflare.assert_called_once_with()


class ProbeTest(unittest.TestCase):
    def test_id_token_signature_is_bound_to_the_received_claims(self):
        def encoded(value):
            return base64.urlsafe_b64encode(value).decode().rstrip("=")

        def openssl(*args, data=None):
            return subprocess.run(["/usr/bin/openssl", *args], input=data, capture_output=True, check=True).stdout

        with tempfile.TemporaryDirectory() as directory:
            private = str(Path(directory) / "fixture.pem")
            openssl("genrsa", "-out", private, "2048")
            modulus = openssl("rsa", "-in", private, "-noout", "-modulus").split(b"=", 1)[1].strip()
            keys = [{"kid": "fixture", "kty": "RSA", "n": encoded(bytes.fromhex(modulus.decode())), "e": "AQAB"}]
            header = encoded(b'{"alg":"RS256","kid":"fixture"}')
            body = encoded(b'{"sub":"fixture-subject"}')
            signed = f"{header}.{body}"
            signature = encoded(openssl("dgst", "-sha256", "-sign", private, data=signed.encode()))
            self.assertEqual(oidc.claims(f"{signed}.{signature}", keys), {"sub": "fixture-subject"})
            substitute = encoded(b'{"sub":"different-subject"}')
            with self.assertRaisesRegex(oidc.CheckFailed, "signature"):
                oidc.claims(f"{header}.{substitute}.{signature}", keys)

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
