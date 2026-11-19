"""Enforce the deadlines of one root-staged grant snapshot; never grant access."""

import os
from pathlib import Path
import re
import socket
import sys
import time


SECOND = 1_000_000_000
MAX_LEASE = 27 * SECOND
# Budget for the connection unit's 2s TERM grace and manager propagation.
HARD_STOP_LEAD = 3 * SECOND


def boot_now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def main(snapshot):
    try:
        # LoadCredential is a copy. The root-owned source may only withdraw
        # this activation, never move its generation or deadlines forward.
        identity = snapshot.stat()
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
        cutoff = min(soft, hard - HARD_STOP_LEAD)
        if not now < cutoff or soft > now + MAX_LEASE:
            raise ValueError
        # These absolute boot-clock values are read once, never slid forward.
        address = os.environ['NOTIFY_SOCKET']
        if address.startswith('@'):
            address = '\0' + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
            notify.sendto(b'READY=1\nSTATUS=grant generation ' + generation, address)
    except (KeyError, OSError, ValueError):
        raise SystemExit('support lease missing, invalid or expired') from None

    while (remaining := cutoff - boot_now()) > 0:
        try:
            current = snapshot.stat()
        except OSError:
            break
        if (current.st_dev, current.st_ino) != (identity.st_dev, identity.st_ino):
            break
        # CLOCK_BOOTTIME includes suspend; re-read it even after a short sleep.
        time.sleep(min(remaining / SECOND, 0.1))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
