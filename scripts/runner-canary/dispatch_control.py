"""Disabled, nonce-only phase checks. No network, socket creation or new key.

An installer must supply a connected local channel between the two named
accounts, plus the observer's existing authenticated GitHub and issuer audit
feeds. The dispatcher cannot provide the order, select a phase or sign it.
"""
import os
import re
import secrets
import select
import socket
from threading import Lock
import time

import fence_socket as ipc
from restore_collector import SOURCES
from restore_service import authenticated
from supervised_install import canonical
import writer_release


def require(ok):
    if not ok:
        raise PermissionError("Independent phase unavailable")


def _digest(value):
    return type(value) is str and re.fullmatch("[a-f0-9]{64}", value) and int(value, 16)


def _order(order):
    phase, run, source, operation, scope, fence = order
    require(phase in ("release", "writer") and operation in ("create", "remove")
            and type(run) is str and re.fullmatch("[1-9][0-9]{0,19}", run)
            and type(source) is str and re.fullmatch("[0-9a-f]{40}", source)
            and _digest(scope) and _digest(fence))
    return phase, run, source, operation, scope, fence


def _peer(conn, local, remote):
    require(type(conn) is socket.socket and conn.family == socket.AF_UNIX
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1)
    who = ipc.peer(conn)
    require(who[0] > 0 and os.geteuid() == ipc.account(local) != ipc.account(remote) == who[1])
    return who


def _timeout(conn, deadline):
    left = deadline - time.monotonic()
    require(left > 0)
    conn.settimeout(left)


class Control:
    """Only the dispatch account. Retire the channel on timeout, EOF or ambiguity."""

    def __init__(self, conn):
        self._peer = _peer(conn, "writer-dispatch", "writer-observer")
        self._conn = conn
        self._lock = Lock()

    def ready(self):
        conn = self._conn
        return (not self._lock.locked() and conn.fileno() >= 0
                and self._peer == _peer(conn, "writer-dispatch", "writer-observer")
                and select.select([conn], [conn], [conn], 0) == ([], [conn], []))

    def __call__(self, nonce, deadline):
        require(self._lock.acquire(blocking=False))
        conn = self._conn
        try:
            require(_digest(nonce) and self._peer == _peer(conn, "writer-dispatch", "writer-observer"))
            deadline = min(deadline, time.monotonic() + 1.5)
            _timeout(conn, deadline)
            ipc.send(conn, dict(nonce=nonce))
            _timeout(conn, deadline)
            data = ipc.receive(conn, self._peer)
            order = _order(data["order"])
            require(data == dict(nonce=nonce, order=list(order)) and time.monotonic() < deadline)
            return nonce, (order,)
        except BaseException:
            conn.close()
            raise
        finally:
            self._lock.release()


class Observer:
    """One active pilot attempt. A new attempt requires a new local observation.

    collect(challenge, deadline) requests current evidence from the pinned
    feeds. GitHub must independently verify one live protected workflow phase
    and its dispatch. The issuer must independently verify the absence of
    custody at release or an open, verified Staff window for writer.
    No job or dispatch field is supplied to either feed.
    """

    def __init__(self, conn, installation, delegation, pins, audit_key, collect):
        self._peer = _peer(conn, "writer-observer", "writer-dispatch")
        require(_digest(installation) and _digest(delegation) and installation != delegation
                and type(pins) is dict and set(pins) == set(SOURCES) and callable(collect))
        keys = (*pins.values(), audit_key)
        require(all(type(k) is bytes and len(k) == 32 and any(k) for k in keys)
                and len(set(keys)) == len(keys))
        self._pins = {name: pins[name] for name in ("github", "issuer")}
        self._installation, self._delegation = installation, delegation
        self._conn, self._collect = conn, collect
        self._previous = None
        self._lock = Lock()

    def _observe(self, deadline):
        require(writer_release.DELEGATION_SHA256 == self._delegation)
        common = dict(installation=self._installation, delegation=self._delegation,
                      nonce=secrets.token_hex(32), as_of=int(time.time()))
        observed = {}
        for name, reply in self._collect(dict(common), deadline):
            require(name in self._pins and name not in observed and time.monotonic() < deadline)
            row = authenticated(self._pins[name], b"live-pilot-phase/v1", reply)
            expected = dict(common, channel=name, complete=True, paused=False, current=True, uncertain=[])
            if name == "github":
                order = _order(row["order"])
                expected.update(order=list(order), original_dispatch=True, run_attempt=1, live_jobs=1,
                                workflow="runner-canary-write.yml", ref="refs/heads/main")
            elif row["custody"] == "inactive":
                # No issuer reservation exists until the release job finishes.
                order = None
                expected.update(custody="inactive", attempts=0)
            else:
                order = _order(row["order"])
                expected.update(order=list(order), attempts=1, reviewed=True, custody="staff-verified")
            require(canonical(row) == canonical(expected))
            observed[name] = order
        require(observed.keys() == self._pins.keys())
        order = observed["github"]
        require(observed["issuer"] == (order if order[0] == "writer" else None))
        require(0 <= time.time() - common["as_of"] < 3 and self._delegation == writer_release.DELEGATION_SHA256)
        if self._previous is not None:
            require(order[1:] == self._previous[1:] and (self._previous[0] != "writer" or order[0] == "writer"))
        else:
            require(order[0] == "release")
        self._previous = order
        return order

    def serve_one(self):
        """Invoke on readable connection only. Failure retires this channel."""
        require(self._lock.acquire(blocking=False))
        conn = self._conn
        try:
            deadline = time.monotonic() + 1.5
            require(self._peer == _peer(conn, "writer-observer", "writer-dispatch"))
            _timeout(conn, deadline)
            request = ipc.receive(conn, self._peer)
            require(set(request) == {"nonce"} and _digest(request["nonce"]))
            order = self._observe(deadline)
            _timeout(conn, deadline)
            ipc.send(conn, dict(nonce=request["nonce"], order=list(order)))
        except BaseException:
            conn.close()
            raise
        finally:
            self._lock.release()
