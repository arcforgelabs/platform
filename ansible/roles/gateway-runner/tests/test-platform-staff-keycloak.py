#!/usr/bin/env python3
"""Offline tests for platform-staff-keycloak: python3 ansible/roles/gateway-runner/tests/test-platform-staff-keycloak.py"""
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


psk = load("platform_staff_keycloak", os.path.join(FILES, "platform-staff-keycloak"))
SHA = "a" * 40
KEYS = "r2_access_key_id=id-1\nr2_secret_access_key=sec-1\n"


class PlatformStaffKeycloakTests(unittest.TestCase):
    def test_argv_takes_only_a_mode_and_a_commit(self):
        with mock.patch.object(psk.os, "geteuid", return_value=0):
            for argv in ([], ["check"], ["run", SHA], ["apply", SHA, "--tags=x"], ["-e", SHA]):
                with self.assertRaises(SystemExit, msg=argv):
                    psk.main(argv)

    def test_refused_off_main_or_without_both_backup_keys(self):
        for on_main, keys in (("behind", KEYS), ("identical", None), ("identical", "r2_access_key_id=id-1\n")):
            rs, work, env = self.fake(on_main, keys)
            with self.patched(rs, work, env), mock.patch.object(psk.subprocess, "run") as run:
                self.assertEqual(psk.main(["apply", SHA]), 1, (on_main, keys))
            run.assert_not_called()

    def test_runs_the_fixed_playbook_with_the_key_in_a_file_never_in_argv(self):
        rs, work, env = self.fake()
        seen = {}

        def run(cmd, **kw):
            path = json.loads(cmd[3])["staff_keycloak_controller_secrets"]
            seen.update(cmd=cmd, path=path, cwd=kw["cwd"], mode=os.stat(path).st_mode & 0o777)
            with open(path) as f:
                seen["secrets"] = json.load(f)
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, env), mock.patch.object(psk.subprocess, "run", side_effect=run):
            self.assertEqual(psk.main(["check", SHA]), 0)
        self.assertEqual(seen["cmd"][:3], ["ansible-playbook", "playbooks/staff-keycloak.yml", "--extra-vars"])
        self.assertEqual(seen["cmd"][4:], ["--check", "--diff"])
        self.assertEqual(seen["cwd"], os.path.join(work, SHA, "ansible"))
        self.assertEqual(seen["mode"], 0o600)
        self.assertEqual(seen["secrets"], {"r2_access_key_id": "id-1", "r2_secret_access_key": "sec-1"})
        self.assertNotIn("sec-1", " ".join(seen["cmd"]))
        self.assertFalse(os.path.exists(seen["path"]), "the secrets file outlived the run")
        self.assertIn(("staff-keycloak", False), rs.locks)
        self.assertIn(("gateway-role", True), rs.locks)

    def fake(self, on_main_status="identical", keys=KEYS):
        work = tempfile.mkdtemp()
        env = os.path.join(tempfile.mkdtemp(), "backup.env")
        if keys is not None:
            with open(env, "w") as f:
                f.write(keys)
        config = os.path.join(work, "runner.json")
        with open(config, "w") as f:
            json.dump({"repo": "arcforgelabs/platform"}, f)

        class Refused(Exception):
            pass

        def on_main(github, repo, token, sha):
            if on_main_status not in ("identical", "ahead"):
                raise Refused("not on main")

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref: on_main(github, repo, token, ref) or ref,
            unpack=lambda stream, dest, tops: os.makedirs(os.path.join(dest, "ansible"), exist_ok=True),
            ROLE_LOCK="gateway-role", locks=[],
        )
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        return rs, work, env

    @contextlib.contextmanager
    def patched(self, rs, work, env):
        with mock.patch.object(psk, "load_role_self", return_value=rs), \
                mock.patch.object(psk, "WORK", work), \
                mock.patch.object(psk, "BACKUP_ENV", env), \
                mock.patch.object(psk.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
