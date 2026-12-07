#!/usr/bin/env python3
"""Native 2.7.1 policy/identity experiment with disposable loopback data.

This qualifies native primitives for the proposed capability/hard-expiry
contract, NOT a finished host lifecycle owner or admitted recovery route.
All keys, groups, JWTs, tokens and CA data are synthetic. No hardware or kit access.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
from threading import Barrier
import time
import urllib.error
import urllib.request

SOURCE = Path(__file__).resolve().parents[2]


def main():
    bao = shutil.which('bao')
    assert bao, 'Pinned OpenBao 2.7.1 must already be installed'
    with tempfile.TemporaryDirectory(prefix='recovery2059-native-') as directory:
        work = Path(directory)
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(work), 'LANG': 'C', 'NO_PROXY': '*'}
        def command(argv, data=None):
            result = subprocess.run(argv, input=data, capture_output=True, env=env, timeout=10)
            assert result.returncode == 0, 'Native fixture command failed; output withheld'
            return result.stdout
        assert b'v2.7.1 ' in command([bao, 'version']), 'This proof pins native OpenBao 2.7.1'
        def port():
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                return sock.getsockname()[1]
        api_port, cluster_port = port(), port()
        for name, cn in (('server', 'localhost'), ('requester', 'recovery2059-stack-write'),
                         ('other', 'recovery2059-stack-write'), ('old', 'old-machine')):
            command(['/usr/bin/openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt',
                     'ec_paramgen_curve:prime256v1', '-nodes', '-days', '1', '-subj', '/CN='+cn,
                     '-addext', 'basicConstraints=critical,CA:FALSE',
                     '-addext', 'subjectAltName=IP:127.0.0.1',
                     '-keyout', str(work/(name+'.key')), '-out', str(work/(name+'.crt'))])
        address = 'https://127.0.0.1:'+str(api_port)
        config = work/'server.hcl'
        config.write_text(f'''api_addr = "{address}"
cluster_addr = "https://127.0.0.1:{cluster_port}"
disable_mlock = true
storage "inmem" {{}}
listener "tcp" {{
 address = "127.0.0.1:{api_port}"
 cluster_address = "127.0.0.1:{cluster_port}"
 tls_cert_file = "{work}/server.crt"
 tls_key_file = "{work}/server.key"
}}
''')
        root = ''
        def api(path, payload=None, token=None, cert=None, method=None):
            context = ssl.create_default_context(cafile=str(work/'server.crt'))
            if cert:
                context.load_cert_chain(str(work/(cert+'.crt')), str(work/(cert+'.key')))
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                                urllib.request.HTTPSHandler(context=context))
            headers = {'Content-Type': 'application/json', 'X-Vault-Token': root if token is None else token}
            req = urllib.request.Request(address+'/v1/'+path,
                                         data=None if payload is None else json.dumps(payload).encode(),
                                         headers=headers, method=method)
            try:
                with opener.open(req, timeout=5) as response:
                    raw = response.read()
                    return response.status, json.loads(raw) if raw else {}
            except urllib.error.HTTPError as error:
                return error.code, json.loads(error.read())
        def checked(path, payload=None, **kwargs):
            status, response = api(path, payload, **kwargs)
            assert status in (200, 204), 'Native request refused at '+path+'; output withheld'
            return response
        with (work/'server.log').open('wb') as log:
            server = subprocess.Popen([bao, 'server', '-config='+str(config)], env=env, stdout=log, stderr=log)
            try:
                for _ in range(100):
                    try:
                        if api('sys/init')[0] == 200:
                            break
                    except OSError:
                        pass
                    assert server.poll() is None, 'Disposable server failed'
                    time.sleep(.05)
                else:
                    raise AssertionError('Disposable server startup timed out')
                init = checked('sys/init', {'secret_shares': 1, 'secret_threshold': 1})
                root = init['root_token']
                checked('sys/unseal', {'key': init['keys_base64'][0]})
                checked('sys/auth/cert', {'type': 'cert'})
                checked('sys/mounts/kv-admin', {'type': 'kv', 'options': {'version': '2'}})
                checked('kv-admin/data/platform/stack-write', {'data': {'token': 'approved-stack-write'}})
                checked('kv-admin/data/platform/neighbor', {'data': {'token': 'fake-neighbor'}})
                policy = (SOURCE/'scripts/openbao/recovery2059/requester.hcl').read_text()
                checked('sys/policies/acl/recovery2059-requester', {'policy': policy})
                approve_policy = 'path "sys/control-group/*" { capabilities = ["update"] }'
                checked('sys/policies/acl/staff-approve', {'policy': approve_policy})
                checked('sys/policies/acl/old-machine', {'policy': 'path "kv-admin/data/platform/neighbor" { capabilities = ["read"] }'})
                old_role = dict(certificate=(work/'old.crt').read_text(), token_policies=['old-machine'],
                                token_no_default_policy=True)
                checked('auth/cert/certs/old-machine', old_role)
                old_before = checked('auth/cert/certs/old-machine')['data']
                # Native signing accepts a public CSR, never an exported private
                # key. The fake CA stays in disposable OpenBao. CSR extensions
                # deliberately ask for forbidden names and server/CA authority.
                checked('sys/mounts/pki-machines', {'type': 'pki'})
                checked('pki-machines/root/generate/internal',
                        {'common_name': 'Synthetic machines only', 'ttl': '1h',
                         'key_type': 'ec', 'key_bits': 256})
                checked('pki-machines/roles/recovery2059-stack-write',
                        {'allowed_domains': ['recovery2059-stack-write'], 'allow_bare_domains': True,
                         'allow_subdomains': False, 'allow_localhost': False, 'allow_ip_sans': False,
                         'enforce_hostnames': False, 'server_flag': False, 'client_flag': True,
                         'use_csr_common_name': False, 'use_csr_sans': False,
                         'key_type': 'ec', 'key_bits': 256, 'ttl': '5m', 'max_ttl': '5m'})
                csr = command(['/usr/bin/openssl', 'req', '-new', '-key', str(work/'requester.key'),
                               '-subj', '/CN=recovery2059-stack-write',
                               '-addext', 'subjectAltName=DNS:forbidden.invalid',
                               '-addext', 'basicConstraints=critical,CA:TRUE',
                               '-addext', 'extendedKeyUsage=serverAuth'])
                signed = checked('pki-machines/sign/recovery2059-stack-write',
                                 {'csr': csr.decode(), 'common_name': 'recovery2059-stack-write',
                                  'ttl': '5m'})['data']
                (work/'requester.crt').write_text(signed['certificate'])
                (work/'machines-ca.crt').write_text(checked('pki-machines/cert/ca')['data']['certificate'])
                command(['/usr/bin/openssl', 'verify', '-purpose', 'sslclient',
                         '-CAfile', str(work/'machines-ca.crt'), str(work/'requester.crt')])
                leaf = signed['certificate'].encode()
                assert 'private_key' not in signed
                details = command(['/usr/bin/openssl', 'x509', '-noout', '-text'], leaf)
                assert b'forbidden.invalid' not in details and b'CA:TRUE' not in details
                assert b'TLS Web Client Authentication' in details
                assert b'TLS Web Server Authentication' not in details
                assert command(['/usr/bin/openssl', 'x509', '-pubkey', '-noout'], leaf) == command(
                    ['/usr/bin/openssl', 'req', '-pubkey', '-noout'], csr)
                assert command(['/usr/bin/openssl', 'x509', '-subject', '-noout', '-nameopt', 'RFC2253'],
                               leaf).strip() == b'subject=CN=recovery2059-stack-write'
                serial = command(['/usr/bin/openssl', 'x509', '-serial', '-noout'], leaf).decode().strip()[7:]
                assert int(serial, 16) == int(signed['serial_number'].replace(':', ''), 16)
                end = command(['/usr/bin/openssl', 'x509', '-enddate', '-noout'], leaf).decode().strip()[9:]
                not_after = datetime.strptime(end, '%b %d %H:%M:%S %Y %Z').replace(tzinfo=timezone.utc).timestamp()
                assert not_after == signed['expiration'] and 0 < not_after-time.time() <= 300
                assert checked('pki-machines/cert/'+signed['serial_number'])['data']['certificate'] == signed['certificate']
                print('PASS native CSR sign: same public key, fixed CN/client-only, discarded extensions, serial/expiry')
                role = dict(certificate=(work/'requester.crt').read_text(),
                            allowed_common_names=['recovery2059-stack-write'],
                            token_policies=['recovery2059-requester'], token_no_default_policy=True,
                            token_ttl='5m', token_max_ttl='5m', token_explicit_max_ttl='5m', token_period=0, token_type='service')
                checked('auth/cert/certs/recovery2059-stack-write', role)
                # A second key with the SAME CN still cannot match an exact leaf.
                assert api('auth/cert/login', {'name': 'recovery2059-stack-write'}, token='', cert='other')[0] == 400
                assert api('auth/cert/login', {'name': 'old-machine'}, token='', cert='requester')[0] == 400
                login = checked('auth/cert/login', {'name': 'recovery2059-stack-write'}, token='', cert='requester')['auth']
                requester, entity = login['client_token'], login['entity_id']
                assert login['policies'] == ['recovery2059-requester'] and login['lease_duration'] <= 300
                assert login['renewable'] is True, 'Native metadata changed; reassess proposed contract'
                accessor = checked('sys/auth')['data']['cert/']['accessor']
                alias = checked('identity/lookup/entity', {'alias_name': 'recovery2059-stack-write', 'alias_mount_accessor': accessor})['data']
                assert alias['id'] == entity, 'Cert alias is not the leaf CN on this native version'
                fresh = checked('identity/entity/id/'+entity)['data']
                assert not login.get('identity_policies') and not fresh['policies']
                assert not fresh['direct_group_ids'] and not fresh['inherited_group_ids']
                assert len(fresh['aliases']) == 1 and fresh['aliases'][0]['mount_accessor'] == accessor
                for path, payload, method in (
                    ('kv-admin/data/platform/neighbor', None, 'GET'),
                    ('kv-admin/metadata/platform', None, 'LIST'),
                    ('kv-admin/data/platform/stack-write', {'data': {'token': 'changed'}}, 'POST'),
                    ('sys/control-group/authorize', {'accessor': 'fake'}, 'POST'),
                    ('auth/token/create', {}, 'POST'),
                    ('auth/token/create-orphan', {}, 'POST'),
                    ('auth/token/create/missing-role', {}, 'POST'),
                    ('auth/token/renew-self', {}, 'POST'),
                    ('auth/token/renew', {'token': requester, 'increment': '1h'}, 'POST'),
                    ('auth/token/renew-accessor', {'accessor': login['accessor']}, 'POST'),
                    ('sys/leases/renew', {'lease_id': 'auth/cert/login/fake'}, 'POST'),
                    ('sys/renew/auth/cert/login/fake', {}, 'POST'),
                    ('auth/cert/renew', {}, 'POST'),
                    ('identity/entity/id/'+entity, {'policies': ['default']}, 'POST'),
                    ('pki-machines/issue/old-machine', {}, 'POST')):
                    for actor in (requester, ''):
                        assert api(path, payload, token=actor, cert='requester', method=method)[0] in (403, 404), path
                before = checked('auth/token/lookup', {'token': requester})['data']
                time.sleep(1.1)
                renewed = checked('auth/token/renew', {'token': requester, 'increment': '1h'}, cert='requester')['auth']
                after = checked('auth/token/lookup', {'token': requester})['data']
                expiry = lambda data: datetime.fromisoformat(data['expire_time'].replace('Z', '+00:00')).timestamp()
                assert expiry(after)-expiry(before) < 1.1
                assert after['explicit_max_ttl'] == 300 and renewed['lease_duration'] < 300
                print('PASS isolated entity, denied renewal/mint APIs, privileged renewal retains issue-time hard cap')
                # Login is public. Omitted-name selection and repeat sessions
                # work; losing the response does not undo issuance.
                second = checked('auth/cert/login', {}, token='', cert='requester')['auth']
                lost_accessor = checked('auth/cert/login', {'name': 'recovery2059-stack-write'},
                                        token='', cert='requester')['auth']['accessor']
                assert second['entity_id'] == entity and second['client_token'] != requester
                assert api('auth/cert/login', {}, token='', cert='other')[0] >= 400
                held = checked('kv-admin/data/platform/stack-write', token=requester)
                wrap = held['wrap_info']
                extra = checked('kv-admin/data/platform/stack-write', token=requester)['wrap_info']
                assert not held.get('data') and wrap['ttl'] <= 300 and extra['accessor'] != wrap['accessor']
                print('GAP reproduced: repeated/omitted-name login, lost issuance, multiple pending reads')
                denied_status, denied = api('sys/wrapping/unwrap', {'token': wrap['token']})
                assert denied_status >= 400 and not denied.get('data'), 'Read escaped the unapproved control group'
                # Exercise configure-staff's native EXTERNAL JWT group model.
                # All issuer keys and claims here are synthetic ES256 data.
                checked('sys/auth/jwt-staff', {'type': 'jwt'})
                command(['/usr/bin/openssl', 'genpkey', '-algorithm', 'EC', '-pkeyopt',
                         'ec_paramgen_curve:prime256v1', '-out', str(work/'staff.key')])
                pub = command(['/usr/bin/openssl', 'pkey', '-in', str(work/'staff.key'), '-pubout']).decode()
                checked('auth/jwt-staff/config', {'bound_issuer': 'https://synthetic.invalid',
                        'jwt_supported_algs': ['ES256'], 'jwt_validation_pubkeys': [pub]})
                checked('auth/jwt-staff/role/staff', {'role_type': 'jwt', 'bound_audiences': ['openbao'],
                        'user_claim': 'sub', 'groups_claim': 'groups',
                        'bound_claims': {'azp': 'openbao-cli', 'groups': ['staff-write', 'staff-approve']},
                        'token_ttl': '5m', 'token_max_ttl': '5m', 'token_explicit_max_ttl': '5m'})
                jwt_accessor = checked('sys/auth')['data']['jwt-staff/']['accessor']
                group = checked('identity/group', {'name': 'staff-approve', 'type': 'external',
                                                   'policies': ['staff-approve']})['data']['id']
                checked('identity/group-alias', {'name': 'staff-approve', 'mount_accessor': jwt_accessor,
                                                 'canonical_id': group})
                def staff(subject):
                    b64 = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b'=')
                    now = int(time.time())
                    body = {'iss': 'https://synthetic.invalid', 'aud': 'openbao', 'sub': subject,
                            'azp': 'openbao-cli', 'groups': ['staff-approve'], 'iat': now, 'exp': now+300}
                    msg = b'.'.join(b64(json.dumps(value).encode()) for value in
                                    ({'alg': 'ES256', 'typ': 'JWT'}, body))
                    der = command(['/usr/bin/openssl', 'dgst', '-sha256', '-sign', str(work/'staff.key')], msg)
                    # P256's native DER signature to JWS's fixed 64-byte form.
                    rlen = der[3]
                    r = int.from_bytes(der[4:4+rlen], 'big')
                    ss = int.from_bytes(der[6+rlen:6+rlen+der[5+rlen]], 'big')
                    jwt = (msg+b'.'+b64(r.to_bytes(32, 'big')+ss.to_bytes(32, 'big'))).decode()
                    return checked('auth/jwt-staff/login', {'role': 'staff', 'jwt': jwt}, token='')['auth']
                approver = staff('synthetic-samuel')
                samuel = approver['entity_id']
                assert samuel != entity and staff('synthetic-samuel')['entity_id'] == samuel
                assert approver['identity_policies'] == ['staff-approve']
                pinned_group = checked('identity/group/id/'+group)['data']
                assert pinned_group['type'] == 'external' and samuel in pinned_group['member_entity_ids']
                assert pinned_group['alias']['mount_accessor'] == jwt_accessor
                pending = checked('sys/control-group/request', {'accessor': wrap['accessor']})['data']
                assert pending['request_path'] == 'kv-admin/data/platform/stack-write'
                assert pending['request_operation'] == 'read' and pending['request_entity']['ID'] == entity
                assert not pending['approved'] and not pending['authorizations']
                assert api('sys/control-group/request', {'accessor': 'wrong-accessor'})[0] >= 400
                # Drop the authorize reply, then observe the SAME accessor.
                checked('sys/control-group/authorize', {'accessor': wrap['accessor']}, token=approver['client_token'])
                approved = checked('sys/control-group/request', {'accessor': wrap['accessor']})['data']
                assert approved['approved'] and [a['entity_id'] for a in approved['authorizations']] == [samuel]
                duplicate_status, duplicate = api('sys/control-group/authorize', {'accessor': wrap['accessor']},
                                                  token=approver['client_token'])
                assert duplicate_status >= 400 and 'approver has already authorized' in ' '.join(duplicate['errors'])
                got = checked('sys/wrapping/unwrap', {'token': wrap['token']}, token='')
                assert got['data']['data'] == {'token': 'approved-stack-write'}
                repeated_status, repeated = api('sys/wrapping/unwrap', {'token': wrap['token']}, token='')
                # Control-group wrapping is NOT ordinary single-use response
                # wrapping on this native build: repeated deferred read works.
                assert repeated_status == 200 and repeated['data']['data'] == {'token': 'approved-stack-write'}
                checked('auth/token/revoke-accessor', {'accessor': wrap['accessor']})
                assert api('sys/wrapping/unwrap', {'token': wrap['token']}, token='')[0] >= 400
                print('GAP reproduced: approved control-group wrapper repeats the read until explicit revocation')
                # Native ACL pins the group, NOT Samuel or one pending read.
                other_staff = staff('synthetic-other-member')
                assert other_staff['entity_id'] != samuel
                assert checked('sys/control-group/authorize', {'accessor': extra['accessor']},
                               token=other_staff['client_token'])['data']['approved']
                checked('auth/token/revoke-accessor', {'accessor': extra['accessor']})
                assert api('sys/wrapping/unwrap', {'token': extra['token']}, token='')[0] >= 400
                print('PASS external staff group, stable human entity, pending facts, lost/duplicate approval and explicit wrapper revocation')
                print('GAP reproduced: another group member can approve a second request; fixed Samuel binding still needed')
                # Qualify native use accounting instead of blindly selecting 1.
                # This is a candidate per-token bound, not enrollment cutoff.
                for uses in (1, 2):
                    checked('auth/cert/certs/recovery2059-stack-write', dict(role, token_num_uses=uses))
                    limited = checked('auth/cert/login', {}, token='', cert='requester')['auth']
                    limited_wrap = checked('kv-admin/data/platform/stack-write', token=limited['client_token'])['wrap_info']
                    checked('sys/control-group/authorize', {'accessor': limited_wrap['accessor']}, token=approver['client_token'])
                    if uses == 1:
                        status, response = api('sys/wrapping/unwrap', {'token': limited_wrap['token']}, token='')
                        assert status >= 400 and not response.get('data')
                    else:
                        # Both unwrappers race the same original request token.
                        barrier = Barrier(2)
                        def racing_unwrap():
                            barrier.wait(timeout=5)
                            return api('sys/wrapping/unwrap', {'token': limited_wrap['token']}, token='')
                        with ThreadPoolExecutor(max_workers=2) as pool:
                            attempts = [pool.submit(racing_unwrap) for _ in range(2)]
                            replies = [attempt.result(timeout=6) for attempt in attempts]
                        assert sum(status == 200 and response.get('data', {}).get('data') == {
                            'token': 'approved-stack-write'} for status, response in replies) == 1
                        assert sum(status >= 400 and not response.get('data') for status, response in replies) == 1
                        status, response = api('sys/wrapping/unwrap', {'token': limited_wrap['token']}, token='')
                        assert status >= 400 and not response.get('data')
                    assert api('kv-admin/data/platform/stack-write', token=limited['client_token'])[0] == 403
                    checked('auth/token/revoke-accessor', {'accessor': limited_wrap['accessor']})
                checked('auth/cert/certs/recovery2059-stack-write', role)
                print('PASS candidate use count: 1 breaks deferred read; 2 permits exactly one of two racing unwraps, then refuses reuse')
                # Three-second analogues prove elapsed-time boundaries without
                # a five-minute CI sleep. Leaf expiry does NOT clip a token.
                short_leaf = checked('pki-machines/sign/recovery2059-stack-write',
                                     {'csr': csr.decode(), 'common_name': 'recovery2059-stack-write',
                                      'ttl': '3s'})['data']['certificate']
                (work/'requester.crt').write_text(short_leaf)
                short_role = dict(role, certificate=short_leaf, token_ttl='15s',
                                  token_max_ttl='15s', token_explicit_max_ttl='15s')
                checked('auth/cert/certs/recovery2059-stack-write', short_role)
                leaf_session = checked('auth/cert/login', {}, token='', cert='requester')['auth']
                leaf_wrap = checked('kv-admin/data/platform/stack-write', token=leaf_session['client_token'])['wrap_info']
                checked('sys/control-group/authorize', {'accessor': leaf_wrap['accessor']}, token=approver['client_token'])
                # Existing wrappers keep their original TTL when policy changes.
                checked('sys/policies/acl/recovery2059-requester', {'policy': policy.replace('ttl = "5m"', 'ttl = "2s"')})
                expiring_wrap = checked('kv-admin/data/platform/stack-write', token=requester)['wrap_info']
                assert expiring_wrap['ttl'] <= 2
                checked('sys/control-group/authorize', {'accessor': expiring_wrap['accessor']}, token=approver['client_token'])
                checked('auth/cert/certs/recovery2059-stack-write', dict(short_role, token_ttl='3s',
                        token_max_ttl='3s', token_explicit_max_ttl='3s'))
                expiring_session = checked('auth/cert/login', {}, token='', cert='requester')['auth']
                checked('sys/policies/acl/recovery2059-requester', {'policy': policy})
                time.sleep(4)
                expired_status, expired_login = api('auth/cert/login', {}, token='', cert='requester')
                assert expired_status >= 400 and not expired_login.get('auth')
                assert api('kv-admin/data/platform/stack-write', token=expiring_session['client_token'])[0] == 403
                assert api('sys/wrapping/unwrap', {'token': expiring_wrap['token']}, token='')[0] >= 400
                assert checked('sys/wrapping/unwrap', {'token': leaf_wrap['token']}, token='')['data']['data'] == {
                    'token': 'approved-stack-write'}
                checked('auth/token/revoke-accessor', {'accessor': leaf_session['accessor']})
                assert api('sys/wrapping/unwrap', {'token': leaf_wrap['token']}, token='')[0] >= 400
                checked('auth/token/revoke-accessor', {'accessor': leaf_wrap['accessor']})
                (work/'requester.crt').write_bytes(leaf)
                checked('auth/cert/certs/recovery2059-stack-write', role)
                print('PASS elapsed token/wrapper expiry; GAP: expired leaf still permits existing approved deferred read')
                checked('sys/policies/acl/staff-write', {'policy': 'path "kv-admin/data/platform/neighbor" { capabilities = ["read"] }'})
                checked('identity/group', {'name': 'legacy-human', 'type': 'internal',
                                           'policies': ['staff-write'], 'member_entity_ids': [samuel]})
                token_accessor = checked('sys/auth')['data']['token/']['accessor']
                checked('identity/entity-alias', {'name': 'synthetic-samuel', 'mount_accessor': token_accessor, 'canonical_id': samuel})
                checked('auth/token/roles/recovery2059-test', {'allowed_entity_aliases': ['synthetic-samuel'],
                                                             'allowed_policies': ['staff-approve'], 'orphan': True, 'renewable': False})
                alias_token = checked('auth/token/create/recovery2059-test', {'entity_alias': 'synthetic-samuel',
                                    'policies': ['staff-approve'], 'no_default_policy': True, 'ttl': '5m', 'renewable': False})['auth']
                assert alias_token['entity_id'] == samuel and alias_token['renewable'] is False
                assert sorted(alias_token['identity_policies']) == ['staff-approve', 'staff-write']
                assert checked('kv-admin/data/platform/neighbor', token=alias_token['client_token'])['data']['data']['token'] == 'fake-neighbor'
                # Deliberately contaminate requester identity to exercise the
                # native self-approval check, not merely an ACL refusal.
                checked('identity/entity-alias', {'name': 'synthetic-self-probe', 'mount_accessor': jwt_accessor,
                                                  'canonical_id': entity})
                self_actor = staff('synthetic-self-probe')
                self_wrap = checked('kv-admin/data/platform/stack-write', token=requester)['wrap_info']
                self_status, self_denied = api('sys/control-group/authorize', {'accessor': self_wrap['accessor']},
                                               token=self_actor['client_token'])
                assert self_status >= 400 and 'token owner cannot be approver' in ' '.join(self_denied['errors'])
                checked('auth/token/revoke-accessor', {'accessor': self_actor['accessor']})
                checked('auth/token/revoke-accessor', {'accessor': self_wrap['accessor']})
                revoked_wrap = checked('kv-admin/data/platform/stack-write', token=second['client_token'])['wrap_info']
                checked('sys/control-group/authorize', {'accessor': revoked_wrap['accessor']}, token=approver['client_token'])
                checked('auth/token/revoke-accessor', {'accessor': second['accessor']})
                assert api('sys/wrapping/unwrap', {'token': revoked_wrap['token']}, token='')[0] >= 400
                checked('auth/token/revoke-accessor', {'accessor': revoked_wrap['accessor']})
                # Stop fresh login before scanning. Deletion is NOT revoke.
                checked('auth/cert/certs/recovery2059-stack-write', method='DELETE')
                for payload in ({}, {'name': 'recovery2059-stack-write'}):
                    assert api('auth/cert/login', payload, token='', cert='requester')[0] >= 400
                held_after_cutoff = checked('kv-admin/data/platform/stack-write', token=requester)['wrap_info']
                listed = checked('auth/token/accessors', method='LIST')['data']
                assert set(listed) == {'keys'}  # 2.7.1 full list, no pagination contract.
                found = set()
                for acc in listed['keys']:
                    info = checked('auth/token/lookup-accessor', {'accessor': acc})['data']
                    if info.get('entity_id') == entity:
                        found.add(acc)
                        checked('auth/token/revoke-accessor', {'accessor': acc})
                assert {login['accessor'], lost_accessor} <= found
                assert api('kv-admin/data/platform/stack-write', token=requester)[0] == 403
                # Wrappers have separate accessors. A known wrapper is not an
                # exhaustive inventory of unknown wrappers from lost reads.
                checked('auth/token/revoke-accessor', {'accessor': held_after_cutoff['accessor']})
                assert api('sys/wrapping/unwrap', {'token': held_after_cutoff['token']}, token='')[0] >= 400
                for acc in checked('auth/token/accessors', method='LIST')['data']['keys']:
                    assert checked('auth/token/lookup-accessor', {'accessor': acc})['data'].get('entity_id') != entity
                assert checked('auth/cert/certs/old-machine')['data'] == old_before
                old = checked('auth/cert/login', {'name': 'old-machine'}, token='', cert='old')['auth']['client_token']
                assert checked('kv-admin/data/platform/neighbor', token=old)['data']['data']['token'] == 'fake-neighbor'
                print('PASS self-approval denial, inherited-grant counterexample, revoked deferred unwrap')
                print('PASS cutoff then native accessor scan finds lost issuance; revocation preserves old role')
                print('NOT QUALIFIED: durable host owner, total cutoff, unknown/partial outcome recovery, installer and live pins')
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == '__main__':
    main()
