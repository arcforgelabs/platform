#!/usr/bin/env python3
"""Fixed recovery owner -> real Shamir generation, SOPS and exact revocation.

The SSH identity and routing are fixtures. OpenBao, root generation, token
policies and encryption are real. No production endpoint or key is used.
"""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2]
BAO = shutil.which('bao')
SOPS = shutil.which('sops')


def main():
    assert BAO and SOPS, 'Install the checksum-pinned bao and sops before this proof'
    with tempfile.TemporaryDirectory(prefix='drill-token-proof-') as directory:
        work = Path(directory)
        # Keep all inherited token helpers and credentials outside the fixture.
        env = {k: v for k, v in os.environ.items() if not k.startswith(('BAO_', 'VAULT_', 'SOPS_'))}
        env.update(HOME=str(work), SOPS_AGE_KEY_FILE=str(work/'age.key'), NO_PROXY='*', no_proxy='*')
        def call(argv, data=None, environment=None):
            return subprocess.run(argv, input=data, text=True, capture_output=True,
                                  timeout=15, env=environment or env)
        def checked(argv, data=None, environment=None):
            result = call(argv, data, environment)
            if result.returncode:
                raise AssertionError(f'Fixture {argv[0]} failed (exit {result.returncode}); output withheld')
            return result.stdout
        def unused_port():
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0))
                return sock.getsockname()[1]
        port, recovery = unused_port(), unused_port()
        checked(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1',
                 '-nodes', '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1',
                 '-keyout', str(work/'tls.key'), '-out', str(work/'tls.crt')])
        config = work/'server.hcl'
        config.write_text(f'''api_addr = "https://127.0.0.1:{port}"
disable_mlock = true
storage "inmem" {{}}
listener "tcp" {{
  address = "127.0.0.1:{port}"
  tls_cert_file = "{work}/tls.crt"
  tls_key_file = "{work}/tls.key"
}}
listener "tcp" {{
  address = "127.0.0.1:{recovery}"
  tls_disable = true
  disable_unauthed_generate_root_endpoints = false
}}
''')
        env.update(BAO_ADDR=f'https://127.0.0.1:{port}', BAO_CACERT=str(work/'tls.crt'))
        with (work/'server.log').open('w') as log:
            server = subprocess.Popen([BAO, 'server', '-config='+str(config)], env=env, stdout=log, stderr=log)
            try:
                for _ in range(80):
                    if call([BAO, 'status']).returncode in (0, 2):
                        break
                    assert server.poll() is None, 'Disposable server failed to start'
                    time.sleep(.1)
                else:
                    raise AssertionError('Disposable server did not start')
                init = json.loads(checked([BAO, 'operator', 'init', '-key-shares=1', '-key-threshold=1', '-format=json']))
                share = init['unseal_keys_b64'][0]
                # The unseal key uses stdin through the real API, never an argument.
                checked(['curl', '--noproxy', '*', '-fsS', '--cacert', str(work/'tls.crt'), '-X', 'PUT', '--data-binary', '@-',
                         env['BAO_ADDR']+'/v1/sys/unseal'], json.dumps({'key':share}))
                admin = {**env, 'BAO_TOKEN':init['root_token']}
                checked([BAO, 'secrets', 'enable', '-path=transit', 'transit'], environment=admin)
                checked([BAO, 'write', '-f', 'transit/keys/openbao-autounseal'], environment=admin)
                checked([BAO, 'policy', 'write', 'openbao-autounseal',
                         str(SOURCE/'scripts/openbao/unseal-policies/openbao-autounseal.hcl')], environment=admin)
                canary = json.loads(checked([BAO, 'token', 'create', '-orphan', '-no-default-policy',
                    '-policy=openbao-autounseal', '-period=24h', '-display-name=main-canary', '-format=json'], environment=admin))['auth']
                checked(['age-keygen', '-o', str(work/'age.key')])
                recipient = checked(['age-keygen', '-y', str(work/'age.key')]).strip()
                tree = work/'repo'
                scripts = tree/'scripts/openbao'
                scripts.mkdir(parents=True)
                for filename in ('lib.sh', 'staff-setup.sh', 'drill-token.sh'):
                    shutil.copy2(SOURCE/'scripts/openbao'/filename, scripts/filename)
                people = tree/'secrets/age-recipients'
                people.mkdir(parents=True)
                for name in ('yubikey-keychain', 'yubikey-safe', 'yubikey-offsite'):
                    (people/(name+'.txt')).write_text('age1yubikey1synthetic\n')
                (tree/'.sops.yaml').write_text('# age1yubikey1synthetic\n')
                bindir = work/'bin'
                bindir.mkdir()
                fixtures = {
                    'id':'#!/bin/sh\necho 0\n',
                    'tailscale':'#!/bin/sh\necho \'{"MagicDNSSuffix":"fixture.invalid"}\'\n',
                    'ssh':'''#!/bin/bash
set -eu
case "§*" in
  *'tailscale status --json')
    echo '{"Self":{"HostName":"prod-forge-openbao-unseal","Tags":["tag:openbao-unseal"],"DNSName":"prod-forge-openbao-unseal.fixture.invalid."}}';;
  *) cmd="§{!#}"; exec bash -c "§{cmd//127.0.0.1:8210/127.0.0.1:§RECOVERY_PORT}";;
esac
''',
                    'bao':'''#!/bin/bash
set -eu
expected_addr="§{BAO_ADDR:-}"
export BAO_ADDR="§REAL_API"
if [[ "§*" = 'list -format=json auth/token/accessors' ]]; then
  case "§{BAD_INVENTORY:-}" in
    unavailable) exit 1 ;;
    wrong) echo '["unrelated"]'; exit 0 ;;
    malformed) echo 'not-json'; exit 0 ;;
    after)
      if [[ -f "§FIXTURE/list-seen" ]]; then exit 1; fi
      touch "§FIXTURE/list-seen" ;;
  esac
fi
if [[ "§{1:-} §{2:-}" = 'token create' ]]; then
  receipt="§("§REAL_BAO" "§@")"
  printf '%s' "§receipt" > "§FIXTURE/issued.json"
  printf '%s' "§receipt"
elif [[ "§{1:-} §{2:-}" = 'token lookup' && "§*" != *-accessor* ]]; then
  # Mirror the fixture address mapping on the CLI lookup error only.
  if [[ "§#" = 2 ]]; then
    rc=0
    result="§("§REAL_BAO" "§@" 2>&1 >/dev/null)" || rc=§?
    printf '%s' "§{result//§REAL_API/§expected_addr}" >&2
    exit "§rc"
  fi
  receipt="§("§REAL_BAO" "§@" -format=json)"
  if jq -e '.data.policies == ["root"]' <<<"§receipt" >/dev/null; then
    printf '%s' "§BAO_TOKEN" > "§FIXTURE/recovered.token"
  fi
  printf '%s' "§receipt"
else
  exec "§REAL_BAO" "§@"
fi
''',
                    'sops':'''#!/bin/bash
set -eu
if [[ "§1" = --decrypt ]]; then exec "§REAL_SOPS" "§@"; fi
input="§(cat)"
if [[ "§{FAIL_ENCRYPT:-}" = 1 && "§input" != 'test: x' ]]; then exit 61; fi
printf '%s' "§input" | "§REAL_SOPS" --age "§RECIPIENT" "§@"
''',
                }
                for filename, content in fixtures.items():
                    path = bindir/filename
                    path.write_text(content.replace('§', chr(36)))
                    path.chmod(0o700)
                runenv = {**env, 'PATH':str(bindir)+':'+env['PATH'], 'REAL_API':env['BAO_ADDR'],
                    'REAL_BAO':BAO, 'REAL_SOPS':SOPS, 'RECOVERY_PORT':str(recovery),
                    'RECIPIENT':recipient, 'PLATFORM_OPENBAO_OUT':str(work/'output'), 'FIXTURE':str(work)}
                credential = tree/'secrets/openbao/drill-transit-token.sops.yaml'
                def operation(mode, extra=None, key=share):
                    result = call(['bash', str(scripts/'staff-setup.sh'), '--drill-token-'+mode], key+'\n', {**runenv, **(extra or {})})
                    # Do not emit shell output: it could contain an unexpected secret.
                    output = result.stdout+result.stderr
                    assert share not in output
                    for name in ("recovered.token", "issued.json"):
                        private = work/name
                        if private.exists():
                            value = private.read_text()
                            if name == "issued.json":
                                value = json.loads(value)["auth"]["client_token"]
                            assert value not in output, "Credential reached operation output"
                    return result
                def token_valid(token):
                    return call([BAO, 'token', 'lookup'], environment={**env, 'BAO_TOKEN':token}).returncode == 0
                assert operation('mint').returncode == 0, 'Fixed mint failed'
                payload = json.loads(checked([SOPS, '--decrypt', '--output-type', 'json', str(credential)]))
                assert token_valid(payload['token']), 'Minted drill token is invalid'
                assert payload['token'] != canary['client_token'], 'Drill token reuses the canary'
                assert not token_valid((work/'recovered.token').read_text()), 'Recovered root remained valid'
                assert (work/'output'/credential.relative_to(tree)).is_file(), 'Encrypted handover missing'
                print('PASS: fixed mint, real root generation, separate orphan token, SOPS handover, root revocation')
                # Simulate lost local checkout custody while the server still owns the token.
                ciphertext = credential.read_text()
                credential.unlink()
                assert operation('mint').returncode != 0, 'Duplicate orphan mint succeeded'
                assert token_valid(payload['token']), 'Duplicate refusal revoked the existing drill token'
                credential.write_text(ciphertext)
                for bad in ('unavailable', 'wrong', 'malformed'):
                    assert operation('revoke', {'BAD_INVENTORY':bad}).returncode != 0
                    assert token_valid(payload['token']), 'Unverified inventory allowed a revoke'
                    assert not token_valid((work/'recovered.token').read_text())
                assert operation('revoke').returncode == 0, 'Fixed revoke failed'
                assert not token_valid(payload['token']), 'Drill token remains valid after exact revoke'
                absent = operation('revoke')
                assert absent.returncode == 0 and 'already absent' in absent.stdout + absent.stderr
                assert not token_valid((work/'recovered.token').read_text())
                assert token_valid(canary['client_token']), 'Exact revoke affected the main canary'
                print('PASS: exact-accessor revoke rejects drill token and preserves main canary')
                credential.unlink()
                assert operation('mint').returncode == 0
                uncertain = operation('revoke', {'BAD_INVENTORY':'after'})
                assert uncertain.returncode != 0 and 'cleanup receipt incomplete' in uncertain.stdout + uncertain.stderr
                assert not token_valid((work/'recovered.token').read_text())
                assert operation('revoke').returncode == 0
                print('PASS: post-revoke inventory failure requires separate reconciliation')
                # A file that names the main token must not authorize its revocation.
                ciphertext = checked([SOPS, '--encrypt', '--age', recipient, '--input-type', 'json',
                    '--output-type', 'json', '--filename-override', str(credential), '/dev/stdin'],
                    json.dumps({'token':canary['client_token'], 'accessor':canary['accessor']}))
                credential.write_text(ciphertext)
                assert operation('revoke').returncode != 0, 'Main-token accessor passed the drill guard'
                assert token_valid(canary['client_token']), 'Wrong accessor affected the main canary'
                credential.unlink()
                assert operation('mint', {'FAIL_ENCRYPT':'1'}).returncode != 0, 'Encryption failure was ignored'
                failed = json.loads((work/'issued.json').read_text())['auth']
                assert not token_valid(failed['client_token']), 'Failed encryption left a drill token active'
                assert not token_valid((work/'recovered.token').read_text()), 'Failure left the recovered root active'
                print('PASS: encryption failure revokes task-owned drill and recovered root tokens')
                assert operation('mint', key='A'*44).returncode != 0, 'Wrong share succeeded'
                attempt = json.loads(checked(['curl', '--noproxy', '*', '-fsS', f'http://127.0.0.1:{recovery}/v1/sys/generate-root/attempt']))
                assert attempt['started'] is False, 'Wrong-share attempt remained open'
                print('PASS: wrong share cancels the owned unfinished recovery flow')
                attempt = json.loads(checked(['curl', '--noproxy', '*', '-fsS', '-X', 'PUT', '--data-binary', '{}',
                    f'http://127.0.0.1:{recovery}/v1/sys/generate-root/attempt']))
                assert operation('mint').returncode != 0, 'Existing recovery flow was adopted'
                retained = json.loads(checked(['curl', '--noproxy', '*', '-fsS',
                    f'http://127.0.0.1:{recovery}/v1/sys/generate-root/attempt']))
                assert retained['nonce'] == attempt['nonce'] and retained['started'], 'Another recovery flow was cancelled'
                checked(['curl', '--noproxy', '*', '-fsS', '-X', 'DELETE',
                    f'http://127.0.0.1:{recovery}/v1/sys/generate-root/attempt'])
                print('PASS: duplicate mint, main-token revocation and foreign recovery flow are refused')
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


if __name__ == '__main__':
    main()
