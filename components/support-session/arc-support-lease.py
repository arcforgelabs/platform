"""Enforce one root-staged enrollment and grant lease; never grant access."""

from contextlib import ExitStack
import os
from pathlib import Path
import re
import socket
import stat
import struct
import sys
import time


SECOND = 1_000_000_000
MAX_LEASE = 27 * SECOND
# Budget for the connection unit's 2s TERM grace and manager propagation.
HARD_STOP_LEAD = 3 * SECOND
POLL_INTERVAL = 0.05
PEER_CREDENTIALS = struct.Struct("iII")


def boot_now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def read_record(path):
    with path.open('rb') as stream:
        return os.fstat(stream.fileno()), stream.read(256)


def unchanged(path, prior):
    identity, record = read_record(path)
    previous, contents = prior
    return (identity.st_dev, identity.st_ino, record) == (previous.st_dev, previous.st_ino, contents)


def open_receiver(stack, scope):
    directory = scope.lstat()
    if (
        not stat.S_ISDIR(directory.st_mode)
        or directory.st_uid != os.geteuid()
        or directory.st_mode & 0o022
    ):
        raise ValueError
    # A systemd restart can never resume an opted-in activation. The staging
    # owner keeps this marker until it retires this unique scope directory.
    (scope / 'started').touch(mode=0o600, exist_ok=False)
    path = scope / 'in'
    receiver = stack.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET))
    receiver.bind(str(path))
    stack.callback(path.unlink, missing_ok=True)
    os.chown(path, -1, directory.st_gid)
    path.chmod(0o660)
    receiver.listen(4)
    return receiver


def receive(receiver, uid, packet_prefix, cutoff, ceiling, current, *, minimum=0):
    remaining = (cutoff - boot_now()) / SECOND
    if remaining <= 0:
        return None
    receiver.settimeout(min(POLL_INTERVAL, remaining))
    try:
        connection, _ = receiver.accept()
    except TimeoutError:
        return None
    with connection:
        connection.settimeout(POLL_INTERVAL)
        try:
            _, peer_uid, _ = PEER_CREDENTIALS.unpack(
                connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, PEER_CREDENTIALS.size)
            )
            if peer_uid == uid:
                record, _, flags, _ = connection.recvmsg(256)
                if not flags & socket.MSG_TRUNC and record.startswith(packet_prefix):
                    match = re.fullmatch(rb'([0-9]{1,20})\n', record[len(packet_prefix):])
                    if match and current():
                        now = boot_now()
                        candidate = int(match[1])
                        if now < cutoff and max(now, minimum) < candidate <= min(ceiling, now + MAX_LEASE):
                            connection.sendall(b'OK\n')
                            return candidate
            connection.sendall(b'NO\n')
        except OSError:
            # A dropped delivery cannot extend the deadline. The caller
            # must not treat a missing acknowledgment as an applied lease.
            pass
    return None


def main(scope, stack):
    snapshot = scope / 'lease'
    applied = scope / 'applied'
    try:
        # LoadCredential is a copy. The root-owned source may only withdraw
        # this activation, never move its revisions or deadlines forward.
        lease_state = read_record(snapshot)
        applied_state = read_record(applied)
        credentials = Path(os.environ['CREDENTIALS_DIRECTORY'])
        _, record = read_record(credentials / 'lease')
        if lease_state[1] != record:
            raise ValueError

        publisher = os.environ.get('ARC_SUPPORT_PUBLISHER_UID')
        local_boot = Path('/proc/sys/kernel/random/boot_id').read_bytes().strip()
        scope_prefix = scope.name.encode() + b' '
        if publisher is not None:
            # The host apply owner supplies this credential independently of
            # both the lease and the publisher, after checking the pinned host.
            _, host_record = read_record(credentials / 'host-instance')
            host_pin = re.fullmatch(
                rb'([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}) ([0-9a-f-]{36})\n',
                host_record,
            )
            if host_pin is None or host_pin[2] != local_boot:
                raise ValueError
            scope_prefix = host_pin[1] + b' ' + scope_prefix
            if not record.startswith(scope_prefix):
                raise ValueError
            record = record[len(scope_prefix):]

        match = re.fullmatch(
            rb'([0-9a-f]{32}) ([0-9a-f]{32}) ([0-9a-f-]{36}) ([0-9]{1,20}) ([0-9]{1,20})\n', record
        )
        if match is None:
            raise ValueError
        enrollment, generation, boot, soft, hard = match.groups()
        if applied_state[1] != enrollment + b' ' + generation + b'\n' or boot != local_boot:
            raise ValueError
        now = boot_now()
        soft, hard = int(soft), int(hard)
        cutoff = min(soft, hard - HARD_STOP_LEAD)
        if not now < cutoff or soft > now + MAX_LEASE:
            raise ValueError
        def current():
            return unchanged(snapshot, lease_state) and unchanged(applied, applied_state)

        receiver = None
        if publisher is not None:
            if not re.fullmatch(r'[1-9][0-9]{0,9}', publisher) or int(publisher) >= 2**32 - 1:
                raise ValueError
            uid = int(publisher)
            prefix = scope_prefix + b' '.join((enrollment, generation, boot)) + b' '
            receiver = open_receiver(stack, scope)
            while boot_now() < cutoff and current():
                initial = receive(receiver, uid, prefix, cutoff, cutoff, current)
                if initial is not None:
                    cutoff = initial
                    break
            else:
                raise ValueError
        elif (scope / 'started').exists():
            raise ValueError  # Do not fall back after authenticated startup.

        if not current() or boot_now() >= cutoff:
            raise ValueError
        address = os.environ['NOTIFY_SOCKET']
        if address.startswith('@'):
            address = '\0' + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
            notify.sendto(b'READY=1\nSTATUS=grant generation ' + generation, address)
    except (KeyError, OSError, ValueError):
        raise SystemExit('support lease missing, invalid or expired') from None

    while (remaining := cutoff - boot_now()) > 0:
        try:
            if not current():
                break
            if receiver is None:
                # CLOCK_BOOTTIME includes suspend.
                time.sleep(min(remaining / SECOND, POLL_INTERVAL))
                continue
            renewed = receive(receiver, uid, prefix, cutoff, hard - HARD_STOP_LEAD,
                              current, minimum=cutoff)
            if renewed is not None:
                cutoff = renewed
        except OSError:
            break


if __name__ == '__main__':
    with ExitStack() as cleanup:
        main(Path(sys.argv[1]), cleanup)
