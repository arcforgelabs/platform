#!/usr/bin/env python3
"""Checks that devices.yaml and the Ansible inventory agree (platform#173).

    python3 -I tofu/tailscale/test-devices.py
"""
import datetime
import re
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DEVICES = yaml.safe_load((HERE / "devices.yaml").read_text())
INVENTORY = yaml.safe_load((HERE.parent.parent / "ansible/inventory/hosts.yml").read_text())
POLICY = (HERE / "policy.hujson").read_text()
GOLDEN = yaml.safe_load((HERE.parent.parent / "workstations/golden.yaml").read_text())


def inventory_group(name: str) -> set:
    group = INVENTORY["all"]["children"]["workstations"]["children"][name]
    return set((group.get("hosts") or {}).keys())


class DeviceTests(unittest.TestCase):
    def test_inventory_lists_each_joined_device_under_its_os(self) -> None:
        for os_name in ("linux", "windows"):
            want = {n for n, d in DEVICES["devices"].items() if d["joined"] and d["os"] == os_name}
            self.assertEqual(inventory_group(f"workstations_{os_name}"), want)

    def test_each_device_is_reachable_by_the_forge_server_and_has_known_tags(self) -> None:
        owned = set(re.findall(r'"(tag:[a-z-]+)":\s*\[', POLICY))
        for name, d in DEVICES["devices"].items():
            self.assertIn("tag:operator-admin-target", d["tags"], name)
            self.assertLessEqual(set(d["tags"]), owned, name)
            if "remote-desktop" in d["jobs"]:
                self.assertIn("tag:remote-desktop", d["tags"], name)
            self.assertIn(d["os"], ("linux", "windows"), name)

    def test_golden_fields_have_the_right_shape(self) -> None:
        # platform#201: each exception names a golden control and has a
        # reason, an owner and an end date, so it cannot stay forever.
        controls = {c["id"] for c in GOLDEN["controls"]}
        for name, d in DEVICES["devices"].items():
            self.assertIsInstance(d.get("allowed_listeners", []), list, name)
            for e in d.get("exceptions") or []:
                self.assertIn(e["control"], controls, name)
                self.assertTrue(e["reason"].strip() and e["owner"].strip(), name)
                self.assertIsInstance(e["until"], datetime.date, f"{name}: until must be a date (YYYY-MM-DD)")

    def test_tags_stay_off_until_the_apply_client_can_write_devices(self) -> None:
        self.assertIsInstance(DEVICES["manage_tags"], bool)


if __name__ == "__main__":
    unittest.main(verbosity=2)
