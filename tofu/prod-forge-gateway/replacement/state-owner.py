"""Bounded continuation of the one-use build owner. No provider apply."""
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import time
import warnings

NAMESPACE = b'arcforge-replacement-state2059'
PRINCIPAL = 'samuel-replacement-state2059'
FIXED = {'version': 1, 'target': 'prod-forge-gateway-next',
         'bucket': 'arcforge-platform-tfstate-prod-forge-gateway-next',
         'key': 'terraform.tfstate', 'lock': 'terraform.tfstate.tflock',
         'endpoint': 'https://fdc03af65091401927c0557d895df743.r2.cloudflarestorage.com'}
IDS = {'linode_instance.replacement': 'instance', 'linode_firewall.replacement': 'firewall'}
MAX_STATE = 4 * 1024 * 1024


def require(ok):
    if not ok:
        raise ValueError('replacement state contract refused')


def initial(build, task, claim):
    ciphertext = build.private_read(task / 'replacement.tfstate', MAX_STATE)
    encrypted = build.json_bytes(ciphertext, MAX_STATE)
    require(set(encrypted) == {'serial', 'lineage', 'meta', 'encrypted_data', 'encryption_version'}
            and encrypted['encryption_version'] == 'v0' and bool(encrypted['encrypted_data']))
    return ciphertext, dict(FIXED, source=claim['reviewed_main_sha'],
                                  deploy=claim['deploy'], operator_attested_provider_account=claim['provider_account'],
                                  ciphertext_sha256=hashlib.sha256(ciphertext).hexdigest())


def masked(prompt):
    require(os.isatty(0) and os.isatty(2))
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt + ': ')
        except getpass.GetPassWarning as exc:
            raise ValueError('masked input unavailable') from exc


def local_inputs():
    passphrase = masked('Replacement state passphrase')
    require(len(passphrase) >= 32)
    return {'TF_VAR_state_passphrase': passphrase}


def remote_inputs():
    result = {key: masked(prompt) for key, prompt in (
        ('TF_VAR_linode_token', 'Fresh read-only Linode token'),
        ('AWS_ACCESS_KEY_ID', 'New bucket-only R2 access key ID'),
        ('AWS_SECRET_ACCESS_KEY', 'New bucket-only R2 secret access key'))}
    require(bool(result['TF_VAR_linode_token'])
            and re.fullmatch('[0-9a-fA-F]{32}', result['AWS_ACCESS_KEY_ID'])
            and re.fullmatch('[0-9a-fA-F]{64}', result['AWS_SECRET_ACCESS_KEY']))
    return result


def run(args, env, *, expected=0, payload=None, capture=True):
    result = subprocess.run(args, env=env, input=payload, stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=300, check=False)
    require(result.returncode == expected)
    return result.stdout


def id_rows(rows, expected=None):
    require(isinstance(rows, list) and len(rows) == 2)
    by_address = {row['address']: row['values'] for row in rows if row.get('mode') == 'managed'}
    require(set(by_address) == IDS.keys())
    host = by_address['linode_instance.replacement']
    firewall = by_address['linode_firewall.replacement']
    ids = {'instance': str(host['id']), 'firewall': str(firewall['id'])}
    require(all(re.fullmatch('[1-9][0-9]{0,18}', x) for x in ids.values())
            and host['label'] == FIXED['target'] and firewall['label'] == FIXED['target'] + '-fw'
            and str(host['firewall_id']) == ids['firewall'])
    require(expected is None or expected == ids)
    return ids


def plan_ids(obj, ids):
    require(obj.get('format_version') == '1.2' and obj.get('terraform_version') == '1.13.1'
            and obj.get('errored') is False and not obj.get('deferred_changes')
            and not obj.get('resource_drift'))
    require(all(c['status'] == 'pass' and all(i['status'] == 'pass' for i in c.get('instances', []))
                for c in obj.get('checks', [])))
    outputs = obj.get('output_changes', {})
    require(set(outputs) == {'linode_id', 'ipv4'})
    for change in outputs.values():
        require(change['actions'] == ['no-op'] and change['before'] == change['after']
                and change['after_unknown'] is False
                and change['before_sensitive'] == change['after_sensitive'])
    require(str(outputs['linode_id']['after']) == ids['instance'])
    rows = obj['resource_changes']
    require(len(rows) == 2 and all('previous_address' not in r and r['change']['actions'] == ['no-op']
                and 'importing' not in r['change'] and not r['change'].get('generated_config')
                and r['change']['before'] == r['change']['after'] for r in rows))
    for side in ('before', 'after'):
        id_rows([dict(r, values=r['change'][side]) for r in rows], ids)


