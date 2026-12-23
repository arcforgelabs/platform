"""Disabled private state lease handoff. No key lookup, filesystem endpoint or retry."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import secrets
import socket
from threading import Event, Lock, Thread
import time

import fence_socket as wire
from stage_ipc import Party, Pins
from stage_ledger import require


INSTALLATION = None
_GROUP = "0::/system.slice/writerstage.service/peers\n"
_WITHDRAW_NS = 300_000_000_000
_GATE_SECONDS = 3
_FINISH_SECONDS = 5


def _path(window, attempt):
    return b"\0writerstage-state-" + bytes.fromhex(window.check(attempt))


def _left(pins):
    left = min(pins.deadline_ns - time.monotonic_ns(),
               pins.window.end * 10**9 - time.time_ns()) - _WITHDRAW_NS
    require(0 < left <= 1200_000_000_000 - _WITHDRAW_NS)
    return left / 1e9


def _gate(pins, gate, callback, stopped=None):
    # A stalled authority may consume a claim but cannot resume this transfer.
    # Never put the key or socket in its thread, or join it during withdrawal.
    done, passed = Event(), Event()

    def check():
        try:
            if callback(pins) is True:
                passed.set()
        except BaseException:
            pass
        finally:
            done.set()

    require(gate is INSTALLATION and (stopped is None or not stopped.is_set()))
    budget = min(_left(pins), _GATE_SECONDS)
    Thread(target=check, daemon=True).start()
    until = time.monotonic() + budget
    while not done.wait(min(0.05, max(0, until - time.monotonic()))):
        require(time.monotonic() < until and (stopped is None or not stopped.is_set()))
    require(passed.is_set() and gate is INSTALLATION and time.monotonic() <= until
            and (stopped is None or not stopped.is_set()))
    _left(pins)


def _pair(value):
    require(type(value) is tuple and len(value) == 2
            and all(type(x) is str for x in value)
            and re.fullmatch("[0-9a-f]{32}", value[0]) and re.fullmatch("[0-9a-f]{64}", value[1]))
    return value


class _Peer:
    def __init__(self, sock, pins, planner, sending):
        require(type(pins) is Pins and type(planner) is type(pins.broker) is Party
                and planner.pid > 1 and planner.uid == planner.gid == 0
                and pins.broker.pid > 1 and pins.broker.pid != planner.pid
                and pins.broker.uid > 0 and pins.broker.gid > 0
                and type(pins.deadline_ns) is int and 0 < _left(pins) <= 1200)
        self.sock, self.pins = sock, pins
        self.stopped = Event()
        self.me, self.other = (pins.broker, planner) if sending else (planner, pins.broker)
        self.who = self.other.pid, self.other.uid, self.other.gid
        self.pin = pins.window.check(pins.attempt)
        self.check()

    def check(self):
        require(not self.stopped.is_set())
        self.me.alive()
        self.other.alive()
        require(os.getpid() == self.me.pid and os.getresuid() == (self.me.uid,) * 3
                and os.getresgid() == (self.me.gid,) * 3
                and self.sock.family == socket.AF_UNIX and self.sock.type == socket.SOCK_SEQPACKET
                and self.sock.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
                and not self.sock.get_inheritable() and wire.peer(self.sock) == self.who
                and self.pin == self.pins.window.check(self.pins.attempt))
        if self.me.uid == 0:
            require(Path(f"/proc/{self.other.pid}/cgroup").read_text() == _GROUP)
        self.sock.settimeout(_left(self.pins))

    def send(self, phase, nonce, **fields):
        self.check()
        wire.send(self.sock, dict(pin=self.pin, end=self.pins.deadline_ns,
                                  phase=phase, nonce=nonce, **fields))

    def receive(self, phase, nonce=None, fields=()):
        self.check()
        row = wire.receive(self.sock, self.who)
        self.check()
        require(set(row) == {"pin", "phase", "nonce", "end", *fields}
                and row["pin"] == self.pin and row["phase"] == phase
                and type(row["end"]) is int and row["end"] == self.pins.deadline_ns
                and type(row["nonce"]) is str and re.fullmatch("[0-9a-f]{64}", row["nonce"])
                and nonce in (None, row["nonce"]))
        return row


def _send_once(peer, pair, gate):
    try:
        nonce = peer.receive("request")["nonce"]
        for check in (gate.current, gate.ready, gate.claim_once, gate.current):
            _gate(peer.pins, gate, check, peer.stopped)
        peer.send("state", nonce, key=pair[0], secret=pair[1])
        peer.receive("finished", nonce)
        for check in (gate.current, gate.finished):
            _gate(peer.pins, gate, check, peer.stopped)
        peer.send("closed", nonce)
        return True
    except BaseException:
        # Never let exception details or payloads cross the thread boundary.
        peer.sock.close()
        return False


@contextmanager
def serve_state(pins, pair):
    """Broker only. Boot must proceed while the planner waits for its offer."""
    gate = INSTALLATION
    require(gate is not None)
    _gate(pins, gate, gate.current)
    with wire.channel() as sock:
        sock.settimeout(min(5, _left(pins)))
        sock.connect(_path(pins.window, pins.attempt))
        peer = _Peer(sock, pins, gate.planner, True)
        _pair(pair)
        done, accepted = Event(), Event()

        def transfer():
            try:
                if _send_once(peer, pair, gate) is True:
                    accepted.set()
            finally:
                done.set()

        thread = Thread(target=transfer, daemon=True)
        thread.start()
        try:
            yield
            # A completed handoff can precede a long wait for host boot.
            # Do not reopen that wait or consume the withdrawal reserve.
            if not done.is_set():
                require(done.wait(min(_FINISH_SECONDS, _left(pins))))
            require(accepted.is_set())
        finally:
            if not done.is_set():
                peer.stopped.set()
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass  # Already disconnected. Never substitute that for the acknowledgement.
                sock.close()
            thread.join(timeout=0.5)
            require(not thread.is_alive())


@contextmanager
def listen(window, attempt):
    """Root planner prebinds once, after arming and before Staff delivery. Invoke receive_state once."""
    require(os.getresuid() == os.getresgid() == (0, 0, 0))
    with wire.channel() as listener:
        listener.bind(_path(window, attempt))
        listener.listen(1)
        once = Lock()

        @contextmanager
        def receive_state(pins, planner):
            require(once.acquire(blocking=False))
            try:
                require(pins.window == window and pins.attempt == attempt)
                listener.settimeout(_left(pins))
                sock, _ = listener.accept()
            finally:
                listener.close()
            with sock:
                peer = _Peer(sock, pins, planner, False)
                nonce = secrets.token_hex(32)
                peer.send("request", nonce)
                row = peer.receive("state", nonce, ("key", "secret"))
                yield _pair((row["key"], row["secret"]))
                peer.send("finished", nonce)
                peer.receive("closed", nonce)
        yield receive_state
