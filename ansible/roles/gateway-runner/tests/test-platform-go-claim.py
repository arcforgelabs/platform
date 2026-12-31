#!/usr/bin/python3 -I
"""Offline tests for platform-go-claim (#1306 step 1). No sudo, window or provider.

Gate: one go hash, root only. Exit 0 only when the window answers that this
hash had its turn now (or, with --check, that it lists it); every other answer,
no window or an unsafe window folder is exit 5. A fake window stands in for
mint-token --job-approval window on a real unix socket.
"""
import runpy
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import socket
import tempfile
import threading
import unittest

import yaml
from unittest.mock import patch

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("go_claim", str(FILES / "platform-go-claim"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
NAME = "e" * 64


class GoClaim(unittest.TestCase):
    def setUp(self):
        # Unit wires use real selector bytes; layout tests below install them
        # at the role-owned libexec path in a private temporary host.
        self.forced = patch.object(m, "FORCED_COMMAND", str(FILES / "platform-operator-command"))
        self.forced.start()
        self.addCleanup(self.forced.stop)

    def window(self, answer):
        directory = tempfile.mkdtemp()
        os.chmod(directory, 0o700)
        self.addCleanup(shutil.rmtree, directory, True)
        path = os.path.join(directory, "socket")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(path)
        server.listen(1)
        self.addCleanup(server.close)
        asked = []
        def serve():
            conn, _ = server.accept()
            with conn:
                asked.append(json.loads(conn.makefile("rb").readline()))
                conn.sendall(json.dumps(answer).encode() + b"\n")
        threading.Thread(target=serve, daemon=True).start()
        return path, asked

    def run_main(self, argv, path, euid=0):
        """As root: the window folder reads as root-owned (the real one is, under /run)."""
        real = os.lstat
        def lstat(target, *a, **k):
            info = list(real(target, *a, **k))
            info[4] = 0
            return os.stat_result(info)
        err = io.StringIO()
        with patch.object(m.os, "geteuid", return_value=euid), patch.object(m.os, "lstat", side_effect=lstat), \
                contextlib.redirect_stderr(err):
            return m.main(argv, path), err.getvalue()

    def test_profile_owner_wire_requires_exact_box_and_sha(self):
        sha = "a" * 40
        self.assertEqual(m.owner_wire("platform-customer-gateway", ["bubblewrap-profile", TEAM_BOX, sha]),
                         f"customer-bubblewrap-profile {TEAM_BOX} " + sha)
        for args in (["bubblewrap-profile", "c0test", sha], ["bubblewrap-profile", TEAM_BOX, "main"],
                     ["bubblewrap-profile", TEAM_BOX, sha, "--force"]):
            self.assertIsNone(m.owner_wire("platform-customer-gateway", args))

    def test_source_reuse_keeps_runtime_permission_and_credential_keys(self):
        sha = "a" * 40
        self.assertFalse(m.operation_requires_go("platform-customer-gateway", ["users", TEAM_BOX, sha]))
        self.assertTrue(m.operation_requires_go("platform-customer-gateway", ["restore-test", TEAM_BOX, sha]))
        self.assertTrue(m.operation_requires_go("platform-customer-gateway", ["roboforge-groups-recover-drained", TEAM_BOX, sha]))
        self.assertTrue(m.operation_requires_go("platform-customer-gateway", ["roboforge-install", TEAM_BOX, sha]))
        self.assertTrue(m.operation_requires_go("platform-role-self", [sha]))

    def test_existing_special_reviewed_wires_preserve_exact_source_plan_and_runtime_gate(self):
        sha, ident = "a" * 40, "b" * 64
        jobs = [(["warp-profile", sha], "1118 warp-profile-apply " + sha, True),
                (["leak-guard-environment-plan", sha], "1646 leak-guard-environment-plan " + sha, False),
                (["leak-guard-environment-apply", sha, ident], "1646 leak-guard-environment-apply " + sha + " " + ident, True),
                (["leak-guard-environment-reconcile", sha, ident], "1646 leak-guard-environment-reconcile " + sha + " " + ident, False)]
        for args, wire, gated in jobs:
            with self.subTest(args=args):
                self.assertEqual(m.owner_wire("platform-reviewed-apply", args), wire)
                self.assertEqual(m.operation_requires_go("platform-reviewed-apply", args), gated)
                forced = m.forced_routes()
                rows = forced.route(wire)
                self.assertEqual(forced.needs_go(rows), gated)
                self.assertEqual(forced.owner_go(rows), gated)
                self.assertIsNone(forced.gate(wire, rows))
                for bad in ([*args, "--other"], [args[0], "main", *args[2:]]):
                    self.assertIsNone(m.owner_wire("platform-reviewed-apply", bad))
        self.assertIsNone(m.owner_wire("platform-reviewed-apply", ["leak-guard-environment-apply", sha, "b" * 63]))

    def test_historical_bootstrap_role_admission_then_new_selector_sitting(self):
        loader = importlib.machinery.SourceFileLoader("bootstrap_selector", str(FILES / "platform-operator-command"))
        forced = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(forced)
        current_ungated = forced.UNGATED
        current_needs = forced.needs_go
        current_sitting = forced.sitting_rows
        # Preserve historical source rather than infer old admission from a
        # fixture installer or today's owner policy.
        old = (FILES.parent / "tests/fixtures/pre-snapshot-selector-admission.py").read_text()
        sha = "a" * 40
        wire = "role-run " + sha
        rows = forced.route(wire)
        self.assertEqual(rows, [("/usr/local/sbin/platform-role-self", sha)])
        exec(compile(old, "pre-snapshot-selector-admission.py", "exec"), forced.__dict__)
        self.assertFalse(forced.needs_go(rows))
        with self.assertRaisesRegex(ValueError, "only YubiKey wire"):
            forced.sitting_rows("sitting - - | " + wire)
        # New selector/owner requires an exact new sitting. This is admission
        # proof, NOT evidence that a physical approval happened in this test.
        forced.UNGATED = current_ungated
        forced.needs_go = current_needs
        self.assertTrue(forced.needs_go(rows))
        self.assertIsNotNone(current_sitting("sitting - - | " + wire))

    def test_reset_id_wire_keeps_owner_claim_and_read_only_modes(self):
        sha, ident = "a" * 40, "b" * 64
        for args, gate in ((["c0test-reset", sha, ident], True),
                           (["c0test-reset-plan", sha], False),
                           (["c0test-reset-reconcile", sha, ident], False)):
            self.assertEqual(m.owner_wire("platform-reviewed-apply", args), " ".join(args))
            self.assertEqual(m.operation_requires_go("platform-reviewed-apply", args), gate)
        for args in (["c0test-reset", sha], ["c0test-reset", sha, "main"],
                     ["c0test-reset-reconcile", sha], ["c0test-reset-view", sha, ident]):
            self.assertIsNone(m.owner_wire("platform-reviewed-apply", args))

    def test_owner_wire_is_exact_and_cannot_be_a_generic_token(self):
        sha = "a" * 40
        self.assertEqual(m.owner_wire("platform-role-self", [sha]), "role-run " + sha)
        self.assertEqual(m.owner_wire("platform-role-self", ["tools", sha]), "tools-run " + sha)
        self.assertEqual(m.owner_wire("platform-customer-gateway", ["apply", TEAM_BOX, sha]), f"customer-apply {TEAM_BOX} " + sha)
        for tool, args in (("platform-role-self", ["main"]), ("platform-role-self", ["tools", "stable"]),
                           ("platform-role-self", [sha, "extra"]), ("platform-batch", ["run", "journal", sha]),
                           ("platform-customer-gateway", ["update", TEAM_BOX, sha]),
                           ("platform-customer-gateway", ["apply", TEAM_BOX, sha, "--data", sha])):
            self.assertIsNone(m.owner_wire(tool, args), (tool, args))
            with patch.object(m.subprocess, "run") as run, self.assertRaises(ValueError):
                m.require_owner(tool, args)
            run.assert_not_called()
        with patch.object(m.subprocess, "run", return_value=type("Result", (), {"returncode": 5})()) as run:
            with self.assertRaisesRegex(ValueError, "required YubiKey"):
                m.require_owner("platform-role-self", [sha])
            self.assertEqual(run.call_args.args[0][-2:], ["--owner", m.hashlib.sha256(("go:role-run " + sha).encode()).hexdigest()])
            self.assertNotIn("SUDO_USER", run.call_args.kwargs["env"])

    def test_connector_jobs_require_an_open_journal(self):
        loader = importlib.machinery.SourceFileLoader("forced_connector_journal", str(FILES / "platform-operator-command"))
        forced = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(forced)
        for operation in ("install", "failover"):
            wire = f"keycloak-connector-{operation} " + "a" * 40
            with self.assertRaisesRegex(ValueError, "requires a detached job in an open journal"):
                forced.start_job(wire, "arc-operator")

    def test_owner_wires_round_trip_the_actual_forced_routes(self):
        loader = importlib.machinery.SourceFileLoader("forced_owner_claim", str(FILES / "platform-operator-command"))
        forced = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(forced)
        sha = "a" * 40
        wires = [kind + " " + sha for kind in ("role-run", "tools-run", "role-check",
                 "1585 roboforge-install", "1585 roboforge-withdraw", "1585 roboforge-groups-recover-drained",
                 f"1585 roboforge-repair-output-{TEAM_BOX}", f"1534 support-ssh-apply-{TEAM_BOX}",
                 f"1722 hooks-apply {TEAM_BOX}", f"1842 warp-apply {TEAM_BOX}", "1118 warp-profile-apply",
                 "keycloak-connector-install", "keycloak-connector-failover", "keycloak-connector-token-check",
                 "keycloak-connector-token-sync", "keycloak-tunnel-rotate")]
        wires += ["1646 leak-guard-environment-apply " + sha + " " + "b" * 64]
        wires += ["customer-" + mode + f" {TEAM_BOX} " + sha for mode in (
            "check", "apply", "users", "sandbox-test", "backup-now", "restore-test", "bubblewrap-only", "bubblewrap-audit")]
        wires += ["customer-check c0test " + sha, "customer-users b4x9tz " + sha,
                  "wazuh-agent-gateway " + sha, "wazuh-agent-gateway-check " + sha,
                  "wazuh-manager " + sha, "wazuh-manager-check " + sha,
                  "staff-keycloak-check " + sha, "keycloak-playbook " + sha,
                  "openbao-agent-check " + sha, "1166 console-migrate " + sha]
        for wire in wires:
            rows = forced.commands(wire)
            tool, *args = rows[0]
            with self.subTest(wire=wire):
                self.assertEqual(m.owner_wire(os.path.basename(tool), args), wire)
                self.assertEqual(forced.needs_go(rows), (forced.lane_key(rows) != "customer-gateway.users" and (TEAM_BOX in wire or "roboforge" in wire or (rows[0][0] not in forced.NO_GO and forced.lane_key(rows) not in forced.UNGATED))))
                self.assertTrue(forced.owner_go(rows))
                self.assertIsNone(forced.gate(wire, rows))
                if (args[0] in forced.KEYCLOAK_TUNNEL_STEPS
                        or wire.startswith(("1118 warp-profile-apply ", "1646 leak-guard-environment-apply "))):
                    self.assertTrue(forced.admitted(rows, "arc-operator"))
                    self.assertFalse(forced.admitted(rows, "roboforge-operator"))
                else:
                    self.assertTrue(forced.admitted(rows, "roboforge-operator"))

    def test_only_this_turn_runs_the_job(self):
        for args in ([NAME], ["--owner", NAME]):
            path, asked = self.window({"go_granted": NAME})
            code, err = self.run_main(args, path)
            self.assertEqual((code, asked), (0, [{"go": NAME}]))
            self.assertIn("covers this YubiKey job", err)

    def test_any_other_answer_runs_nothing(self):
        for answer in ({"refused": "x"}, {"go_granted": "0" * 64}, {}, {"listed": True}):
            path, asked = self.window(answer)
            with self.subTest(answer=answer):
                code, err = self.run_main([NAME], path)
                self.assertEqual(code, m.REFUSED)
                self.assertIn("nothing ran", err)
        self.assertEqual(self.run_main([NAME], "/nonexistent/socket")[0], m.REFUSED)

    def test_check_asks_without_a_turn(self):
        for answer, code in (({"listed": True}, 0), ({"listed": False}, m.REFUSED), ({"go_granted": NAME}, m.REFUSED)):
            path, asked = self.window(answer)
            with self.subTest(answer=answer):
                self.assertEqual(self.run_main(["--check", NAME], path)[0], code)
                self.assertEqual(asked, [{"go_check": NAME}])

    def test_bad_input_non_root_and_an_open_folder_refuse(self):
        for argv in ([], ["E" * 64], [NAME, NAME], ["--check"], ["--check", NAME, "x"], [NAME + "\n"], ["--go", NAME]):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_main(argv, "/unused")[0], 2)
        self.assertEqual(self.run_main([NAME], "/unused", euid=1000)[0], 2)
        path, asked = self.window({"go_granted": NAME})
        os.chmod(os.path.dirname(path), 0o755)
        self.assertEqual(self.run_main([NAME], path)[0], m.REFUSED)
        self.assertEqual(asked, [])

class InstalledOwnerLayout(unittest.TestCase):
    """Real installed bytes at manifest destinations under a temporary host root.

    Only the absolute host prefix is redirected, not the loader or routes.
    This proves layout without privileged installs, credentials or providers.
    """
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        role = FILES.parent
        defaults = yaml.safe_load((role / "defaults/main.yml").read_text())
        self.plain = set(defaults["platform_shelf_plain"])
        tools = defaults["platform_shelf_tools"] + [
            dict(item, dir="sbin") for item in defaults["platform_mint_scripts"]]
        self.claim_item = next(item for item in tools if item["dest"] == "platform-go-claim")
        # The fixed selector is installed for every gateway, even without a
        # certificate identity. Follow the actual role task and default path.
        tasks = yaml.safe_load((role / "tasks/scripts.yml").read_text())
        selector_task = next(task for task in tasks
                             if task.get("ansible.builtin.copy", {}).get("src") == "platform-operator-command")
        self.assertNotIn("when", selector_task)
        selector = selector_task["ansible.builtin.copy"]
        destination = selector["dest"].replace("{{ platform_libexec_dir }}", defaults["platform_libexec_dir"])
        self.assertEqual(destination, "/usr/local/libexec/platform-runner/platform-operator-command")
        self.selector_path = self.root / destination.lstrip("/")
        self.selector_path.parent.mkdir(parents=True)
        shutil.copyfile(FILES / selector["src"], self.selector_path)
        self.claim_subpath = Path("sbin" if self.claim_item["dir"] == "sbin"
                                  else "libexec/platform-runner") / self.claim_item["dest"]
        self.fixed_claim = self.root / "usr/local" / self.claim_subpath
        self.fixed_claim.parent.mkdir(parents=True, exist_ok=True)
        self.tools = self.root / "opt/platform-tools"
        self.tools.mkdir(parents=True)

    def copy_claim(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FILES / self.claim_item["dest"], path)

    def load_claim(self, path):
        loader = importlib.machinery.SourceFileLoader("installed_claim", str(path))
        claim = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(claim)
        self.assertEqual(self.root / claim.FORCED_COMMAND.lstrip("/"), self.selector_path)
        claim.FORCED_COMMAND = str(self.selector_path)
        return claim

    def assert_role_wires(self, claim):
        sha = "a" * 40
        for args, wire in (([sha], "role-run "), (["tools", sha], "tools-run "),
                           (["check", sha], "role-check ")):
            with self.subTest(args=args):
                self.assertEqual(claim.owner_wire("platform-role-self", args), wire + sha)
        self.assertIsNone(claim.owner_wire("platform-role-self", ["main"]))
        self.assertIsNone(claim.owner_wire("platform-role-self", ["tools", sha, "extra"]))

    def test_plain_bootstrap_uses_fixed_libexec_not_a_sbin_sibling(self):
        self.copy_claim(self.fixed_claim)
        (self.fixed_claim.parent / "platform-operator-command").write_text(
            "raise AssertionError('untrusted sbin selector loaded')\n")
        self.assert_role_wires(self.load_claim(self.fixed_claim))

    def test_old_shelf_keeps_claim_but_uses_fixed_selector_after_current_moves_or_breaks(self):
        old_root = self.tools / "releases" / ("a" * 40)
        new_root = self.tools / "releases" / ("b" * 40)
        old, new = old_root / self.claim_subpath, new_root / self.claim_subpath
        self.copy_claim(old)
        self.copy_claim(new)
        current = self.tools / "current"
        current.symlink_to(old_root)
        self.fixed_claim.symlink_to(current / self.claim_subpath)
        # Jobs resolve their tool once, before a later run moves current.
        claim = self.load_claim(self.fixed_claim.resolve())
        for target in (new_root, self.tools / "releases/missing"):
            current.unlink()
            current.symlink_to(target)
            self.assert_role_wires(claim)
            with patch.object(claim.subprocess, "run", return_value=type("Result", (), {"returncode": 0})()) as run:
                claim.require_owner("platform-role-self", ["a" * 40])
            self.assertEqual(run.call_args.args[0][2], str(old))
        # The active selector, never an old/candidate copy, is authoritative.
        with self.selector_path.open("a") as source:
            source.write("\ndef route(wire):\n    raise ValueError('route withdrawn')\n")
        self.assertIsNone(claim.owner_wire("platform-role-self", ["a" * 40]))

    def test_plain_role_repair_island_claim_survives_broken_current(self):
        # The plain role owner must not gain a shelf-linked dependency.
        self.assertIn("platform-role-self", self.plain)
        self.assertIn("platform-go-claim", self.plain,
                      "plain role-self cannot repair broken current through a shelf-linked claim")
        self.copy_claim(self.fixed_claim)
        (self.tools / "current").symlink_to(self.tools / "releases/missing")
        self.assert_role_wires(self.load_claim(self.fixed_claim))


if __name__ == "__main__":
    unittest.main()
