"""Single-bucket reservation held by the independent cutoff service only.

Use one pre-opened permanent directory across all attempts and sources. The
service owns the descriptor for its lifetime. Never reopen to issue, or
reconstruct authority after a crash. The separate supervisor must retain the
watch through verified closure. No network, API credentials or reset method.
"""
from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
import stat
import threading
import time

import stage_provider as provider
from stage_ledger import canonical, require


class Reservation:
    def __init__(self, directory, window, attempt, watcher):
        self.fd, self.window, self.watch = directory, window, watcher
        self.pin = window.check(attempt)
        self.lock = threading.Lock()
        self.records = {}
        self.binding = self.parent = None
        self.stopped = self.failed = False
        self.limit = time.monotonic() + window.end - time.time()
        self._check()
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self._check()

    @contextmanager
    def _guard(self):
        with self.lock:
            try:
                yield
            except BaseException:
                self.stopped = True
                raise

    def _check(self):
        info = os.fstat(self.fd)
        require(not self.failed and stat.S_ISDIR(info.st_mode) and info.st_nlink >= 1
                and info.st_uid == self.window.uid == os.getuid() == os.geteuid()
                and stat.S_IMODE(info.st_mode) == 0o700
                and set(os.listdir(self.fd)) == set(self.records))
        for name, expected in self.records.items():
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
            try:
                row = os.fstat(fd)
                require(stat.S_ISREG(row.st_mode) and row.st_nlink == 1
                        and row.st_uid == info.st_uid and stat.S_IMODE(row.st_mode) == 0o600
                        and os.read(fd, len(expected) + 1) == expected)
            finally:
                os.close(fd)

    def _record(self, event, data):
        self._check()
        self.failed = True
        fd = os.open(event, os.O_CREAT | os.O_WRONLY | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=self.fd)
        try:
            require(os.write(fd, data) == len(data))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(self.fd)
        self.records[event] = data
        self.failed = False
        self._check()
        return True

    def reserve(self, pin, binding, request):
        with self._guard():
            require(not self.records and self.binding is None and pin == self.pin
                    and sha256(request).hexdigest() == binding)
            row = json.loads(request)
            baseline = row["baseline"]
            require(type(baseline) is list and 1 <= len(baseline) <= 5000
                    and sorted(set(map(provider._id, baseline))) == baseline
                    and provider._id(provider.PRINCIPAL) in baseline)
            name = "writer-2059-" + sha256(canonical([pin, provider.PRINCIPAL])).hexdigest()[:40]
            end = provider.datetime.fromtimestamp(self.window.end, provider.timezone.utc)
            body = dict(name=name, expires_on=end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        policies=[dict(effect="allow", resources=provider.RESOURCE,
                                       permission_groups=[dict(id=provider._id(provider.GROUP))])])
            require(request == canonical(dict(pin=pin, principal=provider.PRINCIPAL,
                    account=provider.ACCOUNT, body=body, baseline=baseline, end=self.window.end)))
            self.binding, self.before = binding, frozenset(baseline)
            self._record("request", request)
            require(self.watch.reserve(binding, request) is True)
            return self._current(binding)

    def _same(self, binding):
        self._check()
        require(self.binding is not None and binding == self.binding and "request" in self.records)

    def _current(self, binding):
        self._same(binding)
        require(not self.stopped and self.watch.current(binding) is True
                and time.monotonic() < self.limit and self.window.start <= time.time() < self.window.end)
        return True

    def current(self, binding):
        with self._guard():
            return self._current(binding)

    # These submission and response methods are private to the sole sender.
    def claim_post(self, binding):
        with self._guard():
            self._current(binding)
            require("watch-reserved" in self.records and "post-submit" not in self.records)
            return self._record("post-submit", canonical(binding))

    def received(self, binding, parent):
        with self._guard():
            self._same(binding)
            require("post-submit" in self.records and self.parent is None and provider._id(parent) not in self.before)
            self.parent = parent
            return self._record("received", canonical([binding, parent]))

    def verified_parent(self, binding, parent):
        with self._guard():
            self._current(binding)
            require(self.parent is not None and self.parent == parent
                    and "watch-active" in self.records and "seal" not in self.records)
            return True

    def claim_seal(self, binding, parent):
        with self._guard():
            self._current(binding)
            require(self.parent is not None and self.parent == parent
                    and "received" in self.records and "watch-active" in self.records and "seal" not in self.records)
            return self._record("seal", canonical([binding, parent]))

    def stop(self, binding):
        with self._guard():
            self._same(binding)
            self.stopped = True
            return "stop" in self.records or self._record("stop", canonical(binding))

    def revoke_once(self, binding, parent):
        with self._guard():
            self._same(binding)
            require("post-submit" in self.records and "stop" in self.records and "revoke" not in self.records
                    and provider._id(parent) not in self.before and self.parent in (None, parent)
                    and self.watch.owned_and_drained(binding, parent) is True)
            self.parent = parent
            return self._record("revoke", canonical([binding, parent]))

    def claim_delete(self, binding, parent):
        with self._guard():
            self._same(binding)
            require(self.stopped and self.parent == parent and "delete-submit" not in self.records
                    and self.records.get("revoke") == canonical([binding, parent]))
            return self._record("delete-submit", canonical([binding, parent]))

    def deleted(self, binding, parent):
        with self._guard():
            self._same(binding)
            require(self.parent == parent and "deleted" not in self.records
                    and self.records.get("delete-submit") == canonical([binding, parent]))
            return self._record("deleted", canonical([binding, parent]))

    def closed(self, binding, parent):
        with self._guard():
            self._same(binding)
            require("deleted" in self.records and "closed" not in self.records and self.parent == parent
                    and self.watch.denied(binding, parent) is True)
            return self._record("closed", canonical([binding, parent]))
