#!/usr/bin/env python3
r"""Source-only owner for Samuel's ONE WIN11-BARE replacement build (build2059).

Not an installed service, new authority, or a general provider runner. Run the
reviewed archive's copy with python3 -I in root's private WSL Linux home.
The trusted terminal, OS, clock, root and same-uid processes are the trust boundary.
The WSL hostname must be WIN11-BARE; this is a scope check, not hardware attestation.
A same-uid attacker can bypass any task-local script; this is not isolation.

After the replacement README's input steps, this owner creates its OWN fixed
init and saved plan; it never adopts a caller-prepared plan or backend. Keep TASK, inputs.json and all logs in root's Linux home.
No PIN, handle, token, private key or secret input is read by this CLI itself.
OpenTofu reads the human-local inputs.json to decrypt the saved plan.

  python3 -I SOURCE/scripts/gateway/replacement-build-owner.py prepare \
    --task /root/gateway-next.XXXXXX --reviewed-main FULL_SHA \
    --deploy PUBLIC_DEPLOY_ID --provider-account PUBLIC_ACCOUNT_ID

prepare generates the plan from verified source with the fixed backend, runs
the real plan guard and publishes public approval.json. Its plan
projection and process files stay private. Samuel must review the source,
account, Deploy, target, scope and hashes in his trusted terminal. 'reviewed-main' is an attestation, NOT proof of CI/review/main ancestry.
Verify those facts through the existing source workflow before preparation.
The account identifier is a signed human assertion: Linode's saved plan cannot
prove which account owns the supplied token. Confirm it out-of-band. Do not
claim this CLI checks token scopes or account membership.

Copy ONLY approval.json to the trusted native Windows terminal. Sign its exact
bytes with the EXISTING enrolled FIDO handle, never a new/software key:

  C:\Windows\System32\OpenSSH\ssh-keygen.exe -Y sign -f ENROLLED_HANDLE \
    -n arcforge-replacement-build2059 approval.json

PIN entry and touch belong to Samuel in that native Windows terminal. Do not
run this ceremony through an agent, forwarded key or general approval window.
Copy the public approval.json.sig back to TASK with mode 0600. Do not edit or
reformat approval.json. Approval expires after five minutes. Re-prepare only
before effects; no preparation, signature or new directory permits a retry.

  python3 -I SOURCE/scripts/gateway/replacement-build-owner.py verify --task TASK
  python3 -I SOURCE/scripts/gateway/replacement-build-owner.py apply --task TASK

apply re-verifies EVERYTHING under the one-build lock, records consumed durably
BEFORE executing exactly the fixed saved-plan command once, and never retries.
On any error/timeout/unknown outcome preserve TASK and the owner ledger. Reconcile
state/provider facts under the SAME Deploy. Never remove consumed or make a new
build directory to recover. Success still needs the README's separate post-plan
and initial setup proof. No live provider, Windows or physical proof is claimed
by the offline tests. There is no env hook, alternate key, command or tofu path.
"""
import argparse
import base64
import binascii
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import stat
import struct
import subprocess
import sys
import tarfile
import time

