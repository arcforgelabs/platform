"""Host-local lease protocol. One authenticated connection per attempt, no release RPC."""
from contextlib import contextmanager
import array
import json
import os
import pwd
import re
import socket
import struct
from uuid import UUID

PATH = "/run/writer-supervisor/fence.sock"
CREDENTIALS = struct.Struct("3i")


def require(ok):
    if not ok:
        raise PermissionError("Writer fence refused")


def account(name):
    uid = pwd.getpwnam(name).pw_uid
    require(uid > 0)
    return uid


def channel():
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
    return sock


def listener():
    require(os.geteuid() == account("writer-supervisor"))
    sock = channel()
    try:
        sock.bind(PATH)
        os.chmod(PATH, 0o660)
        sock.listen(16)
        return sock
    except Exception:
        sock.close()
        raise


def peer(sock):
    return CREDENTIALS.unpack(sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, CREDENTIALS.size))


def encode(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def send(sock, row):
    data = encode(row)
    require(sock.send(data) == len(data))


def receive(sock, expected):
    data, ancillary, flags, _ = sock.recvmsg(1024, socket.CMSG_SPACE(CREDENTIALS.size))
    for level, kind, payload in ancillary:
        if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
            for fd in array.array("i", payload):
                os.close(fd)
    require(data and flags == 0 and ancillary == [
        (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, CREDENTIALS.pack(*expected))])
    row = json.loads(data)
    require(type(row) is dict and data == encode(row))
    return row


def serve(conn, authority):
    """Run inside the supervisor. Peer role determines operation and target."""
    with conn:
        conn.settimeout(5)
        who = peer(conn)
        restore = account("writer-restore")
        dispatch = account("writer-dispatch")
        require(restore != dispatch and who[1] in (restore, dispatch))
        row = receive(conn, who)
        require(row["op"] == "acquire")
        if who[1] == restore:
            require(set(row) == {"op", "pin"})
            context = authority.exclusive(row["pin"])
        else:
            require(set(row) == {"op", "pin", "scope"} and type(row["scope"]) is str)
            context = authority.exclusive(row["pin"], row["scope"], target="pilot")
        with context as lease:
            require(lease.check() is True)
            send(conn, dict(identity=lease.identity, generation=lease.generation, pause_id=lease.pause_id))
            conn.settimeout(1800)
            while True:
                if not conn.recv(1, socket.MSG_PEEK):
                    return
                require(receive(conn, who) == {"op": "check"} and lease.check() is True)
                send(conn, {"current": True})


class RemoteLease:
    def __init__(self, sock, who):
        self.sock, self.who = sock, who
        row = receive(sock, who)
        require(set(row) == {"identity", "generation", "pause_id"}
                and re.fullmatch("[0-9a-f]{64}", row["identity"])
                and type(row["generation"]) is int and row["generation"] > 0
                and str(UUID(row["pause_id"])) == row["pause_id"] and UUID(row["pause_id"]).int)
        self.identity, self.generation, self.pause_id = row["identity"], row["generation"], row["pause_id"]

    def check(self):
        try:
            send(self.sock, {"op": "check"})
            row = receive(self.sock, self.who)
            require(set(row) == {"current"} and row["current"] is True)
            return True
        except Exception:
            self.sock.close()
            return False


class Client:
    @contextmanager
    def exclusive(self, pin, scope=None):
        with channel() as sock:
            sock.settimeout(5)
            sock.connect(PATH)
            who = peer(sock)
            require(who[1] == account("writer-supervisor"))
            request = dict(op="acquire", pin=pin)
            if scope is not None:
                request["scope"] = scope
            send(sock, request)
            yield RemoteLease(sock, who)
