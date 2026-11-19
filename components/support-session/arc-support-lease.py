"""Enforce the deadlines of one root-staged grant snapshot; never grant access."""

import os
from pathlib import Path
import re
import socket
import time


SECOND = 1_000_000_000
MAX_LEASE = 27 * SECOND  # Leave margin for systemd's two-second kill grace.


def boot_now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def main():
    try:
        credential = Path(os.environ['CREDENTIALS_DIRECTORY']) / 'lease'
        with credential.open('rb') as source:
            record = source.read(256)
        match = re.fullmatch(rb'([0-9a-f]{32}) ([0-9a-f-]{36}) ([0-9]{1,20}) ([0-9]{1,20})\n', record)
        if match is None:
            raise ValueError
        generation, boot, soft, hard = match.groups()
        if boot != Path('/proc/sys/kernel/random/boot_id').read_bytes().strip():
            raise ValueError
        now = boot_now()
        soft, hard = int(soft), int(hard)
        if not now < soft <= now + MAX_LEASE or hard <= now:
            raise ValueError
        # These absolute boot-clock values are read once, never slid forward.
        cutoff = min(soft, hard)
        address = os.environ['NOTIFY_SOCKET']
        if address.startswith('@'):
            address = '\0' + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
            notify.sendto(b'READY=1\nSTATUS=grant generation ' + generation, address)
    except (KeyError, OSError, ValueError):
        raise SystemExit('support lease missing, invalid or expired') from None

    while (remaining := cutoff - boot_now()) > 0:
        # CLOCK_BOOTTIME includes suspend; re-read it even after a short sleep.
        time.sleep(min(remaining / SECOND, 0.1))


if __name__ == '__main__':
    main()
