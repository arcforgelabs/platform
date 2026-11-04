#!/usr/bin/env python3
"""Offline CLI contract: only the installed customer root command may run."""
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name("rebuild.sh")


class RebuildTests(unittest.TestCase):
    def test_wipe_stops_before_any_command_or_output_and_nonwipe_uses_root_owner(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = pathlib.Path(scratch)
            commands = folder / "commands"
            calls = folder / "calls"
            commands.mkdir()
            sudo = commands / "sudo"
            sudo.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\nexit "$ROOT_RC"\n')
            sudo.chmod(0o755)
            for name in ("ssh", "ansible-playbook", "curl"):
                stub = commands / name
                stub.write_text('#!/bin/sh\necho forbidden-' + name + ' >> "$CALLS"\nexit 99\n')
                stub.chmod(0o755)
            env = {**os.environ, "PATH": f"{commands}:{os.environ['PATH']}",
                   "CALLS": str(calls), "ROOT_RC": "0"}
            out = folder / "held"
            held = subprocess.run(["bash", str(SCRIPT), "--out", str(out)], env=env, capture_output=True, text=True)
            self.assertEqual(held.returncode, 2, held.stderr)
            self.assertIn("wipe rebuild held", held.stderr)
            self.assertFalse(calls.exists(), "a customer/wipe/network command ran before the hold")
            self.assertFalse(out.exists(), "the held run created output")

            for rc in (0, 7):
                out = folder / f"run-{rc}"
                run = subprocess.run(["bash", str(SCRIPT), "--no-wipe", "--out", str(out)],
                                     env={**env, "ROOT_RC": str(rc)}, capture_output=True, text=True)
                self.assertEqual(run.returncode, rc, run.stderr)
                record = json.loads(next(out.glob("*.json")).read_text())
                self.assertEqual(record["playbook_exit"], rc)
                self.assertFalse(record["wipe"])
                self.assertEqual(record["host_metrics"], {})
                self.assertIsNone(record["seconds"]["tunnel_after_playbook"])
                self.assertEqual(next(out.glob("*.log")).stat().st_mode & 0o777, 0o600)
            self.assertEqual(calls.read_text().splitlines(), [
                "-n platform-customer-gateway apply c0test main",
                "-n platform-customer-gateway apply c0test main",
            ])


if __name__ == "__main__":
    unittest.main()
