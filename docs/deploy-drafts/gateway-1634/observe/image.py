"""Authenticate immutable QCOW2; inspect the clean root partition with user-space tools."""
import tempfile
import zlib
import json
import re
import resource
import struct
import subprocess
from pathlib import Path

from safeio import ENV, G, M, digest, fetch, need, room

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


def geometry(table, size):
    need(table['label'] == 'gpt' and table['unit'] == 'sectors' and table['sectorsize'] == 512, 'not supported GPT')
    first, last = table['firstlba'], table['lastlba']
    need(1 < first <= last < size//512-1, 'bad usable range')
    ranges, roots = [], []
    for p in table['partitions']:
        start, count = p['start'], p['size']
        need(type(start) is int and type(count) is int and 0 < count and
             first <= start < start+count <= last+1 and not any(start < b and a < start+count for a,b in ranges),
             'invalid partition range')
        ranges.append((start, start+count))
        if p['type'].lower() in ('0fc63daf-8483-4772-8e79-3d69d8477de4', '4f68bce3-e8cd-4db1-96e7-fbcaf984b709'):
            roots.append((start,count))
    need(len(roots) == 1, 'ambiguous Linux partition')
    return roots[0]


def extract(work, qcow, pin):
    need(digest(qcow) == pin, 'image pin mismatch before parser')
    size = header(qcow)
    raw = work/'disk.raw'
    # qemu-img writes only this private file. Suppress child logs rather than
    # reserving three full-size streams. Explicit format, never open a device.
    room(work, size)
    def limits():
        for key, val in ((resource.RLIMIT_FSIZE, size), (resource.RLIMIT_AS, 1536*M), (resource.RLIMIT_CORE, 0)):
            resource.setrlimit(key, (val, val))
    subprocess.run(['qemu-img', 'convert', '-f', 'qcow2', '-O', 'raw', str(qcow), str(raw)],
                   env=dict(ENV, TMPDIR=str(work)), cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   stdin=subprocess.DEVNULL, check=True, timeout=240, preexec_fn=limits)
    need(raw.stat().st_size == size, 'wrong converted length')
    return root_partition(work, raw)


def gpt(raw, size):
    last = size//512-1
    def read(f, lba, count):
        need(0 <= lba*512 <= size-count, 'out of bounds GPT')
        f.seek(lba*512)
        return f.read(count)
    def table(f, current, other):
        h = bytearray(read(f,current,512))
        need(h[:8]==b'EFI PART' and struct.unpack_from('<II',h,8)==(65536,92), 'unknown GPT')
        expected = struct.unpack_from('<I',h,16)[0]
        h[16:20]=b'\0'*4
        need(zlib.crc32(h[:92])==expected and struct.unpack_from('<QQ',h,24)==(current,other), 'bad GPT header')
        lba,count,width,crc = struct.unpack_from('<QIII',h,72)
        need(0<count<=256 and width==128,'unsupported GPT entries')
        entries = read(f,lba,count*width)
        need(zlib.crc32(entries)==crc, 'bad GPT partition table')
        first,end = struct.unpack_from('<QQ',h,40)
        sectors=(len(entries)+511)//512
        need(1 < first <= end < last and ((1 < lba and lba+sectors <= first) if current==1
             else (end < lba and lba+sectors <= last)), 'GPT metadata overlaps usable range')
        return h[40:72],entries
    with raw.open('rb') as f:
        need(table(f,1,last)==table(f,last,1), 'disagreeing GPT copies')


def root_partition(work, raw):
    size = raw.stat().st_size
    gpt(raw,size)
    tree = json.loads(run(['/usr/sbin/sfdisk','--json', str(raw)], work, M))
    start, sectors = geometry(tree['partitiontable'], size)
    with raw.open('rb') as f:
        f.seek(start*512 + 1024)
        sb = f.read(1024)
    need(sectors*512 >= 2048 and sb[56:58] == b'\x53\xef' and sb[58:60] == b'\x01\x00'
         and not int.from_bytes(sb[96:100],'little') & 4 and sb[120:136].rstrip(b'\0') == b'cloudimg-rootfs',
         'not clean Canonical ext root')
    # debugfs has no partition-offset option. Make only this private, sparse,
    # regular-file slice, checking the floor before each nonzero write.
    part = work/'root.ext4'
    with raw.open('rb') as src, part.open('xb') as dest:
        src.seek(start*512)
        left = sectors*512
        while left:
            data = src.read(min(left,M))
            need(data, 'short partition read')
            if data.count(0) != len(data):
                room(work,len(data))
                dest.write(data)
            else:
                dest.seek(len(data),1)
            left -= len(data)
        dest.truncate()
    raw.unlink()
    part.chmod(0o400)
    return part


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
