"""One container, one TLS 1.3 session. No external URLs, filesystem keys or reconnect."""
import hashlib
import http.client
import os
import re
import ssl
import time
from threading import Lock

HOST = "console-2059.invalid"
PATH = "/release/53078342034/frame"
LIMIT = 4 * 1024 * 1024
WIRE = LIMIT + 65536


def check(ok):
    if not ok:
        raise ValueError("Private Console connection held")


def context(server, cert, key, peer):
    # Installed launcher supplies pre-opened sealed memory files. No OS trust store.
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    c.minimum_version = ssl.TLSVersion.TLSv1_3
    if server:
        c.num_tickets = 0
    c.verify_mode = ssl.CERT_REQUIRED
    c.options |= ssl.OP_NO_TICKET
    c.set_alpn_protocols(["console-2059"])
    c.load_cert_chain(cert, key)
    c.load_verify_locations(cadata=peer)
    return c


class Channel:
    def __init__(self, ctx, peer_sha256, deadline, server):
        check(type(deadline) is int and time.time() < deadline <= time.time()+1800
              and re.fullmatch("[0-9a-f]{64}",peer_sha256)
              and ctx.minimum_version == ssl.TLSVersion.TLSv1_3 and ctx.verify_mode == ssl.CERT_REQUIRED)
        self.rx, self.tx = ssl.MemoryBIO(), ssl.MemoryBIO()
        self.conn = ctx.wrap_bio(self.rx,self.tx,server_side=server,server_hostname=None if server else HOST)
        self.peer, self.deadline, self.pid = peer_sha256, deadline, os.getpid()
        self.until = time.monotonic()+deadline-time.time()
        self.lock = Lock()
        self.closed = self.ready = False
        self.count = 0

    def live(self):
        check(not self.closed and os.getpid() == self.pid and time.time() < self.deadline
              and time.monotonic() < self.until and self.count <= 64)

    def handshake(self):
        try:
            self.conn.do_handshake()
        except ssl.SSLWantReadError:
            return
        check(self.conn.selected_alpn_protocol()=="console-2059" and not self.conn.session_reused
              and hashlib.sha256(self.conn.getpeercert(True)).hexdigest()==self.peer)
        self.ready = True

    def write(self, body):
        check(self.ready and type(body) is bytes and 0 < len(body) <= LIMIT)
        check(self.conn.write(len(body).to_bytes(4,"big")+body)==4+len(body))

    def read(self):
        data = bytearray()
        while True:
            try:
                part = self.conn.read(16384)
            except ssl.SSLWantReadError:
                break
            check(part and len(data)+len(part) <= LIMIT+4)
            data.extend(part)
        check(self.rx.pending==0 and len(data)>4 and int.from_bytes(data[:4],"big")==len(data)-4)
        return bytes(data[4:])

    def serve(self, frame, dispatch):
        with self.lock:
            try:
                self.live()
                check(type(frame) is bytes and 0 < len(frame) <= WIRE)
                self.rx.write(frame)
                if not self.ready:
                    self.handshake()
                if self.ready:
                    self.count += 1
                    self.live()
                    data = self.read()
                    self.live()
                    self.write(dispatch(data))
                self.live()
                reply = self.tx.read()
                check(0 < len(reply) <= WIRE)
                return reply
            except BaseException:
                self.closed = True
                raise

    def call(self, data, exchange):
        with self.lock:
            try:
                self.live()
                if not self.ready:
                    self.handshake()
                    self.rx.write(exchange(self.tx.read()))
                    self.handshake()
                self.live()
                self.count += 1
                self.live()
                self.write(data)
                self.rx.write(exchange(self.tx.read()))
                self.live()
                return self.read()
            except BaseException:
                self.closed = True
                raise


def exchange(frame):
    # Only the private Worker intercept resolves this name. TLS is inside the body.
    check(type(frame) is bytes and 0 < len(frame) <= WIRE)
    c = http.client.HTTPConnection(HOST,timeout=12)
    try:
        c.request("POST", PATH, frame, {"Content-Type":"application/octet-stream"})
        r = c.getresponse()
        check(r.status==200 and r.getheader("Content-Type")=="application/octet-stream")
        body = r.read(WIRE+1)
        check(0 < len(body) <= WIRE)
        return body
    finally:
        c.close()
