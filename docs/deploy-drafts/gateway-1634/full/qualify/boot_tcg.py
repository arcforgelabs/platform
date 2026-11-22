#!/usr/bin/env python3
"""One offline, non-root TCG boot. This launcher never selects KVM."""
import hashlib
from pathlib import Path

SERIAL = 'fixture-1634-no-network'

IMAGE_SHA = '7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9'
FIRMWARE = Path('/usr/share/OVMF')
BOOT_LIMIT = 1200


def qemu_args():
    return ['/usr/bin/qemu-system-x86_64', '-no-user-config', '-nodefaults', '-machine', 'q35,accel=tcg',
            '-cpu', 'max', '-m', '2048', '-smp', '2', '-nic', 'none', '-display', 'none', '-monitor', 'none',
            '-serial', 'file:serial.log', '-no-reboot', '-smbios', f'type=1,serial={SERIAL}',
            '-drive', f'if=pflash,unit=0,format=raw,readonly=on,file={FIRMWARE}/OVMF_CODE_4M.fd',
            '-drive', 'if=pflash,unit=1,format=raw,file=vars.fd',
            '-drive', 'if=virtio,file=disk.qcow2,format=qcow2',
            '-drive', 'if=virtio,file=seed.iso,format=raw,readonly=on']


def check_image(path):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != IMAGE_SHA:
            raise ValueError('wrong Canonical image SHA-256; refusing boot')
