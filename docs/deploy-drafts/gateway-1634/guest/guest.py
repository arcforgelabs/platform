"""Guest-only initializer. Do not execute Platform tools or read credentials."""
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import socket
import stat
import subprocess

SERIAL = 'fixture-1634-no-network'
PASS = 'FIXTURE_1634_BASELINE_OK'
TIMERS = ['platform-secret-register', 'platform-box-users-sync']


def require(condition, message):
    if not condition:
        raise ValueError(message)


def install(root, model):
    # root is a fresh disposable FS. Don't merge with an existing gateway, even in a VM.
    for name in [*model['dirs'], *model['files'], *model['links'], *model['absent']]:
        p = root / name.lstrip('/')
        require(p.parent.resolve() == p.parent, f'parent link: {name}')
        if name in model['dirs']:
            require(not os.path.lexists(p) or (p.is_dir() and not p.is_symlink()), name)
        else:
            require(not os.path.lexists(p), f'already exists: {name}')
    for name in model['dirs']:
        p = root / name.lstrip('/')
        p.mkdir(parents=True, exist_ok=True)
        os.chown(p, os.getuid(), os.getgid())
        p.chmod(0o755)
    for name, (mode, digest) in model['files'].items():
        p = root / name.lstrip('/')
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open('xb') as f:
            f.write(base64.b64decode(model['data'][digest], validate=True))
        p.chmod(mode)
    for name, target in model['links'].items():
        (root / name.lstrip('/')).symlink_to(target)


def verify(root, model, owner=(0, 0)):
    for name in [*model['dirs'], *model['files'], *model['links']]:
        p = root / name.lstrip('/')
        require(p.parent.resolve() == p.parent, name)
        s = p.lstat()
        require((s.st_uid, s.st_gid) == owner, f'owner: {name}')
        if name in model['links']:
            require(stat.S_ISLNK(s.st_mode) and os.readlink(p) == model['links'][name], name)
        elif name in model['dirs']:
            require(s.st_mode == stat.S_IFDIR | 0o755, name)
        else:
            mode, digest = model['files'][name]
            require(s.st_mode == stat.S_IFREG | mode and hashlib.sha256(p.read_bytes()).hexdigest() == digest, name)
    shelf = root / model['shelf'].lstrip('/')
    listed = {n for n in [*model['files'], *model['dirs']] if n.startswith(model['shelf'] + '/')}
    require({'/' + str(p.relative_to(root)) for p in shelf.rglob('*')} == listed, 'unexpected shelf content')
    for name in model['absent']:
        require(not os.path.lexists(root / name.lstrip('/')), f'expected absent: {name}')


def main():
    require(os.getuid() == 0 and platform.machine() == 'x86_64' and
            platform.freedesktop_os_release()['ID'] == 'ubuntu' and
            platform.freedesktop_os_release()['VERSION_ID'] == '26.04' and
            socket.gethostname() == 'rehearsal-1634' and
            Path('/sys/class/dmi/id/product_serial').read_text().strip() == SERIAL and
            Path('/proc/1/comm').read_text().strip() == 'systemd' and
            os.listdir('/sys/class/net') == ['lo'], 'not the isolated rehearsal guest')
    require('arc-operator' not in [u.pw_name for u in pwd.getpwall()], 'unexpected operator')
    require(not list(Path('/etc/ssh').glob('ssh_host_*_key')), 'unexpected SSH host key')
    model = json.loads(Path('/run/rehearsal/baseline.json').read_text())
    install(Path('/'), model)
    verify(Path('/'), model)
    # Timers have real systemd state. Their services can never satisfy this extra condition.
    for name in TIMERS:
        d = Path('/etc/systemd/system') / (name + '.service.d')
        d.mkdir()
        (d / 'fixture.conf').write_text('[Unit]\nConditionPathExists=/dev/null/never\n')
    # Only the existence is significant to secret-register.yml. No real metrics.
    metrics = Path('/var/lib/arcforge/metrics/secret_register.prom')
    metrics.parent.mkdir(parents=True)
    metrics.write_text('# Synthetic fixture only\n')
    subprocess.run(['systemctl', 'daemon-reload'], check=True)
    for name in TIMERS:
        timer = name + '.timer'
        subprocess.run(['systemctl', 'enable', '--now', timer], check=True)
        for state in ['is-active', 'is-enabled']:
            subprocess.run(['systemctl', state, '--quiet', timer], check=True)
    # Keep the console protocol small; no log, rendered policy or source payload exports.
    Path('/dev/ttyS0').write_text('\n' + PASS + '\n')


if __name__ == '__main__':
    main()
