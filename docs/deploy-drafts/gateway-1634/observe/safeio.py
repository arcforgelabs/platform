"""Single-writer staging I/O. No automatic installs, ambient proxies or credentials."""
import hashlib
import shutil
import stat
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
