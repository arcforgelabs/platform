"""One recovery object and two temporary grants, between pinned local processes.

Disabled until the installation supplies independent original custody and
planner identity. No command line, filesystem socket, reconnect or retry.
"""
import array
from contextlib import contextmanager
import json
import os
from pathlib import Path
import select
import socket
import time

import fence_socket as wire
import stage_bundle as bundle
from stage_custody import Grant, Window
from stage_ipc import Party, Pins
from stage_ledger import require
import stage_worker


def _address(pins):
    return b"\0writerstage-grant-" + bytes.fromhex(pins.window.check(pins.attempt))


def _left(pins):
    left = min((pins.deadline_ns - time.monotonic_ns()) / 1e9, pins.window.end - time.time())
    require(0 < left <= 1200)
    return left


def _placement(pid, group):
    require(Path(f"/proc/{pid}/cgroup").read_text() ==
            "0::/system.slice/writerstage.service/" + group + "\n")


def _identity(pins, planner, serving, current):
    require(type(pins) is Pins and type(pins.window) is Window
            and 1170 <= pins.window.end - pins.window.start <= 1200
            and type(pins.deadline_ns) is int and type(planner) is Party
            and planner.uid == planner.gid == 0 and not os.getgroups())
    parties = (pins.owner, pins.broker, pins.watch, pins.issuer)
    require(len({p.uid for p in parties}) == 4 and pins.watch.uid == pins.window.uid
            and all(p.uid > 0 and p.gid > 0 for p in parties))
    parties += (planner,)
    require(len({p.pid for p in parties}) == len({p.pidfd for p in parties}) == 5)
    me, other = (pins.issuer, planner) if serving else (planner, pins.issuer)
    require(os.getpid() == me.pid and os.getresuid() == (me.uid,) * 3
            and os.getresgid() == (me.gid,) * 3 and current(pins) is True)
    for party in parties:
        require(type(party) is Party and party.pid > 1)
        party.alive()
    _placement(planner.pid, "supervisor")
    _placement(pins.issuer.pid, "peers")
    _left(pins)
    return other.pid, other.uid, other.gid


def _grant(pins, grant):
    require(type(grant) is Grant and grant.attempt == pins.attempt)
    bundle.check_pair(pins.attempt.path, grant.writer, grant.reader)
    require(type(grant.expires) is int
            and grant.reader.expires <= grant.writer.expires == grant.expires <= pins.window.end
            and grant.writer.expires <= int(time.time()) + 1140
            and grant.reader.expires <= int(time.time()) + 1100)
    return grant


def _unpack(pins, payload):
    def session(values, actions):
        require(type(values) is list and len(values) == 4)
        return bundle.Session(pins.attempt.path, actions, *values)
    require(type(payload) is list and len(payload) == 2)
    writer = session(payload[0], bundle.WRITE)
    reader = session(payload[1], bundle.READ)
    return _grant(pins, Grant(pins.attempt, writer.expires, writer, reader))


class _Connection:
    def __init__(self, sock, pins, planner, serving, current):
        self.sock, self.pins, self.planner = sock, pins, planner
        self.serving, self.current = serving, current
        self.pin = pins.window.check(pins.attempt)
        self.seq = 0
        self.check()

    def check(self):
        who = _identity(self.pins, self.planner, self.serving, self.current)
        sock = self.sock
        require(type(sock) is socket.socket and not sock.get_inheritable()
                and sock.family == socket.AF_UNIX and sock.type == socket.SOCK_SEQPACKET
                and sock.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
                and wire.peer(sock) == who and self.pins.window.check(self.pins.attempt) == self.pin)
        return who

    def _header(self, op):
        return dict(pin=self.pin, deadline=self.pins.deadline_ns, planner=self.planner.pid,
                    issuer=self.pins.issuer.pid, seq=self.seq, op=op)

    def send(self, op, **extra):
        self.check()
        require(not select.select([self.sock], [], [], 0)[0])
        self.sock.settimeout(min(5, _left(self.pins)))
        wire.send(self.sock, dict(self._header(op), **extra))
        self.seq += 1

    def receive(self, *ops):
        who = self.check()
        self.sock.settimeout(_left(self.pins))
        # Both tokens can be 2048 bytes. Never use the 1024-byte fence reader.
        raw, ancillary, flags, _ = self.sock.recvmsg(
            6144, socket.CMSG_SPACE(wire.CREDENTIALS.size), socket.MSG_CMSG_CLOEXEC)
        for level, kind, data in ancillary:
            if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                for fd in array.array("i", data):
                    os.close(fd)
        require(raw and not flags & ~socket.MSG_CMSG_CLOEXEC and ancillary == [
            (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, wire.CREDENTIALS.pack(*who))])
        require(self.check() == who)
        row = json.loads(raw)
        require(type(row) is dict and wire.encode(row) == raw and row["op"] in ops)
        op = row["op"]
        pair = row.pop("pair") if op == "grant" else None
        require(wire.encode(row) == wire.encode(self._header(op)))
        self.seq += 1
        return op, pair


