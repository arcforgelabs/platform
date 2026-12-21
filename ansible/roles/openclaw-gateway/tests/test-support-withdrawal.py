#!/usr/bin/env python3
"""Grouped support withdrawal on a disposable unprivileged OpenSSH server.

One inetd-mode sshd per transport gives the fixture a precise disconnect
handle. This exercises connection isolation, not production PID discovery.
"""
from contextlib import contextmanager, ExitStack
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import select
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

import jinja2
import yaml

ROLE = Path(__file__).resolve().parents[1]


@contextmanager
def process(*args, **kwargs):
    with subprocess.Popen(*args, **kwargs) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)


class Withdrawal(unittest.TestCase):
    def setUp(self):
        self.sshd = shutil.which('sshd') or '/usr/sbin/sshd'
        self.assertNotEqual(os.geteuid(), 0, 'run this fixture as an unprivileged user')
        self.assertTrue(Path(self.sshd).is_file(), 'stock sshd required')
        self.user = pwd.getpwuid(os.getuid()).pw_name
        directory = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(directory.cleanup)
        root = self.root = Path(directory.name)
        for key in ('host', 'ca', 'member', 'build'):
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', root/key],
                           check=True, timeout=10)
        helper = runpy.run_path(str(ROLE/'files/support-ssh-principal.py'))
        self.identity = 'operator@' + helper['SUPPORT_DOMAIN']
        subprocess.run(['ssh-keygen', '-q', '-s', root/'ca', '-I', self.identity,
                        '-z', '2128', '-n', 'operator', '-V', '-1m:+10m', root/'member.pub'],
                       check=True, timeout=10)
        (root/'pins').write_text('fixture ' + (root/'host.pub').read_text())
        tasks = yaml.safe_load((ROLE/'tasks/support-ssh.yml').read_text())
        template = next(t['vars']['support_sshd_config'] for t in tasks
                        if 'support_sshd_config' in t.get('vars', {}))
        dropin = jinja2.Environment(trim_blocks=True).from_string(template).render(
            openclaw_gateway_support_ssh_grouped=True)
        # Use a system-owned interpreter for the principals command. Only
        # the HTTPS exchange and paths are local substitutes.
        (root/'lookup.py').write_text(f"""
from pathlib import Path
import runpy
from unittest.mock import Mock
root = Path(__file__).parent
main = runpy.run_path({str(ROLE/'files/support-ssh-principal.py')!r})['main']
connection = Mock()
connection.getresponse.return_value.status = int((root/'status').read_text())
main.__globals__.update(CONFIG=root/'grant', HTTPSConnection=Mock(return_value=connection))
main()
""")
        dropin = (dropin.replace('/etc/ssh/arcforge-access-ca.pub', str(root/'ca.pub'))
                  .replace('/etc/ssh/arcforge-principals/%u', str(root/'unused'))
                  .replace('Match User arcforge', 'Match User ' + self.user)
                  .replace('arcforge-ssh-lookup', self.user)
                  .replace('/usr/local/sbin/arcforge-support-ssh-principal',
                           f'/usr/bin/python3 -I {root}/lookup.py'))
        self.config = root/'config'
        self.config.write_text(f"""HostKey {root}/host
AuthorizedKeysFile {root}/build.pub
PasswordAuthentication no
KbdInteractiveAuthentication no
StrictModes no
UsePAM no
{dropin}
""")
        self.open_until = datetime.now(timezone.utc) + timedelta(minutes=5)
        self.grant(self.open_until)
        (root/'status').write_text('204')

    def grant(self, until):
        expiry = until.strftime('%Y%m%d%H%M%S') if until else ''
        (self.root/'grant').write_text(json.dumps(dict(box='c0test', expiry=expiry, token='a'*64)))

    @contextmanager
    def connect(self, key, command='sh'):
        with ExitStack() as stack:
            listener = stack.enter_context(socket.socket())
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            listener.settimeout(8)
            args = ['ssh', '-F', '/dev/null', '-T', '-p', str(listener.getsockname()[1]),
                    '-i', self.root/key, '-oIdentityAgent=none', '-oIdentitiesOnly=yes',
                    '-oBatchMode=yes', '-oControlPath=none', '-oConnectTimeout=8',
                    '-oHostKeyAlias=fixture', '-oStrictHostKeyChecking=yes',
                    '-oGlobalKnownHostsFile=/dev/null', f'-oUserKnownHostsFile={self.root}/pins',
                    self.user + '@127.0.0.1', command]
            client = stack.enter_context(process(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                 stderr=subprocess.PIPE, bufsize=0))
            with listener.accept()[0] as sock:
                server = stack.enter_context(process([self.sshd, '-i', '-e', '-f', self.config],
                                                     stdin=sock, stdout=sock, stderr=subprocess.PIPE))
            listener.close()
            yield client, server

    def fresh(self, key, expected):
        with self.connect(key, 'true') as (client, server):
            _, error = client.communicate(timeout=10)
            _, log = server.communicate(timeout=10)
            self.assertEqual(client.returncode, expected, error + log)
            if expected:
                self.assertIn(b'Permission denied', error)
                self.assertIn(b'Failed publickey', log)

    def ping(self, client):
        client.stdin.write(b'echo alive\n')
        client.stdin.flush()
        self.assertTrue(select.select([client.stdout], [], [], 8)[0])
        self.assertEqual(client.stdout.readline(), b'alive\n')

    def test_withdrawal_and_selective_disconnect(self):
        with self.connect('build') as (build, _), self.connect('member') as (sibling, _):
            self.ping(build)
            self.ping(sibling)
            for trigger in ('expiry', 'end-now', 'removal'):
                if trigger == 'expiry':
                    until = datetime.now(timezone.utc) + timedelta(seconds=8)
                    self.grant(until)
                with self.subTest(trigger=trigger), self.connect('member') as (target, server):
                    self.ping(target)
                    self.fresh('member', 0)
                    if trigger == 'expiry':
                        time.sleep(max(0, until.timestamp() - time.time() + .2))
                    elif trigger == 'end-now':
                        self.grant(None)
                    else:
                        (self.root/'status').write_text('404')
                    self.fresh('member', 255)
                    for client in (target, sibling, build):
                        self.ping(client)
                    server.terminate()
                    _, log = server.communicate(timeout=8)
                    identity = re.escape(self.identity.encode())
                    self.assertRegex(log, rb'Accepted publickey.*' + identity + rb' .*serial 2128\b')
                    self.assertEqual(target.wait(timeout=8), 255)
                    self.ping(sibling)
                    self.ping(build)
                    self.fresh('build', 0)
                self.grant(self.open_until)
                (self.root/'status').write_text('204')
                self.fresh('member', 0)


if __name__ == '__main__':
    unittest.main()
