"""Process-level proof of the production guard's systemd credential interface."""
import os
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


def record(soft, hard, boot=BOOT):
    return f'{GENERATION} {boot} {soft} {hard}\n'


class Lease(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.credential = directory / 'lease'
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
                result = subprocess.run([sys.executable, '-I', GUARD], env=self.env,
                                        capture_output=True, timeout=2)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(b'support lease missing, invalid or expired', result.stderr)
                self.notify.setblocking(False)
                with self.assertRaises(BlockingIOError):
                    self.notify.recv(1024)

    def test_source_replacement_cannot_extend_hard_or_soft_deadline(self):
        for earlier in ('hard', 'soft'):
            with self.subTest(earlier=earlier):
                cutoff = now() + SECOND
                later = cutoff + 5 * SECOND
                deadlines = (later, cutoff) if earlier == 'hard' else (cutoff, later)
                self.credential.write_text(record(*deadlines))
                process = subprocess.Popen([sys.executable, '-I', GUARD], env=self.env)
                try:
                    self.assertEqual(self.notify.recv(1024),
                                     f'READY=1\nSTATUS=grant generation {GENERATION}'.encode())
                    self.credential.write_text(record(later, later))
                    self.assertEqual(process.wait(timeout=3), 0)
                    self.assertGreaterEqual(now(), cutoff)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()


if __name__ == '__main__':
    unittest.main()
