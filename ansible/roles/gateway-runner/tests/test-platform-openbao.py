#!/usr/bin/env python3
"""Offline tests for platform-openbao: python3 ansible/roles/gateway-runner/tests/test-platform-openbao.py"""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
import stat
import subprocess
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")
LIB = os.path.join(HERE, "..", "..", "..", "..", "scripts", "openbao", "lib.sh")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ROBOFORGE_HOST = load(
    "operator_host", os.path.join(HERE, "fixtures/operator-host.py")
).roboforge_host()


po = load("platform_openbao", os.path.join(FILES, "platform-openbao"))
SHA = "a" * 40

# The bootstrap step as a fake script: writes one SOPS-shaped file to the
# folder that platform-openbao gives it, and leaves one file in the tree.
FAKE_BOOTSTRAP = """#!/bin/sh
set -e
umask 077
mkdir -p "$PLATFORM_OPENBAO_OUT/secrets/openbao"
printf 'seal_key_b64: ENC[x]\\nsops:\\n  age: []\\n' > "$PLATFORM_OPENBAO_OUT/secrets/openbao/seal-key.sops.yaml"
pwd > ran-in
"""


class PlatformOpenbaoTests(unittest.TestCase):
    def test_denied_source_owner_never_reaches_locks_or_candidate(self):
        rs, work = self.fake_role_self()
        rs.operation_requires_go.return_value = True
        rs.require_owner_go.side_effect = rs.Refused("exact source key denied")
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run") as run:
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        self.assertEqual(rs.locks, [])
        run.assert_not_called()

    def test_client_owner_claim_is_mandatory_before_auth_even_stale_classifier(self):
        for step in po.CLIENT_STEPS:
            rs,work=self.fake_role_self()
            rs.operation_requires_go.return_value=False
            rs.require_owner_go.side_effect=rs.Refused("exact key denied")
            with self.patched(rs,work),mock.patch.object(po.subprocess,"run") as run:
                self.assertEqual(po.main([step,SHA]),1)
            rs.require_owner_go.assert_called_once_with("platform-openbao",[step,SHA])
            self.assertEqual(rs.locks,[])
            run.assert_not_called()
            with self.assertRaises(SystemExit):po.parse([step,"main"])

    def test_step_table_is_fixed(self):
        self.assertEqual(sorted(po.STEPS), ["agent", "agent-check", "arc-keys", "bootstrap", "console-3045", "drill", "drill-playbook", "drill-token-mint", "drill-token-revoke", "gate", "gateway-role", "handoff-clear", "init", "main-host-key", "operator-client-haven", "operator-client-haven-check", "playbook", "playbook-check", "raft-check", "raft-playbook", "raft-playbook-check", "raft-recover", "raft-staff", "revoke-stray-root", "runner-github", "seal-migrate", "snapshot-check", "staff", "transit-check",
                          "unseal-init", "unseal-open", "unseal-playbook", "unseal-playbook-check", "unseal-reset"])
        self.assertEqual(po.STEPS["drill-playbook"],
                         ("ansible", ["ansible-playbook", "-i", "inventory/drill.yml", "playbooks/openbao.yml"]))
        self.assertEqual(po.STEPS["raft-playbook"], ("ansible", ["ansible-playbook", "playbooks/openbao-raft.yml"]))
        self.assertEqual(po.STEPS["raft-check"], ("", ["scripts/openbao/raft-check.sh"]))
        self.assertEqual(po.STEPS["raft-staff"], ("", ["scripts/openbao/staff-setup.sh"]))
        self.assertNotIn("raft-rejoin-main", po.STEPS)  # retired after #1216: its step-down caused the outage
        self.assertEqual(po.STEPS["raft-recover"], ("", ["scripts/openbao/raft-recover.sh"]))
        self.assertEqual(po.STEPS["revoke-stray-root"], ("", ["scripts/openbao/staff-setup.sh", "--revoke-stray-root"]))
        self.assertEqual(po.STEPS["console-3045"], ("", ["scripts/openbao/staff-setup.sh", "--console-3045-only"]))
        self.assertEqual(po.STEPS["runner-github"], ("", ["scripts/openbao/staff-setup.sh", "--runner-github-only"]))
        self.assertNotIn("publish", po.STEPS)
        self.assertEqual(po.STEPS["playbook"], ("ansible", ["ansible-playbook", "playbooks/openbao.yml"]))
        self.assertEqual(po.STEPS["init"], ("", ["scripts/openbao/init.sh"]))
        self.assertEqual(po.STEPS["staff"], ("", ["scripts/openbao/staff-setup.sh"]))
        self.assertEqual(po.STEPS["agent"], ("ansible", ["ansible-playbook", "playbooks/openbao-agent.yml"]))
        self.assertEqual(po.STEPS["arc-keys"], ("", ["scripts/openbao/put-arc-keys.sh"]))
        self.assertEqual(po.STEPS["handoff-clear"], ("", ["scripts/openbao/clear-handoff.sh"]))
        self.assertEqual(po.STEPS["unseal-playbook"], ("ansible", ["ansible-playbook", "playbooks/openbao-unseal.yml"]))
        self.assertEqual(po.STEPS["unseal-init"], ("", ["scripts/openbao/unseal-init.sh"]))
        self.assertEqual(po.STEPS["unseal-open"], ("", ["scripts/openbao/unseal-open.sh"]))
        self.assertEqual(po.STEPS["unseal-reset"], ("", ["scripts/openbao/unseal-reset.sh"]))
        self.assertEqual(po.STEPS["seal-migrate"], ("", ["scripts/openbao/seal-migrate.sh"]))
        # Deploy gate step 2: a dry run for each playbook step, the same playbook in check mode.
        for step in ("playbook", "raft-playbook", "unseal-playbook", "agent"):
            self.assertEqual(po.STEPS[step + "-check"], (po.STEPS[step][0], [*po.STEPS[step][1], "--check", "--diff"]))

    def test_argv_takes_one_known_step_and_one_commit(self):
        with mock.patch.object(po.os, "geteuid", return_value=0):
            for argv in ([], ["init"], [SHA], ["shell", SHA], ["init", SHA[:39]], ["init", SHA, "-e"],
                         ["console-3045", "main"], ["publish", "main"], ["runner-github", "main"], ["../init", SHA], ["init", SHA.upper()]):
                with self.assertRaises(SystemExit, msg=argv):
                    po.main(argv)

    def test_root_only(self):
        with mock.patch.object(po.os, "geteuid", return_value=1000):
            with self.assertRaises(SystemExit):
                po.main(["init", SHA])

    def test_refused_when_the_commit_is_not_on_main(self):
        rs, work = self.fake_role_self(on_main_status="behind")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        self.assertFalse(os.path.exists(os.path.join(work, "out")))

    def test_staff_rejects_old_revision_and_missing_post_withdrawal_declaration(self):
        installed = load("fixture_role_self", os.path.join(FILES, "platform-role-self"))
        for step in ("staff", "raft-staff"):
            with tempfile.TemporaryDirectory() as folder:
                rs, work = self.fake_role_self()
                rs.Refused = installed.Refused
                rs.not_older = mock.Mock(side_effect=installed.Refused("older than installed"))
                rs.require_roboforge_staff_source = installed.require_roboforge_staff_source
                with (
                    self.patched(rs, work),
                    mock.patch.object(po.subprocess, "run") as run,
                    mock.patch.object(installed, "ROBOFORGE_WITHDRAWN", os.path.join(folder, "withdrawn")),
                ):
                    self.assertEqual(po.main([step, SHA]), 1)
                    rs.not_older.side_effect = None
                    withdrawal_source = os.path.join(folder, "scripts/openbao")
                    os.makedirs(withdrawal_source)
                    with open(os.path.join(withdrawal_source, "roboforge-withdrawn"), "w") as f:
                        f.write(ROBOFORGE_HOST + "\n")
                    installed.require_roboforge_staff_source(folder)
                    self.assertEqual(po.main([step, "b" * 40]), 1)
                    run.assert_not_called()

    def drill_host_calls(self, step, workspace, changes=None):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd[3:])
            out = workspace + "\n" if cmd[3:] == ["workspace", "show"] else json.dumps({"resource_changes": changes or []}) if cmd[3:4] == ["show"] else ""
            return subprocess.CompletedProcess(cmd, 0, stdout=out)
        with mock.patch.object(po.subprocess, "run", side_effect=run):
            rc = po.drill_host(step, "/tree", {})
        return rc, calls

    def test_the_drill_host_is_made_and_deleted_only_in_the_drill_workspace(self):
        rc, calls = self.drill_host_calls("drill-host-up", "drill")
        self.assertEqual(rc, 0)
        self.assertEqual(calls[1], ["workspace", "select", "-or-create", "drill"])
        self.assertEqual(calls[-1], ["apply", "-input=false", "drill.tfplan"])
        rc, calls = self.drill_host_calls("drill-host-down", "drill")
        self.assertEqual((rc, calls[1], calls[-1][0]), (0, ["workspace", "select", "drill"], "apply"))

    def test_drill_plan_refuses_other_hosts_and_replacements_before_apply(self):
        for address, actions in (("linode_instance.raft_node[\"prod-forge-openbao-2\"]", ["create"]),
                                 ("linode_instance.openbao", ["delete", "create"]),
                                 ("linode_firewall.unseal", ["create"])):
            with self.subTest(address=address), self.assertRaisesRegex(ValueError, "other than the drill host"):
                self.drill_host_calls("drill-host-up", "drill", [{"address":address,"change":{"actions":actions}}])

    def test_the_drill_host_step_never_changes_the_default_workspace(self):
        for step in po.DRILL_HOST:
            rc, calls = self.drill_host_calls(step, "default")
            self.assertEqual(rc, 1)
            self.assertNotIn(calls[-1][0], ("apply", "destroy"))

    def test_runs_the_fixed_step_in_the_tree_and_lists_the_files(self):
        rs, work = self.fake_role_self()
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 0)
        # A role run alone; one OpenBao step at a time.
        self.assertEqual(rs.locks, [("openbao", False), ("gateway-role", True)])
        tree = os.path.join(work, "src", SHA)
        with open(os.path.join(tree, "ran-in")) as f:
            self.assertEqual(f.read().strip(), os.path.realpath(tree))
        out = os.path.join(work, "out", f"{SHA}-bootstrap")
        made = os.path.join(out, "secrets", "openbao", "seal-key.sops.yaml")
        self.assertTrue(os.path.isfile(made))
        # The source tree stays root-only; the encrypted output is readable.
        self.assertEqual(stat.S_IMODE(os.stat(tree).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o755)
        # The step runs under umask 077 (lib.sh); the operator must still
        # read the SOPS file and every folder above it.
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(made)).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(made).st_mode), 0o644)

    def test_enrollment_refuses_unclaimed_and_machine_routes(self):
        rs, work = self.fake_role_self()
        rs.operation_requires_go.return_value = False
        rs.require_owner_go.side_effect = rs.Refused("missing hardware turn")
        args = ["runner-enroll", SHA]
        with self.patched(rs, work), mock.patch.dict(os.environ, SUDO_USER="samuel"):
            self.assertEqual(po.main(args), 1)
        rs.require_owner_go.assert_called_once_with("platform-openbao", args)
        self.assertEqual(rs.locks, [])
        forced = load("enrollment_forced", os.path.join(FILES, "platform-operator-command"))
        claim = load("enrollment_claim", os.path.join(FILES, "platform-go-claim"))
        with mock.patch.object(claim, "forced_routes", return_value=forced):
            wire = claim.owner_wire("platform-openbao", args)
        self.assertEqual(wire, "2059 openbao-runner-enroll " + SHA)
        self.assertTrue(forced.needs_go(forced.route(wire)))
        for form in (wire, "sitting - - | " + wire):
            for account in ("arc-operator", "roboforge-operator"):
                self.assertFalse(forced.admitted(forced.commands(form), account))

    def test_single_human_approval_without_key_entries(self):
        import base64
        args = ["runner-first-approval", SHA, "a"*64]
        wire = f"2059 openbao-runner-first {SHA} " + "a"*64
        self.assertEqual(po.parse(args), (args[0], SHA))
        for invalid in [args[:2], args + ["extra"], [args[0], "main", args[-1]]]:
            with self.assertRaises(SystemExit):
                po.parse(invalid)
        rs, pickup, claim = mock.Mock(), mock.Mock(), mock.Mock()
        rs.TOOLS, rs.LIBEXEC, rs.PATH = "/s", "/l", "/bin"
        rs.load.side_effect = [pickup, claim, pickup, claim]
        claim.owner_wire.side_effect = [None, wire]
        with mock.patch.object(po.subprocess, "Popen") as spawn:
            with self.assertRaises(ValueError):
                po.first_approval(rs, args)
            spawn.assert_not_called()
            child = spawn.return_value.__enter__.return_value
            child.wait.return_value = 0
            self.assertEqual(po.first_approval(rs, args), 0)
            self.assertEqual(spawn.call_args.args[0], ["/s/sbin/platform-key-window", "-", "-",
                             base64.urlsafe_b64encode(wire.encode()).decode().rstrip("=")])
            self.assertEqual(spawn.call_args.kwargs["stdin"], subprocess.DEVNULL)
            pickup.first_terminal.return_value.assert_called_once_with(child, "approve")
        with mock.patch.dict(os.environ, SUDO_USER="arc-operator"), mock.patch.object(po.os, "geteuid", return_value=0):
            with self.assertRaises(SystemExit):
                po.main(args)
        with mock.patch.dict(os.environ, SUDO_USER="samuel"), mock.patch.object(po.os, "geteuid", return_value=0), \
                mock.patch.object(po.os, "isatty", return_value=True), self.assertRaisesRegex(SystemExit, "non-PTY"):
            po.main(["runner-first", *args[1:]])

    def test_first_grant_has_distinct_exact_human_approval(self):
        digest = "b"*64
        args = ["runner-first", SHA, digest]
        for bad in (args[:2], [args[0], "main", digest], args + ["other"], [*args[:2], "f"*63]):
            with self.assertRaises(SystemExit):
                po.parse(bad)
        forced = load("first_grant_forced", os.path.join(FILES, "platform-operator-command"))
        claim = load("first_grant_claim", os.path.join(FILES, "platform-go-claim"))
        with mock.patch.object(claim, "forced_routes", return_value=forced):
            wire = claim.owner_wire("platform-openbao", args)
        self.assertEqual(wire, f"2059 openbao-runner-first {SHA} {digest}")
        self.assertTrue(forced.needs_go(forced.route(wire)))
        for form in (wire, "sitting - - | " + wire):
            for account in ("arc-operator", "roboforge-operator"):
                self.assertFalse(forced.admitted(forced.commands(form), account))
        rs, work = self.fake_role_self()
        rs.host_lock = mock.Mock(side_effect=[10, 11, 12, 13])
        rs.operation_requires_go.return_value = False
        rs.resolve = mock.Mock(side_effect=[SHA, "d"*40, SHA, SHA])
        rs.not_older = mock.Mock()
        rs.PATH = "/usr/bin:/bin"
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run") as run, mock.patch.object(po.os, "isatty", return_value=False):
            with mock.patch.dict(os.environ, SUDO_USER="arc-operator"), self.assertRaises(SystemExit):
                po.main(args)
            rs.require_owner_go.assert_not_called()
            with mock.patch.dict(os.environ, SUDO_USER="samuel"):
                rs.require_owner_go.side_effect = rs.Refused("not authorized")
                self.assertEqual(po.main(args), 1)
                rs.require_owner_go.assert_called_once_with("platform-openbao", args)
                rs.resolve.assert_not_called()
                rs.require_owner_go.side_effect = None
                self.assertEqual(po.main(args), 1)
                run.assert_not_called()
                run.return_value.returncode = 0
                with mock.patch.object(po, "first_retired", return_value=True) as retired:
                    self.assertEqual(po.main(args), 0)
                    retired.assert_called_once_with(rs, digest)
        command = run.call_args.args[0]
        self.assertEqual(command[0], "/usr/bin/systemd-run")
        self.assertIn("--unit=platform-runner-first", command)
        self.assertIs(run.call_args.kwargs["start_new_session"], True)
        self.assertEqual(command[-5:], ["PILOT_SOURCE=" + SHA, "PILOT_DIGEST=" + digest,
                                       "/usr/bin/bash", "scripts/openbao/staff-setup.sh", "--runner-first"])
        self.assertIn("runner-first-source", run.call_args.kwargs["cwd"])
        self.assertEqual(run.call_args.kwargs["env"], dict(PATH="/usr/bin:/bin", LANG="C.UTF-8"))
        self.assertEqual(run.call_args.kwargs["pass_fds"], (12,))

    def test_workspace_admission_is_separate(self):
        forced = load("workspace_forced", os.path.join(FILES, "platform-operator-command"))
        claim = load("workspace_claim", os.path.join(FILES, "platform-go-claim"))
        for action in ("workspace-install", "workspace-withdraw"):
            args = [action, SHA, "a"*64]
            self.assertEqual(po.parse(args), (action, SHA))
            for bad in (args[:2], [action, "main", args[2]], args + ["extra"]):
                with self.assertRaises(SystemExit):
                    po.parse(bad)
            with mock.patch.object(claim, "forced_routes", return_value=forced):
                wire = claim.owner_wire("platform-openbao", args)
            self.assertEqual(wire, "2847 openbao-" + " ".join(args))
            self.assertTrue(forced.needs_go(forced.route(wire)))
            for form in (wire, "sitting - - | " + wire):
                for account in ("arc-operator", "roboforge-operator"):
                    self.assertFalse(forced.admitted(forced.commands(form), account))
            with mock.patch.object(po.os, "geteuid", return_value=0), mock.patch.dict(os.environ, SUDO_USER="samuel"), mock.patch.object(po.os, "isatty", return_value=True):
                with self.assertRaises(SystemExit):
                    po.main(args)

    def test_workspace_receipt(self):
        with tempfile.TemporaryDirectory() as parent, mock.patch.object(po, "WORK", parent):
            root = os.path.join(parent, "workspace-2847")
            os.mkdir(root, 0o700)
            for name, value in [("begun", "a"*64), ("configured", "a"*64),
                                ("rollback", ["a"*64, "b"*64])]:
                path = os.path.join(root, name)
                with open(path, "w") as f:
                    json.dump(value, f)
                os.chmod(path, 0o600)
            real = os.fstat
            def owned(fd):
                data = real(fd)
                return types.SimpleNamespace(st_uid=0, st_mode=data.st_mode,
                                             st_nlink=data.st_nlink, st_size=data.st_size)
            with mock.patch.object(po.os, "fstat", side_effect=owned):
                self.assertEqual(po.workspace_receipt("a"*64), "b"*64)
                with self.assertRaises(ValueError):
                    po.workspace_receipt("c"*64)
                os.chmod(path, 0o644)
                with self.assertRaises(ValueError):
                    po.workspace_receipt("a"*64)

    def test_workspace_claim_before_launch(self):
        for action in ("workspace-install", "workspace-withdraw"):
            args = [action, SHA, "a"*64]
            rs, work = self.fake_role_self()
            rs.host_lock = mock.Mock(side_effect=[10, 11])
            rs.operation_requires_go.return_value = False
            rs.resolve = mock.Mock(side_effect=[SHA, SHA])
            rs.not_older = mock.Mock()
            rs.PATH = "/usr/bin:/bin"
            with (self.patched(rs, work), mock.patch.object(po.subprocess, "run") as run,
                  mock.patch.object(po.os, "isatty", return_value=False),
                  mock.patch.dict(os.environ, SUDO_USER="samuel")):
                rs.require_owner_go.side_effect = rs.Refused("not authorized")
                self.assertEqual(po.main(args), 1)
                rs.require_owner_go.assert_called_once_with("platform-openbao", args)
                rs.host_lock.assert_not_called()
                run.assert_not_called()
                rs.require_owner_go.reset_mock()
                rs.require_owner_go.side_effect = None
                run.return_value.returncode = 0
                with mock.patch.object(po, "workspace_receipt", return_value="b"*64) as receipt:
                    self.assertEqual(po.main(args), 0)
                    if action == "workspace-install":
                        receipt.assert_called_once_with(args[2])
                    else:
                        receipt.assert_not_called()
                rs.require_owner_go.assert_called_once_with("platform-openbao", args)
                self.assertEqual(run.call_args.args[0][-1], "--" + action)
                self.assertEqual(run.call_args.kwargs["env"]["WORKSPACE_DIGEST"], args[-1])
                self.assertEqual(run.call_args.kwargs["pass_fds"], (10,))

    def test_first_retirement_is_bound_and_complete(self):
        rs = mock.Mock()
        digest = "b"*64
        receipt = dict(plan_sha256=digest, removed=list("abcdef"), uncertain=[])
        with mock.patch.object(po.os.path, "lexists", return_value=False) as exists, mock.patch("time.sleep"):
            rs.diagnostic_file.side_effect = [FileNotFoundError(), b"", json.dumps(receipt)]
            self.assertTrue(po.first_retired(rs, digest))
            rs.diagnostic_file.side_effect = None
            for bad in (dict(plan_sha256="a"*64), dict(uncertain=["x"]), dict(removed=list("abcdee")),
                        dict(removed=list("abcde")), dict(removed="abcdef")):
                rs.diagnostic_file.return_value = json.dumps(receipt | bad)
                self.assertFalse(po.first_retired(rs, digest))
            rs.diagnostic_file.side_effect = ValueError("custody")
            self.assertFalse(po.first_retired(rs, digest))
            with mock.patch("time.monotonic", side_effect=[0, 421]):
                self.assertFalse(po.first_retired(rs, digest))
            rs.diagnostic_file.side_effect = None
            rs.diagnostic_file.return_value = json.dumps(receipt)
            exists.return_value = True
            self.assertFalse(po.first_retired(rs, digest))

    def test_exact_attended_enrollment_only(self):
        with self.assertRaises(SystemExit):
            po.parse(["runner-enroll", "main"])
        rs, work = self.fake_role_self()
        rs.host_lock = mock.Mock(side_effect=[10, 11])
        rs.resolve = mock.Mock(return_value=SHA)
        rs.not_older = mock.Mock()
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run") as run:
            with mock.patch.dict(os.environ, SUDO_USER="arc-operator"), self.assertRaises(SystemExit):
                po.main(["runner-enroll", SHA])
            run.assert_not_called()
            with mock.patch.dict(os.environ, SUDO_USER="samuel"):
                run.return_value.returncode = 0
                self.assertEqual(po.main(["runner-enroll", SHA]), 0)
        self.assertIs(rs.resolve.call_args.kwargs["trains"], False)
        self.assertEqual(rs.not_older.call_args.args[-1], SHA)
        self.assertEqual(run.call_args.args[0][-1], SHA)
        self.assertEqual(run.call_args.kwargs["pass_fds"], (10,))
        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(set(run.call_args.kwargs["env"]), {"PATH", "LANG"})

    def test_runner_github_keeps_the_openbao_lock_during_recovery(self):
        rs, work = self.fake_role_self()
        rs.host_lock = mock.Mock(side_effect=[10, 11])
        rs.resolve = mock.Mock(return_value=SHA)
        rs.not_older = mock.Mock()
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(po.main(["runner-github", SHA]), 0)
        self.assertEqual(rs.host_lock.call_args_list, [
            mock.call("openbao"), mock.call("gateway-role", shared=True),
        ])
        self.assertIs(rs.resolve.call_args.kwargs["trains"], False)
        self.assertEqual(rs.not_older.call_args.args[-1], SHA)
        self.assertEqual(run.call_args.kwargs["pass_fds"], (10,))

    def test_console_approval_requires_samuel_private_pipe_and_current_main(self):
        rs, work = self.fake_role_self()
        rs.host_lock = mock.Mock(side_effect=[10, 11])
        rs.resolve = mock.Mock(return_value=SHA)
        rs.not_older = mock.Mock()
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run") as run:
            with mock.patch.dict(os.environ, SUDO_USER="other"), self.assertRaises(SystemExit):
                po.main(["console-3045", SHA])
            with mock.patch.dict(os.environ, SUDO_USER="samuel"), mock.patch.object(os, "isatty") as tty:
                tty.return_value = True
                with self.assertRaises(SystemExit):
                    po.main(["console-3045", SHA])
                tty.return_value = False
                run.assert_not_called()
                run.return_value.returncode = 0
                self.assertEqual(po.main(["console-3045", SHA]), 0)
        self.assertEqual(rs.resolve.call_args.args[-1], "main")
        self.assertIs(rs.resolve.call_args.kwargs["trains"], False)
        self.assertEqual(rs.not_older.call_args.args[-1], SHA)
        self.assertEqual(run.call_args.kwargs["pass_fds"], (10,))

    def test_the_step_gets_the_gateways_sops_key(self):
        # The playbook reads the seal key id with sops on the gateway
        # (Deploy #407): without SOPS_AGE_KEY_FILE, sops exits 128.
        rs, work = self.fake_role_self(extra="printf '%s' \"${SOPS_AGE_KEY_FILE:-}\" > key-env\n")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 0)
        with open(os.path.join(work, "src", SHA, "key-env")) as f:
            self.assertEqual(f.read(), "/etc/arcforge/secrets/sops/platform.agekey")

    def test_a_file_without_sops_metadata_stays_root_only_and_fails_the_step(self):
        rs, work = self.fake_role_self(extra="printf 'seal_key_b64: plain\\n' > \"$PLATFORM_OPENBAO_OUT/plain.yaml\"\n")
        with self.patched(rs, work):
            self.assertEqual(po.main(["bootstrap", SHA]), 1)
        plain = os.path.join(work, "out", f"{SHA}-bootstrap", "plain.yaml")
        self.assertEqual(stat.S_IMODE(os.stat(plain).st_mode), 0o600)

    def test_publish_opens_an_earlier_output_without_fetching(self):
        work = tempfile.mkdtemp()
        sops = os.path.join(work, "out", f"{SHA}-bootstrap", "secrets", "openbao")
        os.makedirs(sops, 0o700)
        os.chmod(os.path.join(work, "out", f"{SHA}-bootstrap", "secrets"), 0o700)
        made = os.path.join(sops, "seal-key.sops.yaml")
        with open(made, "w") as f:
            f.write("seal_key_b64: ENC[x]\nsops:\n  age: []\n")
        os.chmod(made, 0o600)
        os.symlink("/etc/shadow", os.path.join(sops, "link.sops.yaml"))
        with mock.patch.object(po, "load_role_self", side_effect=AssertionError("fetched")), \
                mock.patch.object(po, "WORK", work), \
                mock.patch.object(po.os, "geteuid", return_value=0):
            # The symlink is refused, never followed.
            self.assertEqual(po.main(["publish", SHA]), 1)
            os.unlink(os.path.join(sops, "link.sops.yaml"))
            self.assertEqual(po.main(["publish", SHA]), 0)
            self.assertEqual(po.main(["publish", "b" * 40]), 1)
        self.assertEqual(stat.S_IMODE(os.stat(sops).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(sops)).st_mode), 0o755)
        self.assertEqual(stat.S_IMODE(os.stat(made).st_mode), 0o644)

    def test_open_pr_leaves_folders_the_operator_can_open(self):
        # lib.sh sets umask 077; install -D made the new folders 0700.
        out = tempfile.mkdtemp()
        sops = "secrets/tofu-state/prod-forge-openbao.sops.yaml"
        subprocess.run(["bash", "-c", '. "$1"; open_pr b t body "$2"', "_", LIB, sops], check=True,
                       env={**os.environ, "PLATFORM_OPENBAO_OUT": out}, stdout=subprocess.DEVNULL)
        for folder in ("secrets", "secrets/tofu-state"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, folder)).st_mode), 0o755, folder)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, sops)).st_mode), 0o644)

    def test_pending_drill_ciphertext_is_preserved_before_execution(self):
        rs, work = self.fake_role_self()
        credential = os.path.join(work, "out", f"{SHA}-drill-token-mint", "secrets", "openbao", "drill-transit-token.sops.yaml")
        os.makedirs(os.path.dirname(credential))
        with open(credential, "w") as handle:
            handle.write("pending ciphertext")
        with self.patched(rs, work), mock.patch.object(po.subprocess, "run", side_effect=AssertionError("operation executed")):
            self.assertEqual(po.main(["drill-token-mint", SHA]), 1)
        with open(credential) as handle:
            self.assertEqual(handle.read(), "pending ciphertext")

    # Helpers

    def fake_role_self(self, on_main_status="identical", extra=""):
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
            os.makedirs(os.path.join(dest, "scripts", "openbao"), exist_ok=True)
            path = os.path.join(dest, "scripts", "openbao", "gateway-bootstrap.sh")
            with open(path, "w") as f:
                f.write(FAKE_BOOTSTRAP + extra)
            os.chmod(path, 0o755)

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref: on_main(github, repo, token, ref) or ref, unpack=unpack,
            ROLE_LOCK="gateway-role", locks=[], require_owner_go=mock.Mock(),
        )
        rs.operation_requires_go = mock.Mock(return_value=False)
        rs.installed_source = lambda: types.SimpleNamespace(
            checkout=lambda sha, dest: rs.unpack(None, dest, ("fixture-" + sha,)))
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        return rs, work

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(po, "load_role_self", return_value=rs), \
                mock.patch.object(po, "WORK", work), \
                mock.patch.object(po.os, "geteuid", return_value=0):
            yield




