#!/usr/bin/env python3
"""Offline tests for platform-workstation: python3 ansible/roles/gateway-runner/tests/test-platform-workstation.py"""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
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


pws = load("platform_workstation", os.path.join(FILES, "platform-workstation"))
SHA = "a" * 40
DEVICES = """\
devices:
  ws-1:
    joined: true
    jobs: [baseline, remote-desktop]
  ws-2:
    joined: false
    jobs: [remote-desktop]
"""


class PlatformWorkstationTests(unittest.TestCase):
    def test_argv_takes_only_a_mode_a_name_a_commit_and_job_names(self):
        with mock.patch.object(pws.os, "geteuid", return_value=0):
            for argv in ([], ["check", "ws-1"], ["run", "ws-1", SHA], ["apply", "all,ws-1", SHA],
                         ["apply", "ws-1", "main"], ["apply", "ws-1", SHA, "--become-user=x"],
                         ["check", "-e", SHA], ["apply", "ws-1", SHA, "x;y"]):
                with self.assertRaises(SystemExit, msg=argv):
                    pws.main(argv)

    def test_root_only(self):
        with mock.patch.object(pws.os, "geteuid", return_value=1000), \
                mock.patch.object(pws.subprocess, "run") as run:
            with self.assertRaises(SystemExit):
                pws.main(["apply", "ws-1", SHA])
        run.assert_not_called()

    def test_refused_off_main_unjoined_or_a_job_the_device_lacks(self):
        for argv, on_main in ((["apply", "ws-1", SHA], "behind"),
                              (["apply", "ws-2", SHA], "identical"),
                              (["apply", "nope", SHA], "identical"),
                              (["apply", "ws-1", SHA, "backup"], "identical")):
            rs, work = self.fake_role_self(on_main)
            with self.patched(rs, work), mock.patch.object(pws.subprocess, "run") as run:
                self.assertEqual(pws.main(argv), 1, argv)
            run.assert_not_called()

    def test_runs_the_fixed_playbook_on_one_device_with_only_the_named_jobs(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work), mock.patch.object(pws.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(pws.main(["check", "ws-1", SHA, "remote-desktop"]), 0)
            (cmd,), kw = run.call_args
            self.assertEqual(cmd, ["ansible-playbook", "playbooks/workstation.yml", "--limit", "ws-1",
                                   "--check", "--diff", "--extra-vars", '{"workstation_jobs": ["remote-desktop"]}'])
            self.assertEqual(kw["cwd"], os.path.join(work, SHA, "ansible"))
            self.assertEqual(pws.main(["apply", "ws-1", SHA]), 0)
            (cmd,), _ = run.call_args
            self.assertEqual(cmd, ["ansible-playbook", "playbooks/workstation.yml", "--limit", "ws-1"])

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
            os.makedirs(os.path.join(dest, "tofu", "tailscale"), exist_ok=True)
            with open(os.path.join(dest, "tofu", "tailscale", "devices.yaml"), "w") as f:
                f.write(DEVICES)

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main, unpack=unpack,
            ROLE_LOCK="gateway-role", locks=[],
        )
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        return rs, work

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(pws, "load_role_self", return_value=rs), \
                mock.patch.object(pws, "WORK", work), \
                mock.patch.object(pws.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
