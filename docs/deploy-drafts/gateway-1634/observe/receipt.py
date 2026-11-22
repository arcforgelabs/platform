"""Typed, exact, all-or-nothing receipt. Never echo serial, debugfs output, or arbitrary strings."""
from pathlib import Path
import re
import resource
import subprocess
import tempfile
from time import monotonic

from probe import PATHS, PREFIX, need
from safeio import ENV


def typed(fields):
    if fields == ['absent']:
        return dict(kind='absent')
    need(len(fields) == 4 and fields[0] == 'dir' and re.fullmatch('[0-7]{4}', fields[3]))
    for n in fields[1:3]:
        need(re.fullmatch('0|[1-9][0-9]{0,9}', n) and int(n) < 2**32-1)
    return dict(kind='dir', uid=int(fields[1]), gid=int(fields[2]), mode=fields[3])


def debug_row(path, out, err):
    version = rb'debugfs [0-9.]+ \([^\r\n]+\)\n'
    if not out and re.fullmatch(version + re.escape(path.encode()) + rb': File not found by ext2_lookup *\n', err):
        need(path != '/')
        return typed(['absent'])
    need(re.fullmatch(version, err))
    rows = re.findall(rb'^Inode: [1-9][0-9]*\s+Type: directory +Mode: +0([0-7]{3,4}) +Flags: \S+$', out, re.M)
    ids = re.findall(rb'^User: +(\d+) +Group: +(\d+) +Project: +\d+ +Size: +\d+$', out, re.M)
    need(len(rows) == len(ids) == 1 and out.startswith(b'Inode: ')
         and len(re.findall(rb'^Inode:',out,re.M)) == len(re.findall(rb'^User:',out,re.M)) == 1
         and (path != '/' or out.startswith(b'Inode: 2 ')))
    return typed(['dir', *(s.decode() for s in ids[0]), rows[0].decode().zfill(4)])


READ_LIMIT = 60  # As in 05b02714's successful single-file reader, not 5 s per process.
INVENTORY_LIMIT = 90  # Covers all 41 stats together; not 41 * READ_LIMIT.


def disk_rows(raw, offset):
    # Only called with private authenticated raw file + checked partition start.
    ref = f'{raw}?offset={offset}'
    deadline = monotonic() + INVENTORY_LIMIT
    rows = {}
    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    for p in PATHS:  # Parent first: reject a non-directory before considering any descendants.
        need(p == '/' or str(Path(p).parent) in rows)
        with tempfile.TemporaryFile(dir=raw.parent) as out, tempfile.TemporaryFile(dir=raw.parent) as err:
            left = deadline - monotonic()
            if left <= 0:
                raise TimeoutError('disk inventory deadline')
            subprocess.run(['/usr/sbin/debugfs','-R','stat '+p,ref],
                           env=dict(ENV, DEBUGFS_PAGER='/bin/cat', PAGER='/bin/cat'), stdin=subprocess.DEVNULL,
                           check=True, timeout=min(READ_LIMIT,left), stdout=out, stderr=err, preexec_fn=limits)
            need(out.tell() < 65536 and err.tell() < 1024)
            out.seek(0)
            err.seek(0)
            rows[p] = debug_row(p, out.read(), err.read())
            need(rows[p]['kind'] == 'absent' or p == '/' or rows[str(Path(p).parent)]['kind'] == 'dir')
    if monotonic() >= deadline:
        raise TimeoutError('disk inventory deadline')
    return rows


def serial_rows(raw, success):
    need(0 < len(raw) <= 1024**2)
    proof = [b for b in raw.splitlines() if b.startswith(PREFIX.encode()) or b == success.encode()]
    n = len(PATHS)
    need(len(proof) == 2*n+1 and proof[n] == success.encode())
    phases = {}
    for phase, lines in [('pre', proof[:n]), ('post', proof[n+1:])]:
        phases[phase] = rows = {}
        for i, b in enumerate(lines):
            need(len(b) <= 96)
            f = b.decode('ascii').split(' ')
            need(f[:3] == [PREFIX, phase, str(i)])
            rows[PATHS[i]] = typed(f[3:])
    return phases


def records(disk, phases):
    for p in PATHS:
        image, pre, post = disk[p], phases['pre'][p], phases['post'][p]
        run = p == '/run' or p.startswith('/run/')
        if image['kind'] == pre['kind'] == post['kind'] == 'absent':
            source = 'absent-in-all-phases'
        elif post['kind'] == 'absent':
            source = 'image-only' if image['kind'] != 'absent' and pre['kind'] == 'absent' else 'post-absent'
        elif pre['kind'] == 'absent':
            source = 'appeared-during-original-setup'
        elif run or image['kind'] == 'absent':
            source = 'present-before-original-setup'
        else:
            source = 'present-in-image-and-smoke'
        yield dict(path=p, disk_ext4=image, smoke_fs='run-tmpfs' if run else 'root-ext4',
                   smoke_pre=pre, smoke_post=post, phase_comparison=source)
