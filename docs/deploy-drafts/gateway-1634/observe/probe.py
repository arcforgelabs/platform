"""Only this observer is added to the pinned seed. No reads of guest file payloads."""
import os
from pathlib import Path
import socket
import stat
import sys

UNITS = ('backup-runner', 'batch-status', 'batch', 'billing-watch', 'box-users-sync',
         'clawrouter-meter', 'order-runner@', 'secret-register')
REVS = ('aba85749b4943efe44e22c89d4331be5f578fefd', '8eb82f0fc924db040ef45c303c9ad2c05cb044ca')
PATHS = sorted(['/','/etc','/etc/cloud','/etc/cloud/cloud.cfg.d','/etc/ssh','/etc/ssh/sshd_config.d',
                '/etc/sudoers.d','/etc/systemd','/etc/systemd/system','/etc/tmpfiles.d','/home','/opt','/root',
                '/run','/usr','/usr/local','/usr/local/bin','/usr/local/libexec','/var','/var/lib',
                '/etc/arcforge','/etc/arcforge/secrets','/home/fixture-alpha','/home/fixture-beta',
                '/run/platform-operator-jobs','/run/rehearsal','/run/rehearsal/src',
                *('/etc/systemd/system/platform-'+u+'.service.d' for u in UNITS),
                *('/run/rehearsal/src/'+r+s for r in REVS for s in ('','/secrets','/secrets/tofu-state'))])
PREFIX = 'PARENT1634/1'


def need(ok):
    if not ok:
        raise ValueError('parent observation refused')


def mount_check(text):
    # Each observed name has only the expected covering mounts, no bind or stacked mounts.
    for path in PATHS:
        covers = []
        for line in text.splitlines():
            left, right = line.split(' - ')
            root, mount = left.split()[3:5]
            if path == mount or path.startswith(mount.rstrip('/')+'/'):
                covers.append((mount, root, right.split()[0]))
        expected = [('/', '/', 'ext4')]
        if path == '/run' or path.startswith('/run/'):
            expected.append(('/run', '/', 'tmpfs'))
        need(sorted(covers) == expected)


def inode(root, path):
    # Refuse non-directory or symlink ancestors without following them. Only ENOENT is absence.
    fd = os.open(root, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parts = Path(path).parts[1:]
        for component in parts[:-1]:
            new = os.open(component, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = new
        s = os.stat(parts[-1], follow_symlinks=False, dir_fd=fd) if parts else os.fstat(fd)
        need(stat.S_ISDIR(s.st_mode))  # Unexpected type is a refusal, not a directory claim.
        return ('dir', s.st_uid, s.st_gid, format(stat.S_IMODE(s.st_mode), '04o'))
    except FileNotFoundError:
        return ('absent',)
    finally:
        os.close(fd)


def main(phase):
    need(phase in ('pre', 'post') and os.getuid() == 0 and socket.gethostname() == 'rehearsal-1634'
         and Path('/sys/class/dmi/id/product_serial').read_text().strip() == 'fixture-1634-no-network'
         and os.listdir('/sys/class/net') == ['lo'])
    with Path('/proc/self/mountinfo').open() as f:
        text = f.read(262145)
    need(len(text) <= 262144)
    mount_check(text)
    rows = [' '.join(map(str, (PREFIX, phase, i, *inode('/', p)))) for i, p in enumerate(PATHS)]
    with Path('/dev/ttyS0').open('w') as out:
        out.write('\n' + '\n'.join(rows) + '\n')


if __name__ == '__main__':
    main(*sys.argv[1:])
