"""Inspect authenticated incoming debs. Never install, extract to disk, follow links or run controls."""
import io
import os
import resource
import select
import signal
import stat
import subprocess
import tarfile
from time import monotonic

from signed import ENV, M, need

CONTROLS = frozenset(('preinst', 'postinst', 'prerm', 'postrm', 'config', 'triggers'))
DEB_LIMIT = 512*M
CTRL_TAR_LIMIT = 16*M
DATA_TAR_LIMIT = 512*M
CONTROL_LIMIT = M  # each of exactly six possible retained bodies
MEMBERS = 64_000
NAMES_LIMIT = 8*M
NAME_LIMIT = 4096
SECONDS = 120  # whole deb, including both readers
BLOCK = 512
CHUNK = 64*1024
ZERO = bytes(BLOCK)
REG = (tarfile.REGTYPE, tarfile.AREGTYPE)
DIR, SYM, HARD = tarfile.DIRTYPE, tarfile.SYMTYPE, tarfile.LNKTYPE
LONG, LINK = tarfile.GNUTYPE_LONGNAME, tarfile.GNUTYPE_LONGLINK


def _limits():
    for kind, value in ((resource.RLIMIT_AS, 512*M), (resource.RLIMIT_CPU, SECONDS),
                        (resource.RLIMIT_FSIZE, 0), (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(kind, (value, value))


def _remaining(deadline):
    left = deadline - monotonic()
    need(left > 0, 'incoming reader deadline')
    return left


class _Pipe(io.RawIOBase):
    """Put bounds below the buffered reader: a stalled or excessive expansion must not block read(n)."""
    def __init__(self, pipe, limit, deadline):
        self.pipe, self.limit, self.deadline = pipe, limit, deadline

    def readable(self):
        return True

    def readinto(self, buf):
        if not len(buf):
            return 0  # empty read request, not an EOF probe
        ready, _, _ = select.select([self.pipe], [], [], _remaining(self.deadline))
        need(ready, 'incoming reader deadline')
        n = os.readv(self.pipe.fileno(), [memoryview(buf)[:self.limit + 1]])
        self.limit -= n
        need(self.limit >= 0, 'incoming tar exceeds bound')
        return n


def _exact(src, n):
    data = src.read(n)
    need(len(data) == n, 'short incoming tar')
    return data


def _text(raw):
    try:
        value = raw.decode('utf-8')
    except UnicodeError:
        raise ValueError('unsupported tar name encoding') from None
    need(0 < len(raw) <= NAME_LIMIT and value.isprintable() and '\\' not in value, 'unsupported tar name')
    return value


def _path(name, directory=False):
    if directory and name in ('.', './'):
        return '/'
    name = name.removeprefix('./')
    if directory:
        name = name.removesuffix('/')
    parts = name.split('/')
    need(len(parts) <= 64 and all(p not in ('', '.', '..') and len(p.encode()) <= 255 for p in parts),
         'ambiguous tar path')
    return '/' + name


def _field(raw):
    value, _, tail = raw.partition(b'\0')
    need(not any(tail), 'ambiguous tar name field')
    return value


def _archive(src, control):
    # Parse one checked header at a time rather than tarfile's recursive extension
    # handling, implicit name normalization, permissive EOF and member cache.
    found, kinds, extended = {}, {}, {}
    name_bytes = 0
    while True:
        header = _exact(src, BLOCK)
        if header == ZERO:
            need(not extended and _exact(src, BLOCK) == ZERO, 'incomplete tar end')
            pad = src.read(CHUNK+1)
            need(len(pad) <= CHUNK and len(pad) % BLOCK == 0 and not any(pad), 'unexpected trailing tar data')
            break
        magic = header[257:265]
        kind = header[156:157]
        need(magic in (tarfile.GNU_MAGIC, tarfile.POSIX_MAGIC) and kind in (*REG, DIR, SYM, HARD, LONG, LINK),
             'unsupported incoming tar header')
        try:
            info = tarfile.TarInfo.frombuf(header, 'ascii', 'surrogateescape')
        except (tarfile.HeaderError, ValueError):
            raise ValueError('invalid incoming tar header') from None
        # Do not let two parsers disagree on size (e.g. embedded NUL or
        # non-octal text). The bounded archives never need base-256 sizes.
        octal = header[124:136].lstrip(b' ').rstrip(b'\0 ')
        need(octal and not octal.strip(b'01234567'), 'ambiguous tar member size')
        size = info.size
        need(0 <= size <= (CTRL_TAR_LIMIT if control else DATA_TAR_LIMIT), 'invalid tar size')
        if kind in (LONG, LINK):
            need(not control and magic == tarfile.GNU_MAGIC and kind not in extended and 1 < size <= NAME_LIMIT+1,
                 'unsupported tar extension')
            raw = _exact(src, size)
            need(raw.endswith(b'\0') and b'\0' not in raw[:-1], 'ambiguous GNU tar name')
            extended[kind] = raw[:-1]
        else:
            raw = _field(header[:100])
            if magic == tarfile.POSIX_MAGIC:
                prefix = _field(header[345:500])
                if prefix:
                    raw = prefix + b'/' + raw
            raw = extended.pop(LONG, raw)
            name = _path(_text(raw), kind == DIR)
            name_bytes += len(raw)
            need(name not in kinds and len(kinds) < MEMBERS and name_bytes <= NAMES_LIMIT, 'duplicate or excessive tar paths')
            link = extended.pop(LINK, _field(header[157:257]))
            need(bool(link) == (kind in (SYM, HARD)) and (kind in REG or size == 0), 'ambiguous tar member')
            if control:
                need((name == '/' and kind == DIR) or (kind in REG and name.count('/') == 1), 'non-flat or non-file control')
            if kind == HARD:
                need(kinds.get(_path(_text(link))) in REG, 'unsupported hard link target')
            if kind == SYM:
                _text(link)  # leaf name counts; never resolve a symlink, including normal ../ and absolute targets
            kinds[name] = kind
            if control and name[1:] in CONTROLS:
                need(size <= CONTROL_LIMIT, 'incoming control exceeds bound')
                found[name[1:]] = _exact(src, size)
            else:
                left = size
                while left:
                    left -= len(_exact(src, min(CHUNK, left)))
        need(not any(_exact(src, -size % BLOCK)), 'invalid tar member padding')
    if control:
        need(kinds.get('/control') in REG, 'missing regular package control')
        return found
    # A member below a symlink (in either order), hard link or ordinary file
    # would make the lexical trigger path inventory ambiguous.
    for path in kinds:
        parent = path.rpartition('/')[0]
        while parent:
            need(kinds.get(parent, DIR) == DIR, 'tar member below non-directory')
            parent = parent.rpartition('/')[0]
    return set(kinds)


def _inspect(work, package, control, deadline):
    package.seek(0)
    flag = '--ctrl-tarfile' if control else '--fsys-tarfile'
    # These two sequential stdout modes accept stdin; keep a single opened
    # inode for both passes. No tar file, extracted member or diagnostics on disk.
    with subprocess.Popen(['/usr/bin/dpkg-deb', flag, '-'], stdin=package, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, cwd=work, env=dict(ENV, DPKG_DEB_THREADS_MAX='1'),
                          start_new_session=True, preexec_fn=_limits) as child:
        try:
            limit = CTRL_TAR_LIMIT if control else DATA_TAR_LIMIT
            with io.BufferedReader(_Pipe(child.stdout, limit, deadline), CHUNK) as src:
                result = _archive(src, control)
            need(child.wait(timeout=_remaining(deadline)) == 0, 'incoming dpkg-deb failed')
            return result
        except BaseException:
            # Include dpkg's decompressor on timeout/early rejection, before
            # closing stdout or waiting for a writer stuck on a full pipe.
            try:
                if child.returncode is None:
                    os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            raise


def inspect_deb(work, deb):
    """Return only selected raw controls and absolute lexical data-member names (including directories)."""
    deadline = monotonic() + SECONDS
    try:
        package = open(deb, 'rb', opener=lambda path, flags: os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK))
    except OSError:
        raise ValueError('cannot open incoming package') from None
    with package:
        st = os.fstat(package.fileno())
        need(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= DEB_LIMIT, 'invalid incoming package')
        return _inspect(work, package, True, deadline), _inspect(work, package, False, deadline)
