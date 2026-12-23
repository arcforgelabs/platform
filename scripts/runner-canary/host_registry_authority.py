"""One-shot registry supervisor. Preconnected endpoints only. No unit activation."""
import array
import json
import os
import pwd
import socket
import time
from types import SimpleNamespace

import fence_socket as wire
import host_registry as registry
from host_registry import _need, _canonical, _digest

_MAX = registry.MAX_BODY + 64
_REASON = "one-boot-registry-v1"


def _identity(sock, server):
    user = pwd.getpwnam("writer-supervisor")
    client = pwd.getpwnam("writer-dispatch")
    local, remote = (user, client) if server else (client, user)
    peer = wire.peer(sock)
    _need(type(sock) is socket.socket and sock.family == socket.AF_UNIX
          and sock.type == socket.SOCK_SEQPACKET and not sock.get_inheritable()
          and sock.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
          and local.pw_uid != remote.pw_uid and local.pw_gid != remote.pw_gid
          and min(local.pw_uid, local.pw_gid, remote.pw_uid, remote.pw_gid) > 0
          and os.getresuid() == (local.pw_uid,)*3 and os.getresgid() == (local.pw_gid,)*3
          and peer[0] > 1 and peer[1:] == (remote.pw_uid, remote.pw_gid))
    return peer


def _receive(sock, who):
    data, aux, flags, _ = sock.recvmsg(_MAX+1024, socket.CMSG_SPACE(wire.CREDENTIALS.size),
                                      socket.MSG_CMSG_CLOEXEC)
    for level, kind, payload in aux:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            for fd in array.array("i",payload):
                os.close(fd)
    _need(not flags & ~socket.MSG_CMSG_CLOEXEC and data and aux == [
        (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, wire.CREDENTIALS.pack(*who))])
    raw, sep, blob = data.partition(b"\0")
    _need(sep and len(raw) < 1024 and len(blob) <= _MAX)
    row = json.loads(raw)
    _need(type(row) is dict and _canonical(row) == raw)
    return row, blob


def _verified(pins, data):
    _need(64 < len(data) <= _MAX)
    registry._verify(pins, data[64:], data[:64])
    return _digest(data[64:])


def _scope(pins):
    _need(type(pins) is registry.Pins)
    return _digest(_canonical(registry._fixed(pins)))


def _verified_closed(fd, pins, digest):
    _need(set(os.listdir(fd)) == {"reserved", "signed", "closed"})
    _need(registry._read(fd, "reserved") == _scope(pins).encode()
          and _verified(pins, registry._read(fd, "signed")) == digest
          and registry._read(fd, "closed") == digest.encode())


def serve(sock, directory, pins, *, enroll):
    """Supervisor selects the operation independently. Never resume an open attempt."""
    with sock, registry._directory(SimpleNamespace(directory=directory)) as fd:
        _need(type(enroll) is bool)
        scope = _scope(pins)
        who = _identity(sock, True)
        end = time.monotonic() + (80 if enroll else 5)
        state = "fresh" if enroll else "read"
        reads = 0
        for seq in range(24):
            remaining = end - time.monotonic()
            _need(remaining > 0 and _identity(sock, True) == who)
            sock.settimeout(remaining)
            row, blob = _receive(sock, who)
            op, digest = row["op"], row["digest"]
            _need(row == dict(op=op, scope=scope, digest=digest, step=seq, protocol=_REASON)
                  and type(row["step"]) is int and type(digest) is str
                  and time.monotonic() < end and _identity(sock, True) == who)
            if state == "fresh":
                _need(op == "claim" and not blob and not digest and not os.listdir(fd))
                registry._record(fd, "reserved", scope.encode())
                state = "active"
            elif state == "active":
                _need(os.listdir(fd) == ["reserved"] and registry._read(fd,"reserved") == scope.encode())
                if op == "current":
                    _need(not blob and not digest)
                elif op == "abort":
                    _need(not blob and not digest)
                    registry._record(fd,"aborted",scope.encode())
                    state = "halt"
                else:
                    _need(op == "commit" and _verified(pins, blob) == digest)
                    registry._record(fd,"signed",blob)
                    _need(time.monotonic() < end)
                    registry._record(fd,"closed",digest.encode())
                    _verified_closed(fd,pins,digest)
                    state = "read"
            else:
                _need(state == "read" and op == "closed" and not blob)
                _verified_closed(fd,pins,digest)
            _need(time.monotonic() < end and _identity(sock, True) == who)
            wire.send(sock,dict(row, accepted=True))
            # Enrollment checks reserve + load. Bootstrap reads before + after binding.
            if op == "closed":
                reads += 1
            if state == "halt" or reads == 2:
                return
        raise RuntimeError("Registration call limit")


class Client:
    """Set host_registry.INSTALLATION in a dedicated writer-dispatch process."""
    def __init__(self, sock, directory, pins):
        self.sock, self.directory, self.pins = sock, directory, pins
        self._scope = _scope(pins)
        self._who = _identity(sock, False)
        self._step = 0

    def _call(self, op, digest="", blob=b""):
        seq, self._step = self._step, -1
        _need(seq >= 0 and _identity(self.sock,False) == self._who
              and registry.validate() is self.pins and registry.INSTALLATION is self)
        row = dict(op=op, scope=self._scope, digest=digest, step=seq, protocol=_REASON)
        data = _canonical(row)+b"\0"+blob
        self.sock.settimeout(3)
        _need(self.sock.send(data) == len(data))
        reply = wire.receive(self.sock,self._who)
        _need(_canonical(reply) == _canonical(dict(row,accepted=True)))
        self._step = seq+1
        return True

    def claim_once(self, scope):
        _need(scope == self._scope)
        return self._call("claim")

    def current(self):
        return self._call("current")

    def close_once(self, digest):
        if digest is None:
            return self._call("abort")
        with registry._directory(self) as fd:
            data = registry._read(fd, "signed")
            _need(_verified(self.pins,data) == digest)
            return self._call("commit",digest,data)

    def closed(self, digest):
        return self._call("closed",digest)
