"""Guest-local interlock, not attestation or permission to launch a rehearsal.

Identity and virtio disk layout: guest/{guest,prepare,boot_tcg}.py at
b64268c43544f711e35c4dc3ef69820e70564f24. The reviewed seed adapter must
independently establish image/launcher, source, inventory and credential
provenance. A privileged guest or host can forge these observations.
"""
import ipaddress
import os
from pathlib import Path
import platform
import re
import socket
import stat


class AdmissionError(ValueError):
    """Refusal; messages contain no raw config, mount records or secrets."""


def _need(ok, message):
    if not ok:
        raise AdmissionError(message)


def _text(path):
    return Path(path).read_text(encoding='utf-8')


# Allow known guest-local pseudo mounts only at their usual locations. An
# unreviewed layout is a refusal, never grounds to repair or unmount anything.
_PSEUDO = {
    'devtmpfs': {'/dev'}, 'devpts': {'/dev/pts'}, 'mqueue': {'/dev/mqueue'},
    'hugetlbfs': {'/dev/hugepages'}, 'sysfs': {'/sys'}, 'proc': {'/proc'},
    'cgroup2': {'/sys/fs/cgroup'}, 'securityfs': {'/sys/kernel/security'},
    'bpf': {'/sys/fs/bpf'}, 'tracefs': {'/sys/kernel/tracing', '/sys/kernel/debug/tracing'},
    'debugfs': {'/sys/kernel/debug'}, 'fusectl': {'/sys/fs/fuse/connections'},
    'efivarfs': {'/sys/firmware/efi/efivars'}, 'pstore': {'/sys/fs/pstore'},
    'configfs': {'/sys/kernel/config'}, 'binfmt_misc': {'/proc/sys/fs/binfmt_misc'},
    'autofs': {'/proc/sys/fs/binfmt_misc'},
    'tmpfs': {'/tmp', '/run', '/run/lock', '/dev/shm', '/sys/fs/cgroup'},
}
_DISK = {'/': 'ext4', '/boot': 'ext4', '/boot/efi': 'vfat'}
# Expected values from signed-image run 45022939620, not a running-guest receipt.
# See mount-bindings.md. Never learn policy from this boot, env, seed or arguments.
_IMAGE_PARTITIONS = {
    '/': (1, 2324480, 5015519, '753a70b4-f1bf-4958-abe7-8c432bdbff97'),
    '/boot': (13, 2048, 2095105, '3d8c7392-1242-4faf-8bb2-222b427f031e'),
    '/boot/efi': (15, 2107392, 217088, 'e3caa497-9b17-4673-9ff6-c854f57c899d'),
}
_IMAGE_SECTORS = '7340032'


def _partition(target, device):
    _need(set(_IMAGE_PARTITIONS) == set(_DISK), 'unreviewed image partition contract')
    _need(re.fullmatch(r'(?:0|[1-9][0-9]{0,8}):(?:0|[1-9][0-9]{0,8})', device), 'invalid mount device')
    slot, start, size, partuuid = _IMAGE_PARTITIONS[target]
    dev = tuple(map(int, device.split(':')))
    mount = os.stat(target)
    _need(stat.S_ISDIR(mount.st_mode) and
          (os.major(mount.st_dev), os.minor(mount.st_dev)) == dev, 'mount device changed')
    link = Path('/sys/dev/block') / device
    node = link.resolve(strict=True)
    _need(os.path.samefile(node.parent, '/sys/block/vda') and
          _text(node/'dev').strip() == device and _text(node/'partition').strip() == str(slot) and
          _text(node/'start').strip() == str(start) and _text(node/'size').strip() == str(size),
          'unexpected mount partition')
    # Independent userspace GPT identity and block special node. No opening the block device.
    st = (Path('/dev/disk/by-partuuid') / partuuid).stat()
    _need(stat.S_ISBLK(st.st_mode) and (os.major(st.st_rdev), os.minor(st.st_rdev)) ==
          dev, 'unexpected partition identity')


