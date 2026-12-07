#!/usr/bin/python3 -I
"""Public request custody for #2059, NOT an installed issuer or login route.

No OpenBao/SSH/network/token operation lives here. Only public inspection and
local preparation are available. The native token lifecycle and independent
installer are unresolved; the executable refuses every live verb before input.
A local reservation is NOT the required installed host issuance reservation.
"""
import argparse
import base64
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

TARGET = 'prod-forge-gateway-next'
HOST = 'prod-forge-openbao'
ROLE = 'recovery2059-stack-write'
PATH = 'kv-admin/data/platform/stack-write'
NAMESPACE = b'arcforge-openbao-recovery2059'
PRINCIPAL = 'samuel-openbao-recovery2059'
FIELDS = {'version', 'action', 'issuer_host', 'target', 'role', 'path', 'source',
          'deploy', 'csr_sha256', 'nonce', 'issued_at', 'expires_at'}
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}


def require(value, message):
    if not value:
        raise ValueError(message)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, 'duplicate JSON field')
        obj[key] = value
    return obj


def request(raw, now, *, historical=False):
    require(len(raw) <= 4096, 'request too large')
    obj = json.loads(raw, object_pairs_hook=unique)
    require(type(obj) is dict and set(obj) == FIELDS, 'request fields')
    require(canonical(obj) == raw, 'request must retain exact canonical bytes')
    require(type(obj['version']) is int and obj['version'] == 1, 'request version')
    for key, value in dict(action='enroll-temporary-requester', issuer_host=HOST,
                           target=TARGET, role=ROLE, path=PATH).items():
        require(obj[key] == value, 'wrong recovery scope')
    for key, width in (('source', 40), ('csr_sha256', 64), ('nonce', 64)):
        require(type(obj[key]) is str and re.fullmatch('[0-9a-f]{'+str(width)+'}', obj[key]),
                'request hash or nonce')
    require(type(obj['deploy']) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,159}', obj['deploy']),
            'Deploy identifier')
    start, end = obj['issued_at'], obj['expires_at']
    require(type(start) is int and type(end) is int and 0 < end - start <= 300,
            'five-minute approval limit')
    require(historical or start <= now < end, 'request expired or future')
    return obj


def command(argv, data):
    result = subprocess.run(argv, input=data, capture_output=True, env=ENV, timeout=10, check=False)
    require(result.returncode == 0, 'public crypto input refused')
    return result.stdout


def csr_identity(csr):
    """Native signature and public-key check; never accept or generate private input."""
    require(0 < len(csr) <= 8192, 'CSR armor')
    block = re.fullmatch(
        rb'-----BEGIN CERTIFICATE REQUEST-----\n([A-Za-z0-9+/=]+(?:\n[A-Za-z0-9+/=]+)*)\n'
        rb'-----END CERTIFICATE REQUEST-----\n', csr)
    require(block is not None, 'CSR armor')
    encoded = block[1].replace(b'\n', b'')
    der = base64.b64decode(encoded, validate=True)
    require(base64.b64encode(der) == encoded, 'CSR base64 encoding')
    # OpenSSL accepts a valid first object with trailing DER bytes. Its DER
    # round trip must consume exactly the one canonical signed request.
    require(command(['/usr/bin/openssl', 'req', '-inform', 'DER', '-outform', 'DER'], der)
            == der, 'CSR DER framing')
    # Some OpenSSL versions exit zero after a bad CSR self-signature. Check
    # the fixed success result as well; never treat exit zero alone as proof.
    verification = subprocess.run(['/usr/bin/openssl', 'req', '-verify', '-noout'],
                                  input=csr, capture_output=True, env=ENV, timeout=10, check=False)
    # OpenSSL 3.0 writes success to stderr; 3.5 writes it to stdout.
    # Accept only the exact positive message on one stream, with the other empty.
    success = b'Certificate request self-signature verify OK\n'
    require(verification.returncode == 0
            and (verification.stdout, verification.stderr) in ((b'', success), (success, b'')),
            'public crypto input refused')
    subject = command(['/usr/bin/openssl', 'req', '-noout', '-subject', '-nameopt', 'RFC2253'], csr)
    require(subject.strip() == b'subject=CN=' + ROLE.encode(), 'CSR identity')
    public = command(['/usr/bin/openssl', 'req', '-pubkey', '-noout'], csr)
    details = command(['/usr/bin/openssl', 'pkey', '-pubin', '-text_pub', '-noout'], public)
    require(b'ASN1 OID: prime256v1\n' in details and b'Public-Key: (256 bit)' in details, 'CSR must use P256')
    # PKI signing must discard CSR extensions (use_csr_sans=false); caller
    # never treats this public digest as target or physical-key approval.
    return hashlib.sha256(csr).hexdigest()


