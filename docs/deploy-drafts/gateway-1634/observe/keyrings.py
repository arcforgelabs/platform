"""Treat runner keyrings as input bytes. Never trust the runner's writable /usr/share."""
import hashlib
import os
from pathlib import Path
import stat
import sys

ROOT = Path('/run/gateway-1634-keyrings')
SOURCE = Path('/usr/share/keyrings')
# Noble ubuntu-keyring 2023.11.28.1. Deb SHA-256: 36de43b15853ccae0028e9a767613770c704833f82586f28eb262f0311adb8a8.
PINS = {'ubuntu-archive-keyring.gpg': (3607, '80a36b0a6de2f69f49d2df75ef473ccde121e9e190b9ea01d20a4f63778d5c31'),
        'ubuntu-cloudimage-keyring.gpg': (2444, 'c2d40d925557dbe9a0745c12ca0dc98bed593ce9a6652f1b2faa1ff0858dbf2f')}
ARCHIVE = str(ROOT/'ubuntu-archive-keyring.gpg')
CLOUD = str(ROOT/'ubuntu-cloudimage-keyring.gpg')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def protected(path, st, directory):
    require((stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode), f'{path}: wrong file type')
    require(st.st_uid == 0, f'{path}: owner uid {st.st_uid}; expected root')
    require(not st.st_mode & 0o022, f'{path}: writable mode {stat.S_IMODE(st.st_mode):04o}')


def checked_bytes(path, *, anchor):
    size, pin = PINS[path.name]
    if anchor:
        require(path.parent == ROOT, f'{path}: unexpected trust directory')
        for parent in reversed(path.parents):
            protected(parent, parent.lstat(), True)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode), f'{path}: not a regular file')
        if anchor:
            protected(path, st, False)
            require(st.st_nlink == 1, f'{path}: unexpected hard link')
        data = stream.read(size + 1)
    require(len(data) == size, f'{path}: expected {size} bytes, got {len(data)}')
    require(hashlib.sha256(data).hexdigest() == pin, f'{path}: Noble keyring digest mismatch')
    return data


if __name__ == '__main__':
    if sys.argv[1:] == ['verify']:
        for name in PINS:
            checked_bytes(ROOT/name, anchor=True)
    elif len(sys.argv) == 3 and sys.argv[1] == 'emit' and sys.argv[2] in PINS:
        sys.stdout.buffer.write(checked_bytes(SOURCE/sys.argv[2], anchor=False))
    else:
        raise SystemExit('expected verify or emit <packaged keyring>')
