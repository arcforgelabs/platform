"""Disabled one-object cutoff authority and issuer-side client. No endpoints."""
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
import re
import stat
import threading
import time

import stage_custody as custody

require = custody.require


def canonical(row):
    return json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii")


class Cutoff:
    """Only the independent custody service owns the private directory and cutoff."""
    def __init__(self, directory, window, parent, expiry, observer):
        require(type(window) is custody.Window and os.getuid() == os.geteuid() == window.uid
                and window.uid > 0 and re.fullmatch("[a-f0-9]{32}", parent)
                and 1170 <= window.end - window.start <= 1200 and expiry is not observer)
        info = os.fstat(directory)
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == window.uid
                and stat.S_IMODE(info.st_mode) == 0o700)
        # Provision once on a private, rollback-protected local filesystem.
        # Existing records mean reconciliation only. Never reconstruct a lease.
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not os.listdir(directory))
        self.directory, self.window, self.parent = directory, window, parent
        self.expiry, self.observer = expiry, observer
        self.lock = threading.Lock()
        self.attempt = self.pin = None
        self.active = self.closed = self.certified = False
        self.step = 0
        self.receipts = []
        self.records = {}

    def _record(self, event, **details):
        data = canonical(dict(event=event, pin=self.pin, parent=self.parent, **details))
        fd = os.open(event, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=self.directory)
        try:
            require(os.write(fd, data) == len(data))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(self.directory)
        self.records[event] = data

    def arm(self, attempt, end):
        with self.lock:
            require(self.attempt is None and not self.closed and end == self.window.end)
            self.pin = self.window.check(attempt)
            self.attempt = attempt
            self.deadline = time.monotonic() + end - time.time()
            self._record("intent", attempt=vars(attempt), window=vars(self.window))
            # No credential access before independent hard expiry and no-reissue
            # are durable. A lost acknowledgement is still a retirement obligation.
            require(self.expiry.arm(self.pin, self.parent, end) is True)
            self._record("armed")
            self.active = True
            return self._check(self.pin, self.parent)

    def _check(self, pin, parent):
        try:
            require(self.active and not self.closed and (pin, parent) == (self.pin, self.parent)
                    and self.expiry.armed(pin, parent, self.window.end) is True
                    and self.window.check(self.attempt) == pin and time.monotonic() < self.deadline)
            return True
        except BaseException:
            self.active = False
            raise

    def armed(self, attempt):
        with self.lock:
            require(self.attempt == attempt)
            return self._check(self.pin, self.parent)

    def current(self, pin, parent):
        with self.lock:
            return self._check(pin, parent)

    def _request(self, data):
        require(self.step < 4 and type(data) is bytes)
        writer = self.step < 2
        ttl = 1140 if writer else 1100
        actions = ["GetObject", "PutObject", "DeleteObject"] if writer else ["GetObject"]
        require(data == canonical(dict(bucket="arcforge-platform-tfstate-writer-restore",
            objects=["boot/" + self.window.digest + ".json"], actions=actions,
            parentAccessKeyId=self.parent, ttlSeconds=ttl)))
        return ttl

    def begin(self, pin, parent, data):
        with self.lock:
            try:
                self._check(pin, parent)
                ttl = self._request(data)
                require(self.step in (0, 2) and int(time.time()) + ttl + 30 <= self.window.end)
                self.started = int(time.time())
                self._record("begin-" + str(self.step), request=sha256(data).hexdigest())
                self.step += 1
                return self._check(pin, parent)
            except BaseException:
                self.active = False
                raise

    def issued(self, pin, parent, data, fingerprint, upper):
        with self.lock:
            try:
                self._check(pin, parent)
                ttl = self._request(data)
                require(self.step in (1, 3) and re.fullmatch("[a-f0-9]{64}", fingerprint)
                        and type(upper) is int and self.started + ttl <= upper <= self.window.end
                        and fingerprint not in {value[0] for value in self.receipts})
                self._record("issued-" + str(self.step), fingerprint=fingerprint, upper=upper)
                self.receipts.append((fingerprint, upper))
                self.step += 1
                return self._check(pin, parent)
            except BaseException:
                self.active = False
                raise

    def retire(self, attempt):
        with self.lock:
            require(self.attempt == attempt and not self.closed)
            # A failed final custody check can leave both receipts present.
            eligible = self.active is True and self.step == 4 and len(self.receipts) == 2
            self._retirement = threading.Event()
            self.closed, self.active = True, False
        # The issuer may still hold a busy vault while awaiting current or
        # issued. Reject that callback immediately so the vault can drain.
        # No admitted step can mutate the receipts after closed is latched.
        try:
            try:
                try:
                    self._record("closing", step=self.step)
                finally:
                    # Loss of local storage must never suppress the remote cutoff.
                    require(self.expiry.retire(self.pin, self.parent, self.window.end) is True)
                self._record("cutoff", step=self.step)
            finally:
                # Always request independent inventory and denial, including
                # incomplete issuance, lost cutoff replies and journal faults.
                # A positive answer cannot erase a previous exception.
                denied = self.observer.denied(self.pin, self.parent, tuple(self.receipts))
            require(eligible and denied is True)
            self._record("retired")
            with self.lock:
                self.certified = True
            return True
        finally:
            self._retirement.set()

    def verified(self, attempt):
        with self.lock:
            if not self.closed or attempt != self.attempt:
                return False
            settled = self._retirement
        if not settled.is_set():
            left = max(0, min(self.deadline - time.monotonic(), self.window.end - time.time()))
            if not settled.wait(left):
                return False
        with self.lock:
            return self.certified and self.closed and attempt == self.attempt


class IssuerPort:
    """Issuer-side only. Remote exposes current, begin and issued, never retirement."""
    def __init__(self, remote, source):
        require(remote is not source)
        self.remote, self.source = remote, source

    def current(self, pin, parent):
        return self.remote.current(pin, parent) is True

    @contextmanager
    def authorize(self, pin, parent, data):
        require(self.remote.begin(pin, parent, data) is True)
        with self.source.open_once(pin, parent, data) as bearer:
            require(self.current(pin, parent))
            yield bearer

    def issued(self, pin, parent, data, fingerprint, upper):
        return self.remote.issued(pin, parent, data, fingerprint, upper) is True
