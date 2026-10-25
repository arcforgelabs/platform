#!/usr/bin/env python3
"""Policy expectations for the guarded Tailscale ACL (design §4).

    python3 scripts/tailscale/test-policy-expectations.py [path/to/policy.hujson]

When the path is omitted, tries tofu/tailscale/policy.hujson then exits 0
with a skip message if the stack is not landed yet. CI can call this once
the reconciled policy exists on the branch.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "tofu" / "tailscale" / "policy.hujson"


def load_policy(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"^\s*//.*$", "", text, flags=re.M)
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    return json.loads(text)


def grants_matching(policy: dict, *, src_has: str | None = None, dst_has: str | None = None):
    for g in policy.get("grants", []):
        src = g.get("src") or []
        dst = g.get("dst") or []
        if src_has and src_has not in src:
            continue
        if dst_has and dst_has not in dst:
            continue
        yield g


def tests_for(policy: dict, src: str):
    return [t for t in policy.get("tests", []) if t.get("src") == src]


class PolicyExpectationTests(unittest.TestCase):
    path: Path

    @classmethod
    def setUpClass(cls) -> None:
        if not cls.path.is_file():
            raise unittest.SkipTest(f"policy not landed yet: {cls.path}")
        cls.p = load_policy(cls.path)

    def test_haven_ssh_2222_in_huJSON_tests(self) -> None:
        # Operators (or equivalent) must accept openclaw-gateway:2222 once #130 lands.
        found = False
        for t in self.p.get("tests", []):
            accept = t.get("accept") or []
            if any("openclaw-gateway:2222" in a or a.endswith(":2222") and "openclaw" in a for a in accept):
                found = True
                break
            # Also accept gateway:2222 style if Haven uses tag:gateway live — flag in reconcile.
            if t.get("src") in ("group:operators", "tag:operator-workstation", "tag:workstation"):
                if any(a == "tag:openclaw-gateway:2222" for a in accept):
                    found = True
        # Soft until reconcile: require either grant or test mentioning openclaw-gateway:2222
        grant_ips = []
        for g in grants_matching(self.p, dst_has="tag:openclaw-gateway"):
            grant_ips.extend(g.get("ip") or [])
        self.assertTrue(
            found or "tcp:2222" in grant_ips,
            "expected Haven/openclaw-gateway tcp:2222 grant and/or HuJSON test",
        )

    def test_model_ports_11434_11436(self) -> None:
        ips = []
        for g in grants_matching(self.p, src_has="tag:gateway", dst_has="tag:workstation"):
            ips.extend(g.get("ip") or [])
        self.assertTrue(
            "tcp:11434" in ips and "tcp:11436" in ips,
            "gateway → workstation must grant tcp:11434 and tcp:11436 (live Haven/model path)",
        )

    def test_cross_customer_deny(self) -> None:
        customer_tests = tests_for(self.p, "tag:customer")
        self.assertTrue(customer_tests, "need HuJSON tests with src tag:customer")
        deny = []
        for t in customer_tests:
            deny.extend(t.get("deny") or [])
        self.assertTrue(
            any("tag:customer:" in d for d in deny),
            "customer must be denied reaching other customer ports",
        )

    def test_operator_agent_denied_admin_ports_when_closed(self) -> None:
        agent_tests = tests_for(self.p, "tag:operator-agent")
        self.assertTrue(agent_tests, "need HuJSON tests with src tag:operator-agent")
        deny = []
        for t in agent_tests:
            deny.extend(t.get("deny") or [])
        for port in ("tag:gateway:2222", "tag:monitoring:22", "tag:database:5432"):
            self.assertIn(port, deny, f"operator-agent must deny {port} when rotation window closed")


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    PolicyExpectationTests.path = path
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PolicyExpectationTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    # Skipped-all (stack not landed) is success for this stacked PR.
    if result.testsRun == 0 or (result.skipped and not result.failures and not result.errors):
        if not path.is_file():
            print(f"SKIP: {path} missing — land reconciled tofu/tailscale then re-run", file=sys.stderr)
            return 0
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
