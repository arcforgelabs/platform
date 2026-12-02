#!/usr/bin/env python3
"""Offline caller proof. Only temporary fake helpers run; no provider or credential use."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

FILE = Path(__file__).resolve().parent.parent / "files/platform-reviewed-apply"
loader = importlib.machinery.SourceFileLoader("purge_caller", str(FILE))
owner = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(owner)
OK = {"c0test_backups_purge": "verified", "deleted": 5, "empty": True, "token_revoked": True}
SOURCE = types.SimpleNamespace(PATH="/usr/bin:/bin")


class Caller(unittest.TestCase):
    def test_actual_temporary_helper_and_response_validation(self):
        for body, code, valid in ((OK, 0, True), (dict(OK, deleted=True), 0, False),
                (dict(OK, empty=False), 0, False), (dict(OK, token_revoked=False), 0, False), ({}, 4, False)):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as directory:
                helper = Path(directory) / "sbin/mint-token"
                helper.parent.mkdir()
                helper.write_text("#!/usr/bin/python3\nimport sys\nassert sys.argv[1:] == ['c0test-backups-purge']\nprint(" + repr(json.dumps(body)) + ")\nsys.exit(" + str(code) + ")\n")
                helper.chmod(0o700)
                with patch.multiple(owner, TOOLS=directory, RS=SOURCE):
                    if valid:
                        self.assertEqual(owner.c0test_reset_purge(), OK)
                    else:
                        with self.assertRaises(owner.Refused):
                            owner.c0test_reset_purge()

    def test_timeout_terminates_group_and_waits_for_cleanup(self):
        for hard_kill in (False, True):
            events = []
            class Child:
                pid = 987654
                args = ["fake"]
                returncode = None
                def __enter__(self): return self
                def __exit__(self, *args): pass
                def communicate(self, timeout=None):
                    events.append(("wait", timeout))
                    if timeout == 850 or (hard_kill and timeout == 180):
                        raise subprocess.TimeoutExpired(self.args, timeout)
                    self.returncode = 4
                    return b"", b""
            with (self.subTest(hard_kill=hard_kill), patch.object(owner, "RS", SOURCE),
                  patch.object(owner.subprocess, "Popen", return_value=Child()) as launch,
                  patch.object(owner.os, "killpg", side_effect=lambda pid, sig: events.append(("signal", sig)))):
                with self.assertRaisesRegex(owner.Refused, "deadline expired"):
                    owner.c0test_reset_purge()
                self.assertTrue(launch.call_args.kwargs["start_new_session"])
            self.assertEqual(events[:3], [("wait", 850), ("signal", signal.SIGTERM), ("wait", 180)])
            if hard_kill:
                self.assertEqual(events[3:], [("signal", signal.SIGKILL), ("wait", None)])
            else:
                self.assertEqual(len(events), 3)

    def test_interrupt_keeps_cleanup_and_propagates(self):
        calls = []
        class Child:
            pid = 987654
            args = ["fake"]
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def communicate(self, timeout=None):
                calls.append(timeout)
                if timeout == 850: raise KeyboardInterrupt
                return b"", b""
        with (patch.object(owner, "RS", SOURCE),
              patch.object(owner.subprocess, "Popen", return_value=Child()),
              patch.object(owner.os, "killpg") as terminate):
            with self.assertRaises(KeyboardInterrupt): owner.c0test_reset_purge()
            terminate.assert_called_once_with(987654, signal.SIGTERM)
        self.assertEqual(calls, [850, 180])


if __name__ == "__main__": unittest.main()
