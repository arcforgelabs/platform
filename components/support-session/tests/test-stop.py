"""Root-only proof on a disposable hosted Ubuntu VM with cgroup v2."""
from contextlib import ExitStack
import os
from pathlib import Path
import select
import socket
import time
import subprocess
import unittest


class Stop(unittest.TestCase):
    def test_local_lease_expires_and_revokes_only_managed_workloads(self):
        path = '/run/arc-support.sock'
        with ExitStack() as stack:
            control = 'arc-support-proof-control.service'
            subprocess.run([
                'systemd-run', '--quiet', f'--unit={control}',
                '--property=Type=exec', '--property=DynamicUser=yes', '/usr/bin/sleep', '90',
            ], check=True, timeout=15)
            stack.callback(subprocess.run, ['systemctl', 'stop', control], check=True, timeout=15)
            control_pid = int(subprocess.check_output([
                'systemctl', 'show', '--property=MainPID', '--value', control,
            ], timeout=15))
            self.assertGreater(control_pid, 0)
            control_fd = os.pidfd_open(control_pid)
            stack.callback(os.close, control_fd)
            denied = subprocess.run(['systemctl', 'start', 'arc-support.socket'], timeout=15)
            self.assertNotEqual(denied.returncode, 0, 'listener started without a lease')
            credential = Path('/run/arc-support.lease')
            boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            deadline = time.clock_gettime_ns(time.CLOCK_BOOTTIME) + 4_500_000_000
            with os.fdopen(os.open(credential, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as snapshot:
                snapshot.write(f'{"a" * 32} {boot} {deadline} {deadline}\n')
            stack.callback(credential.unlink)
            stack.callback(subprocess.run, ['systemctl', 'stop', 'arc-support-lease.service'],
                           check=True, timeout=15)
            subprocess.run(['systemctl', 'start', 'arc-support.socket'], check=True, timeout=15)
            stack.callback(subprocess.run, ['systemctl', 'stop', 'arc-support.socket'], check=True, timeout=15)
            peers = []
            groups = set()
            dead = select.poll()
            for _ in range(2):
                peer = stack.enter_context(socket.socket(socket.AF_UNIX))
                peer.settimeout(10)
                peer.connect(path)
                peers.append(peer)
                stream = stack.enter_context(peer.makefile('rb'))
                uid, parent, child = map(int, stream.readline().split())
                self.assertNotEqual(uid, 0)
                group = Path(f'/proc/{parent}/cgroup').read_text()
                self.assertIn('/arc-support@', group)
                self.assertEqual(group, Path(f'/proc/{child}/cgroup').read_text())
                groups.add(group)
                for pid in (parent, child):
                    fd = os.pidfd_open(pid)
                    stack.callback(os.close, fd)
                    dead.register(fd, select.POLLIN)
            self.assertEqual(len(groups), 2)
            self.assertFalse(dead.poll(0))
            self.assertFalse(select.select([control_fd], [], [], 0)[0])
            # No stop request or authority service participates after admission.
            reaped = set()
            while len(reaped) < 4:
                timeout_ms = max(0, (deadline - time.clock_gettime_ns(time.CLOCK_BOOTTIME)) // 1_000_000)
                events = dead.poll(timeout_ms)
                if not events:
                    break
                for fd, _ in events:
                    reaped.add(fd)
                    dead.unregister(fd)
            observed = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            self.assertEqual(len(reaped), 4, 'managed processes still live at the hard deadline')
            self.assertLessEqual(observed, deadline, 'process exits not observed by the hard deadline')
            print(f'All four process exits observed {(deadline - observed) / 1e6:.0f}ms before hard deadline')
            for peer in peers:
                self.assertEqual(peer.recv(1), b'')
            self.assertFalse(select.select([control_fd], [], [], 0)[0], "unrelated process exited")
            # A snapshot past its stop-start cutoff also cannot reopen the listener.
            start = subprocess.run(['systemctl', 'start', 'arc-support.socket'], timeout=15)
            self.assertNotEqual(start.returncode, 0)
            with socket.socket(socket.AF_UNIX) as fresh:
                with self.assertRaises((FileNotFoundError, ConnectionRefusedError)):
                    fresh.connect(path)


if __name__ == '__main__':
    if os.getuid() != 0 or os.environ.get('PROOF_RUNNER') != 'github-hosted':
        raise SystemExit('requires root on a disposable GitHub-hosted VM')
    unittest.main()