BUILD = 'build2059'
NAMESPACE = b'arcforge-replacement-build2059'
PRINCIPAL = 'samuel-replacement-build2059'
SK = b'sk-ssh-ed25519@openssh.com'
TOFU_TAR_SHA256 = '378ada19d4bc70c43732004e8159be771b23b9a5afdf059e5f8a2b3fa2c70a69'
SSH_KEYGEN = '/usr/bin/ssh-keygen'
ROOT_REL = 'tofu/prod-forge-gateway/replacement'
OWNER_REL = 'scripts/gateway/replacement-build-owner.py'
GUARD_REL = 'scripts/gateway/replacement-plan-check.py'
# Existing PUBLIC inventory keys only. No dynamic inventory/key/env fallback.
KEYS = (
    'AAAAGnNrLXNzaC1lZDI1NTE5QG9wZW5zc2guY29tAAAAIOzyJKdLBglBZjjMo+Nei4rFqO09tLgr5d81RtbXY1hDAAAAE3NzaDphcmMta2V5Y2hhaW4teWs=',
    'AAAAGnNrLXNzaC1lZDI1NTE5QG9wZW5zc2guY29tAAAAILNWpy30hGJ3z4VMKou/p4L5itQZBIuSBfcdZB9ZH4gJAAAAE3NzaDphcmMtYmFja3VwLTEteWs=',
    'AAAAGnNrLXNzaC1lZDI1NTE5QG9wZW5zc2guY29tAAAAINlRi2WQnqPTA2FFWRg9HgDYj3KKlCrv8sWBkGj6f44+AAAAE3NzaDphcmMtYmFja3VwLTIteWs=',
)
FIXED = dict(version=1, build_id=BUILD, namespace=NAMESPACE.decode(),
             execution_host='WIN11-BARE', target='prod-forge-gateway-next', region='ap-southeast',
             size='g6-standard-2', image='linode/ubuntu26.04',
             scope=['linode_firewall.replacement:create', 'linode_instance.replacement:create'])
FIELDS = set(FIXED) | {'reviewed_main_sha', 'archive_sha256', 'binary_plan_sha256',
                       'bootstrap_key_sha256', 'tofu_data_sha256', 'deploy',
                       'provider_account', 'issued_at', 'expires_at', 'nonce'}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True) + '\n').encode('ascii')


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate JSON field')
        result[key] = value
    return result


def json_bytes(raw, limit):
    need(len(raw) <= limit, 'JSON too large')
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: need(False, 'non-finite JSON'))


def approval(raw, now=None, *, historical=False):
    obj = json_bytes(raw, 8192)
    need(isinstance(obj, dict) and set(obj) == FIELDS, 'approval fields')
    need(canonical(obj) == raw, 'approval must be exact canonical bytes')
    need(type(obj['version']) is int, 'approval version')
    for key, value in FIXED.items():
        need(obj[key] == value, 'wrong approval scope')
    for key in ('archive_sha256', 'binary_plan_sha256', 'bootstrap_key_sha256', 'tofu_data_sha256', 'nonce'):
        need(isinstance(obj[key], str) and re.fullmatch('[0-9a-f]{64}', obj[key]), 'approval hash/nonce')
    need(isinstance(obj['reviewed_main_sha'], str) and re.fullmatch('[0-9a-f]{40}', obj['reviewed_main_sha']), 'source SHA')
    for key in ('deploy', 'provider_account'):
        need(isinstance(obj[key], str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,159}', obj[key]), 'public identifier')
    start, end = obj['issued_at'], obj['expires_at']
    need(type(start) is int and type(end) is int, 'expiry type')
    now = int(time.time()) if now is None else now
    need(0 < end - start <= 300 and (historical or start <= now < end), 'approval expired or future')
    return obj


class Wire:
    """Bounded SSH wire parser; every container must be consumed exactly."""
    def __init__(self, raw):
        need(len(raw) <= 16384, 'SSH container too large')
        self.raw, self.pos = raw, 0

    def take(self, count):
        need(0 <= count <= len(self.raw) - self.pos, 'truncated SSH container')
        out = self.raw[self.pos:self.pos + count]
        self.pos += count
        return out

    def u32(self):
        return struct.unpack('>I', self.take(4))[0]

    def string(self):
        return self.take(self.u32())

    def end(self):
        need(self.pos == len(self.raw), 'trailing SSH data')


def signature_structure(armored, namespace=NAMESPACE):
    need(len(armored) <= 16384, 'SSHSIG too large')
    lines = armored.split(b'\n')
    if lines[-1] == b'':
        lines.pop()
    need(len(lines) >= 3 and lines[0] == b'-----BEGIN SSH SIGNATURE-----'
         and lines[-1] == b'-----END SSH SIGNATURE-----', 'SSHSIG armor')
    need(all(0 < len(line) <= 76 and re.fullmatch(b'[A-Za-z0-9+/=]+', line)
             for line in lines[1:-1]), 'SSHSIG base64 lines')
    try:
        encoded = b''.join(lines[1:-1])
        raw = base64.b64decode(encoded, validate=True)
        need(base64.b64encode(raw) == encoded, 'noncanonical base64')
    except binascii.Error as error:
        raise ValueError('SSHSIG base64') from error
    outer = Wire(raw)
    need(outer.take(6) == b'SSHSIG' and outer.u32() == 1, 'SSHSIG version')
    public = outer.string()
    key = Wire(public)
    need(key.string() == SK and len(key.string()) == 32, 'only enrolled ed25519 FIDO keys')
    application = key.string()
    need(0 < len(application) <= 256, 'FIDO application')
    key.end()
    need(public in tuple(base64.b64decode(k, validate=True) for k in KEYS), 'unrecognized inventory key')
    need(outer.string() == namespace and outer.string() == b''
         and outer.string() == b'sha512', 'SSHSIG namespace/reserved/hash')
    inner = Wire(outer.string())
    outer.end()
    need(inner.string() == SK and len(inner.string()) == 64, 'FIDO signature shape')
    flags = inner.take(1)[0]
    inner.u32()  # Signed counter; not a replay primitive (the one-build ledger is).
    inner.end()
    # Both bits are cryptographically signed in the SK signature verified below.
    # Reject unknown bits too. Never parse human/debug output as security input.
    need(flags == 0x05, 'FIDO signature requires UP (touch) AND UV (PIN)')
    return public


def cryptographic_verify(body, sigfile, allowedfile, namespace=NAMESPACE, principal=PRINCIPAL):
    """OpenSSH verifies real SSHSIG crypto; caller already parsed exact sig bytes."""
    result = subprocess.run([SSH_KEYGEN, '-Y', 'verify', '-f', str(allowedfile),
                             '-I', principal, '-n', namespace.decode(), '-s', str(sigfile)],
                            input=body, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}, timeout=15, check=False)
    need(result.returncode == 0, 'SSHSIG cryptographic verification failed')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def custody(path, directory=False, public_code=False):
    info = path.lstat()
    need(info.st_uid == os.getuid() and not info.st_mode & (0o022 if public_code else 0o077),
         'private owner/mode required')
    need(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode),
         'regular private path required')
    need(directory or info.st_nlink == 1, 'hardlinked private file')


