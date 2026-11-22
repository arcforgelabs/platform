"""Reader-owned trust roots and signed evidence checks; no producer imports."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from pathlib import Path
import re
import stat
import subprocess

import apt_pkg

M = 1 << 20
HEX = r'[0-9a-f]{64}'
CLOUD = Path('/usr/share/keyrings/ubuntu-cloudimage-keyring.gpg')
ARCHIVE = Path('/usr/share/keyrings/ubuntu-archive-keyring.gpg')
IMAGE_NAME = 'ubuntu-26.04-server-cloudimg-amd64.img'
IMAGE_URL = 'https://cloud-images.ubuntu.com/releases/resolute/release-20261108/' + IMAGE_NAME
IMAGE_SIGNER = 'D2EB44626FDDC30B513D5BB71A5D6C4C7DB87C81'
STAMP = '20261109T000000Z'
AT = datetime(2026, 11, 9, tzinfo=timezone.utc)
BASE = f'https://snapshot.ubuntu.com/ubuntu/{STAMP}/'
POCKETS = {
    'resolute': '45f95ce276cdba3e41870516a130e03c58b8b7a79e9546b0efe9e526d255740c',
    'resolute-updates': 'f100a1a2f57a39b2f67a7f34219a462c474d4c275b456a94c2d5f1bccf077f25',
    'resolute-security': '7f66b756f1b4eb0dee5076fe9cd08c7502510da510a86fa25f888449a131f7fe',
}
COMPONENTS = ('main', 'universe')
ENV = {'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent', 'LC_ALL': 'C'}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def trusted_ring(path):
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022, 'untrusted distro keyring')
    return path


def verify_sig(home, ring, message, *, detached=None, signer=None):
    cmd = ['gpgv', '--homedir', str(home), '--keyring', str(ring)]
    args = ['--status-fd', '1', detached, message] if detached else ['--output', '-', message]
    out = subprocess.run(cmd + args, env=ENV, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, check=True, timeout=30).stdout
    if detached:
        need(re.findall(rb'^\[GNUPG:\] VALIDSIG (\w+) ', out, re.M) == [signer.encode()], 'wrong image signer')
    return out


def verify_image(home, ev, image_pin, ring, signer):
    sums = ev / 'SHA256SUMS'
    verify_sig(home, ring, sums, detached=ev / 'SHA256SUMS.gpg', signer=signer)
    rows = [line for line in sums.read_bytes().splitlines() if line[66:] == IMAGE_NAME.encode()]
    need(len(rows) == 1 and rows[0][:64] == image_pin.encode() and rows[0][64:66] in (b' *', b'  '),
         'image checksum absent, ambiguous or disagrees with source')


def index_fields(clear, pocket):
    row = apt_pkg.TagSection(clear)
    keys = [k.lower() for k in row.keys()]
    need(len(set(keys)) == len(keys) and row['Suite'] == pocket and row['Codename'] == 'resolute'
         and row['Origin'] == 'Ubuntu' and 'amd64' in row['Architectures'].split()
         and set(COMPONENTS) <= set(row['Components'].split()), 'wrong signed release')
    need(parsedate_to_datetime(row['Date']) <= AT and ('Valid-Until' not in row or
         AT <= parsedate_to_datetime(row['Valid-Until'])), 'release not valid for snapshot date')
    pins = {}
    for line in row['SHA256'].splitlines():
        if line.strip():
            sha, n, name = line.split()
            need(name not in pins and re.fullmatch(HEX, sha) and n.isascii() and n.isdecimal(), 'bad signed SHA256 table')
            pins[name] = (sha, int(n))
    return pins


def indices(home, ev, ring):
    """One expanded index at a time. APT subsequently consumes the same authenticated .xz files."""
    for pocket, release_hash in POCKETS.items():
        sig = ev / (pocket + '_InRelease')
        need(digest(sig) == release_hash, 'wrong dated snapshot InRelease')
        pins = index_fields(verify_sig(home, ring, sig), pocket)
        for comp in COMPONENTS:
            name = comp + '/binary-amd64/Packages'
            plain_hash, plain_size = pins[name]
            sha, size = pins[name + '.xz']
            xz = ev / (pocket + '_' + comp + '_Packages.xz')
            need(0 < size == xz.stat().st_size <= 64*M and digest(xz) == sha
                 and 0 < plain_size <= 384*M, 'signed Packages size/hash mismatch')
            origin = dict(pocket=pocket, component=comp, index=BASE + 'dists/' + pocket + '/' + name + '.xz',
                          index_sha256=sha, index_size=size, expanded_sha256=plain_hash, expanded_size=plain_size,
                          inrelease_sha256=release_hash)
            plain = home / 'Packages'
            # Authenticate compressed bytes before invoking xz. Limit even a validly signed expansion.
            import resource
            def cap():
                resource.setrlimit(resource.RLIMIT_FSIZE, (plain_size, plain_size))
            with plain.open('xb') as out:
                subprocess.run(['xz', '-dc', '--memlimit-decompress=256MiB', xz], stdout=out, env=ENV,
                               stderr=subprocess.DEVNULL, check=True, timeout=120, preexec_fn=cap)
            need(plain.stat().st_size == plain_size and digest(plain) == plain_hash, 'expanded Packages mismatch')
            yield xz, plain, origin
            plain.unlink()
