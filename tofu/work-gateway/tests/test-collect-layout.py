#!/usr/bin/env python3
"""CLI-boundary evidence preservation and fail-closed partial collection tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LayoutEvidence(unittest.TestCase):
    def run_collector(self, missing=None, failed=None, malformed=False):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            fixture = json.loads((ROOT / "tests/fixtures/mirrored-free.json").read_text())
            if malformed:
                fixture["lsblk"] = {"blockdevices": [{"name": "--help", "type": "disk"}]}
            (path / "fixture.json").write_text(json.dumps(fixture))
            # Only these exact read-only invocations can run. Anything else fails the test.
            script = "#!" + sys.executable + "\n" + r'''
import json, pathlib, sys
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
data = json.loads(pathlib.Path(__file__).with_name("fixture.json").read_text())
allowed = {
 "lsblk": args == ["--json", "--bytes", "--paths", "--output", "NAME,TYPE,SIZE,LOG-SEC,PHY-SEC,PTTYPE,PARTTYPE,PARTUUID,START,FSTYPE,UUID,WWN,SERIAL,MOUNTPOINTS,FSSIZE,FSAVAIL"],
 "findmnt": args == ["--json", "--bytes", "--real", "--output", "TARGET,SOURCE,FSTYPE,OPTIONS,SIZE,USED,AVAIL"],
 "parted": len(args) == 7 and args[:2] == ["--machine", "--script"] and args[2] in data["parted"] and args[3:] == ["unit", "B", "print", "free"],
 "mdadm": args == ["--detail", "--export", "/dev/md0"],
}
if not allowed.get(name):
 print("UNSAFE OR UNEXPECTED INVOCATION", file=sys.stderr)
 sys.exit(97)
value = data[name] if name != "parted" else data[name][args[2]]
print(json.dumps(value) if isinstance(value, dict) else value)
'''
            for name in ("lsblk", "findmnt", "parted", "mdadm"):
                if name == missing:
                    continue
                executable = path / name
                executable.write_text(("#!" + sys.executable + "\nimport sys\nprint('permission denied', file=sys.stderr)\nsys.exit(1)\n") if name == failed else script)
                executable.chmod(0o700)
            result = subprocess.run([sys.executable, "-I", str(ROOT / "collect-layout.py")],
                                    env={**os.environ, "PATH": directory}, text=True,
                                    capture_output=True, timeout=5)
            self.assertNotIn("UNSAFE OR UNEXPECTED", result.stdout + result.stderr)
            return result.returncode, json.loads(result.stdout)

    def test_preserves_device_partition_md_boot_and_filesystem_evidence(self):
        code, report = self.run_collector()
        self.assertEqual(code, 0)
        self.assertTrue(report["collection_complete"])
        evidence = report["evidence"]
        self.assertEqual(evidence["block_devices"]["output"]["blockdevices"][0]["wwn"], "synthetic-eui-0")
        # 400GB free in root is distinct from the 315GB unallocated partition extent.
        self.assertEqual(evidence["mounts"]["output"]["filesystems"][0]["avail"], 400000000000)
        self.assertEqual(evidence["mounts"]["output"]["filesystems"][1]["target"], "/boot/efi")
        self.assertIn("644917231616B:960197107199B:315279875584B:free;", evidence["partition_table:/dev/nvme1n1"]["output"])
        self.assertIn("MD_DEVICE_nvme1n1p2_DEV=/dev/nvme1n1p2", evidence["md_detail:/dev/md0"]["output"])
        self.assertEqual(report["layout_decision"], "not_selected")

    def test_unavailable_or_denied_probe_never_reports_complete(self):
        for kwargs, status in (({"missing": "parted"}, "unavailable"), ({"failed": "parted"}, "failed")):
            with self.subTest(status=status):
                code, report = self.run_collector(**kwargs)
                self.assertEqual(code, 2)
                self.assertFalse(report["collection_complete"])
                self.assertEqual(report["evidence"]["partition_table:/dev/nvme0n1"]["status"], status)
                self.assertEqual(report["layout_decision"], "not_selected")

    def test_invalid_device_listing_is_partial_not_empty_success(self):
        code, report = self.run_collector(malformed=True)
        self.assertEqual(code, 2)
        self.assertEqual(report["evidence"]["block_devices"]["status"], "invalid_output")
        self.assertFalse(any(key.startswith("partition_table:") for key in report["evidence"]))


if __name__ == "__main__":
    unittest.main()
