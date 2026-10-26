#!/usr/bin/env python3
"""Checks on policy.hujson that Tailscale's own "tests" cannot express.

    python3 tofu/tailscale/test-policy.py

Moved from arcforgelabs/infrastructure scripts/test-operator-agent-rotation.py
(platform#18). The `static` job in .github/workflows/plan.yml runs it on every
pull request.
"""
import datetime
import json
import re
import unittest
from pathlib import Path

POLICY = Path(__file__).resolve().parent / "policy.hujson"
REPO = POLICY.parents[2]
EXCEPTIONS = REPO / "docs" / "ssh-exceptions.md"
# A line that turns on Tailscale SSH: `tailscale up/set ... --ssh`, not
# `--ssh=false` and not a comment.
TAILSCALE_SSH = re.compile(r"(?<![\w-])--ssh(?!=false)(?![\w-])")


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

    def test_keycloak_box_reaches_nothing(self) -> None:
        p = policy()
        # The sign-in box holds every customer login: its only grant out is
        # its Wazuh agent to the Wazuh manager (1514, PR #189), and only
        # operators and the gateway reach it, on the admin console (443) and
        # SSH (2222).
        out = [g for g in p["grants"] if "tag:keycloak" in g["src"]]
        self.assertTrue(all(g["dst"] == ["tag:wazuh"] and g["ip"] == ["tcp:1514"] for g in out))
        into = [g for g in p["grants"] if "tag:keycloak" in g["dst"]]
        self.assertEqual(len(into), 1)
        self.assertEqual(set(into[0]["src"]), {"group:operators", "tag:operator-workstation", "tag:gateway"})
        self.assertEqual(into[0]["ip"], ["tcp:443", "tcp:2222"])


def ssh_exceptions() -> list[dict]:
    """Rows of the Exceptions table in docs/ssh-exceptions.md."""
    rows = []
    text = EXCEPTIONS.read_text().split("## Exceptions", 1)[1]
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or cells[0] in ("Where", "") or set(cells[0]) <= set("-"):
            continue
        rows.append({"where": cells[0].strip("`"), "ends": cells[3]})
    return rows


class OneSshDoorTests(unittest.TestCase):
    """One SSH door per box (Samuel, 26 Oct 2026, platform#194)."""

    def test_every_exception_has_a_date_that_has_not_passed(self) -> None:
        today = datetime.date.today()
        for row in ssh_exceptions():
            ends = datetime.date.fromisoformat(row["ends"])
            self.assertGreaterEqual(ends, today, f"SSH exception {row['where']} ended on {ends}")

    def test_every_tailscale_ssh_rule_is_an_exception(self) -> None:
        listed = {row["where"] for row in ssh_exceptions()}
        for rule in policy()["ssh"]:
            for dst in rule["dst"]:
                self.assertIn(dst, listed, f"ssh rule to {dst} has no row in docs/ssh-exceptions.md")

    def test_no_code_turns_on_tailscale_ssh_outside_an_exception(self) -> None:
        listed = {row["where"] for row in ssh_exceptions()}
        found = []
        for top in ("tofu", "ansible"):
            for path in (REPO / top).rglob("*"):
                if path.suffix not in (".tftpl", ".yaml", ".yml", ".sh", ".j2", ".tf"):
                    continue
                for line in path.read_text(errors="replace").splitlines():
                    code = line.split("#", 1)[0]
                    if TAILSCALE_SSH.search(code):
                        found.append(str(path.relative_to(REPO)))
        for f in found:
            self.assertTrue(any(f.startswith(w.rstrip("/") + "/") for w in listed), f"{f} turns on Tailscale SSH and is not in docs/ssh-exceptions.md")


if __name__ == "__main__":
    unittest.main(verbosity=2)