def context(build, task, secrets_env, claim):
    binary = build.checked_tofu(task)
    env = build.tofu_env(task)
    work = task / ('state-run-' + secrets.token_hex(10))
    work.mkdir(mode=0o700)
    source = work / 'source'
    root_copy = source / build.ROOT_REL
    root_copy.mkdir(parents=True, mode=0o700)
    for relative in (build.ROOT_REL + '/main.tf', build.ROOT_REL + '/.terraform.lock.hcl',
                     'scripts/gateway/replacement-first-install',
                     'tofu/prod-forge-gateway/cloud-init.yaml.tftpl'):
        output = source / relative
        output.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        shutil.copyfile(task / 'source' / relative, output)
    env['TF_DATA_DIR'] = str(work / 'tofu-data')
    env.update(secrets_env,
               TF_VAR_deploy=claim['deploy'],
               TF_VAR_source_commit=claim['reviewed_main_sha'],
               TF_VAR_archive_sha256=claim['archive_sha256'],
               TF_VAR_bootstrap_public_key=build.private_read(task / 'bootstrap.pub', 8192).decode().strip(),
               TF_VAR_tailscale_authkey='tskey-auth-unused-for-state')
    command = [str(binary), '-chdir=' + str(root_copy)]
    return work, root_copy, command, env


