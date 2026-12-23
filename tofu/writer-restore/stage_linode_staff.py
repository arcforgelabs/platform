"""One private Staff answer to the isolated Linode worker within the original window."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re
import socket
import time

import fence_socket as wire
from stage_ipc import Party
from stage_ledger import require
from stage_linode_ipc import validate
from stage_linode_parent import PATH
from stage_staff_channel import GROUP


def _path(window, attempt):
    return b"\0writerstage-linode-staff-" + bytes.fromhex(window.check(attempt))


class _Session:
    def __init__(self, pins, staff, sock, sending):
        self.pins, self.staff, self.sock = pins, staff, sock
        self.pin = validate(pins)
        require(type(staff) is Party and staff.pid > 1 and staff.uid == staff.gid == 0
                and all(staff.pid != peer.pid and staff.pidfd != peer.pidfd
                        for peer in (pins.linode, pins.watch, pins.planner)))
        self.me, self.other = (staff, pins.linode) if sending else (pins.linode, staff)
        self.who = self.other.pid, self.other.uid, self.other.gid
        self.end = min(pins.deadline_ns, time.monotonic_ns()+20_000_000_000)
        self.challenge = sha256(wire.encode(dict(pin=self.pin, account=pins.account, path=PATH,
            staff=staff.pid, supervisor=pins.linode.pid, planner=pins.planner.pid,
            watch=pins.watch.pid, deadline=pins.deadline_ns))).hexdigest()
        self.step = 0
        self.current(self.pin)

    def current(self, pin):
        self.staff.alive()
        require(self.pin == pin == validate(self.pins) and os.getpid() == self.me.pid
                and os.getresuid() == (self.me.uid,)*3 and os.getresgid() == (self.me.gid,)*3
                and self.sock.family == socket.AF_UNIX and self.sock.type == socket.SOCK_SEQPACKET
                and self.sock.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
                and not self.sock.get_inheritable() and wire.peer(self.sock) == self.who)
        if self.me is self.staff:
            require(Path(f"/proc/{self.other.pid}/cgroup").read_text() == GROUP)
        left = min(self.end - time.monotonic_ns(), self.pins.window.end*10**9 - time.time_ns())
        require(left > 0)
        self.sock.settimeout(left / 1e9)
        return True

    def take(self, pin, stage):
        previous, self.step = self.step, -1
        require(previous == stage)
        self.current(pin)


class Sender(_Session):
    def ready(self):
        self.take(self.pin, 0)
        require(wire.receive(self.sock, self.who) == {"ready": self.challenge})
        self.current(self.pin)
        self.step = 1
        return True

    def consume_once(self, wrap):
        self.take(self.pin, 1)
        require(type(wrap) is str and re.fullmatch("[A-Za-z0-9._-]{16,512}", wrap))
        wire.send(self.sock, dict(binding=self.challenge, wrapped=wrap))
        self.current(self.pin)
        require(wire.receive(self.sock, self.who) == {"consumed": self.challenge})
        self.current(self.pin)
        self.step = 2
        return True

    def accept_once(self):
        self.take(self.pin, 2)
        wire.send(self.sock, {"accepted": self.challenge})
        return self.current(self.pin)


class Receiver(_Session):
    def receive_once(self, pin):
        self.take(pin, 0)
        wire.send(self.sock, {"ready": self.challenge})
        self.current(pin)
        row = wire.receive(self.sock, self.who)
        self.current(pin)
        require(set(row) == {"binding", "wrapped"} and row["binding"] == self.challenge
                and re.fullmatch("[A-Za-z0-9._-]{16,512}", row["wrapped"]))
        self.step = 1
        return row["wrapped"]

    def acknowledge(self, pin):
        self.take(pin, 1)
        wire.send(self.sock, {"consumed": self.challenge})
        self.current(pin)
        require(wire.receive(self.sock, self.who) == {"accepted": self.challenge})
        return self.current(pin)


@contextmanager
def listen(window, attempt):
    require(os.getresuid() == os.getresgid() == (0,)*3)
    with wire.channel() as listener:
        listener.bind(_path(window, attempt))
        listener.listen(1)

        @contextmanager
        def accept(pins, staff):
            require(pins.window == window and pins.attempt == attempt)
            validate(pins)
            listener.settimeout(5)
            try:
                sock, _ = listener.accept()
            finally:
                listener.close()
            with sock:
                yield Sender(pins, staff, sock, True)
        yield accept


@contextmanager
def connect(pins, staff):
    validate(pins)
    with wire.channel() as sock:
        sock.settimeout(5)
        sock.connect(_path(pins.window, pins.attempt))
        yield Receiver(pins, staff, sock, False)
