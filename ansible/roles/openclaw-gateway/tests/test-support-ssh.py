#!/usr/bin/env python3
"""Disposable stock sshd proof. No provider, deployed host, credential or root.

Renders the role's real principals task, then authenticates with a temporary
CA/certificate as the current local user. Expiry and End now reject fresh
connections but do not terminate an established shell. Requires sshd/ssh-keygen.
"""
from datetime import datetime, timedelta, timezone
import getpass
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

import jinja2
import yaml

ROLE = Path(__file__).resolve().parents[1]


class SupportSSH(unittest.TestCase):
    def test_role_principal_gates_new_connections_not_established_shells(self):
        sshd = shutil.which('sshd') or '/usr/sbin/sshd'
        if not Path(sshd).exists():
            self.skipTest('stock sshd required')
        role_tasks = yaml.safe_load((ROLE / 'tasks/support-ssh.yml').read_text())
        task = next(t for t in role_tasks
                    if t.get('ansible.builtin.copy', {}).get('dest') == '/etc/ssh/arcforge-principals/arcforge')
        env = jinja2.Environment(undefined=jinja2.StrictUndefined)
        with tempfile.TemporaryDirectory(prefix='support-sshd-') as tmp:
            root = Path(tmp)
            for key in ('host', 'replacement-host', 'ca', 'client'):
                subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(root / key)], check=True)
            subprocess.run(['ssh-keygen', '-q', '-s', str(root / 'ca'), '-I', 'support-1534', '-n', 'support',
                            '-V', '-1m:+10m', str(root / 'client.pub')], check=True)
            principal = root / 'principals'

            def write_grant(expiry):
                values = {'openclaw_gateway_support_expiry': expiry,
                          'openclaw_gateway_customer': {'support_email': 'support@example.invalid'}}
                values['support_line'] = env.from_string(task['vars']['support_line']).render(**values)
                principal.write_text(env.from_string(task['ansible.builtin.copy']['content']).render(**values))

            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            dropin = next(t['ansible.builtin.copy']['content'] for t in role_tasks
                          if t.get('ansible.builtin.copy', {}).get('dest') == '/etc/ssh/sshd_config.d/20-arcforge-access.conf')
            dropin = dropin.replace('/etc/ssh/arcforge-access-ca.pub', str(root / 'ca.pub')).replace('/etc/ssh/arcforge-principals/%u', str(principal)).replace('Match User arcforge', 'Match User ' + getpass.getuser())
            config = root / 'sshd.conf'
            config.write_text(f'''Port {port}
ListenAddress 127.0.0.1
HostKey {root / 'host'}
PidFile {root / 'pid'}
AuthorizedKeysFile none
StrictModes no
PasswordAuthentication no
KbdInteractiveAuthentication no
UsePAM no
{dropin}
''')
            with (root / 'log').open('w+') as log:
                server = subprocess.Popen([sshd, '-D', '-e', '-f', str(config)], stdout=log, stderr=log)
                known = root / 'known_hosts'

                def pin(name):
                    key = (root / (name + '.pub')).read_text()
                    known.write_text(f'[127.0.0.1]:{port} {key}')

                ssh = ['ssh', '-F', '/dev/null', '-p', str(port), '-i', str(root / 'client'),
                       '-o', 'IdentityAgent=none', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                       '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={known}',
                       '-o', 'GlobalKnownHostsFile=/dev/null',
                       '-o', 'ControlMaster=no', '-o', 'ConnectTimeout=3', getpass.getuser() + '@127.0.0.1']
                try:
                    time.sleep(.3)
                    if server.poll() is not None:
                        log.seek(0)
                        self.fail('disposable sshd failed: ' + log.read())
                    until = datetime.now(timezone.utc) + timedelta(seconds=8)
                    # Same conservative integer-second boundary as the runner.
                    host_expiry = (until - timedelta(seconds=1)).strftime('%Y%m%d%H%M%S')
                    write_grant(host_expiry)
                    pin('replacement-host')
                    refused = subprocess.run(ssh + ['true'], capture_output=True, timeout=5)
                    self.assertEqual(refused.returncode, 255)
                    self.assertIn(b'Host key verification failed', refused.stderr)
                    pin('host')
                    alive = subprocess.Popen(ssh + ['echo READY; sleep 11; echo SURVIVED'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                    self.assertEqual(alive.stdout.readline().strip(), 'READY')
                    self.assertEqual(subprocess.run(ssh + ['true'], capture_output=True).returncode, 0)
                    write_grant('')
                    self.assertNotEqual(subprocess.run(ssh + ['true'], capture_output=True).returncode, 0)
                    write_grant(host_expiry)
                    time.sleep(max(0, until.timestamp() - time.time()) + .2)
                    self.assertNotEqual(subprocess.run(ssh + ['true'], capture_output=True).returncode, 0)
                    out, _ = alive.communicate(timeout=10)
                    self.assertEqual(alive.returncode, 0)
                    self.assertEqual(out.strip(), 'SURVIVED')
                    log.flush(); log.seek(0)
                    seen = log.read()
                    self.assertIn('support-1534', seen)
                    self.assertIn('Accepted publickey', seen)
                    self.assertIn('Connection closed', seen)
                finally:
                    server.terminate()
                    server.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
