"""Offline only. A fake service manager never starts a daemon or connects to a host."""
import contextlib
import hashlib
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import host_manager as manager
import staff_terminal as terminal

JOB = "maintenance-" + "1" * 32
OTHER = "maintenance-" + "2" * 32
INSTANCE = b"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
BOOT = b"bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
HOST = b"prod-gw-c00001-01"
PUBLIC = b"sk-ssh-ed25519@openssh.com Zml4dHVyZQ==\n"


class UnitReader(unittest.TestCase):
    def test_unknown_is_never_closed(self):
        unit = manager.units(JOB)[0]
        fields = dict(Id=unit, LoadState="loaded", ActiveState="inactive", SubState="dead",
                      MainPID="0", ControlPID="0", Job="", ControlGroup="")
        def read(**kw):
            text = "\n".join(k+"="+v for k,v in (fields | kw).items())
            with patch.object(manager, "systemctl", return_value=text):
                return manager.active(unit)
        self.assertFalse(read())
        self.assertTrue(read(ActiveState="active", SubState="running", MainPID="123", ControlGroup="/fixture"))
        for bad in (dict(Job="12"), dict(ControlGroup="/fixture"), dict(Id="other"), dict(MainPID="3"),
                    dict(LoadState="not-found"), dict(ActiveState="deactivating"), dict(ControlPID="1")):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                read(**bad)

    def test_no_arbitrary_units(self):
        for job in ("", "../bad", JOB+"\n", "x", OTHER+"-extra", None):
            with self.assertRaises(ValueError):
                manager.units(job)


