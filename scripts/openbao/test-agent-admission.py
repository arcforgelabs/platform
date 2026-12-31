#!/usr/bin/env python3
"""Real loopback OpenBao admission; no installation or production calls.

ANSIBLE_PLAYBOOK=ansible-playbook python3 scripts/openbao/test-agent-admission.py [source-tree]
The optional tree enables red/green against a trusted archived base.
"""
import json
import runpy
from unittest.mock import patch
import ssl
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
ANSIBLE = os.environ.get('ANSIBLE_PLAYBOOK', 'ansible-playbook')
operator_host = runpy.run_path(str(Path(__file__).resolve().parents[2] / "ansible/roles/gateway-runner/tests/fixtures/operator-host.py"))
ROBOFORGE_HOST = operator_host["roboforge_host"]()

HAVEN, AEGIS, ROBOFORGE = 'prod-arc-haven', 'prod-arc-maint-01', ROBOFORGE_HOST
# Only the gateway may use a dedicated stack reader identity.
PREVIEW = 'prod-forge-gateway-preview'
GATEWAY, STACKS = 'prod-forge-gateway', 'prod-forge-gateway-stacks'


def run(argv, **kw):
    result = subprocess.run(argv, text=True, capture_output=True, **kw)
    if result.returncode:
        raise RuntimeError(f'{argv[:3]}: {result.stderr}')
    return result


