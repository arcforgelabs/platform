"""One disabled proof socket provider per pilot. No bind, listen or public port."""
from contextlib import contextmanager
import os
import re
import select
import socket
from threading import Event, Lock, Thread, Timer, current_thread
import time

import dispatch_channel as channel
from fence_socket import account


TAGS = {("tag:writer-proof",): "release",
        ("tag:runner-canary-plan", "tag:writer-proof"): "writer"}
_LIFETIME = 30 * 60
_LIMIT = 64


def require(ok):
    if not ok:
        raise PermissionError("Private proof socket unavailable")


def _listener(sock, address):
    # The OS owns setup. Accept only a non-inheritable, isolated Tailscale
    # TCP socket, never an unspecified interface or an HTTP forwarding proxy.
    require(os.geteuid() == account("writer-dispatch") and type(sock) is socket.socket
            and sock.family == socket.AF_INET and channel._private(address)
            and sock.getsockname() == (address, channel.PORT) and not sock.get_inheritable()
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_PROTOCOL) == socket.IPPROTO_TCP
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT) == 0
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16) == b"tailscale0\0")


class Provider:
    """Exclusive ownership of one already listening fd. Never reusable."""

    def __init__(self, listener, address, scope):
        _listener(listener, address)
        require(re.fullmatch("[a-f0-9]{64}", scope) and int(scope, 16))
        self.scope = scope
        self.address = address
        self._listener = listener
        self._stopped = Event()
        self._drain = Event()
        self._clean = Event()
        self._lock = Lock()
        self._active = self._worker = self._pending = None
        self._peers = {}
        self._until = 0

    def current(self):
        if self._stopped.is_set() or self._drain.is_set() or time.monotonic() >= self._until:
            return False
        try:
            _listener(self._listener, self.address)
        except Exception:
            self._stopped.set()
            return False
        return not self._stopped.is_set() and not self._drain.is_set()

    def session(self):
        with self._lock:
            require(current_thread() is self._worker and self.current() and self._active is not None)
            return self._active

    def owns(self, session):
        with self._lock:
            return session is not None and session is self._active and self.current()

    def seal(self):
        """Stop intake and join while the supervisor still holds the attempt."""
        with self._lock:
            require(self.current() and self._active is None and set(self._peers) == {"release", "writer"})
            self._drain.set()
        self._worker.join(timeout=2)
        require(not self._worker.is_alive() and self._clean.is_set())
        return True

    def check_peer(self, endpoint, device, tags):
        """The bounded whois reader must resolve this same connected peer."""
        require(self.current() and re.fullmatch("[A-Za-z0-9_-]{1,128}", device) and tags in TAGS)
        phase = TAGS[tags]
        with self._lock:
            require(self._active is not None and self._active.getpeername() == endpoint
                    and self.current() and self._pending in (None, (device, phase)))
            if phase == "release":
                require("writer" not in self._peers)
            else:
                require("release" in self._peers and self._peers["release"] != device)
            require(self._peers.get(phase, device) == device)
            self._pending = (device, phase)

    def admit(self, enrollment):
        """Pin only after TLS, nonce-bound GitHub identity and a live recheck."""
        with self._lock:
            require(current_thread() is self._worker and self.current() and self._active is not None
                    and self._pending == (enrollment.device, enrollment.job))
            self._peers[enrollment.job] = enrollment.device

    def _stop(self):
        self._stopped.set()
        with self._lock:
            if self._active is not None:
                try:
                    self._active.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def _one(self, conn, handle):
        channel._addresses(conn, self.address, True)
        # TLS wraps and detaches the original descriptor. Keep an independent
        # shutdown handle so expiry and scope exit can interrupt blocked I/O.
        with conn.dup() as interrupt:
            with self._lock:
                require(self.current() and self._active is None)
                self._active, self._pending = interrupt, None
            watchdog = Timer(min(12, max(0, self._until - time.monotonic())), self._stop)
            watchdog.daemon = True
            watchdog.start()
            try:
                handle(conn)
            except BaseException:
                self._stop()
                raise
            finally:
                watchdog.cancel()
                watchdog.join(timeout=1)
                require(not watchdog.is_alive())
                with self._lock:
                    self._active = self._pending = None

    def _run(self, handle):
        try:
            count = 0
            while self.current():
                if not select.select([self._listener], [], [], 0.1)[0]:
                    continue
                require(count < _LIMIT)
                _listener(self._listener, self.address)
                conn, _ = self._listener.accept()
                with conn:
                    count += 1
                    self._one(conn, handle)
            if self._drain.is_set() and not self._stopped.is_set() and time.monotonic() < self._until:
                _listener(self._listener, self.address)
                self._listener.close()
                self._clean.set()
        except Exception:
            # No retry and no exception details exposed to the service log.
            pass
        finally:
            self._stop()
            self._listener.close()

    @contextmanager
    def __call__(self, handle):
        with self._lock:
            require(self._worker is None and callable(handle))
            self._worker = Thread(target=self._run, args=(handle,), daemon=True)
        try:
            _listener(self._listener, self.address)
            self._listener.setblocking(False)
            self._until = time.monotonic() + _LIFETIME
            self._worker.start()
            require(self.current())
            yield
            require(self._clean.is_set() or self.current())
        finally:
            self._stop()
            self._listener.close()
            if self._worker.ident is not None:
                self._worker.join(timeout=2)
                require(not self._worker.is_alive())
