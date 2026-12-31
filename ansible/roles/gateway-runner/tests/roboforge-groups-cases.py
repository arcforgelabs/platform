"""Synthetic fixed team recovery boundary. No production, token reads or services."""
import runpy
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()

HERE = Path(__file__).resolve().parent
OWNER = HERE.parent / "files/platform-customer-gateway"
ROOT = HERE.parents[3]
loader = importlib.machinery.SourceFileLoader("groups_owner", str(OWNER))
pcg = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(pcg)
SERVER = "12345678-1234-1234-1234-123456789abc"
SHA = "a" * 40


class SourceIdentity(unittest.TestCase):
    def test_loaded_program_reexecs_after_public_shelf_link_switch(self):
        source = OWNER.read_bytes()
        class Reexec(Exception):
            pass
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old = root / "old-owner"
            new = root / "new-owner"
            public = root / "current-owner"
            old.write_bytes(source)
            replacement = source.replace(b"GID = 986\n", b"GID = 987\n")
            self.assertNotEqual(source, replacement)
            new.write_bytes(replacement)
            public.symlink_to(old)
            loaded = compile(public.read_bytes(), str(public), "exec")
            public.unlink()
            public.symlink_to(new)
            namespace = {"__file__": str(public), "__name__": "__main__"}
            arguments = [str(public), "roboforge-groups-inspect", TEAM_BOX, SHA]
            with patch.object(sys, "argv", arguments), patch.object(os, "execv", side_effect=Reexec) as reexec:
                with self.assertRaises(Reexec):
                    exec(loaded, namespace)
            reexec.assert_called_once_with(sys.executable, [sys.executable, "-I", str(new), *arguments[1:]])
            self.assertNotIn("INSTALLED_SOURCE", namespace)
            # The resolved program remains stable after another public-link switch.
            public.unlink()
            public.symlink_to(old)
            resolved = {"__file__": str(new), "__name__": "source_identity_test"}
            exec(compile(new.read_bytes(), str(new), "exec"), resolved)
            self.assertEqual(resolved["INSTALLED_SOURCE"], replacement)
            self.assertIn("GID = 987\n", resolved["ROBOFORGE_GROUPS"])


