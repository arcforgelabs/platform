"""One-file owner bridge. No CLI, provider authority, release or reset operation.

Install the reviewed fence_socket helpers in the private operator environment.
Neither this module nor its bindings belong in the first-boot payload.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import os
import re
import select
import socket
import time

from fence_socket import channel, encode, peer, receive, send
import stage_owner as owner

require = owner.require


@dataclass(frozen=True)
class Window:
    source: str
    digest: str
    uid: int       # existing, independently supervised retirement identity
    start: int
    end: int

    def check(self, attempt):
        require(type(attempt) is owner.Attempt and type(self.uid) is int and self.uid>0
                and re.fullmatch("[a-f0-9]{40}",self.source) and re.fullmatch("[a-f0-9]{64}",self.digest)
                and type(self.start) is type(self.end) is int and self.start<=time.time()<self.end
                and attempt.source==self.source and attempt.digest==self.digest
                and attempt.host==owner.delivery.HOST
                and attempt.path==owner.delivery.PREFIX+self.digest+".json"
                and re.fullmatch("[a-f0-9]{64}",attempt.nonce))
        return sha256(encode(dict(window=vars(self),attempt=vars(attempt)))).hexdigest()


@dataclass(frozen=True)
class Grant:
    attempt: owner.Attempt
    expires: int
    writer: owner.delivery.Session
    reader: owner.delivery.Session

    def __repr__(self):
        return "<private boot grant>"


def _socket(sock):
    require(sock.family==socket.AF_UNIX and sock.type==socket.SOCK_SEQPACKET
            and sock.getsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED)==1)
    sock.settimeout(5)
    return peer(sock)


def _await_reply(conn, who, end, limit, budget):
    # One reply, no reconnect. Preserve the shorter send timeout.
    left = min(end - time.time(), limit - time.monotonic(), budget)
    require(left > 0)
    conn.settimeout(left)
    try:
        reply = receive(conn, who)
        require(time.time() < end and time.monotonic() < limit)
        return reply
    finally:
        conn.settimeout(5)


def serve(conn, window, cutoff):
    """Independent owner. One accepted Unix connection. Never receives a credential.

    cutoff.arm fsyncs a one-shot ledger and installs a separate hard expiry
    before acknowledging. cutoff.retire closes issuance and drains racing
    issuance by the same nonce, including requests with no reply.
    """
    with conn:
        require(os.getuid()==os.geteuid()==window.uid)
        who = _socket(conn)
        require(who[0]>0 and who[1]==0)
        pid = os.pidfd_open(who[0])
        try:
            # Bind the PID before accepting the kernel-authenticated request.
            row = receive(conn,who)
            attempt = owner.Attempt(**row["attempt"])
            pin = window.check(attempt)
            require(row==dict(attempt=vars(attempt),pin=pin))
            limit = time.monotonic() + window.end - time.time()
            normal = False
            try:
                require(cutoff.arm(attempt,window.end) is True)
                require(window.check(attempt)==pin and cutoff.armed(attempt) is True)
                send(conn,dict(armed=pin))
                while True:
                    remaining = min(limit-time.monotonic(),window.end-time.time())
                    if remaining<=0:
                        break
                    ready,_,_ = select.select([pid,conn],[],[],min(remaining,1))
                    if pid in ready:
                        break
                    if conn in ready:
                        if conn.recv(1,socket.MSG_PEEK):
                            normal = receive(conn,who)==dict(close=pin)
                        break
                    require(cutoff.armed(attempt) is True)
            finally:
                # An arm reply can also be lost. The external ledger must never
                # act on a different reservation or release the object fence.
                require(cutoff.retire(attempt) is True)
            if normal:
                send(conn,dict(closed=pin))
        finally:
            os.close(pid)


class Authority:
    """Only installed, authenticated owner capabilities. No ambient SDK credentials."""
    def __init__(self, window, endpoint, fence, issuer):
        require(type(window) is Window and fence is not issuer)
        self.window, self.endpoint = window, endpoint
        self.fence, self.issuer = fence, issuer
        self.attempt = self.pin = self.conn = None
        self.expiry = 0
        self.used = self.lost = False

    def reserve(self, attempt):
        require(self.attempt is None and os.getuid()==os.geteuid()==0
                and owner.SOURCE==self.window.source and owner.DIGEST==self.window.digest
                and "SSLKEYLOGFILE" not in os.environ)
        start = time.monotonic()
        self.attempt, self.pin = attempt, self.window.check(attempt)
        self.limit = start + min(1200, self.window.end - time.time())
        return self.fence.reserve(attempt) is True

    def exclusive(self, attempt):
        require(not self.lost and attempt==self.attempt)
        try:
            require(self.fence.exclusive(attempt) is True)
            if self.conn is not None:
                require(self.window.check(attempt)==self.pin
                        and time.time()<self.expiry and "SSLKEYLOGFILE" not in os.environ
                        and not select.select([self.conn],[],[],0)[0]
                        and self.issuer.current(attempt) is True)
            return True
        except BaseException:
            self.lost = True
            raise

    def boot_verified(self, attempt):
        return self.exclusive(attempt) and self.fence.boot_verified(attempt) is True

    def absent(self, attempt):
        return self.exclusive(attempt) and self.fence.absent(attempt) is True

    @contextmanager
    def credentials(self, attempt):
        require(not self.used and self.exclusive(attempt) and self.window.check(attempt)==self.pin)
        self.used = True
        with channel() as conn:
            conn.settimeout(5)
            conn.connect(self.endpoint)
            who = _socket(conn)
            require(who[1]==self.window.uid)
            send(conn,dict(attempt=vars(attempt),pin=self.pin))
            require(_await_reply(conn, who, self.window.end, self.limit, 120)==dict(armed=self.pin))
            self.conn, self.expiry = conn, self.window.end
            try:
                require(self.window.check(attempt)==self.pin and self.exclusive(attempt))
                # Last local check after all callbacks. The issuer must still
                # atomically deny an abandoned reservation and drain races.
                require(not select.select([conn],[],[],0)[0])
                with self.issuer.credentials(attempt) as grant:
                    require(type(grant) is Grant and grant.attempt==attempt
                            and type(grant.expires) is int and time.time()<grant.expires<=self.window.end
                            and grant.expires==grant.writer.expires and grant.reader.expires<=grant.expires)
                    owner.delivery.check_pair(attempt.path,grant.writer,grant.reader)
                    self.expiry = grant.expires
                    require(self.exclusive(attempt))
                    yield grant.writer,grant.reader
            finally:
                self.conn = None
                send(conn,dict(close=self.pin))
                require(_await_reply(conn, who, self.window.end, self.limit, 760)==dict(closed=self.pin))


def deliver(window, endpoint, fence, issuer, retirement):
    """Bind from a reviewed private installation only. PRIVATE_PLAN stays independent."""
    require(owner.AUTHORITY is owner.RETIREMENT is None and owner.route()
            and retirement is not issuer and retirement is not fence and callable(retirement.verified))
    if owner.PLAN_LINK is not None:
        custody = owner.PLAN_LINK.custody
        require(custody is not None and custody is not issuer and custody is not fence
                and custody is not retirement)
    owner.AUTHORITY = Authority(window,endpoint,fence,issuer)
    owner.RETIREMENT = retirement
    return owner.deliver()
