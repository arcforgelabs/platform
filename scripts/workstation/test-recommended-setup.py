#!/usr/bin/env python3
"""Tests for the recommended workstation standard and its check (platform#201).

    python3 -I scripts/workstation/test-recommended-setup.py
"""
import datetime
import importlib.util
import json
import os
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = HERE / "testdata"
CHECK = HERE / "setup-check.py"
STANDARD = yaml.safe_load((ROOT / "workstations/recommended-setup.yaml").read_text())

spec = importlib.util.spec_from_file_location("setup_check", CHECK)
gc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gc)
DEVICES = gc.load_devices()


def results(fixture, today="2026-10-26", device=None):
    audit = json.loads((DATA / fixture).read_text())
    rows = gc.check(audit, device or audit["hostname"], STANDARD, DEVICES, datetime.date.fromisoformat(today))
    return {r["control"]: r["result"] for r in rows}


class RecommendedSetupFileTests(unittest.TestCase):
    def test_controls_are_well_formed(self) -> None:
        ids = [c["id"] for c in STANDARD["controls"]]
        self.assertEqual(len(ids), len(set(ids)), "duplicate control id")
        ops = {"equals", "empty", "at_least", "includes", "excludes", "equals_device", "within_device"}
        for c in STANDARD["controls"]:
            self.assertIn(c["level"], ("must", "should"), c["id"])
            self.assertLessEqual(set(c["os"]), {"linux", "windows"}, c["id"])
            self.assertEqual(len(c["expect"]), 1, c["id"])
            self.assertIn(next(iter(c["expect"])), ops, c["id"])
            self.assertTrue(c["why"].strip() and c["owner"].strip(), c["id"])

    def test_device_fields_have_the_right_shape(self) -> None:
        # Each exception names a recommended setup control and has a reason, an owner
        # and an end date, so it cannot stay forever.
        controls = {c["id"] for c in STANDARD["controls"]}
        tailnet = yaml.safe_load((ROOT / "tofu/tailscale/devices.yaml").read_text())["devices"]
        for name, d in DEVICES.items():
            self.assertIn(d["os"], ("linux", "windows"), name)
            self.assertIn(d["apply"], ("push", "local"), name)
            # A pushed device is in the tailnet file; a local one has its own jobs.
            self.assertTrue(name in tailnet if d["apply"] == "push" else bool(d.get("jobs")), name)
            self.assertIsInstance(d.get("allowed_listeners", []), list, name)
            for e in d.get("exceptions") or []:
                self.assertIn(e["control"], controls, name)
                self.assertTrue(e["reason"].strip() and e["owner"].strip(), name)
                self.assertIsInstance(e["until"], datetime.date, f"{name}: until must be a date (YYYY-MM-DD)")

    def test_latest_ubuntu_matches_the_os_control(self) -> None:
        os_latest = next(c for c in STANDARD["controls"] if c["id"] == "os-latest")
        self.assertEqual(os_latest["expect"]["at_least"], STANDARD["latest_ubuntu"])

    def test_the_audit_reads_every_linux_fact(self) -> None:
        # Each fact a Linux control needs is a key the audit writes.
        source = (HERE / "audit-linux").read_text()
        for c in STANDARD["controls"]:
            if "linux" in c["os"]:
                self.assertIn(f'"{c["fact"]}":', source, c["id"])

    def test_the_windows_audit_reads_every_windows_fact(self) -> None:
        source = (HERE / "audit-windows.ps1").read_text()
        for c in STANDARD["controls"]:
            if "windows" in c["os"] and c["fact"] != "hostname":
                self.assertRegex(source, rf"\b{c['fact']}\s*=", c["id"])


