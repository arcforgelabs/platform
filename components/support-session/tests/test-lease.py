"""Process-level proof of the production guard's systemd credential interface."""
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest


GUARD = Path(__file__).resolve().parents[1] / 'arc-support-lease.py'
GENERATION = 'a' * 32
BOOT = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
SECOND = 1_000_000_000


def now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def record(soft, hard, boot=BOOT, generation=GENERATION):
    return f'{generation} {boot} {soft} {hard}\n'


class Lease(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.credential = directory / 'lease'
        self.snapshot = directory / 'snapshot'
        self.snapshot.touch()
        self.command = [sys.executable, '-I', GUARD, self.snapshot]
        self.notify = self.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM))
        self.notify.settimeout(2)
        self.notify.bind(str(directory / 'notify'))
        self.env = {'CREDENTIALS_DIRECTORY': str(directory), 'NOTIFY_SOCKET': self.notify.getsockname()}

    def test_bad_snapshot_never_signals_ready(self):
        start = now()
        for label, content in (
            ('missing', None),
            ('malformed', 'broken\n'),
            ('wrong boot', record(start + 5 * SECOND, start + 5 * SECOND, '0' * 36)),
            ('expired lease', record(start, start + 5 * SECOND)),
            ('expired hard deadline', record(start + 5 * SECOND, start)),
            ('overlong lease', record(start + 60 * SECOND, start + 60 * SECOND)),
        ):
            with self.subTest(label=label):
                if content is not None:
                    self.credential.write_text(content)
                result = subprocess.run(self.command, env=self.env,
                                        capture_output=True, timeout=2)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(b'support lease missing, invalid or expired', result.stderr)
                self.notify.setblocking(False)
                with self.assertRaises(BlockingIOError):
                    self.notify.recv(1024)

    def test_hard_deadline_without_teardown_budget_never_signals_ready(self):
        start = now()
        self.credential.write_text(record(start + 5 * SECOND, start + SECOND))
        result = subprocess.run(self.command, env=self.env,
                                capture_output=True, timeout=2)
        self.assertNotEqual(result.returncode, 0, 'guard admitted a lease with no teardown budget')
        self.notify.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.notify.recv(1024)

    def test_wrong_generation_cannot_extend_the_copied_deadlines(self):
        for earlier in ('hard', 'soft'):
            with self.subTest(earlier=earlier):
                cutoff = now() + SECOND // 2
                hard = cutoff + 3 * SECOND
                later = cutoff + 5 * SECOND
                deadlines = (later, hard) if earlier == 'hard' else (cutoff, later)
                self.credential.write_text(record(*deadlines))
                process = subprocess.Popen(self.command, env=self.env)
                try:
                    self.assertEqual(self.notify.recv(1024),
                                     f'READY=1\nSTATUS=grant generation {GENERATION}'.encode())
                    self.credential.write_text(record(later, later, generation='b' * 32))
                    self.assertEqual(process.wait(timeout=3), 0)
                    self.assertGreaterEqual(now(), cutoff)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()

    def test_withdrawal_stops_a_ready_guard_without_waiting_for_expiry(self):
        start = now()
        self.credential.write_text(record(start + 10 * SECOND, start + 20 * SECOND))
        with subprocess.Popen(self.command, env=self.env) as process:
            try:
                self.assertIn(b'READY=1', self.notify.recv(1024))
                self.snapshot.unlink()
                self.assertEqual(process.wait(timeout=1), 0)
            finally:
                if process.poll() is None:
                    process.kill()
        # An already-copied credential must not outlive the withdrawn source.
        result = subprocess.run(self.command, env=self.env, capture_output=True, timeout=1)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.notify.setblocking(False)
        with self.assertRaises(BlockingIOError):
            self.notify.recv(1024)


if __name__ == '__main__':
    unittest.main()