with tempfile.TemporaryDirectory(prefix='agent-admission-') as tmp:
    work = Path(tmp)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, HOME=str(work), BAO_ADDR=f'https://127.0.0.1:{port}', BAO_TOKEN='disposable-root',
               BAO_CACERT=str(work / 'vault-ca.pem'), NO_PROXY='*', no_proxy='*')
    log = (work / 'server.log').open('w')
    server = subprocess.Popen(['bao', 'server', '-dev', '-dev-no-store-token', '-dev-tls',
                               f'-dev-tls-cert-dir={work}', '-dev-root-token-id=disposable-root',
                               f'-dev-listen-address=127.0.0.1:{port}'], env=env, stdout=log, stderr=log)
    try:
        for _ in range(100):
            if subprocess.run(['bao', 'status'], env=env, capture_output=True).returncode == 0:
                break
            if server.poll() is not None:
                raise RuntimeError((work / 'server.log').read_text())
            time.sleep(.05)
        run(['bao', 'auth', 'enable', 'cert'], env=env)
        # Exercise the actual role owner; no production endpoint or root token.
        source = work / 'source'
        shutil.copytree(ROOT / 'scripts/openbao', source / 'scripts/openbao')
        enrollment = source / 'hosts' / ROBOFORGE
        enrollment.mkdir(parents=True)
        (enrollment / 'operator-enrollment.json').write_text(json.dumps({
            "server_id": "12345678-1234-1234-1234-123456789abc",
            "gateway_host_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKmpqampqampqampqampqampqampqampqampqampqamp",
        }))
        # Both entry points must stop before any setup writes, even inside an
        # if-condition where shell errexit alone would not stop the command.
        current = enrollment / 'operator-enrollment.json'
        neutral = source / 'hosts/roboforge/operator-enrollment.json'
        neutral.parent.mkdir()
        probe = work / 'probe'
        probe.mkdir()
        marker = probe / 'called'
        (probe / 'bao').write_text('#!/bin/sh\ntouch "$PROBE_MARKER"\nexit 42\n')
        (probe / 'bao').chmod(0o700)
        probe_env = dict(env, PROBE_MARKER=str(marker), PATH=f"{probe}:{env['PATH']}")
        for fault in ('duplicate', 'linked', 'malformed'):
            if fault == 'duplicate':
                shutil.copyfile(current, neutral)
            elif fault == 'linked':
                neutral.symlink_to(current)
            else:
                current.rename(work / 'old')
                neutral.write_text('{}')
            for owner in ('configure-staff.sh', 'configure-operator-ssh.sh'):
                result = subprocess.run(['bash', str(source / 'scripts/openbao' / owner)], env=probe_env,
                                        capture_output=True, timeout=10)
                assert result.returncode == 1 and b'enrollment' in result.stderr and not marker.exists()
            neutral.unlink()
        (work / 'old').rename(current)
        run([str(source / 'scripts/openbao/configure-staff.sh')], env=env)
        def read(path, **kwargs):
            return json.loads(run(['bao', 'read', '-format=json', path], env=env, **kwargs).stdout)['data']

        # General setup never enrolls the preview identity.
        assert PREVIEW not in run(['bao', 'list', 'auth/cert/certs'], env=env).stdout
        assert 'staff-preview-reader' not in run(['bao', 'policy', 'list'], env=env).stdout
        installer = runpy.run_path(str(source / 'scripts/openbao/enroll-staff-preview.py'))
        paths = [installer[k] for k in ('ACL', 'PKI', 'CERT')]
        rules = ''.join('path "' + path + '" { capabilities = ["create", "read", "update"] }\n'
                        for path in paths)
        rules += 'path "pki-machines/cert/ca" { capabilities = ["read"] }\n'
        run(['bao', 'policy', 'write', 'fixture-installer', '-'], env=env, input=rules)
        token = run(['bao', 'token', 'create', '-policy=fixture-installer', '-no-default-policy',
                     '-field=token'], env=env).stdout.strip()
        client = installer['client'](f'127.0.0.1:{port}', token,
                                     ssl.create_default_context(cafile=env['BAO_CACERT']))
        writes = []
        def request(method, path, body=None):
            if method != 'GET':
                writes.append(path)
            return client(method, path, body)
        with patch('http.client.HTTPSConnection') as connection:
            response = connection.return_value.getresponse.return_value
            for status, raw in [(200, b'{"data":null}'), (200, b'{"data":[]}'),
                                (403, b'{"errors":[]}'), (404, b'{"errors":["bad path"]}'),
                                (307, b'{}')]:
                response.status = status
                response.read.return_value = raw
                try:
                    client('GET', paths[0])
                except installer['Stop']:
                    pass
                else:
                    raise AssertionError('ambiguous read accepted')
        installer['enroll'](request, apply=False)
        assert not writes
        installer['enroll'](request, apply=True)
        assert writes == paths
        try:
            installer['enroll'](request, apply=True)
        except installer['Stop'] as error:
            assert 'existing entry' in str(error)
        else:
            raise AssertionError('second install not refused')
        assert writes == paths
        print('PASS preview-only enrollment and repeat refusal', flush=True)
        config = read('auth/cert/certs/' + PREVIEW)
        assert config['token_explicit_max_ttl'] == 3600 and config['token_no_default_policy']
        assert config['token_policies'] == ['staff-preview-reader']
        assert config['allowed_common_names'] == [PREVIEW]
        issued = json.loads(run(['bao', 'write', '-format=json', 'pki-machines/issue/' + PREVIEW,
                                 'common_name=' + PREVIEW], env=env).stdout)['data']
        for key in ('certificate', 'private_key'):
            (work / key).write_text(issued[key])
        client = dict(env, BAO_CLIENT_CERT=str(work / 'certificate'), BAO_CLIENT_KEY=str(work / 'private_key'))
        client.pop('BAO_TOKEN')
        login = json.loads(run(['bao', 'write', '-format=json', 'auth/cert/login', 'name=' + PREVIEW],
                               env=client).stdout)['auth']
        assert login['policies'] == ['staff-preview-reader']
        limited = dict(env, BAO_TOKEN=login['client_token'])
        for stack in ('staff-runner', 'staff-cloud-preview', 'unrelated'):
            for mode in ('plan', 'apply'):
                path = f'stacks/{stack}/{mode}'
                run(['bao', 'kv', 'put', '-mount=kv-platform', '-cas=0', path, 'test=fixture'], env=env)
                result = subprocess.run(['bao', 'read', 'kv-platform/data/' + path],
                                        env=limited, text=True, capture_output=True)
                if stack != 'unrelated' and mode == 'plan':
                    assert result.returncode == 0 and 'fixture' in result.stdout
                else:
                    assert result.returncode != 0 and '403' in result.stderr, path
        for args in (['list', 'kv-platform/metadata/stacks'],
                     ['delete', 'kv-platform/data/stacks/staff-runner/plan'],
                     ['write', 'kv-platform/data/stacks/staff-runner/plan', 'value=fixture'],
                     ['write', 'pki-machines/issue/' + STACKS, 'common_name=' + STACKS]):
            result = subprocess.run(['bao', *args], env=limited, text=True, capture_output=True)
            assert result.returncode != 0 and '403' in result.stderr, args[1]
        run(['bao', 'token', 'revoke', '-self'], env=limited)
        print('PASS limited Staff preview certificate and exact plan reads', flush=True)
        for name in (HAVEN, AEGIS, ROBOFORGE, STACKS):
            configured = json.loads(run(['bao', 'read', '-format=json', f'auth/cert/certs/{name}'], env=env).stdout)
            assert configured['data']['token_explicit_max_ttl'] == 3600, 'machine token hard cap missing'
        assert configured['data']['token_policies'] == ['stack-key-reader'] and configured['data']['token_no_default_policy']
        print('PASS source-owned hard one-hour token caps', flush=True)
        for name in (HAVEN, AEGIS, ROBOFORGE, STACKS, PREVIEW):
            run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt',
                 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '1', '-subj', f'/CN={name}',
                 '-keyout', str(work / f'{name}.key'), '-out', str(work / f'{name}.crt')])

        def role(name, policies, default=False, ttl=60):
            run(['bao', 'write', f'auth/cert/certs/{name}',
                 f'certificate=@{work / (name + ".crt")}', f'allowed_common_names={name}',
                 f'token_policies={policies}', f'token_no_default_policy={str(not default).lower()}',
                 f'token_ttl={ttl}s', f'token_explicit_max_ttl={ttl}s', 'token_max_ttl=24h'], env=env)

        def check(label, target, certificate, allowed, *, key=None, override=None, templates=None, enabled=True,
                  readers=None, proxy=0):
            pair = work / 'pair'
            pair.mkdir(exist_ok=True)
            (pair / 'machine.pem').write_text((work / f'{certificate}.crt').read_text() +
                                             (work / f'{key or certificate}.key').read_text())
            variables = dict(openbao_agent_dir=str(pair), openbao_agent_proxy_port=proxy, openbao_agent_addr=env['BAO_ADDR'],
                             openbao_agent_ca_cert=env['BAO_CACERT'])
            if enabled is not None:
                variables["openbao_agent_enabled"] = enabled
            if override:
                variables['openbao_agent_name'] = override
            if templates:
                variables['openbao_agent_env_files'] = templates
            if readers:
                variables['openbao_agent_token_readers'] = readers
            play = [dict(hosts='all', gather_facts=False, vars=variables,
                         roles=[str(ROOT / 'ansible/roles/openbao-agent')])]
            (work / 'play.json').write_text(json.dumps(play))
            result = subprocess.run([ANSIBLE, '-i', target + ',', '-c', 'local',
                                     str(work / 'play.json'), '--tags', 'admission'],
                                    text=True, capture_output=True, env=env)
            accepted = result.returncode == 0
            if accepted != allowed:
                print(result.stdout, result.stderr)
                raise AssertionError(f'{label}: expected allowed={allowed}, exit={result.returncode}')
            if not allowed and 'changed=0' not in result.stdout:
                raise AssertionError(f'{label}: refused only after an effect: {result.stdout}')
            print(f'PASS {label}', flush=True)
            return result.stdout

        role(HAVEN, 'arc-read', True)
        role(AEGIS, 'aegis-machine')
        role(ROBOFORGE, 'roboforge-machine')
        check('valid RoboForge', ROBOFORGE, ROBOFORGE, True)
        check('Haven certificate on RoboForge', ROBOFORGE, HAVEN, False)
        check('RoboForge disabled by default', ROBOFORGE, ROBOFORGE, False, enabled=None)
        check('RoboForge secret template refused', ROBOFORGE, ROBOFORGE, False, templates=[dict(path='/unused', entries=[])])
        role(ROBOFORGE, 'arc-read', True)
        check('RoboForge refuses Haven policies', ROBOFORGE, ROBOFORGE, False)
        role(ROBOFORGE, 'roboforge-machine')
        check('valid Haven with existing defaults', HAVEN, HAVEN, True, enabled=None)
        check('valid Aegis', AEGIS, AEGIS, True)
        check('Haven certificate on Aegis', AEGIS, HAVEN, False)
        check('Aegis certificate on Haven', HAVEN, AEGIS, False)
        check('mismatched private key', AEGIS, AEGIS, False, key=HAVEN)
        check('inventory identity substitution', AEGIS, HAVEN, False, override=HAVEN)
        check('Aegis secret template refused', AEGIS, AEGIS, False, templates=[dict(path='/unused', entries=[])])
        check('Aegis disabled by default', AEGIS, AEGIS, False, enabled=None)
        role(PREVIEW, 'staff-preview-reader')
        check('limited preview', GATEWAY, PREVIEW, True, override=PREVIEW)
        check('preview on another host', HAVEN, PREVIEW, False, override=PREVIEW)
        check('preview cannot use proxy', GATEWAY, PREVIEW, False, override=PREVIEW, proxy=8100)
        check('preview cannot share token', GATEWAY, PREVIEW, False, override=PREVIEW, readers=['deploy'])
        role(PREVIEW, 'staff-preview-reader,stack-key-reader')
        check('preview refuses broad policy', GATEWAY, PREVIEW, False, override=PREVIEW)
        role(PREVIEW, 'staff-preview-reader', True)
        check('preview refuses default policy', GATEWAY, PREVIEW, False, override=PREVIEW)
        role(STACKS, 'stack-key-reader')
        check('stack-key reader on the gateway', GATEWAY, STACKS, True, override=STACKS)
        check('stack-key reader as a host of its own', STACKS, STACKS, False)
        check('stack-key reader on Haven', HAVEN, STACKS, False, override=STACKS)
        check('gateway under its own host name', GATEWAY, STACKS, False)
        check('Haven certificate as the stack-key reader', GATEWAY, HAVEN, False, override=STACKS)
        check('stack-key reader with a token reader', GATEWAY, STACKS, False, override=STACKS, readers=['deploy'])
        check('stack-key reader with a secret template', GATEWAY, STACKS, False, override=STACKS,
              templates=[dict(path='/unused', entries=[])])
        role(STACKS, 'stack-key-reader', True)
        check('stack-key reader with the default policy', GATEWAY, STACKS, False, override=STACKS)
        role(STACKS, 'stack-key-reader,arc-read')
        check('stack-key reader with an extra policy', GATEWAY, STACKS, False, override=STACKS)
        role(STACKS, 'stack-key-reader')
        # Wrong policy intentionally has no revoke-self. Prove a real residual
        # token is reported, cannot outlive its encoded cap and becomes invalid.
        before = set(json.loads(run(['bao', 'list', '-format=json', 'auth/token/accessors'], env=env).stdout))
        role(AEGIS, 'arc-read', ttl=10)
        refused = check('wrong policy', AEGIS, AEGIS, False)
        after = set(json.loads(run(['bao', 'list', '-format=json', 'auth/token/accessors'], env=env).stdout))
        residual = after - before
        assert len(residual) == 1, 'expected exactly one rejected admission token'
        accessor = residual.pop()
        lookup = ['bao', 'token', 'lookup', '-format=json', '-accessor', accessor]
        live = json.loads(run(lookup, env=env).stdout)['data']
        assert 0 < live['ttl'] <= 10 and live['explicit_max_ttl'] == 10
        assert accessor in refused and 'Admission token cleanup unresolved' in refused
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            expired = subprocess.run(lookup, env=env, text=True, capture_output=True)
            if expired.returncode:
                assert 'invalid accessor' in expired.stderr, 'unrelated failure cannot prove invalidation'
                break
            time.sleep(.1)  # Actual server expiry is the behavior under test.
        else:
            raise AssertionError('rejected admission token survived its hard bound')
        print('PASS rejected token reports accessor and becomes invalid at hard expiry', flush=True)
        role(AEGIS, 'aegis-machine,arc-read')
        check('extra policy', AEGIS, AEGIS, False)
        role(AEGIS, 'aegis-machine', True)
        check('unexpected default policy', AEGIS, AEGIS, False)
        role(AEGIS, 'aegis-machine')
        login = json.loads(run(['bao', 'login', '-no-store', '-method=cert', '-format=json',
                                f'-client-cert={work / (AEGIS + ".crt")}',
                                f'-client-key={work / (AEGIS + ".key")}', f'name={AEGIS}'], env=env).stdout)
        run(['bao', 'token', 'revoke', '-self'],
            env=dict(env, BAO_TOKEN=login['auth']['client_token']))
        run(['bao', 'write', f"identity/entity/id/{login['auth']['entity_id']}", 'policies=arc-read'], env=env)
        check('inherited identity policy', AEGIS, AEGIS, False)
        run(['bao', 'write', f"identity/entity/id/{login['auth']['entity_id']}", 'policies='], env=env)
        role(AEGIS, 'aegis-machine', ttl=7200)
        check('oversized admission lease refused', AEGIS, AEGIS, False)

        # A new hard token cap must not strand the existing stock Agent.
        # Exercise its actual auto-auth re-login across a short fixture cap.
        ca_file = work / 'machine-ca.crt'
        ca_file.write_text(run(['bao', 'read', '-field=certificate', 'pki-machines/cert/ca'], env=env).stdout)
        run(['bao', 'write', f'auth/cert/certs/{HAVEN}', f'certificate=@{ca_file}',
             f'allowed_common_names={HAVEN}', 'token_policies=arc-read',
             'token_no_default_policy=false', 'token_ttl=6s', 'token_explicit_max_ttl=6s'], env=env)
        issued = json.loads(run(['bao', 'write', '-format=json', f'pki-machines/issue/{HAVEN}',
                                 f'common_name={HAVEN}', 'ttl=1h'], env=env).stdout)['data']
        agent_dir = work / 'agent'
        agent_dir.mkdir()
        (agent_dir / 'machine.pem').write_text(issued['certificate'] + '\n' + issued['private_key'])
        config = agent_dir / 'agent.hcl'
        sink = agent_dir / 'token'
        run(['python3', str(ROOT / 'scripts/openbao/render-agent.py'),
             str(ROOT / 'ansible/roles/openbao-agent'), str(config),
             f'openbao_agent_name={HAVEN}', f'openbao_agent_addr={env["BAO_ADDR"]}',
             f'openbao_agent_dir={agent_dir}', f'openbao_agent_token_file={sink}',
             f'openbao_agent_ca_cert={env["BAO_CACERT"]}', 'openbao_agent_proxy_port:=0'], env=env)
        config.write_text(config.read_text().replace('/run/openbao-agent/agent.pid', str(agent_dir / 'agent.pid')))
        with (agent_dir / 'agent.log').open('w') as agent_log:
            agent = subprocess.Popen(['bao', 'agent', f'-config={config}'],
                                     env=dict(env, BAO_TOKEN=''), stdout=agent_log, stderr=agent_log)
            try:
                deadline = time.monotonic() + 15
                first = None
                while time.monotonic() < deadline:
                    if sink.exists() and sink.stat().st_size:
                        current = sink.read_text().strip()
                        if first is None:
                            first = current
                        elif current != first:
                            fresh = json.loads(run(['bao', 'token', 'lookup', '-format=json'],
                                                   env=dict(env, BAO_TOKEN=current)).stdout)['data']
                            assert fresh['policies'] == ['arc-read', 'default']
                            break
                    assert agent.poll() is None, 'stock Agent exited at hard token cap'
                    time.sleep(.1)
                else:
                    # Report categories only: never dump token sink or auth responses.
                    diagnostic = (agent_dir / 'agent.log').read_text()
                    raise AssertionError('stock Agent did not reauthenticate at hard token cap; '
                                         f'permission_denied={"permission denied" in diagnostic}; '
                                         f'authentication_success={"authentication successful" in diagnostic}; '
                                         f'renewal_error={"error renewing" in diagnostic}')
            finally:
                agent.terminate()
                agent.wait(timeout=10)
        print('PASS stock Haven Agent reauthenticates across hard token expiry', flush=True)
        role(HAVEN, 'arc-read,aegis-machine', True)
        check('extra policy on Haven', HAVEN, HAVEN, False)
    finally:
        server.terminate()
        server.wait(timeout=10)
        log.close()
