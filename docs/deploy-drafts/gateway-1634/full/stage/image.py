"""Authenticate immutable QCOW2; read exactly one regular file with user-space tools."""
from contextlib import contextmanager, nullcontext
import os
import stat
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
from keyrings import ARCHIVE, CLOUD, checked_bytes
# UEC Image Automatic Signing Key; verified against the distro cloud keyring.
IMAGE_SIGNER = 'D2EB44626FDDC30B513D5BB71A5D6C4C7DB87C81'
QEMU_IMG = '/usr/bin/qemu-img'


def qemu_img():
    # No ambient PATH or guest-derived tools. The runner provisions the one
    # private fallback from its signed host distro before any guest data arrives.
    native = Path(QEMU_IMG)
    if native.is_file() and os.access(native, os.X_OK):
        return str(native)
    root = Path(os.environ.get('RUNNER_TEMP', ''))
    need(root.is_absolute(), 'missing runner qemu-img')
    tool = root/'stage-1634/fs/host-tools/bin/qemu-img'
    need(tool.is_file() and os.access(tool, os.X_OK), 'missing runner qemu-img')
    return str(tool)


def run(cmd, work, limit, dest=None, seconds=60, env=None):
    """Private files cap stdout, stderr and largest single child-created file."""
    cap = max(limit, 4096)
    room(work, 3*cap)
    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE, (cap, cap))
        resource.setrlimit(resource.RLIMIT_AS, (1536*M, 1536*M))
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryFile(dir=work) as err, (dest.open('xb') if dest else tempfile.TemporaryFile(dir=work)) as out:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=err, cwd=work,
                           env=dict(ENV, TMPDIR=str(work), **(env or {})), timeout=seconds, preexec_fn=limits)
        need(r.returncode == 0 and out.tell() <= limit and err.tell() <= M, f'{Path(cmd[0]).name} failed or exceeded cap')
        if cmd[0] == '/usr/sbin/debugfs':
            err.seek(0)
            need(re.fullmatch(rb'debugfs [0-9.]+ \([^\n]+\)\n', err.read()), 'debugfs diagnostics')
        if not dest:
            out.seek(0)
            return out.read()


def signed(work, ring, message, sig=None):
    need(ring in (CLOUD, ARCHIVE), 'unexpected keyring path')
    checked_bytes(Path(ring), anchor=True)
    # No fallback keys, home, keyserver or online trust bootstrap. gpgv emits
    # the authenticated cleartext for an InRelease, not an ad-hoc armor strip.
    cmd = ['gpgv', '--homedir', str(work), '--keyring', ring]
    if ring == CLOUD:
        need(sig is not None, 'cloud signature must be detached')
        status = run([*cmd, '--status-fd', '1', str(sig), str(message)], work, M)
        signers = re.findall(rb'^\[GNUPG:\] VALIDSIG ([A-Fa-f0-9]+) ', status, re.M)
        need(signers == [IMAGE_SIGNER.encode()], 'unexpected cloud image signer')
        return
    return run([*cmd, *([str(sig), str(message)] if sig else ['--output', '-', str(message)])], work, 4*M)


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
    return roots


@contextmanager
def converted_raw(work, qcow, pin, mark=lambda _: None, *, converter=None, stage=nullcontext):
    """Expose one bounded read-only raw file only for the authenticated input's lifetime."""
    with stage('image-pin'):
        need(digest(qcow) == pin, 'image pin mismatch before parser')
    with stage('qcow-header'):
        size = header(qcow)
    # qemu-img writes only this private file. Suppress child logs rather than
    # reserving three full-size streams. Explicit format, never open a device.
    with stage('raw-reserve'):
        mark('raw-reserve')
        room(work, size)
    def limits():
        for key, val in ((resource.RLIMIT_FSIZE, size), (resource.RLIMIT_AS, 1536*M), (resource.RLIMIT_CORE, 0)):
            resource.setrlimit(key, (val, val))
    # Sparse conversion is an optimization, not a capacity assumption: even a
    # fully allocated raw must fit beside the QCOW (3.5 GiB + ~822 MiB for the
    # approved image). There is never a second full-size partition copy.
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        raw = Path(tmp)/'disk.raw'
        with stage('qemu-convert'):
            mark('qemu-convert')
            subprocess.run([converter or qemu_img(), 'convert', '-f', 'qcow2', '-O', 'raw', '-S', '4096', str(qcow), str(raw)],
                           env=dict(ENV, TMPDIR=str(work)), cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           stdin=subprocess.DEVNULL, check=True, timeout=240, preexec_fn=limits)
        with stage('raw-output'):
            st = raw.lstat()
            need(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size == size, 'wrong converted raw')
            raw.chmod(0o400)
        yield raw


