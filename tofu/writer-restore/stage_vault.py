"""One parent held by the private credential issuer for one boot object.

The supervised issuer is a separate process. Only the owner port can seal
or drain, only the fixed session adapter uses open_once. No external CLI.
"""
from contextlib import contextmanager
import re
from threading import Lock
import time

from stage_ledger import canonical, require
from stage_parent import ParentProbe
from stage_sessions import BUCKET, delivery


class Vault:
    def __init__(self, window, attempt, binding, parent, authority):
        require(1170 <= window.end - window.start <= 1200)
        self._lock = Lock()
        self._window, self._attempt = window, attempt
        self._pin = window.check(attempt)
        require(re.fullmatch("[a-f0-9]{64}", binding) and re.fullmatch("[a-f0-9]{32}", parent))
        self._binding, self._parent, self._authority = binding, parent, authority
        self._until = time.monotonic() + window.end - time.time()
        self._value = None
        self._stopped = self._busy = False
        self._index = 0

    def __reduce__(self):
        raise TypeError("Private issuer")

    def _stop(self):
        self._stopped = True
        self._value = None

    @contextmanager
    def _guard(self):
        with self._lock:
            try:
                yield
            except BaseException:
                self._stop()
                raise

    def _active(self, binding):
        require(not self._stopped and self._binding == binding
                and self._authority.current(binding) is True
                and self._window.check(self._attempt) == self._pin
                and time.monotonic() < self._until)

    def seal_once(self, binding, pin, parent, end, value):
        with self._guard():
            self._active(binding)
            require((pin, parent, end) == (self._pin, self._parent, self._window.end)
                    and self._index == 0 and self._value is None
                    and type(value) is str and value != parent
                    and re.fullmatch("[A-Za-z0-9_-]{32,200}", value))
            require(self._authority.claim_seal(binding, parent) is True)
            self._active(binding)
            self._value = value
            return True

    def current(self, binding):
        with self._guard():
            self._active(binding)
            return self._value is not None or self._index == 2

    @contextmanager
    def open_once(self, pin, parent, data):
        with self._guard():
            self._active(self._binding)
            require((pin, parent) == (self._pin, self._parent) and self._value is not None
                    and not self._busy and self._index < 2 and type(data) is bytes)
            actions, ttl = ((delivery.WRITE, 1140), (delivery.READ, 1100))[self._index]
            require(data == canonical(dict(bucket=BUCKET, objects=["boot/" + self._window.digest + ".json"],
                                         actions=actions, parentAccessKeyId=parent, ttlSeconds=ttl))
                    and time.time() + ttl + 30 <= self._window.end)
            self._index += 1
            self._busy = True
            value = self._value
            if self._index == 2:
                self._value = None
        ok = False
        try:
            yield value
            ok = True
        finally:
            value = None
            with self._guard():
                self._busy = False
                if not ok:
                    self._stop()
                else:
                    self._active(self._binding)

    def drain(self, binding):
        with self._guard():
            self._stop()
            require(binding == self._binding)
            return not self._busy


class OwnerPort:
    """Stable issuer endpoint installed before provider POST. Never replace on loss."""
    def __init__(self, window, attempt, authority):
        self._window, self._attempt, self._authority = window, attempt, authority
        self._lock = Lock()
        self._vault = None
        self._stopped = False
        self._probe = None

    def seal_once(self, binding, pin, parent, end, value):
        with self._lock:
            require(not self._stopped and self._vault is None)
            self._stopped = True
            self._vault = Vault(self._window, self._attempt, binding, parent, self._authority)
            require(self._vault.seal_once(binding, pin, parent, end, value) is True)
            try:
                probe = ParentProbe(self._window, self._attempt, parent, value)
                require(probe.before() is True)
                self._probe = probe
            except BaseException:
                self._vault.drain(binding)
                raise
            self._stopped = False
            return True

    def denied(self, pin, parent, nonce):
        # Called exactly once by the watcher, after drain and confirmed deletion.
        # No ledger or broker callback while handling this request.
        with self._lock:
            probe, self._probe = self._probe, None
            require(probe is not None and self._stopped and self._vault is not None
                    and self._vault._stopped and not self._vault._busy and self._vault._value is None
                    and pin == self._window.check(self._attempt) and parent == self._vault._parent
                    and re.fullmatch("[a-f0-9]{64}", nonce))
        return probe.denied() is True

    def current(self, binding):
        with self._lock:
            require(not self._stopped and self._vault is not None)
            return self._vault.current(binding)

    def open_once(self, pin, parent, data):
        with self._lock:
            require(not self._stopped and self._vault is not None)
            return self._vault.open_once(pin, parent, data)

    def drain(self, binding):
        with self._lock:
            self._stopped = True
            return self._vault is None or self._vault.drain(binding)