class HavenClientRouteTests(unittest.TestCase):
    ROOT = os.path.abspath(os.path.join(FILES,"../../../.."))
    CLIENT = "scripts/gateway/operator-client.py"
    PLAY = "ansible/playbooks/openbao-operator-client-haven.yml"
    def modules(self):
        forced = load("client_only_forced", os.path.join(FILES, "platform-operator-command"))
        claim = load("client_only_claim", os.path.join(FILES, "platform-go-claim"))
        client = load("client_only_client", os.path.join(self.ROOT, self.CLIENT))
        return forced, claim, client

    def test_arc_only_selector_sudo_and_nested_sitting(self):
        import re
        import jinja2
        import tomllib
        forced, _, client = self.modules()
        template = jinja2.Environment(loader=jinja2.FileSystemLoader(os.path.join(FILES, "../templates"))).get_template("openclaw-operator-sudoers.j2")
        with open(os.path.join(self.ROOT, "scripts/gateway/lanes.toml"), "rb") as f:
            lanes = tomllib.load(f)["job"]
        for mode in po.CLIENT_STEPS:
            wire = "openbao-" + mode + " " + SHA
            rows = forced.commands(wire)
            self.assertTrue(forced.needs_go(rows))
            self.assertEqual(lanes[forced.lane_key(rows)]["lane"], "yubikey")
            sitting = "sitting - - | " + wire
            for account in ("arc-operator", "roboforge-operator", "aegis-operator"):
                self.assertEqual(forced.admitted(rows, account), account == "arc-operator")
                self.assertEqual(forced.admitted(forced.commands(sitting), account), account == "arc-operator")
                rendered = template.render(ansible_managed="fixture", platform_cert_operator={"account": account})
                grants = [rule.strip().partition(" ")[::2] for line in rendered.splitlines()
                          if "NOPASSWD:" in line for rule in line.split("NOPASSWD:", 1)[1].split(", ")]
                allowed = lambda args: any(tool == rows[0][0] and re.fullmatch(regex.strip("^$"), args)
                                           for tool, regex in grants)
                self.assertEqual(allowed(mode + " " + SHA), account == "arc-operator")
                for args in (mode + " main", mode + " " + SHA + " --limit other", mode + " " + SHA + " --tags client"):
                    self.assertFalse(allowed(args))
            for identity in (ROBOFORGE_HOST, "prod-arc-maint-01"):
                for command in (wire, "admit " + wire, sitting, "job-start " + wire):
                    with (
                        mock.patch.object(client, "trusted_file", side_effect=AssertionError("credential boundary reached")),
                        self.assertRaises(client.Refused),
                    ):
                        client.request(command, {"machine_identity": identity})
            # Haven is admitted to the normal existing trust check, never supplied a token here.
            for command in (wire, "admit " + wire, sitting):
                with (
                    mock.patch.object(client, "trusted_file", side_effect=RuntimeError("trust boundary")),
                    self.assertRaisesRegex(RuntimeError, "trust boundary"),
                ):
                    client.request(command, {"machine_identity": "prod-arc-haven", "gateway_host": "fixture.invalid",
                                            "openbao_addr": "https://fixture.invalid", "known_hosts": "/synthetic/trust"})

    def test_real_main_denies_other_accounts_and_extra_arguments_before_sudo(self):
        import io
        forced, _, _ = self.modules()
        wire = "openbao-operator-client-haven " + SHA
        for account, command in (("roboforge-operator", wire), ("aegis-operator", wire),
                                 ("arc-operator", wire + " --limit other"),
                                 ("arc-operator", wire + " --tags client"),
                                 ("arc-operator", "openbao-operator-client-haven main")):
            with (
                mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": command}, clear=True),
                mock.patch.object(forced.sys, "argv", [forced.__file__]),
                mock.patch.object(forced.pwd, "getpwuid", return_value=types.SimpleNamespace(pw_name=account)),
                mock.patch.object(forced.subprocess, "run") as run,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(forced.main(), 2)
            run.assert_not_called()

    def test_actual_ansible_source_is_controller_local_and_targets_remain_ssh(self):
        """Inspect stock connection contexts without opening SSH or running modules."""
        from pathlib import Path
        import pwd
        import shutil
        import sys
        import yaml

        sibling = Path(sys.executable).with_name("ansible-playbook")
        ansible = shutil.which("ansible-playbook") or (str(sibling) if sibling.is_file() else None)
        if not ansible:
            self.skipTest("Ansible runtime unavailable; no transport-context proof claimed")
        pin = yaml.safe_load(Path(self.ROOT, "versions.yaml").read_text())["python"]["ansible-core"]["version"]
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            (base / "home").mkdir()
            plugins = base / "action_plugins"
            plugins.mkdir()
            (plugins / "context_spy.py").write_text(r"""from ansible.plugins.action import ActionBase
from ansible.release import __version__
import json
class ActionModule(ActionBase):
    TRANSFERS_FILES = False
    _requires_connection = False
    def run(self, tmp=None, task_vars=None):
        result = dict(name=self._task.name, version=__version__,
                      transport=self._connection.transport,
                      remote_addr=self._play_context.remote_addr,
                      remote_user=self._play_context.remote_user,
                      port=self._play_context.port, become=self._play_context.become,
                      controller_user=getattr(self._connection, 'default_user', None))
        with open(self._task.args['result_file'], 'a') as output:
            output.write(json.dumps(result) + '\n')
        return dict(changed=False)
""")
            play = yaml.safe_load(Path(self.ROOT, self.PLAY).read_text())[0]
            # Keep ALL production play SSH vars, delegation, become and task vars.
            # Replace only stat/copy actions: the inspector never calls a connection.
            inspected = []
            results = base / "contexts.jsonl"
            for task in play["tasks"]:
                module = next(key for key in task if key.startswith("ansible.builtin."))
                if module in ("ansible.builtin.stat", "ansible.builtin.copy"):
                    del task[module]
                    task["context_spy"] = {"result_file": str(results)}
                    inspected.append(task)
            play["tasks"] = inspected
            path = base / "haven.yml"
            path.write_text(yaml.safe_dump([play], sort_keys=False))
            inventory = base / "inventory.yml"
            inventory.write_text("all:\n  hosts:\n    prod-arc-haven:\n")
            cfg = base / "ansible.cfg"
            cfg.write_text("[defaults]\nretry_files_enabled=False\n")
            env = {"PATH": os.environ["PATH"], "HOME": str(base / "home"), "LANG": "C.UTF-8",
                   "ANSIBLE_CONFIG": str(cfg), "ANSIBLE_LOCAL_TEMP": str(base / "local-temp"),
                   "ANSIBLE_NOCOLOR": "1"}
            run = subprocess.run([ansible, "-i", str(inventory), str(path)], cwd=base, env=env,
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            rows = [json.loads(line) for line in results.read_text().splitlines()]
            self.assertEqual([row["name"] for row in rows], [task["name"] for task in inspected])
            self.assertEqual(len(rows), 4)
            for row in rows:
                self.assertEqual(row["version"], str(pin), "transport proof requires the pinned Ansible")
            before, source, copy, after = rows
            self.assertEqual((source["transport"], source["remote_addr"], source["become"]),
                             ("local", "localhost", False))
            # Stock local transport runs as this controller uid, not ansible_user.
            self.assertEqual(source["controller_user"], pwd.getpwuid(os.geteuid()).pw_name)
            for row in (before, copy, after):
                self.assertEqual((row["transport"], row["remote_addr"], row["remote_user"],
                                  row["port"], row["become"]),
                                 ("ssh", "prod-arc-haven", "deploy", 2222, True))

    def test_actual_ansible_private_client_check_copy_and_idempotence(self):
        """Actual modules, no SSH/live path: only uid, transport and path prefixes translated."""
        import hashlib
        from pathlib import Path
        import shutil
        import yaml
        import sys
        sibling=Path(sys.executable).with_name("ansible-playbook")
        ansible=shutil.which("ansible-playbook") or (str(sibling) if sibling.is_file() else None)
        if not ansible:self.skipTest("Ansible runtime unavailable; no module/copy acceptance claimed")
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);playdir=base/"ansible/playbooks";playdir.mkdir(parents=True)
            payload=base/"scripts/gateway/operator-client.py";payload.parent.mkdir(parents=True)
            payload.write_bytes(Path(self.ROOT,self.CLIENT).read_bytes())
            target=base/"managed-client.py";target.write_text("# prior fixture client\n");target.chmod(0o644)
            original=target.read_bytes()
            play=yaml.safe_load(Path(self.ROOT,self.PLAY).read_text())[0]
            play['become']=False
            play['vars'].update(ansible_connection='local',ansible_host='localhost',ansible_user=str(os.getuid()))
            for task in play['tasks']:
                for module in ('ansible.builtin.stat','ansible.builtin.copy'):
                    if module in task:
                        for field in ('path','dest'):
                            if task[module].get(field)=='/usr/local/libexec/arc-operator-client.py':task[module][field]=str(target)
                if 'ansible.builtin.copy' in task:
                    task['ansible.builtin.copy'].update(owner=str(os.getuid()),group=str(os.getgid()))
                if 'ansible.builtin.assert' in task:
                    task['ansible.builtin.assert']['that']=[line.replace(' == 0',' == '+str(os.getuid())) if '.uid' in line else line.replace(' == 0',' == '+str(os.getgid())) if '.gid' in line else line for line in task['ansible.builtin.assert']['that']]
            path=playdir/'haven.yml';path.write_text(yaml.safe_dump([play],sort_keys=False))
            inventory=base/'inventory.yml';inventory.write_text('all:\n  hosts:\n    prod-arc-haven:\n')
            cfg=base/'ansible.cfg';cfg.write_text('[defaults]\ninterpreter_python=/usr/bin/python3\nretry_files_enabled=False\n')
            env={'PATH':os.environ['PATH'],'HOME':str(base/'home'),'LANG':'C.UTF-8','ANSIBLE_CONFIG':str(cfg),
                 'ANSIBLE_LOCAL_TEMP':str(base/'local-temp'),'ANSIBLE_REMOTE_TEMP':str(base/'remote-temp'),'ANSIBLE_NOCOLOR':'1'}
            for flags,changed in ((['--check','--diff'],1),([],1),([],0)):
                run=subprocess.run([ansible,'-i',str(inventory),str(path),*flags],cwd=base,env=env,capture_output=True,text=True,timeout=60)
                self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                self.assertRegex(run.stdout,r'changed='+str(changed)+r'\b')
                if flags:self.assertEqual(target.read_bytes(),original)
                else:
                    self.assertEqual(hashlib.sha256(target.read_bytes()).digest(),hashlib.sha256(payload.read_bytes()).digest())
                    self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o644)

    def test_playbook_has_exactly_one_mutator_and_hash_metadata_readback(self):
        import yaml
        with open(os.path.join(self.ROOT, self.PLAY)) as f:
            plays = yaml.safe_load(f)
        self.assertEqual(len(plays), 1)
        play = plays[0]
        self.assertEqual(set(play), {"name", "hosts", "gather_facts", "become", "vars", "tasks"})
        self.assertEqual((play["hosts"], play["gather_facts"], play["become"]), ("prod-arc-haven", False, True))
        self.assertEqual(play["vars"]["ansible_host"], "prod-arc-haven")
        self.assertIn("StrictHostKeyChecking=yes", play["vars"]["ansible_ssh_args"])
        self.assertIn("UpdateHostKeys=no", play["vars"]["ansible_ssh_args"])
        self.assertIn("CheckHostIP=no", play["vars"]["ansible_ssh_args"])
        modules = [next(key for key in task if key.startswith("ansible.builtin.")) for task in play["tasks"]]
        self.assertEqual(modules, ["ansible.builtin.stat", "ansible.builtin.assert", "ansible.builtin.stat",
                                   "ansible.builtin.assert", "ansible.builtin.copy", "ansible.builtin.stat",
                                   "ansible.builtin.assert", "ansible.builtin.debug"])
        for task in play["tasks"]:
            self.assertFalse(set(task) & {"notify", "loop", "with_items", "include_tasks", "check_mode", "ignore_errors"})
        copy = play["tasks"][4]["ansible.builtin.copy"]
        self.assertEqual(copy, {"src": "{{ playbook_dir }}/../../scripts/gateway/operator-client.py",
                                "dest": "/usr/local/libexec/arc-operator-client.py", "owner": "root", "group": "root",
                                "mode": "0644", "follow": False, "backup": False})
        after = play["tasks"][5]["ansible.builtin.stat"]
        self.assertEqual(after["path"], copy["dest"])
        self.assertEqual(after["checksum_algorithm"], "sha256")
        self.assertFalse(after["follow"])
        proof = play["tasks"][6]
        self.assertEqual(proof["when"], "not ansible_check_mode")
        assertions = proof["ansible.builtin.assert"]["that"]
        self.assertIn("arc_operator_client_after.stat.mode == '0644'", assertions)
        self.assertIn("arc_operator_client_after.stat.uid == 0", assertions)
        self.assertIn("arc_operator_client_after.stat.gid == 0", assertions)
        self.assertIn("arc_operator_client_after.stat.checksum == arc_operator_client_source.stat.checksum", assertions)

if __name__ == "__main__":
    unittest.main()
