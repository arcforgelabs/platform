#!/usr/bin/env python3
"""Offline tests for the customer backup start: python3 -I ansible/roles/openclaw-gateway/tests/test-backup-arm.py

A fake `openclaw` stands in for the stock CLI and records each call. The real
CLI proof (store SecretRef, write-only entry, wrong-key on a rebuild) runs on
the pinned release in test-recommended-setup.sh.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("backup_arm", os.path.join(HERE, "..", "files", "backup-arm.py"))
ba = importlib.util.module_from_spec(importlib.util.spec_from_loader("backup_arm", loader))
loader.exec_module(ba)

NAME = "OPENCLAW_STORAGE_PASSPHRASE"
FAKE = textwrap.dedent("""\
    import json, os, sys
    work = os.environ["FAKE_WORK"]; a = sys.argv[1:]
    with open(work + "/calls", "a") as f: f.write(" ".join(a) + "\\n")
    if a[:3] == ["secrets", "store", "list"]:
        with open(work + "/store") as f: print(f.read())
        sys.exit(0)
    fail = os.environ.get("FAKE_FAIL", "")
    if " ".join(a[:2]) == fail:
        print(os.environ.get("FAKE_MESSAGE", "")); sys.exit(1)
    sys.exit(0)
""")


class BackupArmTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.fake = os.path.join(self.work, "openclaw.py")
        Path(self.fake).write_text(FAKE)
        self.marker = os.path.join(self.work, "marker")
        os.environ["FAKE_WORK"] = self.work
        os.environ.pop("FAKE_FAIL", None)
        self.store([])

    def store(self, entries):
        Path(self.work, "store").write_text(json.dumps(entries))

    def arm(self):
        return ba.arm([sys.executable, "-I", self.fake], NAME, self.marker, ["--to", "offsite", "--every", "6h"])

    def calls(self):
        path = os.path.join(self.work, "calls")
        return Path(path).read_text().splitlines() if os.path.exists(path) else []

    def test_waits_with_no_entry_and_touches_no_storage(self):
        self.store([{"name": "OTHER", "kind": "secret"}, {"name": NAME, "kind": "env"}])
        self.assertEqual(self.arm(), {"result": "waiting", "reason": "no-passphrase"})
        self.assertEqual(self.calls(), ["secrets store list --json"])
        self.assertFalse(os.path.exists(self.marker))

    def test_starts_once_when_the_protected_entry_is_there(self):
        self.store([{"name": NAME, "kind": "secret"}])
        self.assertEqual(self.arm(), {"result": "on", "changed": True})
        self.assertEqual(self.calls(), ["secrets store list --json", "storage init offsite",
                                        "storage test offsite", "backup enable --to offsite --every 6h"])
        self.assertTrue(os.path.exists(self.marker))
        self.assertEqual(self.arm(), {"result": "on"})
        self.assertEqual(len(self.calls()), 4)

    def test_wrong_passphrase_on_a_rebuild_fails_and_enables_nothing(self):
        self.store([{"name": NAME, "kind": "secret"}])
        os.environ.update(FAKE_FAIL="storage init", FAKE_MESSAGE='Wrong encryption passphrase for storage location "offsite".')
        self.assertEqual(self.arm(), {"result": "failed", "reason": "wrong-key"})
        self.assertNotIn("backup enable --to offsite --every 6h", self.calls())
        self.assertFalse(os.path.exists(self.marker))

    def test_failed_test_enables_nothing(self):
        self.store([{"name": NAME, "kind": "secret"}])
        os.environ.update(FAKE_FAIL="storage test")
        self.assertEqual(self.arm(), {"result": "failed", "reason": "storage-test"})
        self.assertFalse(os.path.exists(self.marker))


if __name__ == "__main__":
    unittest.main()
