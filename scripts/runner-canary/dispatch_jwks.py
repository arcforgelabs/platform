"""Fixed public signing-key read across the dispatch sandbox boundary.

The isolated host helper owns the fixed local listener. No CLI, URL input,
credential, cache or general fetch operation. One request per connection.
"""
from array import array
from contextlib import contextmanager
import json
import os
import pwd
import re
import secrets
import socket
import stat
import time

import dispatch_channel as channel
import fence_socket as ipc
from github_evidence import _unique
from install_service import require
from supervised_install import canonical


PATH = "/run/writer-jwks/keys.sock"
_LIMIT = 131072


def _identity(local, remote, peer):
    require(os.getuid() == os.geteuid() == ipc.account(local) != ipc.account(remote) == peer[1]
            and peer[0] > 1 and peer[0] != os.getpid())


def _peer(conn, host):
    require(type(conn) is socket.socket and conn.family == socket.AF_UNIX
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
            and not conn.get_inheritable() and (conn.getsockname() if host else conn.getpeername()) == PATH)
    peer = ipc.peer(conn)
    roles = ("writer-jwks", "writer-dispatch")
    _identity(*(roles if host else roles[::-1]), peer)
    return peer


def _receive(conn, peer, deadline, size):
    channel._timeout(conn, deadline)
    data, extra, flags, _ = conn.recvmsg(size, socket.CMSG_SPACE(ipc.CREDENTIALS.size), socket.MSG_CMSG_CLOEXEC)
    for level, kind, raw in extra:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            for fd in array("i", raw):
                os.close(fd)
    require(data and time.monotonic() < deadline and not flags & ~socket.MSG_CMSG_CLOEXEC
            and extra == [(socket.SOL_SOCKET, socket.SCM_CREDENTIALS, ipc.CREDENTIALS.pack(*peer))])
    row = json.loads(data, object_pairs_hook=_unique)
    require(type(row) is dict and canonical(row) == data)
    return row


def _public(keys):
    # Only project fields used to verify the existing GitHub RS256 proof.
    require(type(keys) is list and 0 < len(keys) <= 64)
    result = []
    for key in keys:
        require(type(key) is dict and key["kty"] == "RSA" and key["use"] == "sig"
                and key.get("alg", "RS256") == "RS256"
                and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", key["kid"])
                and re.fullmatch(r"[A-Za-z0-9_-]{342,1366}", key["n"])
                and re.fullmatch(r"[A-Za-z0-9_-]{1,16}", key["e"]))
        result.append({name: key[name] for name in ("kid", "kty", "use", "n", "e")})
    require(len({k["kid"] for k in result}) == len(result))
    return result


def _directory():
    # Preprovision the directory under /run with group inheritance. The
    # helper never needs membership of the dispatch group or a chown grant.
    parent = os.path.dirname(PATH)
    info = os.lstat(parent)
    uid = ipc.account("writer-jwks")
    gid = pwd.getpwnam("writer-dispatch").pw_gid
    require(uid == os.getuid() == os.geteuid() != ipc.account("writer-dispatch")
            and gid > 0 and os.path.realpath(parent) == parent
            and stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o2750
            and info.st_uid == uid and info.st_gid == gid)
    return uid, gid


@contextmanager
def listener():
    """Host only. Never replace a stale or already bound endpoint."""
    uid, gid = _directory()
    with ipc.channel() as sock:
        sock.bind(PATH)
        original = os.lstat(PATH)
        require(stat.S_ISSOCK(original.st_mode) and original.st_uid == uid and original.st_gid == gid)
        try:
            os.chmod(PATH, 0o660)
            require(stat.S_IMODE(os.lstat(PATH).st_mode) == 0o660)
            sock.listen(2)
            yield sock
        finally:
            sock.close()
            require(_directory() == (uid, gid) and os.path.samestat(original, os.lstat(PATH)))
            os.unlink(PATH)


def serve_one(conn):
    """Called only by a separately installed helper accepting as writer-jwks."""
    with conn:
        deadline = time.monotonic() + 3
        peer = _peer(conn, True)
        row = _receive(conn, peer, deadline, 128)
        require(set(row) == {"nonce"} and re.fullmatch("[a-f0-9]{64}", row["nonce"]))
        keys = channel._bounded(lambda: channel._metadata(channel.JWKS)["keys"], deadline)
        response = canonical(dict(nonce=row["nonce"], keys=_public(keys)))
        require(len(response) <= _LIMIT and _peer(conn, True) == peer)
        channel._timeout(conn, deadline)
        require(conn.send(response) == len(response))


def read(deadline):
    """Dispatch side. Never export a job token, run identifier or URL."""
    deadline = min(deadline, time.monotonic() + 3)
    nonce = secrets.token_hex(32)
    with ipc.channel() as conn:
        channel._timeout(conn, deadline)
        conn.connect(PATH)
        peer = _peer(conn, False)
        channel._timeout(conn, deadline)
        ipc.send(conn, {"nonce": nonce})
        row = _receive(conn, peer, deadline, _LIMIT)
        require(set(row) == {"nonce", "keys"} and row["nonce"] == nonce and _peer(conn, False) == peer)
        keys = _public(row["keys"])
        require(keys == row["keys"] and time.monotonic() < deadline)
        return keys