def private_read(path, limit):
    custody(path)
    need(path.stat().st_size <= limit, 'private input too large')
    return path.read_bytes()


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        sync_dir(path.parent)
    except BaseException:
        # Keep any partial/uncertain record; never erase recovery evidence.
        raise


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def runtime(task):
    need(sys.platform == 'linux' and os.getuid() == 0, 'root WSL Linux home required')
    need('microsoft' in Path('/proc/sys/kernel/osrelease').read_text().lower(), 'WSL required')
    need(os.uname().nodename.upper() == 'WIN11-BARE', 'approved WIN11-BARE WSL hostname required')
    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    need(home == Path('/root') and home.resolve() == home, 'root Linux home required')
    custody(home, True)
    need(task.is_absolute() and task.parent == home and re.fullmatch(r'gateway-next\.[A-Za-z0-9]+', task.name), 'fixed task layout required')
    custody(task, True)
    need(task.resolve() == task, 'task symlink')
    # Fixed durable ledger OUTSIDE task, so a fresh task/nonce cannot reset use.
    ledger = home / '.replacement-build2059-owner'
    if not ledger.exists():
        ledger.mkdir(mode=0o700)
        sync_dir(home)
    custody(ledger, True)
    lock = ledger / 'lock'
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    custody(lock)
    fcntl.flock(fd, fcntl.LOCK_EX)
    return ledger, fd


def tree_digest(root):
    custody(root, True)
    h = hashlib.sha256()
    for path in sorted(root.rglob('*')):
        if path.is_dir() and not path.is_symlink():
            custody(path, True, public_code=True)
            continue
        custody(path, public_code=path.relative_to(root).parts[0] == 'providers')
        h.update(canonical([str(path.relative_to(root)), path.stat().st_mode & 0o777, digest(path)]))
    return h.hexdigest()


