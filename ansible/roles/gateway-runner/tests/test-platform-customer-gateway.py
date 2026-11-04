#!/usr/bin/env python3
"""Offline tests for platform-customer-gateway: python3 ansible/roles/gateway-runner/tests/test-platform-customer-gateway.py"""
import contextlib
import importlib.machinery
import importlib.util
import io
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


pcg = load("platform_customer_gateway", os.path.join(FILES, "platform-customer-gateway"))
SHA = "a" * 40
OUTPUTS = {"host_secrets": {"value": {"c0test": {"tunnel_token": "tun-1"}}}}


class PlatformCustomerGatewayTests(unittest.TestCase):
    def test_argv_takes_only_a_mode_a_client_id_and_a_commit(self):
        with mock.patch.object(pcg.os, "geteuid", return_value=0):
            for argv in ([], ["check", "c0test"], ["run", "c0test", SHA], ["model-login", "c0test"], ["apply", "acme", SHA],
                         ["apply", "c0test", "HEAD"], ["apply", "c0test", SHA, "--tags=x"],
                         ["check", "-e", SHA], ["apply", "../c0te", SHA], ["apply", "cother", SHA]):
                with self.assertRaises(SystemExit, msg=argv):
                    pcg.main(argv)

    def test_root_only(self):
        with mock.patch.object(pcg.os, "geteuid", return_value=1000), \
                mock.patch.object(pcg.subprocess, "run") as run:
            with self.assertRaises(SystemExit):
                pcg.main(["apply", "c0test", SHA])
        run.assert_not_called()

    def test_refused_off_main_or_for_a_customer_without_a_file(self):
        for argv, on_main in ((["apply", "c0test", SHA], "behind"), (["apply", "czzzzz", SHA], "identical")):
            rs, work, secrets = self.fake(on_main)
            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
                self.assertEqual(pcg.main(argv), 1, argv)
            run.assert_not_called()

    def test_refused_without_the_backup_key_or_the_tunnel_token(self):
        for backup, outputs, next_step in (
                (None, OUTPUTS, "mint the backup key first"),
                ("r2_access_key_id=id-1\n", OUTPUTS, "r2_secret_access_key"),
                ("r2_access_key_id=id-1\nr2_secret_access_key=sec-1\n", {"host_secrets": {"value": {}}},
                 "apply tofu/customers first")):
            output = io.StringIO()
            rs, work, secrets = self.fake(backup=backup)

            def run(cmd, **kw):
                if cmd[0] != pcg.PLATFORM_TOFU:
                    raise AssertionError("Ansible ran without every secret")
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run), contextlib.redirect_stderr(output):
                self.assertEqual(pcg.main(["apply", "c0test", SHA]), 1, backup)
            self.assertIn(next_step, output.getvalue())
            self.assertNotIn("sec-1", output.getvalue())

    def test_runs_the_fixed_playbook_for_one_customer_with_secrets_in_a_file_never_in_argv(self):
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/customers"])
                self.assertEqual(kw["cwd"], os.path.join(work, "c0test", SHA))
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            extra = json.loads(cmd[3])
            path = extra["openclaw_gateway_controller_secrets"]
            seen.update(cmd=cmd, extra=extra, path=path, cwd=kw["cwd"], mode=os.stat(path).st_mode & 0o777)
            with open(path) as f:
                seen["secrets"] = json.load(f)
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["check", "c0test", SHA]), 0)
        self.assertEqual(seen["cmd"][:3], ["ansible-playbook", "playbooks/openclaw-gateway.yml", "--extra-vars"])
        self.assertEqual(seen["cmd"][4:], ["--check", "--diff"])
        self.assertEqual(seen["extra"]["customer"], "c0test")
        self.assertEqual(seen["cwd"], os.path.join(work, "c0test", SHA, "ansible"))
        self.assertEqual(seen["mode"], 0o600)
        self.assertEqual(seen["secrets"], {"tunnel_token": "tun-1", "r2_access_key_id": "id-1",
                                           "r2_secret_access_key": "sec-1"})
        self.assertNotIn("sec-1", " ".join(seen["cmd"]))
        self.assertNotIn("tun-1", " ".join(seen["cmd"]))
        self.assertFalse(os.path.exists(seen["path"]), "the secrets file outlived the run")
        self.assertIn(("customer-c0test", False), rs.locks)
        self.assertIn(("gateway-role", True), rs.locks)

    def test_sandbox_test_is_an_apply_with_the_chat_turns_on(self):
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            seen["cmd"] = cmd
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["sandbox-test", "c0test", SHA]), 0)
        self.assertEqual(len(seen["cmd"]), 4, "sandbox-test must not be a --check run")
        self.assertIs(json.loads(seen["cmd"][3])["openclaw_gateway_sandbox_test"], True)

    def test_model_login_runs_one_fixed_command_on_the_host_with_no_secrets(self):
        rs, work, secrets = self.fake(backup=None)
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["model-login", "c0test", SHA]), 0)
        self.assertEqual(len(calls), 1, "model-login read secrets or ran Ansible")
        cmd = calls[0]
        self.assertEqual(cmd[0], "ssh")
        self.assertIn("arcforge@prod-gw-c0test-01", cmd)
        self.assertEqual(cmd[-1], pcg.MODEL_LOGIN)
        self.assertIn(("customer-c0test", False), rs.locks)

    def test_secret_input_errors_are_redacted_and_never_start_ansible(self):
        # Invalid Unicode must never reach a diagnostic; a readable key file
        # must be refused before Ansible starts.
        for payload in (b"r2_access_key_id=id-1\n\xffDO-NOT-PRINT\n", b"r2_access_key_id=id-1\nr2_secret_access_key=sec-1\n"):
            rs, work, secrets = self.fake()
            path = os.path.join(secrets, "c0test-backup.env")
            with open(path, "wb") as f:
                f.write(payload)
            if b"\xff" not in payload:
                os.chmod(path, 0o644)
            output = io.StringIO()

            def run(cmd, **kw):
                self.assertEqual(cmd[0], pcg.PLATFORM_TOFU, "Ansible ran with unsafe secret inputs")
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run), contextlib.redirect_stderr(output):
                self.assertEqual(pcg.main(["apply", "c0test", SHA]), 1)
            self.assertNotIn("DO-NOT-PRINT", output.getvalue())
            self.assertNotIn("\\xff", output.getvalue())
            self.assertFalse(os.path.exists(os.path.join(work, "c0test", SHA, "c0test.json")))

    def test_failed_playbook_removes_the_secret_file(self):
        rs, work, secrets = self.fake()
        paths = []

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            paths.append(json.loads(cmd[3])["openclaw_gateway_controller_secrets"])
            raise OSError("DO-NOT-PRINT")

        output = io.StringIO()
        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run), contextlib.redirect_stderr(output):
            self.assertEqual(pcg.main(["apply", "c0test", SHA]), 1)
        self.assertEqual(len(paths), 1)
        self.assertFalse(os.path.exists(paths[0]))
        self.assertNotIn("DO-NOT-PRINT", output.getvalue())
        self.assertIn("start ansible-playbook", output.getvalue())
        self.assertNotIn("disk space", output.getvalue())

    # Helpers

    def fake(self, on_main_status="identical", backup="r2_access_key_id=id-1\nr2_secret_access_key=sec-1\n"):
        work = tempfile.mkdtemp()
        secrets = tempfile.mkdtemp()
        if backup is not None:
            with open(os.path.join(secrets, "c0test-backup.env"), "w") as f:
                f.write(backup)
            os.chmod(os.path.join(secrets, "c0test-backup.env"), 0o600)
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
            os.makedirs(os.path.join(dest, "customers"), exist_ok=True)
            with open(os.path.join(dest, "customers", "c0test.yaml"), "w") as f:
                f.write("id: c0test\n")

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref: on_main(github, repo, token, ref) or ref, unpack=unpack,
            ROLE_LOCK="gateway-role", locks=[],
        )
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        return rs, work, secrets

    @contextlib.contextmanager
    def patched(self, rs, work, secrets):
        with mock.patch.object(pcg, "load_role_self", return_value=rs), \
                mock.patch.object(pcg, "WORK", work), \
                mock.patch.object(pcg, "SECRETS", secrets), \
                mock.patch.object(pcg.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
