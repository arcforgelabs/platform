"""Offline design fixture, not a provider expression or enforcement engine."""
import unittest
from dataclasses import dataclass, replace

VOTERS = {f"voter-{n}" for n in range(5)}


@dataclass(frozen=True)
class Flow:
    destination: str = "voter-0"
    port: int = 8200
    protocol: str = "tcp"
    network: str = "protected"
    device: str = "device-A"
    registration: str = "registration-A"
    address: str = "192.0.2.1"


def new_connection(flow, *, selector=None, broad_precedence=100):
    """Synthetic first-match rules. No selector means both permits are disabled."""
    protected = flow.network == "protected"
    admitted = protected and selector is not None and selector(flow)
    rules = [
        (10, admitted and flow.protocol == "tcp" and flow.destination in VOTERS and flow.port == 8200, "allow"),
        (20, admitted and flow.protocol == "tcp" and flow.destination == "operator" and flow.port == 2222, "allow"),
        (30, protected, "deny"),
        (40, flow.network == "other-private" and selector is not None and selector(flow), "deny"),
        (broad_precedence, True, "allow"),
    ]
    return next(action for _, matches, action in sorted(rules) if matches)


class PolicyContract(unittest.TestCase):
    def test_disabled_permits_precede_unrelated_allow(self):
        for flow in [Flow(), Flow(destination="operator", port=2222)]:
            self.assertEqual(new_connection(flow), "deny")
        self.assertEqual(new_connection(Flow(network="sibling")), "allow")

    def test_earlier_broad_allow_shadows_protected_deny(self):
        self.assertEqual(new_connection(Flow(), broad_precedence=1), "allow")

    def test_exact_pairings_with_hypothetical_registration_match(self):
        for destination in VOTERS | {"operator", "unknown"}:
            for port in [8200, 2222]:
                for protocol in ["tcp", "udp"]:
                    flow = Flow(destination, port, protocol)
                    expected = protocol == "tcp" and ((destination in VOTERS and port == 8200)
                                                      or (destination == "operator" and port == 2222))
                    with self.subTest(flow=flow):
                        self.assertEqual(new_connection(flow, selector=lambda f: f.registration == "registration-A"),
                                         "allow" if expected else "deny")

    def test_other_private_paths_block_selected_registration_not_siblings(self):
        selected = Flow(network="other-private")
        sibling = replace(selected, registration="registration-B")
        def matches(flow):
            return flow.registration == selected.registration
        self.assertEqual(new_connection(selected, selector=matches), "deny")
        self.assertEqual(new_connection(sibling, selector=matches), "allow")

    def test_two_registrations_on_one_device(self):
        other = Flow(registration="registration-B", address="192.0.2.2")
        self.assertEqual(new_connection(other, selector=lambda f: f.device == "device-A"), "allow")
        self.assertEqual(new_connection(other, selector=lambda f: f.registration == "registration-A"), "deny")
        self.assertEqual(new_connection(other), "deny")

    def test_stale_address_rule_after_reassignment(self):
        original = Flow()
        replacement = replace(original, device="device-B", registration="registration-C")
        by_address = lambda f: f.address == original.address
        self.assertEqual(new_connection(original, selector=by_address), "allow")
        self.assertEqual(new_connection(replacement, selector=by_address), "allow")
        self.assertEqual(new_connection(replacement), "deny")


if __name__ == "__main__":
    unittest.main()