def extract(work, qcow, pin, dst, mark=lambda _: None):
    with converted_raw(work, qcow, pin, mark) as raw:
        return dict(raw_status(work, raw, dst, mark), raw_allocated_bytes=raw.stat().st_blocks*512)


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


def root_partition(raw, candidates):
    roots = []
    with raw.open('rb') as f:
        for start, sectors in candidates:
            if sectors < 4:
                continue
            f.seek(start*512 + 1024)
            sb = f.read(1024)
            if sb[56:58] != b'\x53\xef' or sb[120:136].rstrip(b'\0') != b'cloudimg-rootfs':
                continue  # A separate Linux /boot partition is normal.
            incompat = int.from_bytes(sb[96:100], 'little')
            need(sb[58:60] == b'\x01\x00' and not incompat & 4, 'unclean Canonical root')
            log_block_size = int.from_bytes(sb[24:28], 'little')
            blocks = int.from_bytes(sb[4:8], 'little')
            if incompat & 0x80:  # EXT4_FEATURE_INCOMPAT_64BIT
                blocks += int.from_bytes(sb[336:340], 'little') << 32
            need(log_block_size <= 6 and 2048 <= blocks*(1024 << log_block_size) <= sectors*512,
                 'ext filesystem extends beyond partition')
            roots.append((start, sectors))
    need(len(roots) == 1, 'missing or ambiguous Canonical ext root')
    return roots[0]


def raw_status(work, raw, dst, mark=lambda _: None):
    mark('gpt')
    size = raw.stat().st_size
    gpt(raw,size)
    mark('partition')
    tree = json.loads(run(['/usr/sbin/sfdisk','--json', str(raw)], work, M))
    start, sectors = root_partition(raw, geometry(tree['partitiontable'], size))
    # libext2fs's unix_io manager accepts a byte offset on a regular file.
    # No partition copy, loop device, guest boot, mount, write or replay.
    need('?' not in str(raw), 'ambiguous ext2fs filename')
    part = f'{raw}?offset={start*512}'
    dbg = ['/usr/sbin/debugfs','-R']  # read-only without -w
    mark('debugfs-stat')
    info = run([*dbg,'stat /var/lib/dpkg/status',str(part)],work,M).decode()
    ids = re.findall(r'^Inode: ([1-9][0-9]*)\s+Type: regular\s',info,re.M)
    lens = re.findall(r'^User: .*\bSize: (\d+)$', info,re.M)
    need(len(ids)==len(lens)==1 and 0 < int(lens[0]) <= 32*M, 'ambiguous, nonregular or oversized status')
    ino=ids[0]
    mark('debugfs-read')
    run([*dbg,'cat <'+ino+'>',str(part)],work,int(lens[0]),dst)
    need(dst.stat().st_size==int(lens[0]) and b'Status: install ok installed\n' in dst.read_bytes(),'invalid status bytes')
    return dict(partition_start=start, partition_sectors=sectors, inode=ino, virtual_bytes=size)


def authenticated_qcow(work, evidence, pin, *, stage=nullcontext):
    hosts = {'cloud-images.ubuntu.com'}
    for name, code in (('SHA256SUMS', 'sums-fetch'), ('SHA256SUMS.gpg', 'signature-fetch')):
        with stage(code):
            fetch(BASE+name, evidence/name, M, hosts)
    with stage('sums-signature'):
        signed(work,CLOUD,evidence/'SHA256SUMS',evidence/'SHA256SUMS.gpg')
    with stage('sums-pin'):
        rows = re.findall(rb'^([0-9a-f]{64}) [ *]'+re.escape(NAME.encode())+rb'$', (evidence/'SHA256SUMS').read_bytes(), re.M)
        need(rows == [pin.encode()], 'signed image digest disagrees')
    qcow = work/NAME
    with stage('image-fetch'):
        fetch(BASE+NAME, qcow, 2*G, hosts, pin)
    return qcow


def image_status(work, evidence, dst, pin):
    qcow = authenticated_qcow(work, evidence, pin)
    proof = extract(work, qcow, pin, dst)
    qcow.unlink()
    return dict(proof, url=BASE+NAME, sha256=pin, status_sha256=digest(dst), signer=IMAGE_SIGNER, keyring_sha256=digest(Path(CLOUD)))
