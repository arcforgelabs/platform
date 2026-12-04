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
  ws-3:
    joined: true
    jobs: [baseline, crabbox-serve]
  ws-2:
    joined: false
    jobs: [remote-desktop]
"""


class PlatformWorkstationTests(unittest.TestCase):
    def test_argv_takes_only_a_mode_a_name_a_commit_and_job_names(self):
        with mock.patch.object(pws.os, "geteuid", return_value=0):
            for argv in ([], ["check", "ws-1"], ["run", "ws-1", SHA], ["apply", "all,ws-1", SHA],
                         ["apply", "ws-1", SHA, "--become-user=x"],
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

    def test_a_job_that_needs_keys_gets_them_from_the_stack_in_a_file_never_in_argv(self):
        outputs = {"url": {"value": "https://crabbox.example"}, "shared_token": {"value": "tok-1"},
                   "access_client_id": {"value": "id.access"}, "access_client_secret": {"value": "sec-1"}}
        rs, work = self.fake_role_self()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pws.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/crabbox-coordinator"])
                self.assertEqual(kw["cwd"], os.path.join(work, SHA))
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())
            vars_file = cmd[-1][1:]
            seen["mode"] = os.stat(vars_file).st_mode & 0o777
            with open(vars_file) as f:
                seen["keys"] = json.load(f)
            seen["cmd"] = cmd
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work), mock.patch.object(pws.subprocess, "run", side_effect=run):
            self.assertEqual(pws.main(["apply", "ws-3", SHA, "crabbox-serve"]), 0)
        self.assertEqual(seen["mode"], 0o600)
        self.assertEqual(seen["keys"]["crabbox_serve_keys"], {
            "CRABBOX_COORDINATOR": "https://crabbox.example", "CRABBOX_COORDINATOR_TOKEN": "tok-1",
            "CRABBOX_ACCESS_CLIENT_ID": "id.access", "CRABBOX_ACCESS_CLIENT_SECRET": "sec-1"})
        self.assertNotIn("tok-1", " ".join(seen["cmd"]))
        self.assertFalse(os.path.exists(seen["cmd"][-1][1:]), "the vars file outlived the run")

    def test_refused_when_the_stack_has_no_key_yet(self):
        rs, work = self.fake_role_self()

        def run(cmd, **kw):
            if cmd[0] != pws.PLATFORM_TOFU:
                raise AssertionError("Ansible ran without the keys")
            return types.SimpleNamespace(returncode=0, stdout=b'{"url": {"value": null}}')

        with self.patched(rs, work), mock.patch.object(pws.subprocess, "run", side_effect=run):
            self.assertEqual(pws.main(["apply", "ws-3", SHA]), 1)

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
            # This dispatch fixture replaces hardware, never the child channel.
            require_owner_go=lambda tool, args: None,
            provider_job=lambda *a: contextlib.nullcontext(types.SimpleNamespace(run=lambda *a, **kw: pws.subprocess.run(*a, **kw))),
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref: on_main(github, repo, token, ref) or ref, unpack=unpack,
            ROLE_LOCK="gateway-role", locks=[],
        )
        rs.installed_source = lambda: types.SimpleNamespace(
            checkout=lambda sha, dest: rs.unpack(None, dest, ("fixture-" + sha,)))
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
