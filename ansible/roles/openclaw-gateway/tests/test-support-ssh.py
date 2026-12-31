#!/usr/bin/env python3
"""Disposable stock sshd proof. No provider, deployed host, credential or root.

Renders the role's real principals task, then authenticates with a temporary
CA/certificate as the current local user. Expiry and End now reject fresh
connections but do not terminate an established shell. Requires sshd/ssh-keygen.
"""
from datetime import datetime, timedelta, timezone
import getpass
from itertools import count
from pathlib import Path
import re
import runpy
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import jinja2
import yaml

ROLE = Path(__file__).resolve().parents[1]
PLAYBOOKS = ROLE.parents[1] / 'playbooks'


class GroupSupportSSH(unittest.TestCase):
    def test_full_signed_identity_and_current_membership_gate_principal(self):
        helper = runpy.run_path(str(ROLE / 'files/support-ssh-principal.py'))
        principal = helper['allowed_principal']
        member = 'operator@' + helper['SUPPORT_DOMAIN']
        expiry = (datetime.now(timezone.utc) + timedelta(minutes=5)).strftime('%Y%m%d%H%M%S')
        grant = {'box': 'c0test', 'expiry': expiry, 'token': 'a' * 64}
        connection = Mock()
        open_connection = Mock(return_value=connection)
        with patch.dict(principal.__globals__, HTTPSConnection=open_connection):
            for identity in ('operator', 'operator@example.invalid', member + ' other'):
                self.assertEqual(principal(identity, grant), '')
            self.assertEqual(principal(member, {**grant, 'expiry': ''}), '')
            self.assertEqual(principal(member, {**grant, 'expiry': '20000101000000'}), '')
            self.assertEqual(principal(member, {**grant, 'token': ''}), '')
            open_connection.assert_not_called()

            connection.getresponse.return_value.status = 204
            self.assertEqual(principal(member, grant),
                             f'restrict,pty,expiry-time="{expiry}Z" operator')
            connection.request.assert_called_once_with('POST', '/c0test', headers={
                'Authorization': 'Bearer ' + grant['token'],
                'X-Support-Identity': member,
            })

            # A previously accepted certificate still needs a live allow.
            for status in (404, 302, 503):
                connection.getresponse.return_value.status = status
                self.assertEqual(principal(member, grant), '')


