"""Single-writer staging I/O. No automatic installs, ambient proxies or credentials."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

M = 1 << 20
G = 1 << 30
CHUNK = M
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': '/nonexistent'}


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def free(path):
    return shutil.disk_usage(path).free


def scratch_admit(host, scratch):
    # The runner has reserved this disposable local file before any download.
    need(host.is_dir() and free(host) >= 2*G, 'insufficient host reserve')
    need(scratch == host/'stage-1634/fs' and scratch.is_mount() and
         scratch.stat().st_dev != host.stat().st_dev and
         subprocess.check_output(['findmnt','-n','-o','FSTYPE','-M',str(scratch)],env=ENV).strip()==b'ext4',
         'need dedicated scratch filesystem')
    fs=os.statvfs(scratch)
    need(0 < fs.f_blocks * fs.f_frsize <= 8*G and free(scratch)>2*G, 'scratch capacity/reserve')


def room(path, n):
    # Keep extra rounding/metadata headroom. No unrelated cleanup on refusal.
    need(n >= 0 and free(path) >= n + 2*G + M, 'would breach 2 GiB free floor')


def copy_checked(src, dst, maximum, expected=None, size=None):
    total, h = 0, hashlib.sha256()
    need(size is None or 0 < size <= maximum, 'size outside bound')
    room(dst.parent, size or 0)
    with dst.open('xb') as f:
        while data := src.read(min(CHUNK, (size or maximum) - total + 1)):
            total += len(data)
            need(total <= (size or maximum), 'input exceeds bound')
            room(dst.parent, len(data))
            f.write(data)
            h.update(data)
    digest = h.hexdigest()
    need(total > 0 and (size is None or total == size) and (expected is None or digest == expected),
         'empty, truncated or wrong SHA-256')
    return digest


def small(dst, obj):
    data = json.dumps(obj, sort_keys=True, indent=2).encode() + b'\n'
    return copy_checked(io.BytesIO(data), dst, 4*M)


def safe_url(url, hosts):
    u = urlsplit(url)
    need(u.scheme == 'https' and u.netloc in hosts and not u.fragment and u.path.startswith('/'),
         'unapproved transfer origin')
    return url


class Redirect(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, safe_url(newurl, self.hosts))


def fetch(url, dst, maximum, hosts, expected=None, size=None):
    opener = build_opener(ProxyHandler({}), Redirect(hosts))
    with opener.open(safe_url(url, hosts), timeout=30) as r:
        need(r.status == 200, 'unexpected download response')
        length = r.headers.get('Content-Length')
        if length is not None:
            need(length.isascii() and length.isdigit() and (size is None or int(length) == size), 'unexpected length')
            size = int(length)
        return copy_checked(r, dst, maximum, expected, size)


def digest(path):
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, 'non-private regular file')
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def seal(payload, allow):
    """No wildcard transfer: exact privately constructed names AND expected hashes."""
    need(0 < len(allow) <= 1024 and not payload.is_symlink(), 'payload root/count')
    dirs = {str(p) for name in allow for p in Path(name).parents if p != Path('.')}
    seen, total = set(), 0
    for p in payload.rglob('*'):
        name = str(p.relative_to(payload))
        if stat.S_ISDIR(p.lstat().st_mode):
            need(name in dirs, 'unlisted directory')
            continue
        need(name in allow and digest(p) == allow[name], 'unexpected or changed payload')
        seen.add(name)
        total += p.stat().st_size
    # Reserve 4 MiB for a future single no-compression ZIP's framing. Any
    # activation must also measure the final transport representation itself.
    need(seen == allow.keys() and 0 < total <= 2*G - 4*M, 'artifact inventory or size')
    return total
