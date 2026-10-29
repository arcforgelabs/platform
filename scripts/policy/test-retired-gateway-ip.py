#!/usr/bin/env python3
"""The destroyed prod-forge-gateway public IPv4 must not return (platform#445).

Linode 95292482's public IPv4 now belongs to someone else. Code that still
names it trusts a stranger. The rebuilt gateway's public egress in code is
194.195.127.214 (tofu/oce-canary operator_ip_ranges).

    python3 -I scripts/policy/test-retired-gateway-ip.py

The forbidden address is built from octets so this file itself is not a hit.
"""
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
# Destroyed Linode 95292482 public IPv4 (arcforgelabs/platform#445).
RETIRED_GATEWAY_IPV4 = ".".join(("172", "105", "161", "15"))
SKIP_DIRS = {".git", ".terraform", "__pycache__", "node_modules"}


def hits_in(root: Path) -> list[str]:
    found = []
    for path in root.rglob("*"):
        if not path.is_file() or any(p in SKIP_DIRS for p in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if RETIRED_GATEWAY_IPV4 in text:
            found.append(str(path.relative_to(root)))
    return sorted(found)


class RetiredGatewayIpTests(unittest.TestCase):
    def test_repo_does_not_name_the_retired_gateway_ipv4(self) -> None:
        self.assertEqual(
            hits_in(REPO),
            [],
            "retired prod-forge-gateway IPv4 must not appear after the gateway swap",
        )

    def test_check_fails_when_the_retired_address_returns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "allowlist.md").write_text(
                f"--allow-ip {RETIRED_GATEWAY_IPV4}/32\n", encoding="utf-8"
            )
            self.assertEqual(hits_in(root), ["allowlist.md"])


if __name__ == "__main__":
    unittest.main()
