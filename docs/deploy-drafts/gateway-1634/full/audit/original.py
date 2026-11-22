"""Bounded reads of dpkg control bytes from the independently authenticated original.

collect(work, part, names) -> (controls, file_registry, unincorp). `part` is the
private ext image/offset selected by stage/image.py, NEVER a candidate locator.
`names` identifies wanted packages. `controls` is keyed by exact installed info
stem (package or package:arch), values are {known member name: exact bytes}.
A requested package with no original info is omitted; a scriptless info stem
can have an empty dict. File and Unincorp are exact bytes, not printable output.
Validates every declaration; retains requested, registered and declared interest owners.
"""
from pathlib import Path
import hashlib
import re
import stat
import sys
import time

from controls import declarations
import slotcheck
from control_schema import MEMBERS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'stage'))
from image import M, need, run

INFO_MEMBERS = MEMBERS | {'list'}
STEM = re.compile(r'[a-z0-9][a-z0-9+.\-]+(?::[a-z0-9]+(?:-[a-z0-9]+)*)?')
MAX_OWNERS, MAX_FILES, MAX_TOTAL = 256, 512, 16*M
MAX_DECLARATIONS = 512  # bounded, separate scan of small declarative files
MAX_DIR = 4*M
ROW = re.compile(rb'/([1-9][0-9]{0,9})/([0-7]{6})/[0-9]{1,10}/[0-9]{1,10}/([^/\x00-\x1f\x7f]{1,255})/([0-9]{0,20})/')


EMPTY = b'/0/000000/0/0//0/'


def entries(raw, ino, parent, confirm=None):
    need(len(raw) <= MAX_DIR and raw.endswith(b'\n\n') and raw.count(b'\n') <= 32769, 'incomplete or oversized directory listing')
    result = {}
    h = hashlib.sha256(); empty = False
    for line in raw[:-2].split(b'\n'):
        if line == EMPTY:
            empty = True
            slotcheck.add(h,0,b'')
            continue
        m = ROW.fullmatch(line)
        if not m and line.startswith(b'/0/000000/0/0/'):
            raise ValueError('zero inode directory slot')  # still refused, never skipped
        need(m, 'malformed directory listing')
        ident, mode, name, size = m.groups()
        slotcheck.add(h,int(ident),name)
        mode = int(mode, 8)
        need(name not in result and bool(size) != stat.S_ISDIR(mode), 'duplicate or malformed directory entry')
        result[name] = (int(ident), mode, int(size) if size else None)
    if empty:
        need(confirm is not None and confirm() == h.digest(),'zero inode directory slot')
    for dot, expected in ((b'.', ino), (b'..', parent)):
        entry = result.pop(dot, None)
        need(entry and entry[0] == expected and stat.S_ISDIR(entry[1]), 'wrong directory ancestry')
    return result


def metadata(raw, ino, kind):
    def one(pattern):
        matches = re.findall(pattern, raw, re.M)
        need(len(matches) == 1, 'ambiguous inode metadata')
        return matches[0]
    ident, typ, perms = one(rb'^Inode: ([1-9][0-9]{0,9}) +Type: (\w+) +Mode: +([0-7]{4,5}) ')
    size = int(one(rb'^User: [^\n]*\bSize: ([0-9]{1,20})$'))
    links = int(one(rb'^Links: ([0-9]{1,5}) +Blockcount: '))
    need(int(ident) == ino and typ == kind, 'inode identity or type mismatch')
    return int(perms, 8), size, links


def stem(text):
    need(isinstance(text, str) and len(text) <= 255 and STEM.fullmatch(text), 'invalid original package identity')
    return text


def file_owners(registry):
    need(not registry or registry.endswith(b'\n'), 'incomplete trigger registry')
    need(registry.count(b'\n') <= 4096, 'oversized trigger registry')
    owners, interests = set(), set()
    for line in registry.split(b'\n')[:-1]:
        m = re.fullmatch(rb'(/[!-~]{1,4095}) ([a-z0-9:.+\-]{2,255})(?:/noawait)?', line)
        need(m, 'unsupported trigger registry entry')
        path, pkg = m.groups()
        owner = stem(pkg.decode('ascii'))
        need(not {b'', b'.', b'..'}.intersection(path[1:].split(b'/')) and (path, owner) not in interests,
             'ambiguous trigger registry entry')
        interests.add((path, owner))
        owners.add(owner)
    return owners


