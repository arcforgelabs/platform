#!/usr/bin/env python3
"""One offline, non-root smoke boot on an approved KVM runner; no fallback."""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import time

from guest import PASS, SERIAL
from prepare import seed

IMAGE_SHA = '7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9'
FIRMWARE = Path('/usr/share/OVMF')
BOOT_LIMIT = 300


def qemu_args():
    return ['/usr/bin/qemu-system-x86_64', '-no-user-config', '-nodefaults', '-machine', 'q35,accel=kvm',
            '-cpu', 'host', '-m', '2048', '-smp', '2', '-nic', 'none', '-display', 'none', '-monitor', 'none',
            '-serial', 'file:serial.log', '-no-reboot', '-smbios', f'type=1,serial={SERIAL}',
            '-drive', f'if=pflash,unit=0,format=raw,readonly=on,file={FIRMWARE}/OVMF_CODE_4M.fd',
            '-drive', 'if=pflash,unit=1,format=raw,file=vars.fd',
            '-drive', 'if=virtio,file=disk.qcow2,format=qcow2',
            '-drive', 'if=virtio,file=seed.iso,format=raw,readonly=on']


def check_image(path):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != IMAGE_SHA:
            raise ValueError('wrong Canonical image SHA-256; refusing boot')


def boot(image):
    if os.getuid() == 0 or platform.machine() != 'x86_64' or not os.access('/dev/kvm', os.R_OK | os.W_OK):
        raise SystemExit('requires non-root x86-64 runner with usable /dev/kvm; no fallback')
    if not image.is_file():
        raise SystemExit('requires pre-staged local Canonical image')
    with tempfile.TemporaryDirectory(prefix='fixture-1634-') as tmp:
        work = Path(tmp)
        env = {'PATH': '/usr/bin:/bin', 'HOME': tmp, 'LANG': 'C', 'TMPDIR': tmp}
        shutil.copyfile(image, work / 'disk.qcow2')  # Never boot or modify the supplied file in place.
        check_image(work / 'disk.qcow2')
        shutil.copyfile(FIRMWARE / 'OVMF_VARS_4M.fd', work / 'vars.fd')
        seed(work / 'seed')
        subprocess.run(['/usr/bin/genisoimage', '-quiet', '-volid', 'cidata', '-joliet', '-rock', '-o',
                        'seed.iso', 'seed'], cwd=work, env=env, check=True, timeout=30)
        start = time.monotonic()
        subprocess.run(qemu_args(), env=env, cwd=work, stdin=subprocess.DEVNULL, timeout=BOOT_LIMIT, check=True)
        if PASS.encode() not in (work / 'serial.log').read_bytes().splitlines():
            raise SystemExit('guest stopped without verified baseline')
        print(f'{PASS}: verified guest and powered off in {time.monotonic() - start:.1f}s')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('local_image', type=Path)
    boot(p.parse_args().local_image)
