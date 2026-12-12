#!/usr/bin/env python3
"""Offline tests for platform-staff-keycloak: python3 ansible/roles/gateway-runner/tests/test-platform-staff-keycloak.py"""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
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
    def test_support_port_rejects_aliases_to_the_loopback_backend(self):
        jq = shutil.which("jq") or shutil.which("jq.exe")
        self.assertIsNotNone(jq)
        jq = os.fsdecode(jq)
        helper = Path(HERE).parents[1] / "staff-keycloak/files/staff-keycloak-support-oidc-port"
        peer = "prod-staff-keycloak.tail652898.ts.net"

        def proxy(host, target):
            return {"Web": {host: {"Handlers": {"/": {"Proxy": target}}}}}

        own = proxy(peer + ":8445", "http://127.0.0.1:18445")
        own["TCP"] = {"8445": {"HTTPS": True}}
        running = {"Foreground": {"support": own}}
        aliases = [
            proxy(peer + ":443", "http://127.0.0.1:18445/staff"),
            {"Foreground": {"other": proxy(peer + ":8443", "https+insecure://localhost:018445")}},
            {"Services": {"svc:other": proxy("other:443", "18445")}},
            {"Services": {"svc:other": {"TCP": {"443": {"TCPForward": "[::1]:18445"}}}}},
            {"Services": {"svc:other": {"Tun": True}}},
            {"AllowFunnel": {peer + ":443": True}},
            {"TCP": {"8445": {"HTTPS": True}}},
        ]
        sibling = proxy(peer + ":443", "http://127.0.0.1:8080/route:18445")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "tailscale").write_text('#!/bin/sh\ncat "$SERVE_FIXTURE"\n')
            (root / "ss").write_text('#!/bin/sh\nprintf "%s" "$KERNEL_LISTENER"\n')
            for name in ("tailscale", "ss"):
                (root / name).chmod(0o700)
            script = root / "port"
            script.write_text(helper.read_text().replace("/usr/bin/tailscale", str(root / "tailscale"))
                              .replace("/usr/bin/ss", str(root / "ss")).replace("/usr/bin/jq", f'"{jq}"'))
            fixture = root / "serve.json"

            def check(mode, config, expected, kernel_listener=""):
                fixture.write_text(json.dumps(config))
                env = dict(os.environ, SERVE_FIXTURE=str(fixture), KERNEL_LISTENER=kernel_listener)
                result = subprocess.run(["bash", script, mode], env=env, capture_output=True)
                self.assertEqual(result.returncode == 0, expected, (mode, config, result.stderr))

            check("free", sibling, True)
            check("free", sibling, False, kernel_listener="busy")
            check("free", running, False)
            check("preflight", running, True)
            check("verify", running | sibling, True)
            check("verify", own, False)
            check("verify", {"Foreground": {"one": own, "two": own}}, False)
            for alias in aliases:
                with self.subTest(alias=alias):
                    check("free", alias, False)
                    check("preflight", alias, False)
                    current = running | alias
                    if "Foreground" in alias:
                        current["Foreground"] = running["Foreground"] | alias["Foreground"]
                    check("verify", current, False)

    def test_argv_takes_only_a_mode_and_a_commit(self):
        with mock.patch.object(psk.os, "geteuid", return_value=0):
            for argv in ([], ["check"], ["run", SHA], ["apply", SHA, "--tags=x"], ["-e", SHA],
                         ["fetch-sealed", SHA], ["fetch-sealed", "--out=/tmp"]):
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

    def test_fetch_sealed_takes_the_newest_copy_and_refuses_an_old_one(self):
        now = 1794484800  # 2026-11-12T12:00:00Z
        listing = ("<Key>keycloak-20261110T163000Z.dump.age</Key>"
                   "<Key>keycloak-20261111T163000Z.dump.age</Key><Key>other.txt</Key>")
        self.assertEqual(psk.newest_sealed(listing, now), ("keycloak-20261111T163000Z.dump.age", 70200))
        for bad in (listing, "<IsTruncated>true</IsTruncated>", "<Key>other.txt</Key>"):
            with self.assertRaises(ValueError, msg=bad):
                psk.newest_sealed(bad, now + 86400 if bad == listing else now)

    def test_fetch_sealed_keeps_the_key_out_of_argv_and_leaves_a_readable_sealed_file(self):
        env = os.path.join(tempfile.mkdtemp(), "r2-reader.env")
        with open(env, "w") as f:
            f.write(KEYS)
        out = os.path.join(tempfile.mkdtemp(), "out")
        name = "keycloak-20261111T163000Z.dump.age"
        calls = []

        def run(cmd, input=None, capture_output=None):
            calls.append((cmd, input))
            if "-o" in cmd:
                with open(cmd[cmd.index("-o") + 1], "wb") as f:
                    f.write(b"age-encryption.org/v1\n-> piv-p256 x\n")
                return types.SimpleNamespace(returncode=0, stdout=b"")
            return types.SimpleNamespace(returncode=0, stdout=f"<Key>{name}</Key>".encode())

        with mock.patch.object(psk, "READER_ENV", env), mock.patch.object(psk, "OUT", out), \
                mock.patch.object(psk.os, "geteuid", return_value=0), \
                mock.patch.object(psk.time, "time", return_value=1794484800), \
                mock.patch.object(psk.subprocess, "run", side_effect=run):
            self.assertEqual(psk.main(["fetch-sealed"]), 0)
        self.assertEqual(len(calls), 2)
        for cmd, conf in calls:
            self.assertNotIn("sec-1", " ".join(cmd))
            self.assertIn(b"sec-1", conf)
        self.assertEqual(os.stat(os.path.join(out, name)).st_mode & 0o777, 0o644)

    def test_fetch_sealed_refuses_without_the_reader_key(self):
        with mock.patch.object(psk, "READER_ENV", "/nonexistent/r2-reader.env"), \
                mock.patch.object(psk.os, "geteuid", return_value=0), \
                mock.patch.object(psk.subprocess, "run") as run:
            self.assertEqual(psk.main(["fetch-sealed"]), 1)
        run.assert_not_called()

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
            # This dispatch fixture replaces hardware, never the child channel.
            require_owner_go=lambda tool, args: None,
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref: on_main(github, repo, token, ref) or ref,
            unpack=lambda stream, dest, tops: os.makedirs(os.path.join(dest, "ansible"), exist_ok=True),
            ROLE_LOCK="gateway-role", locks=[],
        )
        rs.operation_requires_go = lambda *a: False
        rs.installed_source = lambda: types.SimpleNamespace(
            checkout=lambda sha, dest: rs.unpack(None, dest, ("fixture-" + sha,)))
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
