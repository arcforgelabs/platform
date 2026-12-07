#!/usr/bin/python3 -I
"""Source-only, fixed MAIN certificate signer/withdrawal owner. Not an entry route."""
import base64
import contextlib
from datetime import datetime, timezone
import fcntl
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import signal
import socket
import stat
import sys
import time

TREE = Path('/usr/local/lib/openbao-recovery2059')
CONFIG = Path('/etc/openbao/recovery2059')
STATE = Path('/var/lib/openbao/recovery2059')
POLICY = 'recovery2059-fixed-signer'
ROLE = 'recovery2059-stack-write'
FILES = ('scripts/openbao/recovery2059-owner.py',
         'scripts/openbao/recovery-request2059.py',
         'scripts/gateway/replacement-build-owner.py',
         'scripts/openbao/recovery2059/fixed-signer.hcl')
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'TMPDIR': str(STATE)}
LIMIT = 65536


def need(ok):
    if not ok:
        raise ValueError('refused')


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result)
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: need(False))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(info, directory=False, private=False):
    need((stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
         and info.st_uid == 0 and not info.st_mode & (0o077 if private else 0o022))
    if not directory:
        need(info.st_nlink == 1)


@contextlib.contextmanager
def directory(path, private=False):
    # Walk every ancestor with no-follow openat, not just the final component.
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        checked(os.fstat(fd), directory=True)
        for part in path.parts[1:]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
            checked(os.fstat(fd), directory=True)
        checked(os.fstat(fd), directory=True, private=private)
        yield fd
    finally:
        os.close(fd)


def read_at(fd, name, maximum, private=True):
    opened = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(opened, 'rb') as source:
        checked(os.fstat(source.fileno()), private=private)
        need(os.fstat(source.fileno()).st_size <= maximum)
        raw = source.read(maximum + 1)
        need(len(raw) <= maximum)
        return raw


def fixed_read(path, maximum, private=True):
    with directory(path.parent) as fd:
        return read_at(fd, path.name, maximum, private)


def save(fd, name, obj):
    # EXCL leaves even a partial write as a permanent stop. Never replace a record.
    opened = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=fd)
    with os.fdopen(opened, 'wb') as out:
        checked(os.fstat(out.fileno()), private=True)
        out.write(canonical(obj))
        out.flush()
        os.fsync(out.fileno())
    os.fsync(fd)


def exists(fd, name):
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def record(fd, name):
    raw = read_at(fd, name, LIMIT)
    obj = parse(raw)
    need(type(obj) is dict and canonical(obj) == raw)
    return obj


def utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def timestamp(value):
    need(type(value) is str and value.endswith('Z'))
    return datetime.fromisoformat(value[:-1] + '+00:00').timestamp()


