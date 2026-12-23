"""Optional one-order Unix connection. Never provision accounts, groups or paths."""
from array import array
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import select
import socket
import stat
from threading import Lock
import time

import fence_socket as ipc
from install_service import require
from supervised_install import digest
import writer_release


@dataclass(frozen=True)
class Pair:
    scope: str
    delegation: str
    issuer_pid: int
    dispatch_pid: int
    deadline_ns: int


# Pinned independently in each dedicated process before setup. The supervisor
# admits one pair per durable order. Never resume a failed pairing.
INSTALLATION = None
_ONCE = Lock()
_DIR = Path("/run/writer-requester")
_PATH = _DIR / "issuer.sock"


def _remaining(pin):
    left = (pin.deadline_ns - time.monotonic_ns()) / 1e9
    require(pin is INSTALLATION and 0 < left <= 30)
    return left


def _check(pin, scope, server):
    require(type(pin) is Pair and pin.scope == scope and pin.delegation == writer_release.DELEGATION_SHA256
            and all(type(v) is str and re.fullmatch("[0-9a-f]{64}", v) and int(v, 16)
                    for v in (pin.scope, pin.delegation))
            and type(pin.deadline_ns) is int and pin.dispatch_pid != pin.issuer_pid
            and all(type(v) is int and v > 1 for v in (pin.issuer_pid, pin.dispatch_pid)))
    _remaining(pin)
    issuer, dispatch = (pwd.getpwnam(name) for name in ("writer-issuer", "writer-dispatch"))
    require(issuer.pw_uid != dispatch.pw_uid and issuer.pw_gid != dispatch.pw_gid
            and all(u.pw_uid > 0 and u.pw_gid > 0 and u.pw_shell == "/usr/sbin/nologin"
                    for u in (issuer, dispatch)))
    local = pin.issuer_pid, issuer.pw_uid, issuer.pw_gid
    remote = pin.dispatch_pid, dispatch.pw_uid, dispatch.pw_gid
    if not server:
        local, remote = remote, local
    require((os.getpid(), os.geteuid(), os.getegid()) == local
            and os.getresuid() == (local[1],)*3 and os.getresgid() == (local[2],)*3)
    parent, info = _DIR.parent.lstat(), _DIR.lstat()
    require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == 0 and not parent.st_mode & 0o022
            and stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o2710
            and (info.st_uid, info.st_gid) == (issuer.pw_uid, dispatch.pw_gid))
    return remote, (issuer.pw_uid, dispatch.pw_gid), info


def _node(info, owner):
    require(os.path.samestat(info, _DIR.lstat()))
    entry = _PATH.lstat()
    require(stat.S_ISSOCK(entry.st_mode) and entry.st_nlink == 1
            and (entry.st_uid, entry.st_gid) == owner and stat.S_IMODE(entry.st_mode) == 0o660)
    return entry


def _receive(conn, expected):
    raw, extra, flags, _ = conn.recvmsg(1024, socket.CMSG_SPACE(ipc.CREDENTIALS.size)
                                        + socket.CMSG_SPACE(4), socket.MSG_CMSG_CLOEXEC)
    for level, kind, data in extra:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            for fd in array("i", data):
                os.close(fd)
    require(raw and flags & ~socket.MSG_CMSG_CLOEXEC == 0 and extra == [
        (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, ipc.CREDENTIALS.pack(*expected))])
    row = json.loads(raw)
    require(type(row) is dict and ipc.encode(row) == raw)
    return row


def _exchange(conn, pin, expected, server):
    require(type(conn) is socket.socket and conn.family == socket.AF_UNIX
            and conn.type == socket.SOCK_SEQPACKET and not conn.get_inheritable()
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
            and ipc.peer(conn) == expected)
    nonce = secrets.token_hex(32)
    conn.settimeout(_remaining(pin))
    ipc.send(conn, dict(pair=digest(asdict(pin)), nonce=nonce, issuer=server))
    conn.settimeout(_remaining(pin))
    row = _receive(conn, expected)
    other = row["nonce"]
    require(re.fullmatch("[a-f0-9]{64}", other) and nonce != other and
            ipc.encode(row) == ipc.encode(dict(pair=digest(asdict(pin)), nonce=other, issuer=not server)))
    proof = digest([asdict(pin), nonce, other] if server else [asdict(pin), other, nonce])
    conn.settimeout(_remaining(pin))
    ipc.send(conn, dict(proof=proof))
    conn.settimeout(_remaining(pin))
    require(_receive(conn, expected) == dict(proof=proof) and ipc.peer(conn) == expected)
    _remaining(pin)


@contextmanager
def _connected(scope, server):
    pin = INSTALLATION
    require(_ONCE.acquire(blocking=False))
    expected, owner, directory = _check(pin, scope, server)
    with ExitStack() as stack:
        pid = os.pidfd_open(expected[0])
        stack.callback(os.close, pid)
        if server:
            with ipc.channel() as listener:
                listener.bind(str(_PATH))
                entry = _PATH.lstat()
                try:
                    require(os.path.samestat(entry, _node(directory, owner)))
                    listener.listen(1)
                    listener.settimeout(_remaining(pin))
                    conn = stack.enter_context(listener.accept()[0])
                finally:
                    listener.close()
                    require(os.path.samestat(directory, _DIR.lstat()) and os.path.samestat(entry, _PATH.lstat())
                            and stat.S_ISSOCK(entry.st_mode) and entry.st_uid == owner[0])
                    _PATH.unlink()
        else:
            _node(directory, owner)
            conn = stack.enter_context(ipc.channel())
            conn.settimeout(_remaining(pin))
            conn.connect(str(_PATH))
        _exchange(conn, pin, expected, server)
        require(not select.select([pid], [], [], 0)[0] and not os.path.lexists(_PATH)
                and _check(pin, scope, server)[0] == expected)
        yield conn


@contextmanager
def dispatch(scope):
    """Use only inside the pinned writer-dispatch process."""
    with _connected(scope, False) as conn:
        yield conn


def issuer(scope):
    """Run in the isolated issuer. Close the listener before either peer proceeds."""
    import issuer_projection
    with _connected(scope, True) as conn:
        require(select.select([conn], [], [], 600)[0])
        issuer_projection.serve(conn, expected_scope=scope)