def checked_source(task, obj):
    """Bind all executable source/config to the signed git archive, before import."""
    archive = task / 'source.tar'
    custody(archive)
    need(digest(archive) == obj['archive_sha256'], 'archive changed')
    wanted = {OWNER_REL, GUARD_REL, 'scripts/gateway/replacement-first-install',
              'tofu/prod-forge-gateway/cloud-init.yaml.tftpl'}
    files = {}
    with tarfile.open(archive, 'r:') as tar:
        need(tar.pax_headers.get('comment') == obj['reviewed_main_sha'], 'git archive commit header')
        for row in tar:
            if row.name in wanted or row.name.startswith(ROOT_REL + '/'):
                need(row.name not in files and '..' not in Path(row.name).parts, 'archive path/duplicate')
                if row.isdir():
                    continue
                need(row.isfile() and row.size <= 4 * 1024 * 1024, 'archive executable input type/size')
                files[row.name] = tar.extractfile(row).read()
    need(wanted <= files.keys() and ROOT_REL + '/main.tf' in files, 'archive missing source')
    source = task / 'source'
    # Parents must not be links, writable by another uid, or escape the task.
    for name, data in files.items():
        path = source / name
        for parent in (path.parent, *path.parent.parents):
            if parent == task:
                break
            need(not parent.is_symlink() and parent.is_dir(), 'source parent symlink')
            info = parent.stat()
            need(info.st_uid == os.getuid() and not info.st_mode & 0o022, 'source parent custody')
        info = path.lstat()
        need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
             and not info.st_mode & 0o022 and info.st_nlink == 1, 'source file custody')
        need(path.read_bytes() == data, 'source bytes changed')
    root = source / ROOT_REL
    actual = {str(p.relative_to(source)) for p in root.rglob('*') if not p.is_dir() or p.is_symlink()}
    need(actual == {n for n in files if n.startswith(ROOT_REL + '/')}, 'unexpected replacement source file')
    need(Path(__file__).resolve() == source / OWNER_REL and Path(__file__).read_bytes() == files[OWNER_REL], 'run reviewed archive owner')
    return root, source / GUARD_REL


def checked_tofu(task):
    archive, binary = task / 'tofu.tar.gz', task / 'bin/tofu'
    custody(archive)
    custody(task / 'bin', True)
    custody(binary, public_code=True)
    need(binary.stat().st_mode & 0o100, 'tofu not executable')
    need(digest(archive) == TOFU_TAR_SHA256, 'pinned tofu 1.13.1 archive digest')
    with tarfile.open(archive, 'r:gz') as tar:
        rows = [r for r in tar.getmembers() if r.name == 'tofu']
        need(len(rows) == 1 and rows[0].isfile() and rows[0].size <= 512 * 1024 * 1024, 'tofu archive member')
        h = hashlib.sha256()
        stream = tar.extractfile(rows[0])
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    need(h.hexdigest() == digest(binary), 'tofu executable digest')
    return binary


def tofu_env(task):
    # No ambient TF_*, provider tokens, plugin overrides, proxy or HOME rc hooks.
    for name in ('empty-home', 'tmp'):
        path = task / name
        if not path.exists():
            path.mkdir(mode=0o700)
        custody(path, True)
    home = task / 'empty-home'
    # Pinned OpenTofu init creates this EMPTY directory even with no providers.
    # Admit no plugins, credentials, CLI rc files or other HOME content.
    need({p.name for p in home.iterdir()} <= {'.terraform.d'}, 'unexpected isolated tofu home content')
    toolhome = home / '.terraform.d'
    if os.path.lexists(toolhome):
        custody(toolhome, True)
        need(not any(toolhome.iterdir()), 'nonempty tofu tool home')
    rc = task / 'empty.tofurc'
    if not rc.exists():
        write_new(rc, b'')
    need(private_read(rc, 1) == b'', 'nonempty tofu CLI config')
    return {'PATH': '/usr/bin:/bin', 'HOME': str(task / 'empty-home'), 'LC_ALL': 'C',
            'TMPDIR': str(task / 'tmp'), 'TF_IN_AUTOMATION': '1',
            'TF_DATA_DIR': str(task / 'tofu-data'), 'TF_CLI_CONFIG_FILE': str(rc),
            'CHECKPOINT_DISABLE': '1'}