def verify_enrollment(raw, csr, signature, now, source):
    obj = request(raw, now)
    require(obj['source'] == source, 'wrong installed source')
    require(csr_identity(csr) == obj['csr_sha256'], 'CSR digest mismatch')
    # Same source tree, existing inventory pins and stock OpenSSH verifier.
    # This helper checks signed UP+UV bits before native crypto verification.
    path = Path(__file__).resolve().parents[1] / 'gateway/replacement-build-owner.py'
    spec = importlib.util.spec_from_file_location('recovery2059_signature', path)
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    key = verifier.signature_structure(signature, namespace=NAMESPACE)
    with tempfile.TemporaryDirectory(prefix='recovery2059-public-') as directory:
        sig, allowed = Path(directory)/'signature', Path(directory)/'allowed'
        sig.write_bytes(signature)
        allowed.write_bytes(PRINCIPAL.encode()+b' '+verifier.SK+b' '+base64.b64encode(key)+b'\n')
        verifier.cryptographic_verify(raw, sig, allowed, namespace=NAMESPACE, principal=PRINCIPAL)
    return obj


class Custody:
    """One local reservation per preparation directory, never per retry nonce.

    This local preparation ledger does not attest root ownership, installed
    source or a host effect. Keep it after a lost preparation response. A
    future host owner still needs its own trusted, locked issuance reservation.
    """
    def __init__(self, directory):
        self.directory = Path(directory)
        self.pending = self.directory / 'request2059.pending'
        with self.directory_fd():
            pass

    @contextlib.contextmanager
    def directory_fd(self):
        fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            require(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                    'private custody directory')
            yield fd
        finally:
            os.close(fd)

    def reserve(self, raw, csr, now):
        obj = request(raw, now)
        require(csr_identity(csr) == obj['csr_sha256'], 'CSR digest mismatch')
        # One file atomically retains BOTH exact public inputs before an effect.
        # EXCL also refuses a different nonce, source, CSR or Deploy after loss.
        record = canonical({'request': base64.b64encode(raw).decode(), 'csr': base64.b64encode(csr).decode()})
        with self.directory_fd() as directory:
            fd = os.open(self.pending.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
            with os.fdopen(fd, 'wb') as out:
                out.write(record)
                out.flush()
                os.fsync(out.fileno())
            os.fsync(directory)

    def observe(self):
        # Observation does not issue, reset, rename or consume the reservation.
        with self.directory_fd() as directory:
            try:
                fd = os.open(self.pending.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                             dir_fd=directory)
            except OSError as error:
                raise ValueError('no trusted pending request') from error
            with os.fdopen(fd, 'rb') as source:
                info = os.fstat(source.fileno())
                require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                        and not info.st_mode & 0o077 and info.st_size <= 20000,
                        'pending record custody')
                raw_record = source.read(20001)
                require(len(raw_record) <= 20000, 'pending record too large')
        obj = json.loads(raw_record, object_pairs_hook=unique)
        require(type(obj) is dict and set(obj) == {'request', 'csr'}, 'pending record fields')
        require(canonical(obj) == raw_record, 'pending record must retain canonical bytes')
        require(all(type(obj[k]) is str for k in ('request', 'csr')), 'pending record encoding')
        raw, csr = (base64.b64decode(obj[k], validate=True) for k in ('request', 'csr'))
        claim = request(raw, 0, historical=True)
        require(csr_identity(csr) == claim['csr_sha256'], 'pending CSR mismatch')
        return claim, csr


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('inspect-public', 'reserve-public'):
        sub = commands.add_parser(action)
        sub.add_argument('source')
        sub.add_argument('request', type=Path)
        sub.add_argument('csr', type=Path)
        if action == 'reserve-public':
            sub.add_argument('signature', type=Path)
            sub.add_argument('directory', type=Path)
    commands.add_parser('observe-public').add_argument('directory', type=Path)
    args = parser.parse_args()
    import time
    if args.action == 'observe-public':
        claim, _ = Custody(args.directory).observe()
    else:
        raw, csr = args.request.read_bytes(), args.csr.read_bytes()
        claim = request(raw, int(time.time()))
        require(claim['source'] == args.source, 'wrong source')
        require(csr_identity(csr) == claim['csr_sha256'], 'CSR digest mismatch')
        if args.action == 'reserve-public':
            verify_enrollment(raw, csr, args.signature.read_bytes(), int(time.time()), args.source)
            Custody(args.directory).reserve(raw, csr, int(time.time()))
    sys.stdout.buffer.write(canonical({'stage': 'public-preparation-only', 'request': claim}))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError):
        print('recovery2059 public preparation refused; no live action taken', file=sys.stderr)
        sys.exit(1)
