#!/usr/bin/env python3
"""Real loopback OpenBao admission; no installation or production calls.

ANSIBLE_PLAYBOOK=ansible-playbook python3 scripts/openbao/test-agent-admission.py [source-tree]
The optional tree enables red/green against a trusted archived base.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
ANSIBLE = os.environ.get('ANSIBLE_PLAYBOOK', 'ansible-playbook')
HAVEN, AEGIS = 'prod-arc-haven', 'prod-arc-maint-01'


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
        for policy in ('arc-read', 'aegis-machine'):
            run(['bao', 'policy', 'write', policy, str(Path(__file__).resolve().parent / 'policies' / f'{policy}.hcl')], env=env)
        for name in (HAVEN, AEGIS):
            run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt',
                 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '1', '-subj', f'/CN={name}',
                 '-keyout', str(work / f'{name}.key'), '-out', str(work / f'{name}.crt')])

        def role(name, policies, default=False):
            run(['bao', 'write', f'auth/cert/certs/{name}',
                 f'certificate=@{work / (name + ".crt")}', f'allowed_common_names={name}',
                 f'token_policies={policies}', f'token_no_default_policy={str(not default).lower()}'], env=env)

        def check(label, target, certificate, allowed, *, key=None, override=None, templates=None, enabled=True):
            pair = work / 'pair'
            pair.mkdir(exist_ok=True)
            (pair / 'machine.pem').write_text((work / f'{certificate}.crt').read_text() +
                                             (work / f'{key or certificate}.key').read_text())
            variables = dict(openbao_agent_dir=str(pair), openbao_agent_addr=env['BAO_ADDR'],
                             openbao_agent_ca_cert=env['BAO_CACERT'])
            if enabled is not None:
                variables["openbao_agent_enabled"] = enabled
            if override:
                variables['openbao_agent_name'] = override
            if templates:
                variables['openbao_agent_env_files'] = templates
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

        role(HAVEN, 'arc-read', True)
        role(AEGIS, 'aegis-machine')
        check('valid Haven with existing defaults', HAVEN, HAVEN, True, enabled=None)
        check('valid Aegis', AEGIS, AEGIS, True)
        check('Haven certificate on Aegis', AEGIS, HAVEN, False)
        check('Aegis certificate on Haven', HAVEN, AEGIS, False)
        check('mismatched private key', AEGIS, AEGIS, False, key=HAVEN)
        check('inventory identity substitution', AEGIS, HAVEN, False, override=HAVEN)
        check('Aegis secret template refused', AEGIS, AEGIS, False, templates=[dict(path='/unused', entries=[])])
        check('Aegis disabled by default', AEGIS, AEGIS, False, enabled=None)
        role(AEGIS, 'arc-read')
        check('wrong policy', AEGIS, AEGIS, False)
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
        role(HAVEN, 'arc-read,aegis-machine', True)
        check('extra policy on Haven', HAVEN, HAVEN, False)
    finally:
        server.terminate()
        server.wait(timeout=10)
        log.close()
