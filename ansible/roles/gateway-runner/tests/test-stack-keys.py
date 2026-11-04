#!/usr/bin/python3 -I
"""Security boundary owner: single-response capability, not a broad unit token.
Existing gate/attack tests own OIDC and systemd hardening. This file owns
payload admission, fail-closed transport, and the exact broker request.
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'files/platform-stack-keys'
loader = importlib.machinery.SourceFileLoader('keys', str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
k = importlib.util.module_from_spec(spec)
loader.exec_module(k)
ALLOWED = r'^(AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|TF_VAR_[a-z0-9_]+)$'


class Keys(unittest.TestCase):
    def test_admission_is_atomic_and_never_echoes_values(self):
        for data, mode in [({'PATH': 'do-not-echo'}, 'plan'),
                           ({'TF_VAR_x': 'do-not-echo\nPATH=bad'}, 'plan'),
                           ({'TF_VAR_x': 'do-not-echo\0'}, 'plan'),
                           ({'PLAN_REFRESH': 'false'}, 'apply'),
                           ({'TF_VAR_x': 2}, 'plan'), ({}, 'plan')]:
            with self.subTest(data=list(data)), self.assertRaises(k.Refused) as e:
                k.validate(data, mode, ALLOWED)
            self.assertNotIn('do-not-echo', str(e.exception))
        self.assertEqual(k.validate({'TF_VAR_x': 'ordinary0=a=b', 'PLAN_REFRESH': 'false'}, 'plan', ALLOWED),
                         {'TF_VAR_x': 'ordinary0=a=b', 'PLAN_REFRESH': 'false'})

    def test_broker_binds_exact_response_and_only_unmigrated_can_fallback(self):
        config = json.dumps({'address': 'https://bao.example', 'stacks': {'logging': 'openbao'}})
        def read(path, owner=0):
            return config if path == k.CONFIG else 'agent-token-never-delivered'
        seen = []
        def request(addr, token, path, **kw):
            seen.append((path, kw))
            return {'wrap_info': {'token': 'one-use-capability', 'creation_path': path}}
        with patch.object(k.pwd, 'getpwnam'), patch.object(k.os, 'geteuid', return_value=0), patch.object(k, 'root_file', side_effect=read), patch.object(k, 'request', side_effect=request):
            self.assertIsNone(k.broker('plan', 'unmigrated'))
            self.assertEqual(k.broker('plan', 'logging'), {'address': 'https://bao.example', 'token': 'one-use-capability'})
            self.assertEqual(seen, [('kv-platform/data/stacks/logging/plan', {'wrap': True})])
            with self.assertRaises(k.Refused):
                k.broker('plan', '../logging/apply')
        for sources in ([], None, {'logging': 'unknown'}):
            malformed = json.dumps({'address': 'https://bao.example', 'stacks': sources})
            with patch.object(k.os, 'geteuid', return_value=0), patch.object(k, 'root_file', return_value=malformed):
                with self.assertRaises(k.Refused):
                    k.broker('plan', 'logging')
        with patch.object(k.pwd, 'getpwnam'), patch.object(k.os, 'geteuid', return_value=0), patch.object(k, 'root_file', side_effect=read), patch.object(k, 'request', side_effect=k.Refused('sealed')):
            with self.assertRaises(k.Refused):
                k.broker('plan', 'logging')

    def test_agent_owned_regular_file_only_not_writable_or_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'token'
            path.write_text('synthetic')
            path.chmod(0o640)
            self.assertEqual(k.root_file(str(path), os.getuid()), 'synthetic')
            with patch.object(k, 'TOKEN', str(path)):
                path.chmod(0o644)
                with self.assertRaises(k.Refused):
                    k.root_file(str(path), os.getuid())
            path.chmod(0o666)
            with self.assertRaises(k.Refused):
                k.root_file(str(path), os.getuid())
            link = Path(folder) / 'link'
            link.symlink_to(path)
            with self.assertRaises(k.Refused):
                k.root_file(str(link), os.getuid())

    def test_transport_rejects_non_https_and_does_not_echo_server_errors(self):
        for addr in ('http://bao.example', 'https://user:pass@bao.example', 'https://bao.example/path'):
            with self.assertRaises(k.Refused):
                k.request(addr, 'token', 'sys/wrapping/unwrap', {})
        with patch.object(k.urllib.request, 'build_opener') as opener:
            opener.return_value.open.side_effect = OSError('secret-server-body')
            with self.assertRaises(k.Refused) as e:
                k.request('https://bao.example', 'token', 'sys/wrapping/unwrap', {})
            self.assertNotIn('secret-server-body', str(e.exception))


if __name__ == '__main__':
    unittest.main()
