"""One protected recovery window. No network, credential lookup or launcher."""
import array
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import select
import socket
from threading import Lock
import time
from types import SimpleNamespace

from fence_socket import CREDENTIALS, peer
from stage_custody import Window
from stage_denial import Probes
from stage_ledger import Cutoff, canonical, require
from stage_provider import Resident, _Expiry, _BROKER_END
from stage_readback import Readback
from stage_reservation import Reservation
from stage_vault import OwnerPort
from stage_watch import Watch


@dataclass(frozen=True)
class Party:
    pid: int
    uid: int
    gid: int
    pidfd: int

    def alive(self):
        require(not os.get_inheritable(self.pidfd)
                and not select.select([self.pidfd], [], [], 0)[0]
                and os.readlink(f"/proc/self/fd/{self.pidfd}") == "anon_inode:[pidfd]"
                and f"Pid:\t{self.pid}" in Path(f"/proc/self/fdinfo/{self.pidfd}").read_text().splitlines())


@dataclass(frozen=True)
class Pins:
    owner: Party
    watch: Party
    broker: Party
    issuer: Party
    window: Window
    attempt: object
    deadline_ns: int  # fixed CLOCK_MONOTONIC horizon, never reset by reconnect


# Dedicated supervisor-provisioned connected descriptors. No remote target or
# attribute lookup. Argument shapes are binding, pin, parent id, proposal,
# phase, nonce, absolute end, value. Only one direction can carry the value.
_OWNER_BROKER = ("owner", "broker", Resident, (
    (Resident.proposal, ""), (Resident.create, "b"), (Resident.seal, "bi"),
    (Resident.sealed, "b"), (Resident.drain, "b"), (Resident.created, "b"),
    (Resident.revoke, "bi")))
_OWNER_LEDGER = ("owner", "watch", Reservation, (
    (Reservation.reserve, "pbr"), (Reservation.current, "b"), (Reservation.stop, "b"),
    (Reservation.revoke_once, "bi"), (Reservation.closed, "bi")))
_OBSERVER = ("owner", "watch", Watch, ((Watch.read, "bhn"),))
_WATCH_BROKER = ("watch", "broker", Resident, (
    (Resident.arm, "br"), (Resident.current, "b"), (Resident.drain, "b"),
    (Resident.created, "b"), (Resident.revoke, "bi")))
_BROKER_LEDGER = ("broker", "watch", Reservation, (
    (Reservation.current, "b"), (Reservation.claim_post, "b"), (Reservation.received, "bi"),
    (Reservation.verified_parent, "bi"), (Reservation.claim_delete, "bi"), (Reservation.deleted, "bi")))
_SEAL = ("broker", "issuer", OwnerPort, (
    (OwnerPort.seal_once, "bpiex"), (OwnerPort.current, "b"), (OwnerPort.drain, "b")))
_ISSUER_LEDGER = ("issuer", "watch", Reservation, (
    (Reservation.current, "b"), (Reservation.claim_seal, "bi")))
_EXPIRY = ("watch", "owner", _Expiry, (
    (_Expiry.arm, "pie"), (_Expiry.armed, "pie"), (_Expiry.retire, "pie")))
_ISSUER_CUTOFF = ("issuer", "watch", Cutoff, (
    (Cutoff.current, "pi"), (Cutoff.begin, "pir"), (Cutoff.issued, "pirbu")))
_OWNER_CUTOFF = ("owner", "watch", Cutoff, ((Cutoff.verified, "p"),))
_WATCH_PROBES = ("watch", "issuer", Probes, ((Probes.denied, "pibbn"),))
_WATCH_PARENT = ("watch", "issuer", OwnerPort, ((OwnerPort.denied, "pin"),))
_WATCH_READBACK = ("watch", "broker", Readback, ((Readback.matches, "baf"),))
_LIMIT = 192 * 1024


def _budget(method):
    # Fixed ceilings, always clipped to the original window. The watcher
    # cannot spend its cleanup path waiting on the owner's expired reply.
    return 1_000_000_000 * {
        Resident.proposal: 100, Resident.create: 105, Resident.seal: 105, Readback.matches: 150,
        Resident.drain: 150, Resident.revoke: 300, OwnerPort.drain: 8,
        Reservation.revoke_once: 150, Reservation.closed: 90,
        Cutoff.verified: 180, Probes.denied: 45, Watch.read: 150, _Expiry.arm: 115, _Expiry.retire: 750,
    }.get(method, 30)