class Bao:
    """Native API, fixed loopback listener, no redirect/proxy or caller endpoint."""
    def __init__(self):
        raw = fixed_read(CONFIG / 'signer.token', 4096)
        need(re.fullmatch(rb'[A-Za-z0-9._-]{16,4095}\n?', raw) is not None)
        self.token = raw.rstrip(b'\n').decode('ascii')

    def call(self, operation, payload=None, serial=None):
        routes = {
            'self': ('GET', 'auth/token/lookup-self'),
            'policy': ('GET', 'sys/policies/acl/' + POLICY),
            'role': ('GET', 'pki-machines/roles/' + ROLE),
            'sign': ('POST', 'pki-machines/sign/' + ROLE),
            'revoke': ('POST', 'pki-machines/revoke'),
            'cert': ('GET', 'pki-machines/cert/' + (serial or '')),
        }
        need(operation in routes)
        if operation == 'cert':
            valid_serial(serial)
        method, path = routes[operation]
        connection = http.client.HTTPConnection('127.0.0.1', 8210, timeout=3)
        try:
            connection.request(method, '/v1/' + path,
                               body=canonical(payload) if payload is not None else None,
                               headers={'X-Vault-Token': self.token, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            need(response.status == 200)
            raw = response.read(LIMIT + 1)
            need(len(raw) <= LIMIT)
            obj = parse(raw)
            need(type(obj) is dict and not obj.get('errors') and not obj.get('wrap_info')
                 and not obj.get('auth') and type(obj.get('data')) is dict)
            return obj['data']
        finally:
            connection.close()

    def admit(self, pin, acl):
        data = self.call('self')
        # lookup-self can omit zero period and empty identity policies.
        need(data.get('policies') == [POLICY] and data.get('identity_policies', []) == []
             and not data.get('entity_id') and data.get('orphan') is True
             and data.get('type') == 'service' and data.get('renewable') is False
             and data.get('period', 0) == 0 and data.get('num_uses') == 0
             and data.get('path') in ('auth/token/create', 'auth/token/create-orphan'))
        for key in ('ttl', 'creation_ttl', 'explicit_max_ttl'):
            need(type(data.get(key)) is int and 0 < data[key] <= 3600)
        need(type(data.get('creation_time')) is int)
        expiry = timestamp(data.get('expire_time'))
        issued = timestamp(data.get('issue_time'))
        # Native creation_time has whole seconds; issue_time retains lease precision.
        need(data['creation_time'] <= issued < data['creation_time'] + 2)
        need(time.time() < expiry <= issued + data['explicit_max_ttl']
             and data['ttl'] <= data['explicit_max_ttl'])
        native_policy = self.call('policy')
        need(native_policy.get('policy', '').strip() == acl.decode('ascii').strip())

    def admit_signing_role(self, pin):
        # Cleanup remains available after issuance is disabled or its role changes.
        role = self.call('role')
        need(digest(canonical(role)) == pin['role_sha256'])
        expected = {
            'allowed_domains': [ROLE], 'allow_bare_domains': True,
            'allow_subdomains': False, 'allow_glob_domains': False,
            'allow_any_name': False, 'allow_localhost': False, 'allow_ip_sans': False,
            'use_csr_common_name': False, 'use_csr_sans': False,
            'server_flag': False, 'client_flag': True, 'code_signing_flag': False,
            'email_protection_flag': False, 'key_type': 'ec', 'key_bits': 256,
            'no_store': False, 'generate_lease': False, 'not_before_duration': 0,
            'allowed_uri_sans': [], 'allowed_other_sans': [],
            'key_usage': ['DigitalSignature'], 'ext_key_usage': [],
            'ext_key_usage_oids': [], 'policy_identifiers': [],
        }
        for key, value in expected.items():
            # Native empty list fields may be null. No nonempty alternative is admitted.
            need(role.get(key) == value or value == [] and role.get(key) is None)
        for key in ('ttl', 'max_ttl'):
            need(type(role.get(key)) is int and 0 < role[key] <= 300)
        need(role['ttl'] <= role['max_ttl'])


def valid_serial(serial):
    need(type(serial) is str and re.fullmatch(r'[0-9a-f]{2}(?::[0-9a-f]{2}){0,31}', serial))
    need(int(serial.replace(':', ''), 16) > 0)


def installed():
    need(sys.flags.isolated and sys.flags.ignore_environment)
    need(os.getuid() == 0 and os.geteuid() == 0 and os.getgid() == 0
         and os.getegid() == 0 and socket.gethostname() == 'prod-forge-openbao')
    need(Path(__file__).absolute() == TREE / FILES[0])
    pin = parse(fixed_read(CONFIG / 'installation.json', 4096))
    need(type(pin) is dict and set(pin) == {'source', 'files', 'role_sha256'})
    need(type(pin['source']) is str and re.fullmatch('[0-9a-f]{40}', pin['source']))
    need(type(pin['role_sha256']) is str and re.fullmatch('[0-9a-f]{64}', pin['role_sha256']))
    need(type(pin['files']) is dict and set(pin['files']) == set(FILES))
    contents = {}
    sys.dont_write_bytecode = True
    for name in FILES:
        contents[name] = fixed_read(TREE / name, 131072, private=False)
        need(digest(contents[name]) == pin['files'][name])
        if name.endswith('.py'):
            # Never execute an unpinned cached bytecode copy of a pinned helper.
            need(not os.path.lexists(importlib.util.cache_from_source(str(TREE / name))))
    spec = importlib.util.spec_from_file_location('recovery2059_public', TREE / FILES[1])
    public = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(public)
    return pin, public, contents[FILES[3]]


def certificate(public, data, claim, csr, historical=False):
    need(type(data.get('certificate')) is str and not any('private' in key for key in data))
    cert = data['certificate'].encode('ascii')
    need(len(cert) <= 8192 and re.fullmatch(
        rb'-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+-----END CERTIFICATE-----\n?', cert))
    command = public.command
    need(command(['/usr/bin/openssl', 'x509', '-noout', '-subject', '-nameopt', 'RFC2253'], cert)
         .strip() == b'subject=CN=' + ROLE.encode())
    need(command(['/usr/bin/openssl', 'x509', '-pubkey', '-noout'], cert)
         == command(['/usr/bin/openssl', 'req', '-pubkey', '-noout'], csr))
    details = command(['/usr/bin/openssl', 'x509', '-text', '-noout'], cert)
    need(b'CA:FALSE' in details and b'TLS Web Client Authentication' in details
         and b'TLS Web Server Authentication' not in details
         and b'X509v3 Subject Alternative Name:' not in details)
    serial = data.get('serial_number')
    valid_serial(serial)
    native = command(['/usr/bin/openssl', 'x509', '-serial', '-noout'], cert).strip()
    need(native.startswith(b'serial=') and int(native[7:], 16) == int(serial.replace(':', ''), 16))
    end = command(['/usr/bin/openssl', 'x509', '-enddate', '-noout'], cert).strip()
    need(end.startswith(b'notAfter='))
    expiry = int(datetime.strptime(end[9:].decode('ascii'), '%b %d %H:%M:%S %Y %Z')
                 .replace(tzinfo=timezone.utc).timestamp())
    need(type(data.get('expiration')) is int and expiry == data['expiration']
         and claim['issued_at'] < expiry <= claim['expires_at']
         and (historical or time.time() < expiry <= time.time() + 300))
    return {'serial': serial, 'expires_at': expiry, 'certificate': cert.decode('ascii')}


def reservation(fd, public):
    saved = record(fd, 'sign.pending')
    need(set(saved) == {'request', 'csr', 'signature'})
    raw, csr, sig = (base64.b64decode(saved[k], validate=True) for k in ('request', 'csr', 'signature'))
    claim = public.request(raw, 0, historical=True)
    need(public.csr_identity(csr) == claim['csr_sha256'])
    return claim, csr


def known(fd, public, claim, csr):
    saved = record(fd, 'sign.result')
    need(set(saved) == {'serial', 'expires_at', 'certificate'})
    checked_cert = certificate(public, {'serial_number': saved['serial'],
                                       'expiration': saved['expires_at'],
                                       'certificate': saved['certificate']}, claim, csr, historical=True)
    need(checked_cert == saved)
    return saved


def observe(fd, public):
    if not exists(fd, 'sign.pending'):
        return {'status': 'unused', 'token_cleanup': 'not-in-scope'}
    claim, csr = reservation(fd, public)
    status = 'sign-pending-unknown'
    result = {'status': status, 'expires_at': claim['expires_at'],
              'expired': time.time() >= claim['expires_at'], 'token_cleanup': 'not-in-scope'}
    if exists(fd, 'sign.result'):
        saved = known(fd, public, claim, csr)
        result.update(status='signed', serial=saved['serial'])
        if exists(fd, 'withdraw.pending'):
            need(record(fd, 'withdraw.pending') == {'serial': saved['serial']})
            result['status'] = 'withdraw-pending-unknown'
        if exists(fd, 'withdraw.result'):
            need(record(fd, 'withdraw.result') == {'serial': saved['serial'], 'revoked': True})
            result['status'] = 'certificate-revoked'
    return result


def run(action):
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.environ.clear()
    os.environ.update(ENV)
    pin, public, acl = installed()
    with directory(STATE, private=True) as fd:
        lock = os.open('owner.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            checked(os.fstat(lock), private=True)
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if action == 'observe':
                return observe(fd, public)
            if action == 'sign':
                # Refuse BEFORE credential/network access on every repeat.
                need(not any(exists(fd, name) for name in
                             ('sign.pending', 'sign.result', 'withdraw.pending', 'withdraw.result')))
                raw = read_at(fd, 'request.json', 4096)
                csr = read_at(fd, 'request.csr', 8192)
                signature = read_at(fd, 'request.json.sig', 16384)
                claim = public.verify_enrollment(raw, csr, signature, int(time.time()), pin['source'])
                # Reject even signed caller extensions; role also discards CSR SANs/extensions.
                details = public.command(['/usr/bin/openssl', 'req', '-text', '-noout'], csr)
                if b'Requested Extensions:' in details:
                    extensions = details.split(b'Requested Extensions:', 1)[1].split(b'Signature Algorithm:', 1)[0]
                    need(not extensions.strip())
                bao = Bao()
                bao.admit(pin, acl)
                bao.admit_signing_role(pin)
                public.request(raw, int(time.time()))
                save(fd, 'sign.pending', {k: base64.b64encode(v).decode('ascii') for k, v in
                                         (('request', raw), ('csr', csr), ('signature', signature))})
                # Absolute NotAfter avoids native request-processing delay extending the window.
                # No retry: timeout, malformed response or sync failure leaves pending intact.
                public.request(raw, int(time.time()))
                data = bao.call('sign', {'csr': csr.decode('ascii'), 'common_name': ROLE,
                                         'not_after': utc(claim['expires_at']),
                                         'exclude_cn_from_sans': True})
                saved = certificate(public, data, claim, csr)
                save(fd, 'sign.result', saved)
                return {'status': 'signed', **saved, 'token_cleanup': 'not-in-scope'}
            claim, csr = reservation(fd, public)
            need(exists(fd, 'sign.result'))
            # Expired certificates remain withdrawable; validate the original public bound.
            saved = known(fd, public, claim, csr)
            if action == 'recover-certificate':
                # Local read only: a lost stdout response must not require reissuance.
                need(not exists(fd, 'withdraw.pending') and not exists(fd, 'withdraw.result'))
                need(time.time() < saved['expires_at'])
                return {'status': 'signed', **saved, 'token_cleanup': 'not-in-scope'}
            if exists(fd, 'withdraw.result'):
                return observe(fd, public)
            bao = Bao()
            bao.admit(pin, acl)
            if action == 'withdraw':
                need(not exists(fd, 'withdraw.pending'))
                save(fd, 'withdraw.pending', {'serial': saved['serial']})
                reply = bao.call('revoke', {'serial_number': saved['serial']})
                need(type(reply.get('revocation_time')) is int and reply['revocation_time'] > 0)
            else:
                # Reconcile only a known serial; never list, guess, sign or repeat revocation.
                need(action == 'reconcile' and exists(fd, 'withdraw.pending'))
                need(record(fd, 'withdraw.pending') == {'serial': saved['serial']})
                reply = bao.call('cert', serial=saved['serial'])
                need(reply.get('certificate', '').strip() == saved['certificate'].strip())
                if not (type(reply.get('revocation_time')) is int and reply['revocation_time'] > 0):
                    return observe(fd, public)
            save(fd, 'withdraw.result', {'serial': saved['serial'], 'revoked': True})
            return observe(fd, public)
        finally:
            os.close(lock)


def deadline(_signum, _frame):
    raise TimeoutError('deadline')


if __name__ == '__main__':
    try:
        need(len(sys.argv) == 2 and sys.argv[1] in ('sign', 'observe', 'recover-certificate', 'withdraw', 'reconcile'))
        signal.signal(signal.SIGALRM, deadline)
        signal.alarm(60)
        result = run(sys.argv[1])
        sys.stdout.buffer.write(canonical(result))
    except Exception:
        # Never echo raw API errors, tokens, public input, native stderr or exception text.
        sys.stderr.write('recovery2059 refused; preserve custody and observe the same reservation\n')
        sys.exit(1)
