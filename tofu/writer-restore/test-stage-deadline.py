"""Linux offline fixtures. Never open the real cgroup tree or signal a process."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import select
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import stage_deadline as d

_INHIBIT = d._inhibit


class TestDeadline(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.dir = Path(self.stack.enter_context(tempfile.TemporaryDirectory(dir=".")))
        self.events = self.dir / "cgroup.events"
        self.events.write_bytes(b"populated 1\nfrozen 0\n")
        fd = d._keep(self.stack, os.open(self.dir, d._DIRECTORY))
        self.kill, write = self.pipe()
        self.read, self.ready = self.pipe()
        self.reader, self.writer = self.pipe()
        self.inhibit = self.mock("_inhibit", side_effect=lambda stack: d._keep(stack, os.dup(self.writer)))
        self.mock("_open_tree", return_value=(fd, write))
        self.verify = self.mock("_peers", return_value="a" * 64)
        self.stack.enter_context(patch.object(d, "_HOLD", str(self.dir / "hold-dir")))
        Path(d._HOLD).mkdir(mode=0o700)
        # Only the fixture directory changes ownership in this mocked stat result.
        real = os.fstat
        def info(handle):
            row = real(handle)
            if row.st_ino == Path(d._HOLD).stat().st_ino:
                return SimpleNamespace(st_uid=0, st_mode=0o40700)
            return row
        self.stack.enter_context(patch.object(os, "fstat", side_effect=info))
        now = int(time.time())
        self.pins = SimpleNamespace(window=SimpleNamespace(start=now - 10, end=now + 1190),
                                    deadline_ns=time.monotonic_ns() + 10 * d._SECOND)

    def mock(self, attr, **kw):
        return self.stack.enter_context(patch.object(d, attr, **kw))

    def pipe(self):
        return tuple(d._keep(self.stack, fd) for fd in os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC))

    def run_watch(self):
        result = d.supervise(self.pins, self.ready)
        self.assertEqual(os.read(self.kill, 10), b"1")
        return result

    def test_real_monotonic_expiry_does_not_certify_populated_group(self):
        self.pins.deadline_ns = time.monotonic_ns() + 300_000_000
        self.assertFalse(self.run_watch())
        self.assertGreaterEqual(time.monotonic_ns(), self.pins.deadline_ns)
        hold = (Path(d._HOLD) / "hold").read_bytes()
        self.assertEqual(os.read(self.read, 4096), hold)
        self.assertEqual(json.loads(hold)["deadline_ns"], self.pins.deadline_ns)
        self.assertEqual(os.listdir(d._HOLD), ["hold"])

    def test_utc_timer_wins_and_clock_change_is_terminal(self):
        mono = d._timer(self.stack, time.CLOCK_MONOTONIC, time.monotonic_ns() + 10 * d._SECOND)
        utc = d._timer(self.stack, time.CLOCK_REALTIME, time.time_ns() + 20_000_000)
        fd = d._keep(self.stack, os.open(self.events, os.O_RDONLY))
        self.assertFalse(d._wait((mono, utc), fd, self.writer))
        self.assertEqual(select.select([mono, utc], [], [], 0)[0], [utc])
        # POLLERR on either timer (including cancellation) is terminal.
        with patch.object(select, "poll") as poll:
            poll.return_value.poll.return_value = [(utc, select.POLLERR)]
            self.assertFalse(d._wait((mono, utc), fd, self.writer))

    def test_clips_to_wall_and_rejects_long_window(self):
        with patch.object(time, "monotonic_ns", return_value=1), patch.object(
                time, "time_ns", return_value=self.pins.window.end * d._SECOND - 100):
            self.pins.deadline_ns = 500
            self.assertEqual(d._bounds(self.pins)[0], 101)
        self.pins.window.start -= 1
        self.assertFalse(self.run_watch())
        self.assertFalse(select.select([self.read], [], [], 0)[0])

    def test_missing_proof_or_existing_hold_never_ready(self):
        self.verify.side_effect = RuntimeError()
        self.assertFalse(self.run_watch())
        self.verify.side_effect = None
        (Path(d._HOLD) / "hold").write_bytes(b"old")
        self.assertFalse(self.run_watch())
        self.assertFalse(select.select([self.read], [], [], 0)[0])
        self.assertEqual((Path(d._HOLD) / "hold").read_bytes(), b"old")

    def test_identity_drift_after_durable_hold(self):
        self.verify.side_effect = ["a" * 64, "b" * 64]
        self.assertFalse(self.run_watch())
        self.assertFalse(select.select([self.read], [], [], 0)[0])
        self.assertEqual(os.listdir(d._HOLD), ["hold"])

    def test_single_peer_exit_keeps_watcher_until_last_descendant(self):
        poller = self.mock("_wait", wraps=d._wait)
        with patch.object(select, "poll") as poll, patch.object(d, "_held", return_value=True):
            def notices():
                fd = poller.call_args.args[1]
                if poll.return_value.poll.call_count == 2:
                    self.events.write_bytes(b"populated 0\n")
                return [(fd, select.POLLPRI | select.POLLERR)]
            poll.return_value.poll.side_effect = notices
            self.assertTrue(self.run_watch())
            self.assertEqual(poll.return_value.poll.call_count, 2)
        self.assertEqual(sorted(os.listdir(d._HOLD)), ["empty", "hold"])

    def test_expired_even_if_shutdown_proven(self):
        def expired(*args):
            self.events.write_bytes(b"populated 0\n")
            return False
        self.mock("_wait", side_effect=expired)
        self.assertFalse(self.run_watch())
        self.assertEqual(sorted(os.listdir(d._HOLD)), ["cutoff-empty", "hold"])

    def test_no_lock_no_readiness(self):
        self.inhibit.side_effect = PermissionError()
        self.assertFalse(self.run_watch())
        self.assertFalse(select.select([self.read], [], [], 0)[0])
        self.assertEqual(os.listdir(d._HOLD), [])

    def test_reader_loss_triggers_cutoff(self):
        read, write = os.pipe()
        d._keep(self.stack, write)
        os.close(read)
        self.assertFalse(d._held(write))
        fd = d._keep(self.stack, os.open(self.events, os.O_RDONLY))
        self.assertFalse(d._wait((), fd, write))

    def test_synthetic_logind(self):
        sd = Mock()
        def assigned(*args):
            args[-1]._obj.value = 11
            return 1
        sd.sd_bus_open_system.side_effect = sd.sd_bus_call.side_effect = assigned
        sd.sd_bus_message_new_method_call.side_effect = lambda _, req, *args: assigned(req)
        sd.sd_bus_message_get_sender.return_value = b":1.8"
        for name in ("sd_bus_set_method_call_timeout", "sd_bus_message_set_auto_start",
                     "sd_bus_message_set_allow_interactive_authorization", "sd_bus_message_append",
                     "sd_bus_message_has_signature"):
            getattr(sd, name).return_value = 1
        def read(*args):
            args[-1]._obj.value = self.writer
            return 1
        sd.sd_bus_message_read_basic.side_effect = read
        def sleep(*args):
            args[-1]._obj.value = pending
            return 0
        sd.sd_bus_get_property_trivial.side_effect = sleep
        with patch.object(d.c, "CDLL", return_value=sd), patch.dict(os.environ, {}, clear=True):
            pending = 1
            with self.assertRaises(RuntimeError):
                _INHIBIT(self.stack)
            pending = 0
            with ExitStack() as life:
                fd = _INHIBIT(life)
                self.assertNotEqual(fd, self.writer)
                self.assertTrue(d._held(fd))
                self.assertFalse(os.get_inheritable(fd))
            with self.assertRaises(OSError):
                os.fstat(fd)
            self.assertEqual(sd.sd_bus_message_append.call_args.args[1:],
                             (b"ssss", b"sleep", b"writerstage", b"Attended setup #2059", b"block"))
            self.assertEqual(sd.sd_bus_close_unref.call_count, 2)
            self.assertEqual(sd.sd_bus_message_unref.call_count, 4)


if __name__ == "__main__":
    unittest.main()