class Worker(unittest.TestCase):
    def exercise(self, mode="recover-drained", fault=None, current=False):
        ns = {}
        exec(compile(pcg.ROBOFORGE_GROUPS, "reviewed-worker", "exec"), ns)
        calls, reads = [], []
        state = {"manager": 101, "gateway": 201, "refreshed": current, "starts": 0, "shows": 0}
        def opened(path, *args, **kwargs):
            reads.append(path)
            if path == "/proc/self/cgroup":
                return io.StringIO("0::/system.slice/roboforge-groups.service" if fault != "scope" else "0::/user.slice/user-1002.slice")
            if path.startswith("/proc/") and path.endswith("/status"):
                fresh = state["refreshed"] and fault != "missing-group"
                if fault == "gateway-stale" and "/201/" in path:
                    fresh = False
                if fault == "gateway-fresh" and "/201/" in path:
                    fresh = True
                uid = 1003 if fault == "process-uid" else 1002
                return io.StringIO("Uid:\t" + " ".join([str(uid)] * 4) + "\nGroups:\t1002" + (" 986" if fresh else "") + "\n")
            raise AssertionError("unexpected file read: " + path)
        def run(argv, **kw):
            calls.append((argv, kw))
            if argv == ["/usr/bin/hostnamectl", "--static"]:
                out = "wrong-host" if fault == "hostname" else f"prod-gw-{TEAM_BOX}-01"
            elif argv == ["/usr/bin/cloud-init", "query", "instance_id"]:
                out = "wrong-instance" if fault == "instance" else SERVER
            elif argv[:3] == ["/usr/bin/python3", "-I", "-c"]:
                self.assertEqual(kw["user"], 1002)
                self.assertEqual(kw["extra_groups"], [1002, 986])
                self.assertIn("os.access", argv[-1])
                out = "0" if fault == "access" else "1"
            elif argv == ["/usr/bin/systemctl", "is-active", "openbao-agent.service"]:
                out = "active"
            elif argv == ["/usr/bin/systemctl", "restart", "user@1002.service"]:
                state["manager"] = 111 if fault != "same-pid" else 101
                state["refreshed"] = True
                if fault in ("restart-timeout", "restart-pending"):
                    raise subprocess.TimeoutExpired(argv, 55)
                out = ""
            elif argv == ["/usr/bin/systemctl", "list-jobs", "user@1002.service", "--no-legend", "--no-pager", "--plain"]:
                out = "123 user@1002.service stop running" if fault == "restart-pending" and state["refreshed"] else ""
            elif argv[:3] == ["/usr/bin/systemctl", "show", "user@1002.service"]:
                state["shows"] += 1
                if fault == "concurrent-refresh" and state["shows"] == 2:
                    state.update(manager=111, refreshed=True)
                out = "ActiveState=active\nMainPID=" + str(state["manager"])
            elif argv[0] == "/usr/sbin/runuser" and argv[-2:] == ["start", "openclaw-gateway.service"]:
                state["starts"] += 1
                if fault == "start-fails" or fault == "first-start-fails" and state["starts"] == 1:
                    raise subprocess.TimeoutExpired(argv, 35)
                state["gateway"] = 211
                out = ""
            elif argv[0] == "/usr/sbin/runuser" and "show" in argv:
                out = ("LoadState=loaded\nActiveState=" + ("inactive" if fault == "inactive" else "active")
                       + "\nSubState=running\nMainPID=" + str(state["gateway"])
                       + "\nUnitFileState=" + ("enabled" if fault == "enablement" and state["starts"] else "disabled"))
            else:
                raise AssertionError("unexpected command: " + repr(argv))
            return types.SimpleNamespace(returncode=0, stdout=out.encode())
        def lstat(path):
            directory = path == "/run/openbao-agent"
            return types.SimpleNamespace(st_uid=900, st_gid=986,
                st_mode=(stat.S_IFDIR | 0o750) if directory else ((stat.S_IFLNK if fault == "symlink" else stat.S_IFREG) | (0o644 if fault == "permissions" else 0o640)))
        def user(name):
            return types.SimpleNamespace(pw_uid=1003 if name == "openclaw" and fault == "mapping" else
                                         1002 if name == "openclaw" or name == "arcforge" and fault == "ssh-uid" else
                                         1000 if name == "arcforge" else 900,
                                         pw_gid=1002 if name == "openclaw" else 986)
        real_open, real_stat = os.open, os.fstat
        with tempfile.TemporaryDirectory() as folder, contextlib.ExitStack() as stack:
            stack.enter_context(patch("builtins.open", side_effect=opened))
            stack.enter_context(patch.object(ns["os"], "geteuid", return_value=0))
            stack.enter_context(patch.object(ns["os"], "getgrouplist", return_value=[1002, 986]))
            stack.enter_context(patch.object(ns["os"], "lstat", side_effect=lstat))
            stack.enter_context(patch.object(ns["os"], "open", side_effect=lambda path, flags, mode: real_open(folder + "/lock", flags, mode)))
            stack.enter_context(patch.object(ns["os"], "fstat", side_effect=lambda fd: types.SimpleNamespace(st_uid=0, st_mode=real_stat(fd).st_mode)))
            stack.enter_context(patch.object(ns["pwd"], "getpwnam", side_effect=user))
            stack.enter_context(patch.object(ns["grp"], "getgrnam", side_effect=lambda name: types.SimpleNamespace(gr_gid=986 if name == "openbao-token" else 1002)))
            stack.enter_context(patch.object(ns["socket"], "gethostname", return_value=f"prod-gw-{TEAM_BOX}-01"))
            stack.enter_context(patch.object(ns["subprocess"], "run", side_effect=run))
            stack.enter_context(patch.object(ns["signal"], "signal"))
            if fault == "lock":
                # Real independent open-file descriptions contend in the kernel;
                # a pretend exception would not prove this lock's exclusivity.
                held = real_open(folder + "/lock", os.O_CREAT | os.O_RDWR, 0o600)
                ns["fcntl"].flock(held, ns["fcntl"].LOCK_EX | ns["fcntl"].LOCK_NB)
                stack.callback(os.close, held)
            output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            code = ns["main"](mode, SERVER)
            result = json.loads(output.getvalue())
        pcg.valid_group_receipt(result)
        self.assertNotIn("/run/openbao-agent/token", reads)
        self.assertEqual(result["gateway_exec_acceptance"], "not-tested")
        self.assertFalse(any(any(i in ("enable", "disable", "chmod", "chown") for i in argv) for argv, _ in calls))
        return code, result, [argv for argv, _ in calls]

    def test_inspect_does_not_stop_or_start_anything(self):
        code, result, calls = self.exercise("inspect")
        self.assertEqual((code, result["state"]), (0, "inspected"))
        self.assertFalse(any("restart" in c or "start" in c for c in calls))

    def test_stale_manager_refreshes_and_starts_existing_disabled_gateway(self):
        code, result, calls = self.exercise()
        self.assertEqual((code, result["state"]), (0, "recovered-host-only"))
        self.assertEqual(result["before"]["enablement"], result["after"]["enablement"])
        self.assertNotEqual(result["before"]["manager_pid"], result["after"]["manager_pid"])
        self.assertTrue(result["after"]["gateway_has_group"])
        self.assertEqual(sum("restart" in c for c in calls), 1)
        self.assertEqual(sum("start" in c for c in calls), 1)

    def test_current_manager_is_not_restarted(self):
        code, result, calls = self.exercise(current=True)
        self.assertEqual((code, result["state"]), (0, "already-current"))
        self.assertFalse(any("restart" in c or "start" in c for c in calls))

    def test_preconditions_and_lock_refuse_without_interruption(self):
        for fault in ("hostname", "instance", "scope", "process-uid", "permissions", "symlink", "mapping", "ssh-uid", "access", "inactive", "lock", "gateway-fresh", "concurrent-refresh"):
            with self.subTest(fault=fault):
                code, result, calls = self.exercise(fault=fault)
                self.assertEqual((code, result["state"]), (1, "refused"))
                self.assertFalse(any("restart" in c or "start" in c for c in calls))
        code, result, calls = self.exercise(fault="gateway-stale", current=True)
        self.assertEqual((code, result["state"]), (1, "refused"))
        self.assertFalse(any("restart" in c or "start" in c for c in calls))

    def test_pending_restart_is_uncertain_and_never_races_user_start(self):
        code, result, calls = self.exercise(fault="restart-pending")
        self.assertEqual((code, result["state"], result["service_recovery"]), (1, "partial-uncertain", "uncertain"))
        self.assertEqual(sum("restart" in c for c in calls), 1)
        self.assertFalse(any("start" in c for c in calls))

    def test_partial_failures_attempt_only_supervised_service_recovery(self):
        for fault in ("restart-timeout", "same-pid", "missing-group", "first-start-fails", "start-fails", "enablement"):
            with self.subTest(fault=fault):
                code, result, calls = self.exercise(fault=fault)
                self.assertEqual((code, result["state"]), (1, "partial-uncertain"))
                self.assertEqual(sum("restart" in c for c in calls), 1)
                self.assertGreaterEqual(sum("start" in c for c in calls), 1)
                self.assertEqual(result["service_recovery"], "uncertain" if fault == "start-fails" else "active")