class SupportSSH(unittest.TestCase):
    def test_rehearsal_uses_the_protected_support_address(self):
        plays = yaml.safe_load((PLAYBOOKS / 'rehearsal-monitoring.yml').read_text())
        host, = (play['hosts'] for play in plays if play['hosts'] != 'localhost')
        self.assertTrue(re.fullmatch(r'prod-gw-[a-z0-9]+-[0-9]+', host))
        from hashlib import sha256
        source = PLAYBOOKS / 'vars_plugins'
        entry = f'"{sha256(host.encode()).hexdigest()}": "profile_01.yml"'
        self.assertTrue(entry in (source / 'inventory_profiles.py').read_text(), 'Wrong rehearsal profile')
        config = source / 'profile_01.yml'
        self.assertTrue(config.is_file(), 'Missing rehearsal host settings')
        host_vars = yaml.safe_load(config.read_text())
        self.assertTrue('ssh_support_email | default' in host_vars['openclaw_gateway_support_ssh_email'])

    def test_role_principal_gates_new_connections_not_established_shells(self):
        sshd = shutil.which('sshd') or '/usr/sbin/sshd'
        if not Path(sshd).exists():
            self.skipTest('stock sshd required')
        role_tasks = yaml.safe_load((ROLE / 'tasks/support-ssh.yml').read_text())
        task = next(t for t in role_tasks
                    if t.get('ansible.builtin.copy', {}).get('dest') == '/etc/ssh/arcforge-principals/arcforge')
        env = jinja2.Environment(undefined=jinja2.StrictUndefined)
        named_principal = 'operator'
        named_support = {'openclaw_gateway_support_ssh_email': named_principal + '@example.invalid'}
        with tempfile.TemporaryDirectory(prefix='support-sshd-') as tmp:
            root = Path(tmp)
            for key in ('host', 'ca', 'client', 'legacy'):
                subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(root / key)], check=True)
            for key, name in [('client', named_principal), ('legacy', 'support')]:
                subprocess.run(['ssh-keygen', '-q', '-s', str(root / 'ca'), '-I', 'support-' + name, '-n', name,
                                '-V', '-1m:+10m', str(root / (key + '.pub'))], check=True)
            principal = root / 'principals'

            def write_grant(expiry, identity):
                values = {'openclaw_gateway_support_expiry': expiry,
                          'openclaw_gateway_customer': {'support_email': 'support@example.invalid'},
                          **identity}
                values['support_email'] = env.from_string(task['vars']['support_email']).render(**values)
                values['support_line'] = env.from_string(task['vars']['support_line']).render(**values)
                copy = task['ansible.builtin.copy']
                principal.write_text(env.from_string(copy['content']).render(**values))
                mode = env.from_string(copy['mode']).render(**values)
                principal.chmod(int(mode, 8))
                if identity:
                    self.assertEqual(mode, '0640')
                    self.assertEqual(env.from_string(copy['group']).render(**values), 'arcforge')

            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            snippet = next(t['vars']['support_sshd_config'] for t in role_tasks
                          if t.get('ansible.builtin.copy', {}).get('dest') == '/etc/ssh/sshd_config.d/20-arcforge-access.conf')
            dropin = env.from_string(snippet).render(openclaw_gateway_support_ssh_grouped=False)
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
                ssh = ['ssh', '-F', '/dev/null', '-p', str(port), '-i', str(root / 'client'),
                       '-o', 'IdentityAgent=none', '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                       '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=/dev/null',
                       '-o', 'ControlMaster=no', '-o', 'ConnectTimeout=3', getpass.getuser() + '@127.0.0.1']
                legacy_ssh = [str(root / 'legacy') if arg == str(root / 'client') else arg for arg in ssh]
                refused_sources = count(2)

                def assert_refused(command):
                    source = '127.0.0.' + str(next(refused_sources))
                    result = subprocess.run(command[:1] + ['-b', source] + command[1:] + ['true'],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 255)
                    self.assertIn('Permission denied', result.stderr)

                alive = None
                try:
                    time.sleep(.3)
                    if server.poll() is not None:
                        log.seek(0)
                        self.fail('disposable sshd failed: ' + log.read())
                    until = datetime.now(timezone.utc) + timedelta(seconds=10)
                    # Same conservative integer-second boundary as the runner.
                    host_expiry = (until - timedelta(seconds=1)).strftime('%Y%m%d%H%M%S')
                    write_grant(host_expiry, {})
                    legacy_result = subprocess.run(legacy_ssh + ['true'], capture_output=True, text=True)
                    log.seek(0)
                    self.assertEqual(legacy_result.returncode, 0, legacy_result.stderr + log.read())
                    assert_refused(ssh)
                    write_grant(host_expiry, {'openclaw_gateway_support_ssh_email': ''})
                    assert_refused(ssh)
                    assert_refused(legacy_ssh)
                    write_grant(host_expiry, named_support)
                    assert_refused(legacy_ssh)
                    alive = subprocess.Popen(ssh + ['echo READY; sleep 11; echo SURVIVED'],
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    ready = alive.stdout.readline().strip()
                    if ready != 'READY':
                        _, error = alive.communicate(timeout=5)
                        log.seek(0)
                        self.fail(error + log.read() + 'Principals: ' + principal.read_text())
                    self.assertEqual(subprocess.run(ssh + ['true'], capture_output=True).returncode, 0)
                    write_grant('', named_support)
                    assert_refused(ssh)
                    write_grant(host_expiry, named_support)
                    time.sleep(max(0, until.timestamp() - time.time()) + .2)
                    assert_refused(ssh)
                    out, _ = alive.communicate(timeout=10)
                    self.assertEqual(alive.returncode, 0)
                    self.assertEqual(out.strip(), 'SURVIVED')
                    log.flush(); log.seek(0)
                    seen = log.read()
                    self.assertIn('support-' + named_principal, seen)
                    self.assertIn('Accepted publickey', seen)
                    self.assertIn('Connection closed', seen)
                finally:
                    if alive is not None and alive.poll() is None:
                        alive.terminate()
                        alive.communicate(timeout=5)
                    server.terminate()
                    server.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