def _check(shape, args, pin, end):
    require(len(args) == len(shape))
    if shape == "baf":
        binding, phase, parent = args
        require(type(binding) is str and re.fullmatch("[a-f0-9]{64}", binding)
                and type(phase) is str and phase in ("before", "active", "removed"))
        require(parent is None if phase == "before" else
                type(parent) is str and re.fullmatch("[a-f0-9]{32}", parent))
        return
    for kind, value in zip(shape, args):
        if kind == "p":
            require(value == pin)
        elif kind == "e":
            require(type(value) is int and value == end)
        elif kind == "u":
            require(type(value) is int and 0 < value <= end)
        elif kind == "h":
            require(value in ("reserved", "active", "absent"))
        elif kind == "r":
            require(type(value) is bytes and len(value) <= _LIMIT and canonical(json.loads(value)) == value)
        else:
            require(type(value) is str and re.fullmatch({
                "i": "[a-f0-9]{32}", "n": "[a-f0-9]{64}", "b": "[a-f0-9]{64}",
                "x": "[A-Za-z0-9_-]{32,200}"}[kind], value))


def _result(method, value):
    if method in (Probes.denied, OwnerPort.denied):
        require(value is True)
        return True
    if method is Resident.proposal:
        require(type(value) is dict and set(value) == {"pin", "principal", "account", "body", "baseline", "end"})
        return canonical(value)
    if method in (Resident.create, Resident.created):
        require(type(value) is str and re.fullmatch("[a-f0-9]{32}", value))
    elif method is Watch.read:
        fields = {"binding", "phase", "nonce", "principal", "name", "end", "inventory_complete",
                  "external_cutoff", "parent"}
        require(type(value) is dict and set(value) == fields | {
            "reserved": {"absent", "reserved"}, "active": {"active", "scope_verified"},
            "absent": {"absent", "denied", "drained"}}[value["phase"]])
    else:
        require(type(value) is bool)
    return value


