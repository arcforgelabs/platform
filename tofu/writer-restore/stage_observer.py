"""Watcher end of the #2059 observer channel. Draft for the sealed worker package.

Answers five fixed questions, once each, for one supervisor and one attempt.
It holds no observations of its own. The caller must supply a separate observer
for every name; there is no default and no way to skip one. The real ones, in
stage_witness, rest partly on what sealed workers report. They are not a second
read of the provider.
"""
from contextlib import contextmanager
import array
import json
import os
from pathlib import Path
import re
import select
import socket
import stat
import struct
import time

from stage_ledger import require

FOLDER = Path("/run/writerstage-observer")
SUPERVISOR = "0::/system.slice/writerstage-supervisor.service\n"
NAMES = ("linode-plan", "linode-apply", "state", "file", "staff")
_CRED = struct.Struct("3i")
_LIMIT = 2048


def _line(row):
    return (json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def _pin(value, size=64):
    require(type(value) is str and re.fullmatch("[a-f0-9]{%d}" % size, value) and value != "0"*size)
    return value


def _left(pins):
    left = min((pins.deadline_ns - time.monotonic_ns()) / 1e9, pins.window.end - time.time())
    require(left > 0)
    return left


def _ticks(pid):
    row = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    require(row[0] not in ("Z", "X"))
    return int(row[19])


class _Peer:
    """The live root supervisor, held by pidfd so its number cannot be reused."""
    def __init__(self, sock):
        self.ident = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CRED.size)
        self.pid, uid, gid = _CRED.unpack(self.ident)
        require(uid == gid == 0 and self.pid > 1 and self.pid != os.getpid())
        self.pidfd = os.pidfd_open(self.pid)
        try:
            self.ticks = _ticks(self.pid)
            self.alive()
        except BaseException:
            os.close(self.pidfd)
            raise

    def alive(self):
        require(not select.select([self.pidfd], [], [], 0)[0] and _ticks(self.pid) == self.ticks
                and Path(f"/proc/{self.pid}/cgroup").read_text() == SUPERVISOR)


@contextmanager
def connect(pins):
    """Only after the final identity drop. The kernel records it at connect."""
    me = pins.watch
    require(os.getpid() == me.pid and me.uid > 0 and me.gid > 0 and not os.getgroups()
            and os.getresuid() == (me.uid,)*3 and os.getresgid() == (me.gid,)*3)
    folder, path = FOLDER.lstat(), (FOLDER / "watch").lstat()
    require(stat.S_ISDIR(folder.st_mode) and stat.S_IMODE(folder.st_mode) == 0o710
            and stat.S_ISSOCK(path.st_mode) and stat.S_IMODE(path.st_mode) == 0o660
            and (folder.st_uid, folder.st_gid) == (path.st_uid, path.st_gid) == (0, me.gid))
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        sock.settimeout(min(5, _left(pins)))
        sock.connect(str(FOLDER / "watch"))
        peer = _Peer(sock)
        try:
            yield sock, peer
        finally:
            os.close(peer.pidfd)


def _receive(sock, peer):
    data, aux, flags, _ = sock.recvmsg(_LIMIT, socket.CMSG_SPACE(_CRED.size), socket.MSG_CMSG_CLOEXEC)
    for level, kind, body in aux:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            for fd in array.array("i", body):
                os.close(fd)
    require(data and not flags & ~socket.MSG_CMSG_CLOEXEC
            and aux == [(socket.SOL_SOCKET, socket.SCM_CREDENTIALS, peer.ident)])
    row = json.loads(data)
    require(type(row) is dict and _line(row) == data)
    return row


def _context(ctx, pins, peer):
    require(type(ctx) is dict and set(ctx) == {"scope", "origin", "attempt", "reservation", "deadline"})
    for key in ("scope", "reservation", "deadline"):
        _pin(ctx[key])
    origin = ctx["origin"]
    require(type(origin) is dict and set(origin) == {"boot", "inventory", "pid", "ticks", "invocation"}
            and ctx["attempt"] == pins.window.check(pins.attempt)
            and (origin["pid"], origin["ticks"]) == (peer.pid, peer.ticks)
            and origin["boot"] == Path("/proc/sys/kernel/random/boot_id").read_text().strip())
    _pin(origin["inventory"])
    _pin(origin["invocation"], 32)


def serve(pins, sock, peer, observers):
    """True only after all five answers were sent and the supervisor hung up.

    True does not mean the answers were accepted. Any doubt ends the channel.

    observers maps each name to a call returning (result, observations). The
    second value is the SHA-256 of that observer's own retained record. Report
    what was seen: the supervisor decides whether it proves retirement.
    """
    # Different objects only. Independence must come from reviewing the observers.
    require(type(observers) is dict and set(observers) == set(NAMES)
            and all(callable(f) for f in observers.values())
            and len({id(f) for f in observers.values()}) == len(NAMES))
    waiting, context, nonces, seen = set(NAMES), None, set(), set()
    while waiting:
        sock.settimeout(_left(pins))
        ask = _receive(sock, peer)
        require(set(ask) == {"context", "name", "nonce"} and ask["name"] in waiting)
        if context is None:
            _context(ask["context"], pins, peer)
            context = _line(ask["context"])
        require(_line(ask["context"]) == context and _pin(ask["nonce"]) not in nonces)
        nonces.add(ask["nonce"])
        waiting.remove(ask["name"])  # Spent before the observer runs.
        peer.alive()
        result, observations = observers[ask["name"]]()
        require(type(result) is dict and _pin(observations) not in seen)
        seen.add(observations)
        data = _line(dict(ask, result=result, observations=observations))
        require(len(data) < _LIMIT)
        peer.alive()
        sock.settimeout(min(5, _left(pins)))
        require(sock.send(data) == len(data))
    # The supervisor checks this process is alive after reading the last answer.
    sock.settimeout(_left(pins))
    # An empty message is not a hang-up: it still carries the sender's credentials.
    require(sock.recvmsg(1, socket.CMSG_SPACE(_CRED.size))[:3] == (b"", [], 0))
    return True
