#!/usr/bin/env python3
"""Offline tests for platform-wazuh: python3 ansible/roles/gateway-runner/tests/test-platform-wazuh.py"""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
import re
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


pw = load("platform_wazuh", os.path.join(FILES, "platform-wazuh"))
SHA = "a" * 40

# The shape wazuh-passwords-tool.sh -a writes (values made up).
TOOL_OUTPUT = """\
27/10/2026 10:52:01 INFO: The password for user admin is Ab1.made-up
27/10/2026 10:52:01 INFO: The password for user kibanaserver is Cd2.made-up
27/10/2026 10:52:01 INFO: The password for user admin_backup is Ef3.made-up
27/10/2026 10:52:09 INFO: The password for Wazuh API user wazuh is Gh4.made-up
27/10/2026 10:52:09 INFO: The password for Wazuh API user wazuh-wui is Ij5.made-up
"""


class PlatformWazuhTests(unittest.TestCase):
    def test_argv_takes_only_the_fixed_steps(self):
        with mock.patch.object(pw.os, "geteuid", return_value=0):
            for argv in ([], ["passwords", SHA], ["shred", "-f"], ["manager"], ["manager", SHA[:39]],
                         ["manager", SHA, "--limit", "all"], ["shell"], ["manager", "main"]):
                with self.assertRaises(SystemExit, msg=argv):
                    pw.main(argv)

    def test_root_only(self):
        with mock.patch.object(pw.os, "geteuid", return_value=1000), \
                mock.patch.object(pw.subprocess, "run") as run:
            for argv in (["passwords"], ["shred"], ["manager", SHA]):
                with self.assertRaises(SystemExit):
                    pw.main(argv)
        run.assert_not_called()

    def test_passwords_pick_only_admin_and_wazuh_wui(self):
        shown = [l for l in TOOL_OUTPUT.splitlines() if re.search(pw.LINES, l)]
        self.assertEqual([l.split(" is ")[0].split("for ")[1] for l in shown],
                         ["user admin", "Wazuh API user wazuh-wui"])

    def test_passwords_refused_without_a_terminal(self):
        with mock.patch.object(pw.os, "geteuid", return_value=0), \
                mock.patch.object(pw.sys.stdin, "isatty", return_value=False), \
                mock.patch.object(pw.subprocess, "run") as run:
            self.assertEqual(pw.main(["passwords"]), 1)
        run.assert_not_called()

    def test_manager_refused_when_the_commit_is_not_on_main(self):
        rs, work = self.fake_role_self(on_main_status="behind")
        with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
            self.assertEqual(pw.main(["manager", SHA]), 1)
        run.assert_not_called()

    def test_manager_runs_the_fixed_playbook_on_wazuh_1_only(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work), mock.patch.object(pw.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(pw.main(["manager", SHA]), 0)
        (cmd,), kw = run.call_args
        self.assertEqual(cmd, ["ansible-playbook", "playbooks/security-monitoring.yml", "--limit", "wazuh-1"])
        self.assertEqual(kw["cwd"], os.path.join(work, SHA, "ansible"))
        self.assertEqual(kw["env"]["SOPS_AGE_KEY_FILE"], pw.SOPS_KEY)

    # Helpers

    def fake_role_self(self, on_main_status="identical"):
        work = tempfile.mkdtemp()
        config = os.path.join(work, "runner.json")
        with open(config, "w") as f:
            json.dump({"repo": "arcforgelabs/platform"}, f)

        class Refused(Exception):
            pass

        def on_main(github, repo, token, sha):
            if on_main_status not in ("identical", "ahead"):
                raise Refused("not on main")

        def unpack(stream, dest, tops):
            os.makedirs(os.path.join(dest, "ansible"), exist_ok=True)

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main, unpack=unpack,
        )
        return rs, work

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(pw, "load_role_self", return_value=rs), \
                mock.patch.object(pw, "WORK", work), \
                mock.patch.object(pw.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
