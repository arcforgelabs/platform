"""Executed inside the exact hosted OCI policy BEFORE a parser touches input bytes."""
import os
from pathlib import Path
import shutil
import socket
import subprocess

import apt_pkg
import yaml


def require(ok, reason):
    if not ok:
        raise RuntimeError('sandbox preflight: ' + reason)


if __name__ == '__main__':
    status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    require(os.getuid() > 0 and os.getgid() > 0 and not os.getgroups(), 'unexpected identity')
    require(all(int(status[key], 16) == 0 for key in ('CapEff', 'CapPrm', 'CapBnd', 'CapAmb', 'CapInh')) and
            int(status['NoNewPrivs']) == 1 and int(status['Seccomp']) == 2, 'privilege controls')
    for name in ('/', '/src', '/input', '/run/gateway-1634-keyrings'):
        require(os.statvfs(name).f_flag & os.ST_RDONLY, 'writable ' + name)
    require(not any(Path(p).exists() for p in ('/proc/partitions', '/sys/class', '/run/docker.sock', '/etc/resolv.conf')),
            'host resources visible')
    require(set(os.listdir('/run')) == {'gateway-1634-keyrings'}, 'runtime services visible')
    require(set(os.environ) <= {'HOME', 'LC_ALL', 'PATH', 'TMPDIR', 'LC_CTYPE'}, 'extra environment')
    for family in (socket.AF_INET, socket.AF_UNIX, socket.AF_NETLINK):
        try:
            sock = socket.socket(family, socket.SOCK_DGRAM)
        except PermissionError:
            continue
        sock.close()
        raise RuntimeError('socket creation not blocked')
    with open('/work/.probe', 'xb') as stream:
        stream.write(b'ok')
    os.unlink('/work/.probe')
    apt_pkg.init_system()
    for tool in ('git', 'apt-get', 'dpkg-deb', 'tar', 'rm', 'xz', 'gpgv', 'qemu-img', '/usr/sbin/sfdisk'):
        require(shutil.which(tool), tool)
        subprocess.run([tool, '--version'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    subprocess.run(['git', '-C', '/src', 'cat-file', '-e', '8eb82f0fc924db040ef45c303c9ad2c05cb044ca:versions.yaml'],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    subprocess.run(['/usr/sbin/debugfs', '-V'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
