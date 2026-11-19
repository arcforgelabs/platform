"""Root-only proof on a disposable hosted Ubuntu VM with cgroup v2."""
from contextlib import ExitStack
import os
from pathlib import Path
import select
import socket
import subprocess
import unittest


class Stop(unittest.TestCase):
    def test_stop_socket_revokes_established_workloads(self):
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
            subprocess.run(['systemctl', 'start', 'arc-support.socket'], check=True, timeout=15)
            stack.callback(subprocess.run, ['systemctl', 'stop', 'arc-support.socket'], check=True)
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
            subprocess.run(['systemctl', 'stop', 'arc-support.socket'], check=True, timeout=15)
            for peer in peers:
                self.assertEqual(peer.recv(1), b'')
            self.assertEqual(len(dead.poll(0)), 4)
            self.assertFalse(select.select([control_fd], [], [], 0)[0], "unrelated process exited")
            with socket.socket(socket.AF_UNIX) as fresh:
                with self.assertRaises((FileNotFoundError, ConnectionRefusedError)):
                    fresh.connect(path)


if __name__ == '__main__':
    if os.getuid() != 0 or os.environ.get('PROOF_RUNNER') != 'github-hosted':
        raise SystemExit('requires root on a disposable GitHub-hosted VM')
    unittest.main()
