"""Local supervisor checks. No host cgroup or installed program is touched."""
import os
import time
import unittest
from unittest.mock import patch

import stage_launch as launch


class Supervision(unittest.TestCase):
    def test_unknown_handle_before_provisioning(self):
        with open(os.devnull, "rb") as extra:
            self.assertIn(extra.fileno(), launch._descriptors())
            with patch.object(launch, "_private"), patch.object(launch, "accounts") as lookup:
                with self.assertRaises(Exception):
                    launch.supervise(None, None, {}, object())
                lookup.assert_not_called()

    def test_abnormal_watcher_exit_never_certifies_shutdown(self):
        for code in (0, 1, 127):
            child = os.fork()
            if not child:
                os._exit(code)
            fd = os.pidfd_open(child)
            try:
                self.assertIs(launch._observe(child, fd, time.monotonic_ns()+5_000_000_000,
                                              time.time()+5), code == 0)
            finally:
                os.close(fd)

    def test_expired_window_never_waits_for_worker(self):
        with patch.object(launch.select, "select") as poll:
            now = time.monotonic_ns()
            self.assertFalse(launch._observe(0, -1, now-1, time.time()+1))
            self.assertFalse(launch._observe(0, -1, now+1_000_000_000, time.time()-1))
            poll.assert_not_called()



@unittest.skipUnless(os.getuid() == 0, "requires disposable Linux root fixture")
class Reporting(unittest.TestCase):
    def setUp(self):
        import subprocess
        self.child = self.enterContext(subprocess.Popen(["/bin/sleep", "15"]))
        self.addCleanup(self.child.terminate)
        self.pid = self.child.pid
        import package_expiry as x
        self.ticks = x._owner(self.pid)

    def test_roles_and_handle_cleanup(self):
        from contextlib import ExitStack
        row = [self.pid, self.ticks, 0, 0]
        before = launch._descriptors()
        for role, rows in (
                ("broker", dict(staff=row, planner=row)),
                ("watch", dict(staff=row)),
                ("watch", dict(staff=row, planner=row, linode=row)),
                ("broker", dict(staff=[self.pid, self.ticks+1, 0, 0])),
                ("broker", dict(staff=[self.pid, self.ticks, False, 0])),
                ("watch", dict(linode=[self.pid, self.ticks, 722, 722], planner=row, staff=row))):
            with self.subTest(role=role, rows=rows), self.assertRaises(RuntimeError), ExitStack() as stack:
                launch._reporters(role, rows, os.getppid(), stack)
            self.assertEqual(launch._descriptors(), before)
        with ExitStack() as stack:
            staff = launch._reporters("broker", dict(staff=row), os.getppid(), stack)["staff"]
            staff.alive()
            self.child.terminate()
            self.child.wait()
            with self.assertRaises(RuntimeError):
                staff.alive()
        self.assertEqual(launch._descriptors(), before)

    def test_original_closed_claim_only(self):
        from hashlib import sha256
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        import stage_report_identity as gate
        import package_expiry as x
        line = gate.service._line
        root = launch.Path(self.enterContext(TemporaryDirectory(dir="/var/lib")))
        state = root / "state"
        state.mkdir(mode=0o700)
        control = root / "control"
        control.mkdir(mode=0o700)
        install = root / "install"
        install.mkdir(mode=0o700)
        for name in ("reserved", "installed"):
            (install/name).write_bytes(b"package")
        fragment = root/"unit"
        fragment.write_bytes(b"unit")
        self.enterContext(patch.multiple(gate, ROOT=root, INSTALL=install, STAFF=root/"staff", STATE=state))
        self.enterContext(patch.object(gate.unit, "FRAGMENT", fragment))
        self.enterContext(patch.object(gate.service, "_CONTROL", control))
        self.enterContext(patch.multiple(x, STATE=state, PACKAGE=sha256(b"package").hexdigest(),
                                        FRAGMENT=sha256(b"unit").hexdigest(),
                                        TIMER="c"*64, EXPIRY="d"*64, STAFF_SHA256="e"*64,
                                        STAFF=root/"staff"))
        utc, elapsed, mono = x._clock()
        deadline = dict(boot=x._boot(), controller=os.getppid(), ticks=x._owner(os.getppid()),
                        package=x.PACKAGE, unit=x.FRAGMENT, attempt="f"*64, utc=utc,
                        elapsed=elapsed, mono=mono, end=int(time.time())+1195)
        pins = SimpleNamespace(window=SimpleNamespace(check=lambda _: deadline["attempt"],
                                                      end=deadline["end"]), attempt=object())
        claim = dict(pid=self.pid, ticks=self.ticks, reservation="9"*64, boot=x._boot(),
                     package=x.PACKAGE, staff=x.STAFF_SHA256)
        pickup = {k: deadline[k] for k in ("controller", "ticks", "boot", "package", "utc", "elapsed", "mono")}
        records = {state/"pickup": line(dict(pickup, staff=claim["staff"], reservation=claim["reservation"])),
                   state/"deadline": line(deadline), state/"seen": x._beat(deadline),
                   state/"picked": line(dict(reservation=claim["reservation"])),
                   root/"claimed": line(claim),
                   root/"closed": line(dict(pin=sha256(line(claim)).hexdigest()))}
        for path, data in records.items():
            path.write_bytes(data)
            path.chmod(0o600)
        self.assertEqual(gate.identity(pins, set()), [self.pid, self.ticks, 0, 0])
        with self.assertRaises(RuntimeError):
            gate.identity(pins, {self.pid})
        for path, bad in ((state/"picked", line(dict(reservation="8"*64))),
                          (root/"closed", line(dict(pin="1"*64))),
                          (root/"claimed", line(dict(claim, staff="2"*64))),
                          (state/"seen", b"{}")):
            path.write_bytes(bad)
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                gate.identity(pins, set())
            path.write_bytes(records[path])
        import subprocess
        import sys
        import stage_package
        lib = root/"lib"
        lib.mkdir()
        for path, data in stage_package.build()[1].items():
            if path.parent == stage_package.inverse.LIB:
                (lib/path.name).write_bytes(data)
        subprocess.run([sys.executable, "-I", "-S", "-B", "-c",
                        "import sys; sys.path.insert(0,sys.argv[1]); import stage_report_identity,stage_launch",
                        str(lib)], timeout=5, check=True)
        (state/"denied").touch()
        with self.assertRaises(RuntimeError):
            gate.identity(pins, set())


if __name__ == "__main__":
    unittest.main()
