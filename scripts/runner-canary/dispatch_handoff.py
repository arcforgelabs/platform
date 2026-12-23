"""One pre-authorized host-to-sandbox handoff. No CLI, unit, socket path or live pins."""
from array import array
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import fcntl
import os
import re
import secrets
import socket
import struct
from threading import Lock
import time

import dispatch_channel as channel
from dispatch_socket import Provider, _listener, require
import fence_socket as ipc
from supervised_install import digest
import writer_release


@dataclass(frozen=True)
class Handoff:
    address: str
    delegation: str
    scope: str
    sender: int
    receiver: int


# Both processes must be independently provisioned with the same local order and
# actual peer PIDs. No command argument, environment or message can supply them.
INSTALLATION = None
_ONCE = Lock()
_DEVICE = b"tailscale0\0"
_INT = array("i").itemsize


def _peer(conn, pin, sending):
    require(type(pin) is Handoff and pin is INSTALLATION and channel._private(pin.address)
            and pin.delegation == writer_release.DELEGATION_SHA256
            and all(type(s) is str and re.fullmatch("[a-f0-9]{64}", s) and int(s, 16)
                    for s in (pin.scope, pin.delegation))
            and all(type(pid) is int and pid > 1 for pid in (pin.sender, pin.receiver))
            and pin.sender != pin.receiver)
    local, other = (pin.sender, pin.receiver) if sending else (pin.receiver, pin.sender)
    require(type(conn) is socket.socket and conn.family == socket.AF_UNIX
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1 and not conn.get_inheritable())
    peer = ipc.peer(conn)
    require(os.getpid() == local and peer[0] == other
            and peer[1] == os.geteuid() == ipc.account("writer-dispatch") and peer[2] == os.getegid())
    return peer


def _timeout(conn, deadline):
    left = deadline - time.monotonic()
    require(left > 0)
    conn.settimeout(left)


def _send(conn, deadline, phase, proof, fd=None):
    raw = ipc.encode(dict(phase=phase, proof=proof))
    extra = [] if fd is None else [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array("i", [fd]))]
    _timeout(conn, deadline)
    require(conn.sendmsg([raw], extra) == len(raw))


def _receive(conn, peer, deadline, phase, proof=None):
    _timeout(conn, deadline)
    data, extra, flags, _ = conn.recvmsg(256, socket.CMSG_SPACE(ipc.CREDENTIALS.size)
                                        + socket.CMSG_SPACE(_INT), socket.MSG_CMSG_CLOEXEC)
    fds = []
    try:
        creds = []
        for level, kind, raw in extra:
            if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                fds.extend(array("i", raw))
            else:
                creds.append((level, kind, raw))
        require(flags & ~socket.MSG_CMSG_CLOEXEC == 0 and time.monotonic() < deadline
                and creds == [(socket.SOL_SOCKET, socket.SCM_CREDENTIALS, ipc.CREDENTIALS.pack(*peer))]
                and len(fds) == int(phase == "offer"))
        if phase == "challenge":
            import json
            proof = json.loads(data)["proof"]
            require(type(proof) is str and re.fullmatch("[a-f0-9]{64}", proof))
        require(data == ipc.encode(dict(phase=phase, proof=proof)))
        if fds:
            require(not os.get_inheritable(fds[0]))
            listener = socket.socket(fileno=fds[0])
            fds.pop()
            return listener
        return proof
    finally:
        for fd in fds:
            os.close(fd)


def _open(pin):
    require(pin is INSTALLATION and type(pin) is Handoff and pin.sender == os.getpid()
            and ipc.account("writer-dispatch") == os.geteuid() and channel._private(pin.address))
    address = pin.address
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP)
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, _DEVICE)
        # Linux SIOCGIFADDR. A local address on another interface is not enough.
        info = fcntl.ioctl(listener, 0x8915, struct.pack("256s", _DEVICE))
        require(socket.inet_ntoa(info[20:24]) == address)
        listener.bind((address, channel.PORT))
        require(listener.getsockname() == (address, 9444)
                and listener.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16) == _DEVICE
                and listener.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT) == 0)
        listener.listen(2)
        _listener(listener, address)
        return listener
    except BaseException:
        listener.close()
        raise


def deliver(conn):
    """Host side. No listener until peer and exact authorization agree."""
    with conn:
        pin = INSTALLATION
        end = time.monotonic() + 5
        peer = _peer(conn, pin, True)
        # Both endpoints are one-order processes. Never unlock on uncertainty.
        require(_ONCE.acquire(blocking=False))
        nonce = _receive(conn, peer, end, "challenge")
        proof = digest(dict(order=asdict(pin), challenge=nonce, protocol=channel.PROTOCOL))
        _receive(conn, peer, end, "ready", proof)
        require(_peer(conn, pin, True) == peer and time.monotonic() < end)
        with _open(pin) as listener:
            _send(conn, end, "offer", proof, listener.fileno())
        # The sender never duplicates the descriptor and closes it before
        # releasing the receiver. A lost release never authorizes a new try.
        require(listener.fileno() == -1 and _peer(conn, pin, True) == peer)
        _send(conn, end, "released", proof)


@contextmanager
def receive(conn):
    """Dispatch side. Installation must consume this provider inside this scope."""
    with conn:
        pin = INSTALLATION
        end = time.monotonic() + 5
        peer = _peer(conn, pin, False)
        require(_ONCE.acquire(blocking=False))
        nonce = secrets.token_hex(32)
        proof = digest(dict(order=asdict(pin), challenge=nonce, protocol=channel.PROTOCOL))
        _send(conn, end, "challenge", nonce)
        _send(conn, end, "ready", proof)
        with _receive(conn, peer, end, "offer", proof) as listener:
            _receive(conn, peer, end, "released", proof)
            require(_peer(conn, pin, False) == peer and time.monotonic() < end)
            conn.close()
            yield Provider(listener, pin.address, pin.scope)
