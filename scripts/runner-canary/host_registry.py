"""Disabled one-time public setup record. No socket, credentials or activation."""
from contextlib import contextmanager
from dataclasses import dataclass, fields
from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import re
import stat
from threading import Lock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

INSTALLATION = None
DOMAIN = b"writer-2059/host-registry/v1\0"
MAX_BODY = 16384
INVENTORY = "a71160108d6049f2e866565acd34a0d3411d80b12cb8de7a6c7ac8e48366f812"
LANES = ("requester", "verifier", "publisher", "cleanup", "inspector")
_KEYS = ("dispatch", "observer", "owner", "github", "original", "review", "signer")
_ONCE = Lock()


def _need(ok):
    if not ok:
        raise RuntimeError("Host registry refused")


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _digest(data):
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Pins:
    source: str
    bundle: str
    host_sha256: str
    device_sha256: str
    client_certificate_sha256: str
    server_certificate_sha256: str
    certificate: str
    delegation: str
    qualification: str
    network: str
    dispatch: bytes
    observer: bytes
    owner: bytes
    github: bytes
    original: bytes
    review: bytes
    signer: bytes


def _identity():
    user = pwd.getpwnam("writer-dispatch")
    _need(user.pw_uid > 0 and user.pw_gid > 0 and os.getresuid() == (user.pw_uid,)*3
          and os.getresgid() == (user.pw_gid,)*3)


def validate():
    local = INSTALLATION
    _identity()
    _need(local is not None and type(local.pins) is Pins)
    p = local.pins
    _need(type(p.source) is str and re.fullmatch("[0-9a-f]{40}",p.source) and p.source != "0"*40)
    hashes = [getattr(p,f.name) for f in fields(p) if f.name not in _KEYS and f.name != "source"]
    _need(all(type(x) is str and re.fullmatch("[0-9a-f]{64}",x) and x != "0"*64 for x in hashes)
          and len(set((p.network,p.certificate,p.delegation,INVENTORY))) == 4
          and p.host_sha256 != p.device_sha256 and p.client_certificate_sha256 != p.server_certificate_sha256)
    keys = [getattr(p,k) for k in _KEYS]
    _need(all(type(k) is bytes and len(k) == 32 and any(k) for k in keys) and len(set(keys)) == len(keys))
    _need(local is INSTALLATION and local.pins is p)
    return p


def _fixed(p):
    # The signer key is exclusively local. Only its identifier is signed.
    return dict(action="writer-2059/host-registry/v1", inventory=INVENTORY,
                signer_sha256=_digest(p.signer), **{
                    f.name: getattr(p,f.name).hex() if f.name in _KEYS else getattr(p,f.name)
                    for f in fields(p) if f.name != "signer"})


def _verify(p, raw, signature):
    _need(type(raw) is bytes and 0 < len(raw) <= MAX_BODY
          and type(signature) is bytes and len(signature) == 64)
    Ed25519PublicKey.from_public_bytes(p.signer).verify(signature, DOMAIN+raw)
    row = json.loads(raw)
    _need(type(row) is dict and _canonical(row) == raw)
    images, jobs = row["pins"], row["jobs"]
    _need(type(images) is dict and type(jobs) is dict and set(images) == set(jobs) == set(LANES)
          and all(type(i) is str and re.fullmatch("sha256:[0-9a-f]{64}",i)
                  and i != "sha256:"+"0"*64 for i in images.values())
          and all(type(j) is str and re.fullmatch("[a-zA-Z0-9_-]{1,128}",j) for j in jobs.values())
          and len(set(images.values())) == len(set(jobs.values())) == len(LANES))
    _need(raw == _canonical(dict(_fixed(p), pins=images, jobs=jobs)))
    return row


def _private(fd):
    info = os.fstat(fd)
    _need(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
          and stat.S_IMODE(info.st_mode) == 0o700)


@contextmanager
def _directory(local):
    path = local.directory
    _need(isinstance(path,Path) and path.is_absolute() and path.resolve(strict=True) == path)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        _private(fd)
        _need(os.path.samestat(os.fstat(fd),path.lstat()))
        yield fd
    finally:
        os.close(fd)


def _read(fd, name):
    _private(fd)
    file = os.open(name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        info = os.fstat(file)
        _need(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_nlink == 1
              and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= MAX_BODY+64)
        raw = os.read(file, MAX_BODY+65)
        _need(len(raw) == info.st_size)
        return raw
    finally:
        os.close(file)


def _record(fd, name, raw):
    _private(fd)
    file = os.open(name, os.O_WRONLY | os.O_CLOEXEC | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                   0o600, dir_fd=fd)
    try:
        _need(os.write(file,raw) == len(raw))
        os.fsync(file)
    finally:
        os.close(file)
    os.fsync(fd)
    _need(_read(fd,name) == raw)


class _Attempt:
    def __init__(self, local, p, fd):
        self.local, self.pins, self.fd = local, p, fd
        self.used = self.finished = False
        self.result = None

    def _current(self):
        _need(not self.finished and self.local is INSTALLATION and self.local.current() is True
              and self.pins is validate())

    def install_once(self, raw, signature):
        if self.used:
            self.result = None
            raise RuntimeError("Host registry spent")
        self.used = True
        self._current()
        _verify(self.pins,raw,signature)
        self._current()
        _record(self.fd,"signed",signature+raw)
        self._current()
        self.result = _digest(raw)
        return self.result


@contextmanager
def reserve():
    """Enter before accepting. A failed exchange never makes a record usable."""
    _need(_ONCE.acquire(blocking=False))
    local = INSTALLATION
    p = validate()
    scope = _digest(_canonical(_fixed(p)))
    with _directory(local) as fd:
        _need(not os.listdir(fd))
        attempt = _Attempt(local,p,fd)
        commit = None
        try:
            _record(fd,"reserved",scope.encode())
            _need(local.claim_once(scope) is True)
            attempt._current()
            yield attempt
            _need(attempt.result is not None)
            attempt._current()
            commit = attempt.result
        finally:
            attempt.finished = True
            _need(local.close_once(commit) is True)
        result = attempt.result
        _need(local is INSTALLATION and local.closed(result) is True and validate() is p)
        _need(_read(fd,"reserved") == scope.encode())
        blob = _read(fd,"signed")
        _need(_digest(blob[64:]) == result)
        _verify(p,blob[64:],blob[:64])
        _record(fd,"closed",result.encode())


def load():
    """Local authenticated read only. Never unmask a unit or mutate release pins."""
    local = INSTALLATION
    p = validate()
    with _directory(local) as fd:
        _need(set(os.listdir(fd)) == {"reserved","signed","closed"})
        _need(_read(fd,"reserved") == _digest(_canonical(_fixed(p))).encode())
        result, blob = _read(fd,"closed"), _read(fd,"signed")
        digest = _digest(blob[64:])
        _need(result == digest.encode() and local.closed(digest) is True)
        row = _verify(p,blob[64:],blob[:64])
        _need(local is INSTALLATION and validate() is p)
        return row