class CheckTests(unittest.TestCase):
    def test_a_recommended_setup_laptop_passes_every_control(self) -> None:
        r = results("laptop-recommended-setup.json")
        self.assertEqual({k for k, v in r.items() if v != "PASS"}, set())

    def test_workstation_01_today_shows_its_gaps(self) -> None:
        r = results("workstation-01-today.json")
        for control in ("disk-encryption", "disk-unlock", "os-latest", "secure-boot"):
            self.assertEqual(r[control], "EXCEPTION", control)
        for control in ("backup", "security-agent", "toolchain"):
            self.assertEqual(r[control], "FAIL", control)
        self.assertEqual(r["ssh-one-door"], "UNKNOWN")      # not read without root
        self.assertEqual(r["listeners"], "FAIL")           # tcp/8096 is not allowed
        self.assertEqual(r["ssh-no-passwords"], "PASS")

    def test_a_recovery_key_fails_the_standard(self) -> None:
        # Samuel's rule (26 Oct 2026): no code that bypasses the YubiKeys.
        audit = json.loads((DATA / "laptop-recommended-setup.json").read_text())
        audit["luks_unlock"] = ["fido2", "recovery", "tpm2"]
        rows = {r["control"]: r["result"] for r in gc.check(audit, "samuel-laptop", STANDARD, DEVICES, datetime.date(2026, 10, 26))}
        self.assertEqual(rows["disk-no-recovery-code"], "FAIL")
        self.assertEqual(rows["disk-unlock"], "PASS")

    def test_an_exception_stops_covering_after_its_date(self) -> None:
        r = results("workstation-01-today.json", today="2027-01-01")
        self.assertEqual(r["disk-encryption"], "FAIL")

    def test_windows_skips_linux_only_controls(self) -> None:
        r = results("xforge-windows-today.json")
        self.assertEqual(r["disk-unlock"], "N/A")
        self.assertEqual(r["disk-encryption"], "EXCEPTION")
        self.assertEqual(r["tpm"], "UNKNOWN")
        self.assertEqual(r["tailscale"], "FAIL")           # untagged until devices.tf applies

    def test_exit_code_fails_on_a_must_control(self) -> None:
        ok = subprocess.run([sys.executable, "-I", str(CHECK), str(DATA / "laptop-recommended-setup.json"), "--today", "2026-10-26"], capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = subprocess.run([sys.executable, "-I", str(CHECK), str(DATA / "workstation-01-today.json"), "--today", "2026-10-26"], capture_output=True, text=True)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("FAIL      must   backup", bad.stdout)

    def test_an_unknown_device_is_refused(self) -> None:
        r = subprocess.run([sys.executable, "-I", str(CHECK), "--device", "nope", str(DATA / "laptop-recommended-setup.json")], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not in workstations/devices.yaml", r.stderr)


class AutoinstallTests(unittest.TestCase):
    def render(self, device):
        out = Path(tempfile.mkdtemp()) / "cidata"
        env = {**os.environ, "MAKE_AUTOINSTALL_TEST": "1"}
        r = subprocess.run([sys.executable, "-I", str(HERE / "make-autoinstall"), device, str(out)], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(oct((out / "user-data").stat().st_mode & 0o777), "0o600")
        return yaml.safe_load((out / "user-data").read_text())["autoinstall"]

    def test_each_linux_device_renders_an_encrypted_install(self) -> None:
        for name, d in DEVICES.items():
            if d["os"] != "linux":
                continue
            doc = self.render(name)
            self.assertEqual(doc["identity"]["hostname"], name)
            self.assertEqual(doc["storage"]["layout"]["name"], "lvm")
            self.assertTrue(doc["storage"]["layout"]["password"])  # LUKS on
            self.assertFalse(doc["ssh"]["allow-pw"])
            self.assertIn("fido2-tools", doc["packages"])

    def test_the_install_matches_the_subiquity_schema(self) -> None:
        # CI downloads the schema at a pinned subiquity commit (ci.yml, checks-workstation lane).
        path = os.environ.get("SUBIQUITY_SCHEMA")
        if not path:
            self.skipTest("SUBIQUITY_SCHEMA not set")
        import jsonschema
        schema = json.loads(Path(path).read_text())
        for name, d in DEVICES.items():
            if d["os"] == "linux":
                jsonschema.validate(self.render(name), schema)

    def test_it_refuses_to_write_into_the_repository(self) -> None:
        r = subprocess.run([sys.executable, "-I", str(HERE / "make-autoinstall"), "samuel-laptop", str(ROOT / "out")],
                           env={**os.environ, "MAKE_AUTOINSTALL_TEST": "1"}, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((ROOT / "out").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
