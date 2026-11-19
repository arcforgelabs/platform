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


    def test_host_deadline_stops_only_the_target_connection(self):
        with ExitStack() as stack:
            subprocess.run(['systemctl', 'start', 'arc-support.socket'], check=True, timeout=15)
            stack.callback(subprocess.run, ['systemctl', 'stop', 'arc-support.socket'], check=True, timeout=15)

            def connect():
                peer = stack.enter_context(socket.socket(socket.AF_UNIX))
                peer.settimeout(10)
                peer.connect('/run/arc-support.sock')
                stream = stack.enter_context(peer.makefile('rb'))
                _, parent, child = map(int, stream.readline().split())
                cgroup = Path(f'/proc/{parent}/cgroup').read_text().strip()
                unit = cgroup.rsplit('/', 1)[-1]
                self.assertRegex(unit, r'^arc-support@.+\.service$')
                fds = []
                for pid in (parent, child):
                    fd = os.pidfd_open(pid)
                    stack.callback(os.close, fd)
                    fds.append(fd)
                return peer, unit, fds

            target, unit, target_fds = connect()
            _, control_unit, control_fds = connect()
            self.assertNotEqual(unit, control_unit)
            self.assertFalse(select.select(target_fds + control_fds, [], [], 0)[0])

            # Arm a local deadline on only this connection. No customer action
            # or live authority service participates after the timer is queued.
            timer = 'arc-support-proof-deadline'
            subprocess.run([
                'systemd-run', '--quiet', f'--unit={timer}', '--on-active=1s',
                '--timer-property=AccuracySec=100ms', '--property=Type=oneshot',
                '--property=RemainAfterExit=yes',
                '/usr/bin/systemctl', 'stop', unit,
            ], check=True, timeout=15)
            def stop_timer():
                for suffix in ('timer', 'service'):
                    result = subprocess.run(['systemctl', 'stop', f'{timer}.{suffix}'],
                                            capture_output=True, text=True, timeout=15)
                    # systemd may already have collected the transient unit.
                    if result.returncode not in (0, 5):
                        raise RuntimeError(result.stderr.strip())

            stack.callback(stop_timer)
            deadline = time.monotonic() + 8
            target.settimeout(max(0.001, deadline - time.monotonic()))
            self.assertEqual(target.recv(1), b'')
            for fd in target_fds:
                self.assertTrue(select.select([fd], [], [], max(0, deadline - time.monotonic()))[0])
            self.assertFalse(select.select(control_fds, [], [], 0)[0], 'other connection exited')


if __name__ == '__main__':
    if os.getuid() != 0 or os.environ.get('PROOF_RUNNER') != 'github-hosted':
        raise SystemExit('requires root on a disposable GitHub-hosted VM')
    unittest.main()