GENERATION_FIELDS = ('reviewed_main_sha', 'archive_sha256', 'binary_plan_sha256',
                     'bootstrap_key_sha256', 'tofu_data_sha256')


def generation_check(task, obj):
    # Saved plans embed their backend and executable configuration. The JSON
    # projection and current backend metadata cannot attest either origin.
    raw = private_read(task / 'owner-generation.json', 8192)
    expected = dict(version=1, build_id=BUILD, task=str(task),
                    backend=str(task / 'replacement.tfstate'),
                    **{key: obj[key] for key in GENERATION_FIELDS})
    need(raw == canonical(expected), 'owner plan provenance changed or absent')


def generate_plan(task, args):
    for name in ('build.plan', 'tofu-data', 'owner-generation.json',
                 'owner-generation.started', 'replacement.tfstate',
                 'replacement.tfstate.backup', 'approval.json', 'approval.json.sig'):
        need(not os.path.lexists(task / name), 'preexisting plan/backend/generation refused')
    bootstrap = private_read(task / 'bootstrap.pub', 8192).decode('ascii').strip()
    obj = dict(reviewed_main_sha=args.reviewed_main,
               archive_sha256=digest(task / 'source.tar'),
               bootstrap_key_sha256=hashlib.sha256((bootstrap + chr(10)).encode()).hexdigest())
    need(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,159}', args.deploy), 'public Deploy')
    root, _ = checked_source(task, obj)
    binary = checked_tofu(task)
    custody(task / 'inputs.json')
    env = tofu_env(task)
    # A failed generation must be reconciled, never adopted or silently retried.
    write_new(task / 'owner-generation.started', canonical(dict(build_id=BUILD, task=str(task))))
    (task / 'tofu-data').mkdir(mode=0o700)
    commands = [
        [str(binary), '-chdir=' + str(root), 'init', '-input=false', '-lockfile=readonly',
         '-var-file=' + str(task / 'inputs.json'), '-backend-config=path=' + str(task / 'replacement.tfstate')],
        [str(binary), '-chdir=' + str(root), 'plan', '-input=false',
         '-var-file=' + str(task / 'inputs.json'), '-var=deploy=' + args.deploy, '-out=' + str(task / 'build.plan')]]
    for index, command in enumerate(commands):
        checked_source(task, obj)
        checked_tofu(task)
        need(not os.path.lexists(task / 'replacement.tfstate'), 'state appeared before generation')
        fd = os.open(task / ('owner-generate-' + str(index) + '.private.log'),
                     os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as output:
            result = subprocess.run(command, env=env, stdout=output,
                                    stderr=subprocess.STDOUT, timeout=600, check=False)
        need(result.returncode == 0, 'owner plan generation failed; preserve task')
    checked_source(task, obj)
    checked_tofu(task)
    custody(task / 'build.plan')
    need(not os.path.lexists(task / 'replacement.tfstate'), 'state appeared during generation')
    obj.update(binary_plan_sha256=digest(task / 'build.plan'),
               tofu_data_sha256=tree_digest(task / 'tofu-data'))
    write_new(task / 'owner-generation.json', canonical(dict(version=1, build_id=BUILD,
              task=str(task), backend=str(task / 'replacement.tfstate'), **obj)))
    return obj


def inspect_plan(task, obj):
    generation_check(task, obj)
    root, guardpath = checked_source(task, obj)
    binary = checked_tofu(task)
    planfile = task / 'build.plan'
    custody(planfile)
    custody(task / 'inputs.json')  # Never parse/print the human-local secret file.
    need(not os.path.lexists(task / 'replacement.tfstate'), 'state already exists; reconcile without retry')
    need(digest(planfile) == obj['binary_plan_sha256'], 'saved binary plan changed')
    need(tree_digest(task / 'tofu-data') == obj['tofu_data_sha256'], 'provider/backend data changed')
    # Defense in depth only: generation owns saved-plan backend provenance.
    backend = json_bytes(private_read(task / 'tofu-data/terraform.tfstate', 1024 * 1024), 1024 * 1024)
    need(backend.get('backend', {}).get('type') == 'local'
         and backend['backend']['config'].get('path') == str(task / 'replacement.tfstate')
         and backend['backend']['config'].get('workspace_dir') in (None, '', 'terraform.tfstate.d')
         and not os.path.lexists(task / 'tofu-data/environment'), 'wrong backend/workspace')
    env = tofu_env(task)
    # The JSON is generated NOW from the exact saved binary plan, not caller JSON.
    projection = task / 'owner-plan.private.json'
    if os.path.lexists(projection):
        custody(projection)
    fd = os.open(projection, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    custody(projection)
    with os.fdopen(fd, 'wb') as output:
        result = subprocess.run([str(binary), '-chdir=' + str(root), 'show', '-json',
                                 '-var-file=' + str(task / 'inputs.json'), str(planfile)],
                                env=env, stdout=output, stderr=subprocess.DEVNULL,
                                timeout=120, check=False)
    need(result.returncode == 0, 'saved plan projection failed')
    plan = json_bytes(private_read(projection, 64 * 1024 * 1024), 64 * 1024 * 1024)
    guard = {'__name__': 'reviewed_replacement_plan_check'}
    # Compile verified source bytes, never a timestamp-matched .pyc cache.
    exec(compile(guardpath.read_bytes(), str(guardpath), 'exec'), guard)
    guard['check'](plan)
    variables = plan.get('variables', {})
    need(variables.get('source_commit', {}).get('value') == obj['reviewed_main_sha']
         and variables.get('archive_sha256', {}).get('value') == obj['archive_sha256']
         and variables.get('deploy', {}).get('value') == obj['deploy'], 'plan source/Deploy binding')
    bootstrap = private_read(task / 'bootstrap.pub', 8192).decode('ascii').strip()
    need(re.fullmatch('ssh-ed25519 [A-Za-z0-9+/=]+( [^\r\n]+)?', bootstrap), 'bootstrap public key')
    need(hashlib.sha256((bootstrap + '\n').encode()).hexdigest() == obj['bootstrap_key_sha256']
         and variables.get('bootstrap_public_key', {}).get('value', '').strip() == bootstrap, 'bootstrap key binding')
    host = next(r['change']['after'] for r in plan['resource_changes'] if r['address'] == 'linode_instance.replacement')
    need(host.get('authorized_keys') == [bootstrap], 'plan bootstrap authorized key')
    # Recheck files used by show. Nothing here authorizes an apply or starts one.
    need(digest(planfile) == obj['binary_plan_sha256']
         and tree_digest(task / 'tofu-data') == obj['tofu_data_sha256'], 'plan/runtime changed during inspection')
    return binary, root, env


def verify(task):
    body = private_read(task / 'approval.json', 8192)
    obj = approval(body)
    sig = private_read(task / 'approval.json.sig', 16384)
    public = signature_structure(sig)
    # Freeze the parsed bytes in an exclusive private verify directory. The same
    # bytes reach OpenSSH; no race between parsing one file and verifying another.
    work = task / ('verify-' + secrets.token_hex(16))
    work.mkdir(mode=0o700)
    sigfile, allowedfile = work / 'signature', work / 'allowed_signers'
    write_new(sigfile, sig)
    write_new(allowedfile, PRINCIPAL.encode() + b' ' + SK + b' ' + base64.b64encode(public) + b'\n')
    cryptographic_verify(body, sigfile, allowedfile)
    executable = inspect_plan(task, obj)
    approval(body)  # Time bound must still hold after projection/hash work.
    return body, obj, executable


def consumption(task, body, obj):
    return canonical(dict(build_id=BUILD, task=str(task),
                          approval_sha256=hashlib.sha256(body).hexdigest(), deploy=obj['deploy'],
                          status='consumed-before-apply; reconcile any unknown outcome'))


def consume(ledger, task, body, obj):
    # O_EXCL plus the enclosing lock is durable, fail-closed one-build use.
    write_new(ledger / 'consumed', consumption(task, body, obj))


def continue_state(args, task, ledger):
    body = private_read(task / 'approval.json', 8192)
    claim = approval(body, historical=True)
    need(private_read(ledger / 'consumed', 8192) == consumption(task, body, claim),
         'no matching consumed build')
    need(private_read(ledger / 'result', 8192) == canonical(dict(exit_code=0, build_id=BUILD)),
         'no successful completed build')
    root, _ = checked_source(task, claim)
    module = {'__name__': 'reviewed_replacement_state'}
    path = root / 'state-owner.py'
    exec(compile(path.read_bytes(), str(path), 'exec'), module)
    module['execute'](sys.modules[__name__], args, task, ledger, root, claim)

def apply_once(ledger, task):
    need(not os.path.lexists(ledger / 'consumed'), 'build already consumed; reconcile same task/Deploy')
    body, obj, (binary, root, env) = verify(task)
    # Exclusive log reservation is still before consumption/effects.
    fd = os.open(task / 'owner-apply.private.log', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as output:
        consume(ledger, task, body, obj)
        # No shell, arbitrary command, fallback, plan regeneration or retry.
        result = subprocess.run([str(binary), '-chdir=' + str(root), 'apply', '-input=false',
                                 '-var-file=' + str(task / 'inputs.json'), '-var=deploy=' + obj['deploy'], str(task / 'build.plan')],
                                env=env, stdout=output, stderr=subprocess.STDOUT, check=False)
    write_new(ledger / 'result', canonical(dict(exit_code=result.returncode, build_id=BUILD)))
    need(result.returncode == 0, 'apply failed; consumed remains; reconcile same task/Deploy')
    print('Apply exited 0. Build consumed. Post-plan and setup proof remain required.')


def prepare(task, args):
    # An approval refresh may reuse ONLY this exact owner-generated plan.
    if os.path.lexists(task / 'owner-generation.json'):
        receipt = json_bytes(private_read(task / 'owner-generation.json', 8192), 8192)
        obj = {key: receipt[key] for key in GENERATION_FIELDS}
        need(obj['reviewed_main_sha'] == args.reviewed_main, 'generation source mismatch')
        generation_check(task, obj)
    else:
        obj = generate_plan(task, args)
    now = int(time.time())
    obj.update(FIXED, deploy=args.deploy, provider_account=args.provider_account,
               issued_at=now, expires_at=now + 300, nonce=secrets.token_hex(32))
    body = canonical(obj)
    approval(body)
    inspect_plan(task, obj)
    approval(body)
    write_new(task / 'approval.json', body)
    print(body.decode('ascii'), end='')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='action', required=True)
    for name in ('prepare', 'verify', 'apply', 'state-prepare', 'state-seed', 'state-readback', 'state-cleanup-report'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--task', type=Path, required=True)
        if name == 'prepare':
            cmd.add_argument('--reviewed-main', required=True)
            cmd.add_argument('--deploy', required=True)
            cmd.add_argument('--provider-account', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    ledger, lock = runtime(args.task)
    try:
        if args.action.startswith('state-'):
            continue_state(args, args.task, ledger)
            return 0
        need(not os.path.lexists(ledger / 'consumed'), 'build already consumed; reconcile same task/Deploy')
        if args.action == 'prepare':
            prepare(args.task, args)
        elif args.action == 'verify':
            verify(args.task)
            print('Verified exact approval, UP+UV crypto, reviewed bytes and saved two-create plan. No apply.')
        else:
            apply_once(ledger, args.task)
    finally:
        os.close(lock)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, IndexError, UnicodeError,
            tarfile.TarError, subprocess.SubprocessError, EOFError):
        # Never echo exception text: subprocess, JSON and paths can contain secrets.
        sys.exit('Refused. No automatic retry. Preserve task/ledger; reconcile any consumed build under the same Deploy.')
