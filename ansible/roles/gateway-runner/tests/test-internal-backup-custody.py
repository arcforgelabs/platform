#!/usr/bin/env python3
"""Offline OpenBao wire contract: no credentials or network; no production seam."""
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import types
import unittest
from unittest import mock

path = Path(__file__).resolve().parents[1] / 'files/platform-customer-gateway'
loader = importlib.machinery.SourceFileLoader('gateway_custody', str(path))
pcg = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(pcg)


class CustodyTests(unittest.TestCase):
    def session(self, host, *, missing=False, failure=None):
        customer = pcg.CLIENT_ID.fullmatch(host)
        writer, recovery = (None, f'platform/customers/{host}/backup-recovery') if customer else pcg.INTERNAL_BACKUP[host]
        storage = {} if customer else {writer: {'r2_access_key_id': 'synthetic-id', 'r2_secret_access_key': 'synthetic-writer'}}
        if not missing: storage[recovery] = {'passphrase': 'synthetic-recovery'}
        calls = []
        class Connection:
            def __init__(self, hostname, port, **kw):
                self.hostname, self.port = hostname, port
            def request(self, method, path, body=None, headers=None):
                calls.append((method, path, json.loads(body) if body else None, headers))
                self.method, self.path, self.body = method, path, json.loads(body) if body else None
            def getresponse(self):
                if self.path == '/v1/auth/cert/login':
                    status, body = 200, {'auth': {'client_token': 'synthetic-login'}}
                elif self.path == '/v1/auth/token/revoke-self':
                    status, body = (503, {}) if failure == 'revoke' else (204, None)
                else:
                    if failure == 'transport': raise OSError('synthetic-private-error')
                    if failure in (403, 500) or (failure == 'cas' and self.method == 'POST'):
                        return types.SimpleNamespace(status=failure if isinstance(failure, int) else 400, read=lambda: b'synthetic-private-error')
                    key = self.path.removeprefix('/v1/secret/data/')
                    if self.method == 'GET':
                        status, body = (200, {'data': {'data': storage[key]}}) if key in storage else (404, {'errors': []})
                    elif key == recovery and self.body['options']['cas'] == 0 and key not in storage:
                        storage[key] = self.body['data']
                        status, body = 200, {'data': {'version': 1}}
                    else:
                        status, body = 400, {'errors': ['CAS mismatch']}
                return types.SimpleNamespace(status=status, read=lambda: json.dumps(body).encode() if body else b'')
            def close(self): pass
        return Connection, storage, calls, recovery

    def exercise(self, host, *, initialize=False, missing=False, failure=None):
        connection, storage, calls, recovery = self.session(host, missing=missing, failure=failure)
        with mock.patch.object(pcg.ssl, 'create_default_context') as tls, \
                mock.patch.object(pcg.http.client, 'HTTPSConnection', connection), \
                mock.patch.object(pcg.subprocess, 'run', return_value=types.SimpleNamespace(
                    returncode=0, stdout=b'{"MagicDNSSuffix":"synthetic.ts.net"}')):
            try:
                result = (pcg.customer_backup(host, initialize=initialize) if pcg.CLIENT_ID.fullmatch(host)
                          else pcg.internal_backup(host, initialize=initialize))
                error = None
            except ValueError as caught:
                result, error = None, str(caught)
            tls.return_value.load_cert_chain.assert_called_once_with(pcg.GATEWAY_CERT, pcg.GATEWAY_KEY)
        self.assertEqual(calls[-1][1], '/v1/auth/token/revoke-self')
        self.assertEqual(calls[-1][3]['X-Vault-Token'], 'synthetic-login')
        for method, path, _, headers in calls[1:]:
            self.assertEqual(headers['X-Vault-Token'], 'synthetic-login')
        return result, error, storage, calls, recovery

    def test_fixed_host_custody_reads_and_create_only_initialization(self):
        for host in (pcg.MAINTENANCE_HOST, pcg.TEAM_HOST):
            for initialize, missing in ((False, False), (True, False), (True, True), (False, True)):
                result, error, storage, calls, recovery = self.exercise(host, initialize=initialize, missing=missing)
                writes = [c for c in calls if c[0] == 'POST' and '/secret/data/' in c[1]]
                self.assertEqual(len(writes), int(initialize and missing))
                if missing and not initialize:
                    self.assertIsNotNone(error)
                    self.assertNotIn(recovery, storage)
                else:
                    self.assertIsNone(error)
                    self.assertEqual(result['backup_passphrase'], storage[recovery]['passphrase'])
                    if not missing: self.assertEqual(result['backup_passphrase'], 'synthetic-recovery')
                if writes: self.assertEqual(writes[0][2]['options'], {'cas': 0})
                foreign = 'platform/team/' if host == pcg.MAINTENANCE_HOST else 'platform/maintenance/'
                self.assertFalse(any(foreign in c[1] for c in calls))

    def test_customer_custody_is_create_once_and_reads_only_its_own_path(self):
        for initialize, missing in ((False, False), (True, False), (True, True), (False, True)):
            result, error, storage, calls, recovery = self.exercise('c0test', initialize=initialize, missing=missing)
            writes = [c for c in calls if c[0] == 'POST' and '/secret/data/' in c[1]]
            self.assertEqual(len(writes), int(initialize and missing))
            if missing and not initialize:
                self.assertIsNotNone(error)
            else:
                expected = {'backup_passphrase': storage[recovery]['passphrase']}
                if missing: expected['backup_passphrase_created'] = True
                self.assertEqual(result, expected)
            if writes: self.assertEqual(writes[0][2]['options'], {'cas': 0})
            data = [c[1] for c in calls if '/secret/data/' in c[1]]
            self.assertTrue(all(c == '/v1/secret/data/' + recovery for c in data))

    def test_denial_transport_and_revoke_failure_never_initialize_or_deliver(self):
        for failure in (403, 500, 'transport', 'revoke', 'cas'):
            result, error, storage, calls, recovery = self.exercise(pcg.MAINTENANCE_HOST,
                initialize=True, missing=True, failure=failure)
            self.assertIsNone(result)
            self.assertIsNotNone(error)
            self.assertNotIn('synthetic-private-error', error)
            if failure != 'revoke': self.assertNotIn(recovery, storage)


if __name__ == '__main__':
    unittest.main()