class _Wire:
    def __init__(self, conn, pins, route, serving):
        require(type(pins) is Pins and type(pins.window) is Window
                and 1170 <= pins.window.end - pins.window.start <= 1200
                and type(pins.deadline_ns) is int
                and 0 < pins.deadline_ns - time.monotonic_ns() <= 1200_000_000_000)
        parties = pins.owner, pins.watch, pins.broker, pins.issuer
        require(all(type(p) is Party and all(type(v) is int and v > 0 for v in vars(p).values())
                    and p.pid > 1 for p in parties)
                and len({p.pid for p in parties}) == len({p.uid for p in parties}) == 4
                and pins.watch.uid == pins.window.uid)
        self.sender, self.receiver, self.kind, self.methods = route
        self.pin = pins.window.check(pins.attempt)
        self.me = getattr(pins, self.receiver if serving else self.sender)
        self.other = getattr(pins, self.sender if serving else self.receiver)
        self.conn, self.pins = conn, pins
        self.lock, self.seq = Lock(), 0
        self.tag = [self.pin, self.sender, self.receiver, self.kind.__name__]
        self._ready(pins.deadline_ns)

    def _ready(self, deadline):
        me, other, conn = self.me, self.other, self.conn
        me.alive()
        other.alive()
        require(os.getpid() == me.pid and os.geteuid() == os.getuid() == me.uid
                and os.getegid() == os.getgid() == me.gid and type(conn) is socket.socket
                and not conn.get_inheritable() and conn.family == socket.AF_UNIX
                and conn.type == socket.SOCK_SEQPACKET and conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
                and peer(conn) == (other.pid, other.uid, other.gid)
                and self.pins.window.check(self.pins.attempt) == self.pin)
        left = min((min(deadline, self.pins.deadline_ns)-time.monotonic_ns()) / 1e9,
                   self.pins.window.end - time.time())
        require(left > 0)
        conn.settimeout(left)

    def _send(self, row, end):
        data = canonical([self.tag, self.seq, end, row])
        self._ready(end)
        require(len(data) <= _LIMIT and self.conn.send(data) == len(data))

    def _receive(self, deadline):
        self._ready(deadline)
        data, aux, flags, _ = self.conn.recvmsg(
            _LIMIT, socket.CMSG_SPACE(CREDENTIALS.size), socket.MSG_CMSG_CLOEXEC)
        for level, kind, payload in aux:
            if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                for fd in array.array("i", payload):
                    os.close(fd)
        require(data and not flags & ~socket.MSG_CMSG_CLOEXEC and aux == [
            (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, CREDENTIALS.pack(*peer(self.conn)))])
        tag, seq, end, row = json.loads(data)
        require(type(end) is int and time.monotonic_ns() < end <= deadline
                and data == canonical([self.tag, self.seq, end, row]))
        self._ready(end)
        return end, row

    def _client(self, index):
        method, shape = self.methods[index]

        def request(*args):
            require(self.lock.acquire(blocking=False))
            try:
                if method in (Probes.denied, OwnerPort.denied):
                    require(self.seq == 0)
                _check(shape, args, self.pin, self.pins.window.end)
                end = min(self.pins.deadline_ns, time.monotonic_ns()+_budget(method))
                values = [json.loads(x) if k == "r" else x for k, x in zip(shape, args)]
                self._send([index, values], end)
                until, result = self._receive(end)
                require(until == end)
                self.seq += 1
                if result is not None:
                    return _result(method, result)
            except BaseException:
                self.conn.close()
            finally:
                self.lock.release()
            raise RuntimeError("Private custody request refused")
        return request

    def client(self):
        return SimpleNamespace(**{m.__name__: self._client(i) for i, (m, _) in enumerate(self.methods)})

    def serve(self, target):
        with self.conn:
            require(type(target) is self.kind)
            if self.kind is OwnerPort:
                require(target._window.check(target._attempt) == self.pin)
            elif self.kind is Cutoff:
                require(target.window == self.pins.window and target.window.uid == self.me.uid)
            elif self.kind in (Resident, _Expiry, Probes, Readback):
                require(target.pin == self.pin)
            else:
                ledger = target.ledger if self.kind is Watch else target
                watch = ledger.watch
                require(type(watch) is Watch and watch.ledger is ledger and ledger.pin == self.pin
                        and watch.ready.is_set() and self.pins.owner.pid > 1
                        and f"Pid:\t{self.pins.owner.pid}" in Path(f"/proc/self/fdinfo/{watch.owner}").read_text().splitlines())
            while True:
                end, (index, args) = self._receive(self.pins.deadline_ns)
                require(type(index) is int and 0 <= index < len(self.methods) and type(args) is list)
                method, shape = self.methods[index]
                require(end <= time.monotonic_ns()+_budget(method))
                require(len(args) == len(shape))
                args = [canonical(v) if k == "r" else v for k, v in zip(shape, args)]
                _check(shape, args, self.pin, self.pins.window.end)
                self._ready(end)
                try:
                    if self.kind is Cutoff:
                        require(target.window == self.pins.window and target.pin == self.pin
                                and target.attempt == self.pins.attempt)
                        if method is Cutoff.verified:
                            # The peer can ask only about this connection's attempt.
                            result = target.verified(self.pins.attempt)
                        else:
                            require(args[1] == target.parent)
                            result = method(target, *args)
                    elif self.kind in (Resident, Readback):
                        remaining = max(0, self.pins.window.end - time.time())
                        token = _BROKER_END.set(min(end, time.monotonic_ns() + int(remaining*1e9)))
                        try:
                            result = method(target, *args)
                        finally:
                            _BROKER_END.reset(token)
                    else:
                        result = method(target, *args)
                    if method is Resident.proposal:
                        result = json.loads(result)
                    _result(method, result)
                except (Exception, SystemExit):
                    # Never propagate provider errors. Keep independent deletion
                    # available after a semantic refusal on the same ledger.
                    result = None
                finally:
                    del args
                self._send(result, end)
                self.seq += 1
                if method in (Cutoff.verified, Probes.denied, OwnerPort.denied):
                    return result is True
                if method is _Expiry.retire:
                    return result is True and target.closed and target.done


def _port(route):
    def connect(conn, pins):
        return _Wire(conn, pins, route, False).client()

    def serve(conn, pins, target):
        try:
            return _Wire(conn, pins, route, True).serve(target)
        except BaseException:
            conn.close()
        return False  # EOF or loss never certifies closure
    return connect, serve


owner_broker, serve_owner_broker = _port(_OWNER_BROKER)
owner_ledger, serve_owner_ledger = _port(_OWNER_LEDGER)
owner_observer, serve_owner_observer = _port(_OBSERVER)
watch_broker, serve_watch_broker = _port(_WATCH_BROKER)
broker_ledger, serve_broker_ledger = _port(_BROKER_LEDGER)
broker_issuer, serve_broker_issuer = _port(_SEAL)
issuer_ledger, serve_issuer_ledger = _port(_ISSUER_LEDGER)
watch_expiry, serve_expiry = _port(_EXPIRY)
issuer_cutoff, serve_issuer_cutoff = _port(_ISSUER_CUTOFF)
_owner_cutoff, serve_owner_cutoff = _port(_OWNER_CUTOFF)
watch_probes, serve_watch_probes = _port(_WATCH_PROBES)
watch_parent, serve_watch_parent = _port(_WATCH_PARENT)
watch_readback, serve_watch_readback = _port(_WATCH_READBACK)


def owner_cutoff(conn, pins):
    remote = _owner_cutoff(conn, pins)

    def verified(attempt):
        require(type(attempt) is type(pins.attempt) and attempt == pins.attempt)
        return remote.verified(pins.window.check(attempt))

    return SimpleNamespace(verified=verified)
