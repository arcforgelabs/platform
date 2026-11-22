"""Authenticate the dated, pinned Canonical QCOW2 before parsing or using it as backing."""
import tempfile
import re
import resource
import struct
import subprocess
from pathlib import Path

from safeio import ENV, G, M, fetch, need, room

NAME = 'ubuntu-26.04-server-cloudimg-amd64.img'
BASE = 'https://cloud-images.ubuntu.com/releases/resolute/release-20261108/'
from keyrings import CLOUD, checked_bytes

IMAGE_SIGNER = 'D2EB44626FDDC30B513D5BB71A5D6C4C7DB87C81'


def run(cmd, work, limit, seconds=60):
    """Private files cap stdout, stderr and largest single child-created file."""
    cap = max(limit, 4096)
    room(work, 3*cap)
    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE, (cap, cap))
        resource.setrlimit(resource.RLIMIT_AS, (1536*M, 1536*M))
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryFile(dir=work) as err, tempfile.TemporaryFile(dir=work) as out:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=err, cwd=work,
                           env=dict(ENV, TMPDIR=str(work)), timeout=seconds, preexec_fn=limits)
        need(r.returncode == 0 and out.tell() <= limit and err.tell() <= M, f'{Path(cmd[0]).name} failed or exceeded cap')
        out.seek(0)
        return out.read()


def signed(work, ring, message, sig):
    need(ring == CLOUD and sig is not None, 'expected protected cloud ring and detached signature')
    checked_bytes(Path(ring), anchor=True)
    status = run(['/usr/bin/gpgv', '--homedir', str(work), '--keyring', ring,
                  '--status-fd', '1', str(sig), str(message)], work, M)
    signers = re.findall(rb'^\[GNUPG:\] VALIDSIG ([A-Fa-f0-9]+) ', status, re.M)
    need(signers == [IMAGE_SIGNER.encode()], 'unexpected cloud image signer')


def header(path):
    with path.open('rb') as f:
        h = f.read(104)
    need(len(h) == 104 and h[:4] == b'QFI\xfb', 'not QCOW2')
    version, backing, backinglen, cluster, size, enc = struct.unpack_from('>IQIIQI', h, 4)
    need(version in (2, 3) and not backing and not backinglen and not enc and 9 <= cluster <= 21
         and 0 < size <= 6*G and size % 512 == 0 and not int.from_bytes(h[60:64], 'big')
         and (version == 2 or int.from_bytes(h[72:80], 'big') == 0), 'unsupported QCOW2 features/size')
    return size


def authenticated(work, pin):
    hosts = {'cloud-images.ubuntu.com'}
    for name in ('SHA256SUMS', 'SHA256SUMS.gpg'):
        fetch(BASE+name, work/name, M, hosts)
    signed(work,CLOUD,work/'SHA256SUMS',work/'SHA256SUMS.gpg')
    rows = re.findall(rb'^([0-9a-f]{64}) [ *]'+re.escape(NAME.encode())+rb'$', (work/'SHA256SUMS').read_bytes(), re.M)
    need(rows == [pin.encode()], 'signed image digest disagrees')
    qcow = work/NAME
    fetch(BASE+NAME, qcow, 2*G, hosts, pin)
    qcow.chmod(0o400)
    return qcow
