"""Independent single-window custody. Disabled, no credential reader or listener."""
from hashlib import sha256
import json
import os
import re
import secrets
import select
from threading import Event, get_ident
import time

import stage_provider as provider
from stage_reservation import Reservation
from stage_ledger import canonical, require


class Watch:
    """Construct only inside the protected reservation service.

    inventory exposes independent fixed GETs. evidence authenticates custody
    statements. broker is the resident owner, never the attended caller.
    """
    def __init__(self, directory, window, attempt, owner_pid, inventory, evidence, broker):
        require(type(window) is provider.custody.Window and 1170 <= window.end - window.start <= 1200
                and type(owner_pid) is int and owner_pid > 1 and owner_pid != os.getpid()
                and len({id(inventory), id(evidence), id(broker)}) == 3)
        self.api, self.evidence, self.broker = inventory, evidence, broker
        self.principal = provider._id(provider.PRINCIPAL)
        self.ledger = Reservation(directory, window, attempt, self)
        self.ready, self.done = Event(), Event()
        self.binding = self.parent = self.thread = None
        self.owner = os.pidfd_open(owner_pid)

    def _live(self):
        require(self.ready.is_set() and not self.done.is_set() and self.thread != get_ident()
                and self.owner >= 0 and not select.select([self.owner], [], [], 0)[0]
                and time.monotonic() < self.ledger.limit and self.principal == provider.PRINCIPAL
                and self.ledger.window.start <= time.time() < self.ledger.window.end)

    def _receipt(self, phase, expected):
        # Independent authenticated endpoint. No expected ID or values cross.
        nonce = secrets.token_hex(32)
        started = time.monotonic()
        row = self.evidence.read(self.binding, phase, nonce)
        require(0 <= time.monotonic() - started < 5 and canonical(row) == canonical(dict(
            binding=self.binding, phase=phase, nonce=nonce, principal=self.principal,
            end=self.ledger.window.end, **expected)))

    def _inventory(self, parent=None):
        rows = provider._inventory(self.api)
        expected = set(self.ledger.before)
        if parent is not None:
            expected.add(parent)
        require(set(rows) == expected and {k for k,v in rows.items() if v == self.body["name"]}
                == (set() if parent is None else {parent}))

    def _owned(self, parent):
        require(provider._id(parent) not in self.ledger.before and self.parent in (None, parent)
                and self.ledger.parent in (None, parent))
        self._receipt("created", dict(parent=parent, request_verified=True, exclusive=True))
        self._inventory(parent)
        provider._readback(self.api, parent, self.body)
        self.parent = parent

    # Reservation calls these four methods under its lock. Never expose them.
    def reserve(self, binding, request):
        self._live()
        require(self.binding is None and binding == self.ledger.binding == sha256(request).hexdigest()
                and request == self.ledger.records["request"])
        self.binding = binding
        self.body = json.loads(request)["body"]
        self._inventory()
        self.ledger._record("watch-intent", canonical(dict(binding=binding, end=self.ledger.window.end)))
        require(self.broker.arm(binding, request) is True)
        self._receipt("armed", dict(exclusive=True, external_cutoff=True, no_reissue=True))
        self._live()
        return self.ledger._record("watch-armed", canonical(binding))

    def current(self, binding):
        self._live()
        require(binding == self.binding and "watch-armed" in self.ledger.records
                and self.broker.current(binding) is True)
        self._live()
        return True

    def owned_and_drained(self, binding, parent):
        require(binding == self.binding and "watch-armed" in self.ledger.records)
        self._receipt("drained", dict(drained=True, no_reissue=True))
        self._owned(parent)
        return True

    def denied(self, binding, parent):
        require(binding == self.binding and parent == self.parent and parent is not None)
        self._inventory()
        self._receipt("denied", dict(parent=parent, drained=True, explicitly_denied=True,
                                     control_succeeded=True, no_reissue=True))
        return True

    def read(self, binding, phase, nonce):
        """Export only this method on the separate observer endpoint."""
        with self.ledger._guard():
            self.ledger._same(binding)
            require(binding == self.binding and re.fullmatch("[a-f0-9]{64}", nonce))
            result = dict(binding=binding, phase=phase, nonce=nonce, principal=self.principal,
                          name=self.body["name"], end=self.ledger.window.end,
                          inventory_complete=True, external_cutoff=True)
            if phase == "absent":
                require("revoke" in self.ledger.records and self.denied(binding, self.parent))
                result.update(parent=self.parent, absent=True, denied=True, drained=True)
            else:
                require(self.ledger._current(binding))
                if phase == "reserved":
                    require(self.ledger.parent is None)
                    self._inventory()
                    result.update(parent=None, absent=True, reserved=True)
                else:
                    require(phase == "active" and "watch-reserved" in self.ledger.records
                            and "received" in self.ledger.records)
                    self._owned(self.ledger.parent)
                    result.update(parent=self.parent, active=True, scope_verified=True)
                require(self.ledger._current(binding))
            self.ledger._record("watch-" + phase, canonical(result))
            return result

    def _lost(self):
        # Close issuance before looking up a possibly late provider receipt.
        # A consumed delete is never submitted again, even if its reply was lost.
        ledger = self.ledger
        binding = self.binding
        if binding is None:
            return
        try:
            ledger.stop(binding)
        finally:
            require(self.broker.drain(binding) is True)
        if "revoke" in ledger.records:
            # An earlier DELETE may already have reached Cloudflare. Verify
            # denial but never certify a missing receipt or send another DELETE.
            require(self.denied(binding, ledger.parent))
            require("closed" in ledger.records)
            return
        # Only the broker retaining the original authenticated POST can
        # identify its result. A name match or inventory delta cannot.
        parent = provider._id(self.broker.created(binding))
        require(ledger.revoke_once(binding, parent) is True)
        try:
            require(self.broker.revoke(binding, parent) is True)
        finally:
            require(self.denied(binding, parent))
        require(ledger.closed(binding, ledger.parent) is True)

    def supervise(self):
        """Independent thread must be running before reservation is admitted."""
        with self.ledger.lock:
            require(self.thread is None)
            self.thread = get_ident()
            self.ready.set()
        try:
            while True:
                with self.ledger.lock:
                    self.ledger._check()
                    if "closed" in self.ledger.records:
                        return True
                left = min(self.ledger.limit-time.monotonic(), self.ledger.window.end-time.time())
                if left <= 0 or select.select([self.owner], [], [], min(left, 0.25))[0]:
                    break
            return False
        finally:
            self.done.set()
            try:
                if "closed" not in self.ledger.records:
                    self._lost()
            finally:
                os.close(self.owner)
                self.owner = -1
