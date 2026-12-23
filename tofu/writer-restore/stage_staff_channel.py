"""Private one-message Staff-to-broker handoff. No filesystem socket or reconnect."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import time

import fence_socket as wire
from stage_ipc import Party, Pins
from stage_ledger import require

GROUP = "0::/system.slice/writerstage.service/peers\n"


class _Channel:
    def __init__(self, pins, staff, sock, sending):
        require(type(pins) is Pins and type(staff) is Party and staff.uid == staff.gid == 0
                and staff.pid > 1 and pins.broker.uid > 0 and pins.broker.gid > 0)
        self.pins, self.staff, self.sock = pins, staff, sock
        self.pin = pins.window.check(pins.attempt)
        self.end = min(pins.deadline_ns, time.monotonic_ns() + 20_000_000_000)
        self.me, self.other = (staff, pins.broker) if sending else (pins.broker, staff)
        self.who = self.other.pid, self.other.uid, self.other.gid
        self.step = 0
        self.current(self.pin)

    def current(self, pin):
        p = self.pins
        self.staff.alive()
        p.broker.alive()
        require((os.getpid(), os.getuid(), os.getgid()) == (self.me.pid, self.me.uid, self.me.gid)
                and os.getresuid() == (self.me.uid,) * 3 and os.getresgid() == (self.me.gid,) * 3
                and wire.peer(self.sock) == self.who and not self.sock.get_inheritable()
                and pin == self.pin == p.window.check(p.attempt))
        # Only the root end needs host procfs visibility across identities.
        if self.me is self.staff:
            require(Path(f"/proc/{p.broker.pid}/cgroup").read_text() == GROUP)
        left = min(self.end - time.monotonic_ns(), p.window.end*10**9 - time.time_ns())
        require(left > 0)
        self.sock.settimeout(left/1e9)
        return True

    def _take(self, pin, step):
        require(self.step == step)
        self.step = -1
        self.current(pin)


class Sender(_Channel):
    def ready(self):
        self._take(self.pin, 0)
        require(wire.receive(self.sock, self.who) == {"ready": self.pin})
        self.step = 1
        return True

    def consume_once(self, wrap):
        self._take(self.pin, 1)
        require(type(wrap) is str and re.fullmatch(r"[A-Za-z0-9._-]{16,512}", wrap))
        wire.send(self.sock, dict(pin=self.pin, wrapped=wrap))
        self.current(self.pin)
        require(wire.receive(self.sock, self.who) == {"consumed": self.pin})
        self.current(self.pin)
        self.step = 2
        return True

    def accept_once(self):
        self._take(self.pin, 2)
        wire.send(self.sock, {"accepted": self.pin})
        return True


class Receiver(_Channel):
    def receive_once(self, pin):
        self._take(pin, 0)
        wire.send(self.sock, {"ready": pin})
        self.current(pin)
        row = wire.receive(self.sock, self.who)
        require(set(row) == {"pin", "wrapped"} and row["pin"] == pin
                and re.fullmatch(r"[A-Za-z0-9._-]{16,512}", row["wrapped"]))
        self.current(pin)
        self.step = 1
        return row["wrapped"]

    def acknowledge(self, pin):
        self._take(pin, 1)
        wire.send(self.sock, {"consumed": pin})
        self.current(pin)
        require(wire.receive(self.sock, self.who) == {"accepted": pin})
        return self.current(pin)


def _path(window, attempt):
    return b"\0writerstage-" + bytes.fromhex(window.check(attempt))


@contextmanager
def listen(window, attempt):
    """Bind before launch. get_pins must be the authenticated supervisor receipt."""
    with wire.channel() as listener:
        listener.settimeout(20)
        listener.bind(_path(window, attempt))
        listener.listen(1)

        @contextmanager
        def accept(pins, staff):
            require(pins.window == window and pins.attempt == attempt)
            sock, _ = listener.accept()
            with sock:
                listener.close()
                yield Sender(pins, staff, sock, True)
        yield accept


@contextmanager
def connect(pins, staff):
    with wire.channel() as sock:
        sock.settimeout(5)
        sock.connect(_path(pins.window, pins.attempt))
        yield Receiver(pins, staff, sock, False)
