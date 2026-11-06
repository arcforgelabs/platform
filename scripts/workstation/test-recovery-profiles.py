#!/usr/bin/env python3
"""Recovery safety contracts at the real make-autoinstall CLI (platform#699)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEVICE = "workstation-01-x-forge"


class RecoveryProfilesTests(unittest.TestCase):
    def run_generator(self, *args, root=ROOT):
        return subprocess.run([sys.executable, "-I", str(root / "scripts/workstation/make-autoinstall"),
                               DEVICE, *map(str, args)], capture_output=True, text=True,
                              env={**os.environ, "MAKE_AUTOINSTALL_TEST": "1"})

    def test_media_selects_exact_root_and_requires_physical_storage_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cidata"
            result = self.run_generator(out)
            self.assertEqual(result.returncode, 0, result.stderr)
            ai = yaml.safe_load((out / "user-data").read_text())["autoinstall"]
            self.assertEqual(ai["storage"]["layout"]["match"], {"serial": "S6Z2NJ0TA15355W"})
            self.assertIn("storage", ai["interactive-sections"])

    def test_linux_profiles_preserve_other_disks_and_full_rebuild_is_unsupported(self):
        for profile, windows_required in (("linux-beside-windows", True), ("linux-only", False)):
            with self.subTest(profile=profile):
                result = self.run_generator("--profile", profile, "--plan")
                self.assertEqual(result.returncode, 0, result.stderr)
                plan = json.loads(result.stdout)
                self.assertEqual(plan["scope"]["write_disks"], [{"serial": "S6Z2NJ0TA15355W"}])
                self.assertTrue(plan["scope"]["preserve_all_other_disks"])
                self.assertEqual(set(plan["scope"]["protected_disks"]),
                                 {"7VS011NT", "7VS00YNT", "7VS0106S", "S4CYNF0M415057W"})
                self.assertEqual(plan["scope"]["restore_paths"], ["/home/samuelrodda"])
                self.assertEqual(plan["scope"]["shared_data_writes"], False)
                self.assertEqual(plan["scope"]["windows_efi_writes"], False)
                self.assertEqual(plan["baremetal_windows_required"], windows_required)
                self.assertEqual(plan["approval"], "reviewed-physical-approval-required")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "must-not-exist"
            result = self.run_generator(out, "--profile", "full-windows-linux")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Windows unattended provisioning is not implemented", result.stderr)
            self.assertFalse(out.exists())

    def test_unsafe_root_selectors_fail_before_output_or_secret_prompts(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "repo"
            for directory in ("scripts/workstation", "workstations"):
                shutil.copytree(ROOT / directory, fixture / directory)
            devices_path = fixture / "workstations/devices.yaml"
            devices = yaml.safe_load(devices_path.read_text())
            for selector in ({"model": "Samsung SSD 990 PRO*"}, {"path": "/dev/nvme1n1"},
                             {"serial": "S6Z2*"}, {"size": "largest"},
                             {"serial": "7VS011NT"},
                             {"serial": "S6Z2NJ0TA15355W", "path": "/dev/nvme1n1"}):
                with self.subTest(selector=selector):
                    devices["workstations"][DEVICE]["install"]["disk"] = selector
                    devices_path.write_text(yaml.safe_dump(devices))
                    out = Path(tmp) / "must-not-exist"
                    result = self.run_generator(out, root=fixture)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("exact unprotected disk serial", result.stderr)
                    self.assertFalse(out.exists())

    def test_generated_early_command_blocks_every_other_writable_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            out = tmp / "cidata"
            result = self.run_generator(out)
            self.assertEqual(result.returncode, 0, result.stderr)
            ai = yaml.safe_load((out / "user-data").read_text())["autoinstall"]
            command = ai["early-commands"][0]
            self.assertEqual(command[-1], "/autoinstall.yaml")
            # Subiquity extracts the unwrapped mapping from NoCloud user-data.
            installer_config = tmp / "autoinstall.yaml"
            installer_config.write_text(yaml.safe_dump(ai))
            command[-1] = str(installer_config)
            # Fixture only replaces the read-only lsblk probe, not its decision.
            inventory = tmp / "inventory.json"
            probe = tmp / "lsblk"
            probe.write_text(f'#!/bin/sh\ncat "{inventory}"\n')
            probe.chmod(0o700)
            udev = tmp / "udevadm"
            udev.write_text("#!/bin/sh\nprintf 'ID_SERIAL_SHORT=S6Z2NJ0TA15355W\n"
                            "ID_SERIAL=Samsung_SSD_990_PRO_2TB_S6Z2NJ0TA15355W\n'\n")
            udev.chmod(0o700)
            root = {"type": "disk", "ro": False, "serial": "S6Z2NJ0TA15355W", "path": "/dev/synthetic"}
            media = {"type": "disk", "ro": True, "serial": "READONLY-CIDATA"}
            for devices, expected, diagnostic in (
                ([root, media], 0, ""),
                ([root, media, {"type": "disk", "ro": False, "serial": "7VS011NT"}], 1, "disconnect"),
                ([root, {"type": "disk", "ro": False, "serial": "UNKNOWN-USB"}], 1, "disconnect"),
                ([root, {"type": "disk", "serial": "UNKNOWN-RO-STATE"}], 1, "disconnect"),
                ([media], 1, "exactly one"),
                ([root, root], 1, "exactly one"),
                ([{**root, "ro": True}, media], 1, "exactly one"),
            ):
                with self.subTest(devices=devices):
                    inventory.write_text(json.dumps({"blockdevices": devices}))
                    check = subprocess.run(command, capture_output=True, text=True,
                                           env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"})
                    self.assertEqual(check.returncode, expected, check.stderr)
                    self.assertIn(diagnostic, check.stderr)
                    if expected == 0:
                        rendered = yaml.safe_load(installer_config.read_text())
                        self.assertEqual(rendered["storage"]["layout"]["match"],
                                         {"serial": "Samsung_SSD_990_PRO_2TB_S6Z2NJ0TA15355W"})
            inventory.write_text(json.dumps({"blockdevices": [root, media]}))
            # Preserve direct wrapped input as well as the normal extracted input.
            installer_config.write_text(yaml.safe_dump({"autoinstall": ai}))
            wrapped = subprocess.run(command, capture_output=True, text=True,
                                     env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"})
            self.assertEqual(wrapped.returncode, 0, wrapped.stderr)
            self.assertIn("autoinstall", yaml.safe_load(installer_config.read_text()))
            for properties in ("ID_SERIAL_SHORT=WRONG\nID_SERIAL=anything\n",
                               "ID_SERIAL_SHORT=S6Z2NJ0TA15355W\nID_SERIAL=Samsung_*\n", ""):
                with self.subTest(properties=properties):
                    udev.write_text(f"#!/bin/sh\nprintf '%s' '{properties}'\n")
                    before = installer_config.read_text()
                    check = subprocess.run(command, capture_output=True, text=True,
                                           env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"})
                    self.assertNotEqual(check.returncode, 0)
                    self.assertIn("exact udev serial identity", check.stderr)
                    self.assertEqual(installer_config.read_text(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