class Transport(unittest.TestCase):
    def test_receipt_cannot_claim_recovery_without_its_postconditions(self):
        state = {"state": "recovered-host-only", "before": None, "after": None,
                 "service_recovery": "not-needed", "gateway_exec_acceptance": "not-tested"}
        with self.assertRaises(ValueError):
            pcg.valid_group_receipt(state)

    def test_entry_is_fixed_and_named(self):
        for mode in pcg.GROUP_MODES:
            self.assertEqual(pcg.parse([mode, TEAM_BOX, SHA]), (mode, TEAM_BOX, SHA, ""))
            for argv in ([mode, "c0test", SHA], [mode, TEAM_BOX, "main"], [mode, TEAM_BOX, SHA, "/tmp/x"]):
                with self.assertRaises(SystemExit):
                    pcg.parse(argv)

    def test_transport_custody_bytes_and_response_filter(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            reviewed = dest / "ansible/roles/gateway-runner/files/platform-customer-gateway"
            reviewed.parent.mkdir(parents=True)
            reviewed.write_bytes(pcg.INSTALLED_SOURCE)
            enrollment = dest / f"hosts/prod-gw-{TEAM_BOX}-01/operator-enrollment.json"
            enrollment.parent.mkdir(parents=True)
            manifest = pcg.roboforge_enrollment(ROOT, {"host": f"prod-gw-{TEAM_BOX}-01"})
            manifest["server_id"] = SERVER
            enrollment.write_text(json.dumps(manifest))
            receipt = {"state": "refused", "before": None, "after": None,
                       "service_recovery": "not-needed", "gateway_exec_acceptance": "not-tested"}
            def run(argv, **kw):
                self.assertEqual(argv[0], "/usr/bin/ssh")
                self.assertIn("StrictHostKeyChecking=yes", argv)
                self.assertIn("GlobalKnownHostsFile=/dev/null", argv)
                self.assertIn("IdentityAgent=none", argv)
                self.assertIn("PasswordAuthentication=no", argv)
                self.assertIn("ControlPath=none", argv)
                self.assertIn("--system", argv[-1])
                self.assertIn("--property=RuntimeMaxSec=180", argv[-1])
                self.assertIn("--property=User=root", argv[-1])
                self.assertEqual(kw["pass_fds"], (11, 12))
                self.assertEqual(kw["timeout"], 270)
                self.assertIn(SERVER.encode(), kw["input"])
                self.assertNotIn(b"SYNTHETIC-SECRET", kw["input"])
                compile(kw["input"], "fixed-remote-payload", "exec")
                kw["stdout"].write(json.dumps(receipt).encode())
                return types.SimpleNamespace(returncode=1)
            with patch.object(pcg, "roboforge_binding", return_value={"server_id": SERVER, "host": f"prod-gw-{TEAM_BOX}-01"}), \
                    patch.object(pcg, "roboforge_provider_id", return_value=SERVER) as provider, \
                    patch.object(pcg, "pinned_roboforge_env", return_value={"SYNTHETIC-SECRET": "not-in-argv"}), \
                    patch.object(pcg.subprocess, "run", side_effect=run) as ssh, \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(pcg.run_roboforge_groups(folder, {}, pcg.GROUP_MODES[0], SHA, (11, 12)), 1)
                self.assertEqual(json.loads(output.getvalue())["state"], "refused")
                receipt["secret"] = "SYNTHETIC-SECRET"
                with self.assertRaisesRegex(ValueError, "unavailable/uncertain"):
                    pcg.run_roboforge_groups(folder, {}, pcg.GROUP_MODES[0], SHA, (11, 12))
                receipt.pop("secret")
                receipt.update(state="inspected", before={"manager_pid": 101, "gateway_pid": 201,
                    "manager_has_group": False, "gateway_has_group": False, "enablement": "disabled"})
                output.seek(0)
                output.truncate()
                self.assertEqual(pcg.run_roboforge_groups(folder, {}, pcg.GROUP_MODES[0], SHA, (11, 12)), 1)
                self.assertEqual(json.loads(output.getvalue())["state"], "partial-uncertain")
                receipt.update(state="already-current")
                receipt["before"].update(manager_has_group=True, gateway_has_group=True)
                with self.assertRaisesRegex(ValueError, "does not match"):
                    pcg.run_roboforge_groups(folder, {}, pcg.GROUP_MODES[0], SHA, (11, 12))
                provider.return_value = "other-instance"
                count = ssh.call_count
                with self.assertRaisesRegex(ValueError, "identity mismatch"):
                    pcg.run_roboforge_groups(folder, {}, pcg.GROUP_MODES[0], SHA, (11, 12))
                self.assertEqual(ssh.call_count, count)
                reviewed.write_bytes(b"wrong installed bytes")
                with self.assertRaisesRegex(ValueError, "differs from reviewed"):
                    pcg.run_roboforge_groups(folder, {}, pcg.GROUP_MODES[0], SHA, (11, 12))
                self.assertEqual(ssh.call_count, count)

    def test_transport_timeout_is_not_a_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            reviewed = dest / "ansible/roles/gateway-runner/files/platform-customer-gateway"
            reviewed.parent.mkdir(parents=True)
            reviewed.write_bytes(pcg.INSTALLED_SOURCE)
            enrollment = dest / f"hosts/prod-gw-{TEAM_BOX}-01/operator-enrollment.json"
            enrollment.parent.mkdir(parents=True)
            manifest = pcg.roboforge_enrollment(ROOT, {"host": f"prod-gw-{TEAM_BOX}-01"})
            manifest["server_id"] = SERVER
            enrollment.write_text(json.dumps(manifest))
            with patch.object(pcg, "roboforge_binding", return_value={"server_id": SERVER, "host": f"prod-gw-{TEAM_BOX}-01"}), \
                    patch.object(pcg, "roboforge_provider_id", return_value=SERVER), \
                    patch.object(pcg, "pinned_roboforge_env", return_value={}), \
                    patch.object(pcg.subprocess, "run", side_effect=subprocess.TimeoutExpired("ssh", 270)) as ssh:
                with self.assertRaisesRegex(ValueError, "transport uncertain"):
                    pcg.run_roboforge_groups(folder, {}, pcg.GROUP_MODES[1], SHA, ())
                self.assertEqual(ssh.call_count, 1)


if __name__ == "__main__":
    unittest.main()