@unittest.skipUnless(os.geteuid() == 0, "requires isolated root-owned fixtures")
class Lifetime(unittest.TestCase):
    def setUp(self):
        ctx = contextlib.ExitStack()
        self.addCleanup(ctx.close)
        base = Path(ctx.enter_context(tempfile.TemporaryDirectory()))
        self.state, root = base / "jobs", base / "run"
        self.scope = root / JOB
        self.scope.mkdir(parents=True)
        self.state.mkdir(mode=0o700)
        self.active = {}
        self.calls = []
        self.connection, self.guard = manager.units(JOB)
        self.active[self.guard] = True
        ctx.enter_context(patch.multiple(manager, STATE=self.state, PIN=base/"pin",
            now=lambda:1000, systemctl=self.control, active=lambda unit:self.active.get(unit, False)))
        ctx.enter_context(patch.multiple(terminal, JOBS=self.state, ROOT=root, BOOT=base/"boot",
            ENROLLED=base/"operator.pub", local_identity=lambda *args:(HOST, "fixture"),
            check_machine=lambda *args:None))
        (base/"boot").write_bytes(BOOT)
        (base/"operator.pub").write_bytes(PUBLIC)
        (base/"pin").write_bytes(INSTANCE+b" "+BOOT+b"\n")
        (base/"pin").chmod(0o600)
        applied = b"a"*32 + b" " + b"b"*32
        identity = b" ".join([INSTANCE, JOB.encode(), applied, BOOT])+b" "
        decision = identity + HOST + b" fixture " + hashlib.sha256(PUBLIC).hexdigest().encode()+b"\n"
        (self.scope/"applied").write_bytes(applied+b"\n")
        (self.scope/"lease").write_bytes(identity+b"1200 1500\n")
        (self.scope/"staff").write_bytes(decision)
        (self.scope/"started").touch()
        sock = ctx.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET))
        sock.bind(str(self.scope/"in"))
        self.permit = manager.Permit(JOB,INSTANCE,BOOT,hashlib.sha256(decision).hexdigest(),1150,1500)

    def control(self, action, unit):
        self.calls.append((action, unit))
        self.active[unit] = action == "start"

    def start(self):
        return manager.start(JOB, lambda job:self.permit)

    def verify_claim(self, job=JOB, tick=1000, decision=None, lease=None):
        with patch.object(terminal.time, "clock_gettime_ns", return_value=tick):
            terminal.require_claim(job, decision or (self.scope/"staff").read_bytes(),
                                   lease or (self.scope/"lease").read_bytes(), BOOT)

    def test_single_use_and_verified_close(self):
        with self.assertRaises(FileNotFoundError):
            self.verify_claim()
        self.assertTrue(self.start().terminal_active)
        self.verify_claim()
        (self.state/(OTHER+".claim")).touch()
        with self.assertRaises(ValueError):
            self.verify_claim(OTHER)
        with self.assertRaises(ValueError):
            manager.start(OTHER, lambda _:None)
        self.assertTrue(manager.close(JOB).stopped)
        self.assertTrue(manager.close(JOB).stopped)
        self.assertFalse((self.state/"active").exists())
        with self.assertRaises(ValueError):
            self.verify_claim()
        with self.assertRaises(ValueError):
            self.start()

    def test_wrong_target_or_expired(self):
        from dataclasses import replace
        for change in (dict(job=OTHER),dict(boot=INSTANCE),dict(instance=BOOT),dict(decision_sha256=""),
                       dict(admit_before_ns=1000), dict(hard_stop_ns=1600)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                manager.check_admission(JOB,replace(self.permit,**change))
        self.assertEqual(self.calls,[])

    def test_failed_admission_stops_owned_publisher(self):
        (self.scope/"staff").unlink()
        with self.assertRaises(FileNotFoundError):
            self.start()
        self.assertTrue(manager.observe(JOB).stopped)
        self.assertEqual(self.calls, [("stop", self.connection), ("stop", self.guard)])

    def test_failed_initial_check_and_stop_block_next_job(self):
        (self.scope/"staff").unlink()
        with patch.object(manager, "systemctl", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            self.start()
        self.assertEqual(manager.pending_owner(), JOB)
        with self.assertRaises(ValueError):
            manager.start(OTHER, lambda _: self.fail("second reservation reached"))
        with self.assertRaises(ValueError):
            manager.close(OTHER)
        self.assertTrue(manager.close(JOB).stopped)
        self.assertIsNone(manager.pending_owner())

    def test_unconfirmed_owner_never_stops_other_job(self):
        with self.assertRaises(ValueError):
            manager.start(OTHER, lambda _: self.permit)
        self.assertFalse(self.calls)
        self.start()
        with self.assertRaises(ValueError):
            manager.close(OTHER)
        self.assertTrue(manager.same_owner(JOB))

    def test_seal_failure_does_not_skip_shutdown(self):
        self.start()
        with patch.object(manager, "mark", side_effect=OSError), self.assertRaises(OSError):
            manager.close(JOB)
        self.assertTrue(manager.same_owner(JOB))
        self.assertFalse(any(self.active.values()))
        self.assertFalse((self.scope/"applied").exists())
        self.assertTrue(manager.close(JOB).stopped)

    def test_handoff_deadline_and_decision(self):
        self.start()
        self.verify_claim(tick=1149)
        for change in [dict(tick=1150), dict(decision=b"changed"), dict(lease=b"1000 1501")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify_claim(**change)

    def test_restart_before_claim(self):
        with patch.object(manager, "check_admission", side_effect=ValueError), \
                patch.object(manager, "_close", side_effect=InterruptedError), self.assertRaises(InterruptedError):
            self.start()
        self.assertFalse((self.state/(JOB+".claim")).exists())
        self.assertEqual(manager.pending_owner(), JOB)
        self.scope.rename(self.scope.parent/"old")
        with self.assertRaises(ValueError):
            manager.close(JOB, after_reboot=True)
        terminal.BOOT.write_bytes(b"cccccccc-cccc-cccc-cccc-cccccccccccc")
        self.assertTrue(manager.close(JOB, after_reboot=True).stopped)
        self.assertIsNone(manager.pending_owner())
        self.assertTrue(manager.close(JOB, after_reboot=True).stopped)

    def test_missing_scope_requires_verified_reboot(self):
        self.start()
        self.scope.rename(self.scope.parent/"old")
        with self.assertRaises(FileNotFoundError):
            manager.close(JOB)
        with self.assertRaises(ValueError):
            manager.close(JOB, after_reboot=True)
        self.assertTrue(manager.same_owner(JOB))
        terminal.BOOT.write_bytes(INSTANCE)
        self.assertTrue(manager.close(JOB, after_reboot=True).stopped)
        self.assertFalse(manager.same_owner(JOB))
        self.assertTrue(manager.close(JOB, after_reboot=True).stopped)

    def test_late_start_and_concurrency(self):
        with manager.exclusive(), self.assertRaises(BlockingIOError):
            self.start()
        manager.close(JOB)
        with self.assertRaises(ValueError):
            self.start()
        self.assertFalse(any(action=="start" for action,_ in self.calls))

    def test_lost_reservation_after_service_start(self):
        answers=iter([self.permit,self.permit,None])
        with self.assertRaises(RuntimeError):
            manager.start(JOB,lambda _:next(answers))
        self.assertTrue(manager.observe(JOB).stopped)
        self.assertEqual(self.calls,[("start",self.connection),("stop",self.connection),("stop",self.guard)])

    def test_partial_shutdown_retains_reservation(self):
        self.start()
        with patch.object(manager, "systemctl", return_value=""), self.assertRaises(RuntimeError):
            manager.close(JOB)
        self.assertTrue(manager.same_owner(JOB))
        self.assertTrue(manager.close(JOB).stopped)

    def test_stop_error_still_stops_guard(self):
        self.start()
        def fail(action, unit):
            if unit == self.connection:
                raise TimeoutError
            self.control(action,unit)
        with patch.object(manager, "systemctl", side_effect=fail), self.assertRaises(TimeoutError):
            manager.close(JOB)
        self.assertFalse(self.active[self.guard])
        self.assertTrue(manager.same_owner(JOB))
        self.assertFalse((self.scope/"applied").exists())


if __name__ == "__main__":
    unittest.main()