def _serve(link, attempt, current, credentials):
    require(attempt == link.pins.attempt)
    link.receive("check")
    require(current(attempt) is True)
    link.send("current")
    link.receive("issue")
    require(current(attempt) is True)
    with credentials(attempt) as grant:
        _grant(link.pins, grant)
        require(current(attempt) is True)
        link.send("grant", pair=[[s.expires, *s.fields()] for s in (grant.writer, grant.reader)])
        while True:
            op, _ = link.receive("check", "finish")
            require(current(attempt) is True)
            if op == "finish":
                break
            link.send("current")
    link.send("closed")
    return True


def issuer_installation(resolve_planner, current):
    """resolve_planner(pins) borrows a pidfd from independent launch evidence.

    Resolve only after the parent is sealed, never from a connection or message.
    The original owner retains the descriptor until the role terminates.
    """
    @contextmanager
    def opened(pins):
        with wire.channel() as listener:
            listener.bind(_address(pins))
            listener.listen(1)

            def serve_issuer(attempt, valid, credentials):
                try:
                    planner = resolve_planner(pins)
                    _identity(pins, planner, True, current)
                    listener.settimeout(_left(pins))
                    conn, _ = listener.accept()
                    with conn:
                        listener.close()
                        conn.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
                        return _serve(_Connection(conn, pins, planner, True, current),
                                      attempt, valid, credentials)
                except BaseException:
                    return False

            yield stage_worker.Issuer(serve_issuer)
    return stage_worker.Installation("issuer", current, opened)


class Client:
    """stage_session.Ports.issuer for the original single-threaded root planner."""
    def __init__(self, pins, planner, current):
        self.pins, self.planner, self.valid = pins, planner, current
        self.sock = self.link = None
        self.state = "new"
        self.finished = False

    def _close(self):
        self.state = "spent"
        if self.sock is not None:
            self.sock.close()

    def current(self, attempt):
        try:
            require(attempt == self.pins.attempt and self.state in ("new", "using"))
            if self.state == "new":
                self.state = "opening"
                _identity(self.pins, self.planner, False, self.valid)
                self.sock = wire.channel()
                self.sock.settimeout(min(5, _left(self.pins)))
                self.sock.connect(_address(self.pins))
                self.link = _Connection(self.sock, self.pins, self.planner, False, self.valid)
            self.link.send("check")
            self.link.receive("current")
            if self.state == "opening":
                self.state = "armed"
            return True
        except BaseException:
            self._close()
            return False

    @contextmanager
    def credentials(self, attempt):
        try:
            require(self.state == "armed" and attempt == self.pins.attempt)
            self.state = "waiting"
            self.link.send("issue")
            _, payload = self.link.receive("grant")
            grant = _unpack(self.pins, payload)
            del payload
            self.state = "using"
            yield grant
            require(self.state == "using")
            self.link.send("finish")
            self.link.receive("closed")
            self.finished = True
        except BaseException:
            raise RuntimeError("Private setup handoff incomplete") from None
        finally:
            self._close()
