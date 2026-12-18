#!/usr/bin/env python3
"""Offline tests for platform-keycloak: python3 ansible/roles/gateway-runner/tests/test-platform-keycloak.py"""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


pk = load("platform_keycloak", os.path.join(FILES, "platform-keycloak"))
SHA = "a" * 40


class PlatformKeycloakTests(unittest.TestCase):
    def test_argv_takes_only_the_fixed_steps(self):
        with mock.patch.object(pk.os, "geteuid", return_value=0), \
                mock.patch.object(pk.subprocess, "run") as run:
            for argv in ([], ["keys"], [SHA], ["keys", SHA[:39]], ["shell", SHA],
                         ["playbook", SHA, "--limit", "all"], ["realm", SHA, "-e", "x=1"],
                         ["../keys", SHA], ["keys", SHA.upper()],
                         ["staff-invite", SHA, "person@arcforge.au"],
                         ["staff-status", SHA, "--realm", "master"]):
                with self.assertRaises(SystemExit, msg=argv):
                    pk.main(argv)
        run.assert_not_called()

    def test_root_only(self):
        with mock.patch.object(pk.os, "geteuid", return_value=1000), \
                mock.patch.object(pk.subprocess, "run") as run:
            for step in pk.STEPS + pk.CONNECTOR_STEPS:
                with self.assertRaises(SystemExit):
                    pk.main([step, SHA])
        run.assert_not_called()

    def test_refused_when_the_commit_is_not_on_main(self):
        rs, work = self.fake_role_self(on_main_status="behind")
        with self.patched(rs, work), mock.patch.object(pk.subprocess, "run") as run:
            self.assertEqual(pk.main(["keys", SHA]), 1)
        run.assert_not_called()

    def test_each_step_runs_the_one_script_from_the_commit(self):
        for step in pk.STEPS + pk.CONNECTOR_STEPS:
            rs, work = self.fake_role_self()
            with self.patched(rs, work), mock.patch.object(pk.subprocess, "run") as run:
                run.return_value.returncode = 3
                self.assertEqual(pk.main([step, SHA]), 3)
            (cmd,), kw = run.call_args
            self.assertEqual(cmd, ["scripts/keycloak/gateway-deploy.sh", step])
            self.assertEqual(kw["cwd"], os.path.join(work, SHA))
            # A clean environment: nothing from the caller (BAO_TOKEN,
            # KEYCLOAK_KV, PLATFORM_TOFU ...) reaches the step. PLATFORM_TOFU
            # is the job's own shelf's platform-tofu.
            self.assertEqual(sorted(kw["env"]), ["ANSIBLE_NOCOLOR", "HOME", "LANG", "PATH", "PLATFORM_TOFU", "PLATFORM_TOFU_JOB"])
            self.assertEqual(kw["env"]["PLATFORM_TOFU"], f"{pk.TOOLS}/sbin/platform-tofu")

    def test_private_jobs_require_samuel_and_an_attended_terminal(self):
        rs, work = self.fake_role_self()
        private_steps = pk.EMERGENCY_ADMIN_STEPS + pk.POSTGRES_STEPS + ("sure-personal",)
        with self.patched(rs, work), mock.patch.object(pk, "run_step", return_value=0) as run:
            for user, tty in (("another-user", True), ("samuel", False)):
                with mock.patch.dict(pk.os.environ, {"SUDO_USER": user}), mock.patch.object(
                    pk.sys, "stdin", types.SimpleNamespace(isatty=lambda: tty)
                ):
                    for step in private_steps:
                        with self.assertRaises(SystemExit):
                            pk.main([step, SHA])
            run.assert_not_called()
            with mock.patch.dict(pk.os.environ, {"SUDO_USER": "samuel"}), mock.patch.object(
                pk.sys, "stdin", types.SimpleNamespace(isatty=lambda: True)
            ):
                for step in private_steps:
                    with self.assertRaises(SystemExit):
                        pk.main([step, "main"])
                    self.assertEqual(pk.main([step, SHA]), 0)
            self.assertEqual(run.call_args_list, [mock.call(step, SHA) for step in private_steps])

    def test_the_fetched_tree_is_root_only(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work), mock.patch.object(pk.subprocess, "run") as run:
            run.return_value.returncode = 0
            pk.main(["realm", SHA])
        self.assertEqual(os.stat(os.path.join(work, SHA)).st_mode & 0o777, 0o700)

    def test_postgres_requires_exact_native_ssh_and_workstation_before_checkout(self):
        rs, work = self.fake_role_self()
        native = mock.Mock()
        direct = mock.Mock()
        load_default = rs.load
        rs.load = lambda name, path: {
            "keycloak_native": native, "keycloak_tailnet": direct,
        }.get(name) or load_default(name, path)
        checkout = mock.Mock()
        rs.installed_source = lambda: types.SimpleNamespace(snapshot=mock.Mock(), checkout=checkout)
        with self.patched(rs, work):
            native.native_admission.side_effect = ValueError("non-native session")
            self.assertEqual(pk.run_step("postgres-cutover", SHA), 1)
            checkout.assert_not_called()
            native.native_admission.side_effect = None
            direct.require_tailnet.side_effect = ValueError("unknown workstation")
            self.assertEqual(pk.run_step("postgres-cutover", SHA), 1)
            checkout.assert_not_called()
            native.native_admission.assert_called_with(["postgres-cutover", SHA], keycloak=True)
            direct.require_tailnet.assert_called_once_with(native, native.native_admission.return_value)

    def test_busy_playbook_refuses_connector_job_before_loading_source(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work), open(pk.PLAYBOOK_LOCK, "a") as existing:
            pk.fcntl.flock(existing, pk.fcntl.LOCK_EX | pk.fcntl.LOCK_NB)
            with mock.patch.object(pk, "run_step") as run:
                self.assertEqual(pk.main(["connector-failover", SHA]), 1)
            run.assert_not_called()

    def test_native_sure_approval_precedes_the_activation_and_owns_its_result(self):
        rs, work = self.fake_role_self()
        approval = mock.Mock()
        record = mock.Mock()
        record.attach_mock(approval, "approval")
        record.installed_status.return_value = {"full_role_success": SHA}
        rs.installed_status = record.installed_status
        rs.host_lock = mock.Mock(side_effect=lambda *a, **kw: os.open(os.devnull, os.O_RDONLY))
        rs.ci_gate_passed = record.ci_gate
        rs.require_owner_go = mock.Mock()
        direct = types.SimpleNamespace(Approval=mock.Mock(return_value=approval), trusted_file=mock.Mock())
        load_default = rs.load
        rs.load = lambda name, path: direct if name == "sure_native_approval" else load_default(name, path)
        with self.patched(rs, work), mock.patch.dict(os.environ, {"SUDO_USER": "samuel"}), \
                mock.patch.object(pk.sys, "stdin", types.SimpleNamespace(isatty=lambda: True)), \
                mock.patch.object(pk.subprocess, "run", record.run):
            record.run.return_value.returncode = 3
            self.assertEqual(pk.main(["sure-activate", SHA]), 3)
        self.assertEqual([call[0] for call in record.mock_calls], [
            "approval.prepare", "installed_status", "ci_gate", "approval.qualify", "approval.authorize",
            "run", "approval.finish",
        ])
        approval.authorize.assert_called_once_with("sure-1", SHA)
        approval.finish.assert_called_once_with(3)
        rs.require_owner_go.assert_not_called()
        self.assertEqual(rs.host_lock.call_args_list, [mock.call(rs.TOOLS_LOCK), mock.call(rs.ROLE_LOCK, shared=True)])
        self.assertFalse(os.path.exists(record.run.call_args.kwargs["cwd"]))

    def test_native_sure_refusal_never_uses_arc_claim_or_runs_script(self):
        rs, work = self.fake_role_self()
        approval = mock.Mock()
        approval.prepare.side_effect = ValueError("non-native session")
        direct = types.SimpleNamespace(Approval=lambda *a: approval, trusted_file=None)
        load_default = rs.load
        rs.load = lambda name, path: direct if name == "sure_native_approval" else load_default(name, path)
        rs.require_owner_go = mock.Mock()
        with self.patched(rs, work), mock.patch.dict(os.environ, {"SUDO_USER": "samuel"}), \
                mock.patch.object(pk.sys, "stdin", types.SimpleNamespace(isatty=lambda: True)), \
                mock.patch.object(pk.subprocess, "run") as run:
            self.assertEqual(pk.main(["sure-activate", SHA]), 1)
        approval.authorize.assert_not_called()
        rs.require_owner_go.assert_not_called()
        run.assert_not_called()

    def test_certificate_sure_activation_still_requires_arc_claim(self):
        rs, work = self.fake_role_self()
        rs.operation_requires_go = lambda *a: True
        rs.require_owner_go = mock.Mock(side_effect=rs.Refused("no exact hardware approval"))
        with self.patched(rs, work), mock.patch.dict(os.environ, {"SUDO_USER": "arc-operator"}), \
                mock.patch.object(pk.subprocess, "run") as run:
            self.assertEqual(pk.main(["sure-activate", SHA]), 1)
        rs.require_owner_go.assert_called_once_with("platform-keycloak", ["sure-activate", SHA])
        run.assert_not_called()

    def test_native_sure_requires_the_platform_repository_and_active_full_role(self):
        for repo, active in (("outside/repo", SHA), ("arcforgelabs/platform", "b" * 40)):
            with self.subTest(repo=repo, active=active):
                rs, work = self.fake_role_self()
                with open(rs.CONFIG, "w", encoding="utf-8") as config:
                    json.dump({"repo": repo}, config)
                source = rs.installed_source()
                source.selected = lambda: active
                rs.installed_source = lambda: source
                approval = mock.Mock()
                with self.patched(rs, work), mock.patch.object(pk.subprocess, "run") as run:
                    self.assertEqual(pk.run_checked(rs, "sure-activate", SHA, approval=approval), 1)
                approval.authorize.assert_not_called()
                run.assert_not_called()

    def test_postgres_source_fence_refuses_old_playbook_and_single_host_connector(self):
        rs, work = self.fake_role_self()
        with open(os.path.join(work, "planetscale-source-floor"), "w", encoding="ascii") as fence:
            fence.write("b" * 40 + "\n")
        with self.patched(rs, work), mock.patch.object(pk.subprocess, "run") as run:
            self.assertEqual(pk.main(["playbook", SHA]), 1)
            self.assertEqual(pk.main(["connector-install", "b" * 40]), 1)
            run.assert_not_called()
            run.return_value.returncode = 0
            self.assertEqual(pk.main(["playbook", "b" * 40]), 0)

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

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            ROLE_LOCK="fixture-role", TOOLS_LOCK="fixture-tools",
            host_lock=lambda *a, **kw: os.open(os.devnull, os.O_RDONLY),
            # This dispatch fixture replaces hardware, never the child channel.
            require_owner_go=lambda tool, args: None,
            provider_job=lambda owner, sha, dest, args: contextlib.nullcontext(types.SimpleNamespace(
                run_keycloak=lambda step, env: pk.subprocess.run(["scripts/keycloak/gateway-deploy.sh", step], cwd=dest, env=env))),
            load=lambda name, path: types.SimpleNamespace(owner_wire=lambda *a: "fixture") if name == "platform_owner_claim" else types.SimpleNamespace(start=lambda *a, **kw: contextlib.nullcontext(types.SimpleNamespace(run_keycloak=lambda step, env: pk.subprocess.run(["scripts/keycloak/gateway-deploy.sh", step], cwd=a[2], env=env)))) if name == "platform_job_context" else tools,
            installed_source=lambda: types.SimpleNamespace(selected=lambda: SHA, snapshot=lambda sha: "/fixture/installed", checkout=lambda sha, dest: None),
            operation_requires_go=lambda *a: False, on_main=on_main,
            resolve=lambda github, repo, token, ref, **kw: on_main(github, repo, token, ref) or ref, unpack=lambda stream, dest, tops: None,
        )
        return rs, work

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(pk, "load_role_self", return_value=rs), \
                mock.patch.object(pk, "WORK", work), \
                mock.patch.object(pk, "PLAYBOOK_LOCK", os.path.join(work, "playbook.lock")), \
                mock.patch.object(pk, "SURE_LOCK", os.path.join(work, "sure.lock")), \
                mock.patch.object(pk, "CURRENT_SHELF", types.SimpleNamespace(resolve=lambda **kw: Path(pk.TOOLS))), \
                mock.patch.object(pk.os, "geteuid", return_value=0), \
                mock.patch.dict(os.environ, {"BAO_TOKEN": "caller-token"}):
            yield


if __name__ == "__main__":
    unittest.main()