def collect(work, part, names):
    location, sep, offset = str(part).partition('?')
    host = Path(location)
    need(host.is_absolute() and host.is_relative_to(work) and host.resolve() == host and
         (not sep or re.fullmatch(r'offset=(0|[1-9][0-9]{0,12})', offset)), 'invalid original image locator')
    st = host.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, 'not a private original image file')
    wanted = set()
    need(not isinstance(names, (str, bytes)), 'expected a collection of package names')
    for count, name in enumerate(names, 1):
        need(count <= MAX_OWNERS, 'too many requested packages')
        wanted.add(stem(name))

    deadline = time.monotonic() + 120

    def dbg(op, ino, limit):
        # The only parameter in the debugfs command language is a parsed inode number.
        remaining = int(deadline - time.monotonic())
        need(remaining > 0, 'original inspection time limit')
        return run(['/usr/sbin/debugfs', '-R', f'{op} <{ino}>', str(part)], work, limit, seconds=min(10, remaining))

    directories = set()
    def listing(entry, parent):
        ino, mode, _ = entry
        need(ino not in directories and stat.S_ISDIR(mode), 'not a distinct original directory')
        perms, size, links = metadata(dbg('stat', ino, 65536), ino, b'directory')
        need((mode == stat.S_IFDIR or perms == stat.S_IMODE(mode)) and 0 < size <= MAX_DIR and links >= 2,
             'bad original directory metadata')
        directories.add(ino)
        def confirm():
            remaining = int(deadline - time.monotonic())
            need(remaining > 0, 'original inspection time limit')
            return run(['/usr/bin/python3','-IB',str(Path(slotcheck.__file__).resolve()),str(part),str(ino)],
                       work,32,seconds=min(10,remaining))
        return entries(dbg('ls -p', ino, MAX_DIR), ino, parent, confirm)

    def get(table, name):
        need(name in table, 'missing original dpkg entry')
        return table[name]

    entry, parent = (2, stat.S_IFDIR, None), 2
    for name in (b'var', b'lib', b'dpkg'):
        entry, parent = get(listing(entry, parent), name), entry[0]
    dpkg = listing(entry, parent)
    info = listing(get(dpkg, b'info'), entry[0])
    triggers = listing(get(dpkg, b'triggers'), entry[0])
    total, files, declaration_files = 0, set(), set()

    def checked(entry, limit, declaration=False):
        ino, mode, size = entry
        need(stat.S_ISREG(mode) and ino not in files and ino not in directories and ino not in declaration_files and
             size is not None and size <= limit, 'original control type, alias or limit')
        if declaration:
            need(len(declaration_files) < MAX_DECLARATIONS, 'original declaration count')
        else:
            need(len(files) < MAX_FILES, 'original file count')
        perms, length, links = metadata(dbg('stat', ino, 65536), ino, b'regular')
        need(links == 1 and perms == stat.S_IMODE(mode) and length == size, 'original control link or metadata mismatch')
        (declaration_files if declaration else files).add(ino)
        return ino, size

    def read(entry, limit, declaration=False):
        nonlocal total
        ino, size = checked(entry, limit, declaration)
        total += size
        need(total <= MAX_TOTAL, 'original control byte limit')
        data = dbg('cat', ino, size)
        need(len(data) == size, 'short original control read')
        return data

    registry = read(get(triggers, b'File'), M)
    unincorp = read(get(triggers, b'Unincorp'), M)
    owners = file_owners(registry)
    by_stem, by_base = {}, {}
    selected = set()
    for name, ent in info.items():
        prefix, dot, member = name.rpartition(b'.')
        member = member.decode('ascii', 'replace')
        if not dot or member not in INFO_MEMBERS:
            continue
        key = stem(prefix.decode('ascii', 'replace'))
        by_base.setdefault(key.split(':')[0], set()).add(key)
        members = by_stem.setdefault(key, {})
        members[member] = ent
    for name in wanted | owners:
        matches = {name} & by_stem.keys() if ':' in name else by_base.get(name, set())
        need(len(matches) <= 1 and (name not in owners or matches), 'missing trigger owner or ambiguous package stem')
        selected.update(matches)
    need(len(selected) <= MAX_OWNERS, 'too many original control owners')
    # Consume every line, including those after the first interest. Malformed
    # declarations never become silent negative matches.
    trigger_bodies = {}
    for key, members in sorted(by_stem.items()):
        if 'triggers' not in members:
            continue
        body = read(members['triggers'], 4*M, declaration=True)
        interested = False
        for action, _ in declarations(body):
            interested |= action.startswith('interest')
        if interested or key in selected:
            need(len(by_base[key.partition(':')[0]]) == 1, 'missing trigger owner or ambiguous package stem')
            selected.add(key)
            need(len(selected) <= MAX_OWNERS, 'too many original control owners')
            trigger_bodies[key] = body
    controls = {}
    for key in sorted(selected):
        members = by_stem[key]
        if members.keys() == {'list'}:
            checked(members['list'], 32*M)  # identity marker only; never cat the payload list
        controls[key] = {m: trigger_bodies[key] if m == 'triggers' else read(ent, 4*M)
                         for m, ent in sorted(members.items()) if m != 'list'}
    return controls, registry, unincorp
