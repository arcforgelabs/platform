#!/usr/bin/env python3
"""Run with a local Linux user manager, stock sshd and pidfd support."""

from contextlib import ExitStack
import getpass
import os
from pathlib import Path
import select
import shlex
import socket
import subprocess
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
SECOND = 1_000_000_000


def systemctl(*args, check=True):
    return subprocess.run(
        ['systemctl', '--user', *args], text=True, capture_output=True, check=check, timeout=8,
    )


def boot_now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


class ScopedSSH(unittest.TestCase):
    def setUp(self):
        if not Path('/usr/sbin/sshd').is_file() or not hasattr(os, 'pidfd_open'):
            self.skipTest('stock sshd and Linux pidfd_open are required')
        if systemctl('show-environment', check=False).returncode:
            self.skipTest('a local systemd user manager is required')
        runtime = Path(os.environ['XDG_RUNTIME_DIR'])
        parent = runtime / 'arc-support'
        parent.mkdir(mode=0o700, exist_ok=True)
        root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='proof-', dir=parent)))
        self.prefix = root.name
        self.keys = root
        self.guard = f'arc-support-lease-{self.prefix}'
        self.server = f'arc-support-sshd-{self.prefix}'
        units = runtime / 'systemd/user'
        units.mkdir(parents=True, exist_ok=True)
        self.addCleanup(systemctl, 'daemon-reload')
        for template, name in [('lease', self.guard), ('sshd', self.server)]:
            unit = units / f'{name}@.service'
            self.addCleanup(unit.unlink, missing_ok=True)
            content = (HERE / f'arc-support-{template}@.service').read_text()
            content = content.replace('arc-support-lease@', self.guard + '@')
            content = content.replace('%t/arc-support/%i', f'%t/arc-support/{self.prefix}/%i')
            content = content.replace('/usr/libexec/arc-support/arc-support-lease.py',
                                      f'"{HERE / "arc-support-lease.py"}"')
            unit.write_text(content)
        systemctl('daemon-reload')
        for name in ('host', 'client'):
            subprocess.run(
                ['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(root / name)],
                check=True, timeout=5,
            )

    def scope(self, name):
        directory = self.keys / name
        directory.mkdir(mode=0o700)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        user = getpass.getuser()
        (directory / 'sshd_config').write_text(
            f'Port {port}\nListenAddress 127.0.0.1\nHostKey {self.keys / "host"}\n'
            f'PidFile {directory / "pid"}\nAuthorizedKeysFile {self.keys / "client.pub"}\n'
            'StrictModes no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n'
            f'AllowUsers {user}\n',
        )
        (directory / 'known_hosts').write_text(
            f'[127.0.0.1]:{port} ' + (self.keys / 'host.pub').read_text(),
        )
        names = (f'{self.server}@{name}.service', f'{self.guard}@{name}.service')
        self.addCleanup(systemctl, 'reset-failed', *names, check=False)
        self.addCleanup(systemctl, 'stop', *names)
        ssh = [
            'ssh', '-F', '/dev/null', '-T', '-p', str(port), '-i', str(self.keys / 'client'),
            '-o', 'IdentityAgent=none', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={directory / "known_hosts"}',
            '-o', 'ConnectTimeout=2', f'{user}@127.0.0.1',
        ]
        return directory, ssh

    def enable_receiver(self, scope, uid):
        unit = self.keys.parent.parent / 'systemd/user' / f'{self.guard}@{scope.name}.service.d'
        unit.mkdir()
        config = unit / 'publisher.conf'
        self.addCleanup(unit.rmdir)
        self.addCleanup(config.unlink)
        config.write_text(f'[Service]\nEnvironment=ARC_SUPPORT_PUBLISHER_UID={uid}\n')
        systemctl('daemon-reload')
        systemctl('start', '--no-block', f'{self.server}@{scope.name}.service')

    def publish(self, scope, record):
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as connection:
            connection.settimeout(2)
            timeout = time.monotonic() + 2
            while True:
                try:
                    connection.connect(str(scope / 'in'))
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    if time.monotonic() >= timeout:
                        raise
                    time.sleep(0.01)
            if record is not None:
                connection.sendall(record.encode())
            return connection.recv(16)

    def start(self, name):
        result = systemctl('start', f'{self.server}@{name}.service', check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def session(self, stack, ssh, command):
        process = stack.enter_context(subprocess.Popen(
            ssh + [command], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ))
        stack.callback(self.stop_client, process)
        self.assertTrue(select.select([process.stdout], [], [], 3)[0], 'SSH did not respond')
        line = process.stdout.readline().strip()
        if not line:
            _, error = process.communicate(timeout=2)
            self.fail(f'disposable SSH exited before READY: {error}')
        return process, line

    @staticmethod
    def stop_client(process):
        if process.poll() is None:
            process.kill()
            process.wait(timeout=3)

    def test_withdrawal_stops_only_the_established_scope(self):
        revoked, ssh = self.scope('revoked')
        unrelated, other_ssh = self.scope('unrelated')
        wrong_peer, wrong_ssh = self.scope('wrong-peer')
        enrollment, grant = '1' * 32, '2' * 32
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        now = boot_now()
        soft, hard = now + 18 * SECOND, now + 22 * SECOND
        for scope, revision in ((revoked, enrollment), (unrelated, '3' * 32),
                                (wrong_peer, enrollment)):
            (scope / 'lease').write_text(f'{revision} {grant} {boot} {soft} {hard}\n')
            (scope / 'applied').write_text(f'{revision} {grant}\n')
        self.start(unrelated.name)  # Existing, default-off behavior.
        self.assertFalse((unrelated / 'in').exists())
        self.enable_receiver(wrong_peer, os.getuid() + 1)
        self.assertEqual(self.publish(wrong_peer, None), b'NO\n')
        refused = subprocess.run(wrong_ssh + ['true'], text=True, capture_output=True, timeout=4)
        self.assertIn('Connection refused', refused.stderr)
        systemctl('stop', f'{self.server}@{wrong_peer.name}.service',
                  f'{self.guard}@{wrong_peer.name}.service')

        self.enable_receiver(revoked, os.getuid())
        initial = boot_now() + 3 * SECOND
        prefix = f'{revoked.name} {enrollment} {grant} {boot}'
        self.assertEqual(self.publish(revoked, f'unrelated {enrollment} {grant} {boot} {initial}\n'),
                         b'NO\n')
        refused = subprocess.run(ssh + ['true'], text=True, capture_output=True, timeout=4)
        self.assertIn('Connection refused', refused.stderr)
        self.assertEqual(self.publish(revoked, f'{prefix} {initial}\n'), b'OK\n')
        self.start(revoked.name)
        renewed = boot_now() + 11 * SECOND
        self.assertEqual(self.publish(revoked, f'{prefix} {renewed}\n'), b'OK\n')
        self.assertEqual(self.publish(revoked, f'{prefix} {renewed}\n'), b'NO\n')
        stale = f'{revoked.name} {enrollment} {"9" * 32} {boot}'
        self.assertEqual(self.publish(revoked, f'{stale} {renewed + SECOND}\n'), b'NO\n')
        self.assertEqual(self.publish(revoked, f'{prefix} {hard}\n'), b'NO\n')

        # Detach from the SSH process group and ignore TERM. The service cgroup
        # must kill this process; exiting the login shell is not enough.
        child = (
            'import os,signal,time; os.setsid(); signal.signal(signal.SIGTERM, signal.SIG_IGN);'
            ' print(os.getpid(), flush=True); time.sleep(60)'
        )
        with ExitStack() as sessions:
            connection, pid = self.session(sessions, ssh, f'python3 -c {shlex.quote(child)} & wait')
            other, ready = self.session(sessions, other_ssh,
                                        'echo READY; read -r line; echo "$line"')
            self.assertEqual(ready, 'READY')
            cgroup = systemctl('show', f'{self.server}@revoked.service',
                               '--property=ControlGroup', '--value').stdout.strip()
            self.assertTrue(cgroup)
            self.assertIn(f'0::{cgroup}', Path(f'/proc/{pid}/cgroup').read_text().splitlines())
            child_fd = os.pidfd_open(int(pid))
            sessions.callback(os.close, child_fd)
            self.assertFalse(select.select([child_fd], [], [], 0)[0])

            time.sleep(max(0, (initial - boot_now()) / SECOND) + 0.1)
            self.assertIsNone(connection.poll(), 'session ended at the original deadline')
            self.assertFalse(select.select([child_fd], [], [], 0)[0])

            # Stand in only for the trusted staging owner; do not stop any
            # unit directly. Enrollment changes; the applied grant does not.
            update = revoked / 'next'
            update.write_text(f'revoked {grant}\n')
            update.replace(revoked / 'applied')
            withdrawal = boot_now()
            connection.communicate(timeout=4)
            self.assertNotEqual(connection.returncode, 0)
            self.assertTrue(select.select([child_fd], [], [], 4)[0], 'SSH child survived')
            self.assertLess(boot_now(), min(renewed, withdrawal + 5 * SECOND))
            other.stdin.write('STILL OPEN\n')
            other.stdin.flush()
            out, error = other.communicate(timeout=3)
            self.assertEqual((other.returncode, out.strip()), (0, 'STILL OPEN'), error)

        # A later deadline for the withdrawn enrollment cannot reopen the listener.
        now = boot_now()
        (revoked / 'lease').write_text(
            f'{enrollment} {grant} {boot} {now + 20 * SECOND} {now + 24 * SECOND}\n',
        )
        restart = systemctl('start', f'{self.server}@revoked.service', check=False)
        self.assertNotEqual(restart.returncode, 0, restart.stderr)
        fresh = subprocess.run(ssh + ['true'], text=True, capture_output=True, timeout=4)
        self.assertNotEqual(fresh.returncode, 0)
        self.assertIn('Connection refused', fresh.stderr)

    def test_authenticated_lease_expires_without_renewal(self):
        scope, ssh = self.scope('expired')
        enrollment, grant = '1' * 32, '2' * 32
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        soft, hard = boot_now() + 12 * SECOND, boot_now() + 18 * SECOND
        (scope / 'lease').write_text(f'{enrollment} {grant} {boot} {soft} {hard}\n')
        (scope / 'applied').write_text(f'{enrollment} {grant}\n')
        self.enable_receiver(scope, os.getuid())
        prefix = f'{scope.name} {enrollment} {grant} {boot}'
        initial = boot_now() + 3 * SECOND
        self.assertEqual(self.publish(scope, f'{prefix} {initial}\n'), b'OK\n')
        self.start(scope.name)
        with ExitStack() as sessions:
            connection, ready = self.session(sessions, ssh, 'echo READY; read -r line')
            self.assertEqual(ready, 'READY')
            renewed = boot_now() + 4 * SECOND
            self.assertEqual(self.publish(scope, f'{prefix} {renewed}\n'), b'OK\n')
            self.assertEqual(self.publish(scope, f'{prefix} {renewed - SECOND}\n'), b'NO\n')
            connection.wait(timeout=7)
            self.assertNotEqual(connection.returncode, 0)
            self.assertGreaterEqual(boot_now(), renewed)
            self.assertLess(boot_now(), renewed + 3 * SECOND)
        # Same staged record, same boot, unchanged authority: it still cannot
        # be resumed after its local lease expired.
        restart = systemctl('start', f'{self.server}@{scope.name}.service', check=False)
        self.assertNotEqual(restart.returncode, 0, restart.stderr)


if __name__ == '__main__':
    unittest.main()