def _mounts(records):
    disks = set()
    for line in records.splitlines():
        before, sep, after = line.partition(' - ')
        fields, fs = before.split(), after.split()
        _need(sep and len(fields) >= 6 and len(fs) == 3, 'invalid mount record')
        device, root, target = fields[2:5]
        kind = fs[0]
        _need(root == '/', 'subtree mount')
        if target in _DISK:
            _need(target not in disks and kind == _DISK[target], 'unexpected disk mount')
            _partition(target, device)
            disks.add(target)
        elif kind == 'tmpfs' and re.fullmatch(r'/run/(?:user/[0-9]+|credentials/[^/]+)', target):
            continue
        else:
            _need(target in _PSEUDO.get(kind, ()), 'unexpected mount')
    _need(disks == set(_DISK), 'missing required disk mount')


def _resolver(nss, resolv):
    # The offline full-role seed must narrow NSS to local hosts. Do not send
    # even a negative probe to an external name or contact a resolver.
    entries = [line.partition('#')[0].strip() for line in nss.splitlines()]
    _need([line.split(':', 1)[1].split() for line in entries
           if line.partition(':')[0].strip().lower() == 'hosts' and ':' in line] == [['files']],
          'nonlocal NSS hosts policy')
    for line in resolv.splitlines():
        words = re.split('[#;]', line, maxsplit=1)[0].split()
        if not words:
            continue
        if words[0] == 'nameserver' and len(words) == 2:
            _need(ipaddress.ip_address(words[1]).is_loopback, 'external resolver')
        elif words == ['search', '.'] or words[0] == 'options' and set(words[1:]) <= {'edns0', 'trust-ad'}:
            continue
        else:
            raise AdmissionError('unexpected resolver configuration')


def _check_guest_disks():
    _need(os.getuid() == os.geteuid() == 0 and platform.system() == 'Linux' and
          platform.machine() == 'x86_64' and socket.gethostname() == 'rehearsal-1634',
          'not the rehearsal guest')
    release = platform.freedesktop_os_release()
    _need((release.get('ID'), release.get('VERSION_ID')) == ('ubuntu', '26.04') and
          _text('/sys/class/dmi/id/product_serial').strip() == 'fixture-1634-no-network' and
          _text('/proc/1/comm').strip() == 'systemd', 'wrong guest identity')
    for ns in ('mnt', 'net', 'pid', 'user', 'uts'):
        _need(os.path.samefile(f'/proc/self/ns/{ns}', f'/proc/1/ns/{ns}'), 'private namespace')
    _need(os.path.samefile('/', '/proc/1/root'), 'private root')
    _need(os.listdir('/sys/class/net') == ['lo'] and _text('/sys/class/net/lo/type').strip() == '772',
          'unexpected network interface')
    virtio = os.listdir('/sys/bus/virtio/devices')
    _need(len(virtio) == 2 and all(_text(f'/sys/bus/virtio/devices/{dev}/device').strip() == '0x0002'
                                   for dev in virtio), 'unexpected virtio device')
    # Exclude even unmounted extra disks; inert kernel loop slots are normal.
    blocks = set(os.listdir('/sys/block'))
    _need({'vda', 'vdb'} <= blocks and all(re.fullmatch(r'loop[0-9]+', block) and
          _text(f'/sys/block/{block}/size').strip() == '0' for block in blocks - {'vda', 'vdb'}),
          'unexpected block device')
    _need(_text('/sys/block/vda/ro').strip() == '0' and _text('/sys/block/vdb/ro').strip() == '1' and
          os.path.samefile('/dev/disk/by-label/cidata', '/dev/vdb'), 'unexpected seed device')
    _need(_text('/sys/block/vda/size').strip() == _IMAGE_SECTORS and
          _text('/sys/block/vda/queue/logical_block_size').strip() == '512', 'unexpected disk geometry')
    mounts = _text('/proc/self/mountinfo')
    _mounts(mounts)
    _need(_text('/proc/self/mountinfo') == mounts, 'mount table changed')


def _check():
    _check_guest_disks()
    _resolver(_text('/etc/nsswitch.conf'), _text('/etc/resolv.conf'))


def require_guest() -> None:
    """Read fixed guest-local evidence now or raise AdmissionError. No overrides, network probes or repairs."""
    try:
        _check()
    except AdmissionError:
        raise
    except (OSError, ValueError):
        # Do not leak file contents (including malformed nameserver values).
        raise AdmissionError('guest evidence unavailable or invalid') from None