def object_call(command, config, *, write=False):
    # GitHub/Linode/BAO secrets never enter curl's environment. The R2 key
    # reaches curl through stdin config, not command arguments or disk.
    args = ['/usr/bin/curl', '-q', '--config', '-', '--silent', '--fail',
            '--max-time', '60', '--proto', '=https', '--aws-sigv4', 'aws:amz:auto:s3']
    return run(args + command, {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'},
               payload=config, capture=not write)


def store_once(build, ledger, body, path, env):
    url = FIXED['endpoint'] + '/' + FIXED['bucket'] + '/' + FIXED['key']
    config = ('user = "' + env['AWS_ACCESS_KEY_ID'] + ':' + env['AWS_SECRET_ACCESS_KEY'] + '"\n').encode('ascii')
    build.write_new(ledger / 'state-consumed', body)
    object_call(['--header', 'If-None-Match: *', '--upload-file', str(path), url], config, write=True)


def proof(build, ledger, body, work, cmd, env, fixed):
    url = FIXED['endpoint'] + '/' + FIXED['bucket'] + '/' + FIXED['key']
    config = ('user = "' + env['AWS_ACCESS_KEY_ID'] + ':' + env['AWS_SECRET_ACCESS_KEY'] + '"\n').encode('ascii')
    observed = object_call(['--max-filesize', str(MAX_STATE), url], config)
    require(hashlib.sha256(observed).hexdigest() == fixed['ciphertext_sha256'])
    # OpenTofu independently opens the encrypted remote state. The plan takes
    # its native .tflock. Never run apply, and never write projected JSON.
    run(cmd + ['init', '-input=false', '-lockfile=readonly'], env, capture=False)
    plan = work / 'proof.plan'
    run(cmd + ['plan', '-input=false', '-detailed-exitcode', '-lock-timeout=0s', '-out=' + str(plan)], env, capture=False)
    projection_env = {k: v for k, v in env.items()
                      if not k.startswith('AWS_') and k != 'TF_VAR_linode_token'}
    obj = json.loads(run(cmd + ['show', '-json', str(plan)], projection_env))
    plan_ids(obj, fixed['ids'])
    final = object_call(['--max-filesize', str(MAX_STATE), url], config)
    require(final == observed)
    if not os.path.lexists(ledger / 'state-verified'):
        build.write_new(ledger / 'state-verified', body)
    else:
        require(build.private_read(ledger / 'state-verified', 8192) == body)
    print('R2 ciphertext read-back and an unchanged plan with locking enabled passed. Writer handoff is pending.')


# Fixed names only. Never open plaintext or hash a credential.
PLAINTEXT = {
    'inputs.json': 'last local post-build plan',
    'owner-plan.private.json': 'last build verification or approved failure review',
    'owner-generate-0.private.log': 'approved build evidence review',
    'owner-generate-1.private.log': 'approved build evidence review',
    'owner-apply.private.log': 'approved build evidence review',
    'post-plan.log': 'post-build plan review',
    'bootstrap': 'fresh Samuel login and confirmed temporary root key refusal',
}


def cleanup_report(build, task, ledger, facts):
    body = build.private_read(ledger / 'state-verified', 8192)
    approved = build.json_bytes(body, 8192)
    require(body == build.private_read(ledger / 'state-consumed', 8192)
            == build.private_read(task / 'state-approval.json', 8192)
            and all(approved.get(k) == v for k, v in facts.items()))
    observed = {name: {'last_consumer': last, 'status': 'present' if os.path.lexists(task / name) else 'absent'}
                for name, last in PLAINTEXT.items()}
    report = dict(version=1, deploy=facts['deploy'], source=facts['source'],
                  state_approval_sha256=hashlib.sha256(body).hexdigest(),
                  retained_ciphertext_sha256=facts['ciphertext_sha256'],
                  observed_at=int(time.time()), listed_paths=observed,
                  retain=['encrypted state and plan copies', 'reviewed source and approval pairs',
                          'owner ledger and approved failure evidence'],
                  scope='names in original task only; no secure erasure, copy, recovery or revocation claim')
    raw = build.canonical(report)
    if all(row['status'] == 'absent' for row in observed.values()):
        build.write_new(ledger / ('cleanup-observed-' + secrets.token_hex(10)), raw)
    print(raw.decode('ascii'), end='')


def execute(build, args, task, ledger, root, claim):
    ciphertext, facts = initial(build, task, claim)
    name = task / 'state-approval.json'
    phase = args.action
    consumed = ledger / 'state-consumed'
    if phase == 'state-cleanup-report':
        cleanup_report(build, task, ledger, facts)
        return
    if phase == 'state-readback':
        require(build.private_read(consumed, 8192) == build.private_read(name, 8192))
    else:
        require(not os.path.lexists(consumed))
    if phase == 'state-prepare':
        require(not any(os.path.lexists(p) for p in (name, task / 'state-approval.json.sig')))
    local = local_inputs()
    work, root_copy, cmd, env = context(build, task, local, claim)
    copy = work / 'source.tfstate'
    build.write_new(copy, ciphertext)
    run(cmd + ['init', '-backend=false', '-input=false', '-lockfile=readonly'], env, capture=False)
    state = json.loads(run(cmd + ['show', '-json', str(copy)], env))
    values = state['values']['root_module']
    require(not values.get('child_modules'))
    ids = id_rows(values['resources'])
    facts['ids'] = ids
    if phase == 'state-prepare':
        body = build.canonical(dict(facts, issued_at=int(time.time()), nonce=secrets.token_hex(32)))
        build.write_new(name, body)
        print(body.decode('ascii'), end='')
        return
    body = build.private_read(name, 8192)
    signed = build.json_bytes(body, 8192)
    require(signed == dict(facts, issued_at=signed['issued_at'], nonce=signed['nonce'])
            and body == build.canonical(signed) and type(signed['issued_at']) is int
            and re.fullmatch('[0-9a-f]{64}', signed['nonce']))
    if phase == 'state-seed':
        require(0 <= time.time() - signed['issued_at'] <= 300)
        sig = build.private_read(task / 'state-approval.json.sig', 16384)
        public = build.signature_structure(sig, namespace=NAMESPACE)
        sigfile, allowed = work / 'signature', work / 'allowed_signers'
        build.write_new(sigfile, sig)
        build.write_new(allowed, PRINCIPAL.encode() + b' ' + build.SK + b' ' + base64.b64encode(public) + b'\n')
        build.cryptographic_verify(body, sigfile, allowed, namespace=NAMESPACE, principal=PRINCIPAL)
        require(0 <= time.time() - signed['issued_at'] <= 300)
    else:
        require(build.private_read(consumed, 8192) == body)
    # Do not prompt for remote credentials until local checks and approval pass.
    remote_env = dict(env, **remote_inputs(), AWS_EC2_METADATA_DISABLED='true', AWS_MAX_ATTEMPTS='1')
    require(build.private_read(task / 'replacement.tfstate', MAX_STATE) == ciphertext)
    if phase == 'state-seed':
        require(0 <= time.time() - signed['issued_at'] <= 300)
        store_once(build, ledger, body, copy, remote_env)
    # Only the copy gains the fixed reviewed remote backend. The local task
    # root, its data directory and its state file are never edited here.
    build.write_new(root_copy / 'state_override.tf', (root / 'state-backend.tf.example').read_bytes())
    proof(build, ledger, body, work, cmd, remote_env, signed)
