#!/usr/bin/env python3
"""Checks on policy.hujson that Tailscale's own "tests" cannot express.

    python3 tofu/tailscale/test-policy.py

Moved from arcforgelabs/infrastructure scripts/test-operator-agent-rotation.py
(platform#18). The `static` job in .github/workflows/plan.yml runs it on every
pull request.
"""
import json
import re
import unittest
from pathlib import Path

POLICY = Path(__file__).resolve().parent / "policy.hujson"


def policy() -> dict:
    text = POLICY.read_text()
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


class PolicyTests(unittest.TestCase):
    def test_policy_parses_and_scopes_the_operator_agent(self) -> None:
        p = policy()
        self.assertIn("tag:operator-agent", p["tagOwners"])
        # Between rotation windows the agent has no grant and no SSH rule; a
        # window opens exactly the gateway dispatcher port, in check mode
        # (infrastructure docs/security/operator-agent-environment.md).
        agent_grants = [g for g in p["grants"] if "tag:operator-agent" in g["src"]]
        agent_ssh = [r for r in p["ssh"] if "tag:operator-agent" in r["dst"]]
        self.assertIn(agent_grants, ([], [{"src": ["tag:operator-agent"], "dst": ["tag:gateway"], "ip": ["tcp:2222"]}]))
        self.assertEqual(bool(agent_grants), bool(agent_ssh))
        self.assertTrue(all(r["action"] == "check" and r.get("checkPeriod") == "12h" for r in agent_ssh))


if __name__ == "__main__":
    unittest.main(verbosity=2)
