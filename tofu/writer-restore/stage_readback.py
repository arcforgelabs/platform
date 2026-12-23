"""Fixed one-window readback inside the approved key service. No entry point."""
from hashlib import sha256
from pathlib import Path
import threading
import time
from types import SimpleNamespace

import stage_provider as provider
from stage_ledger import canonical, require


class Readback:
    """Private service object. Expose only matches over a pinned watcher channel."""

    def __init__(self, window, attempt, mint, api):
        require(type(window) is provider.custody.Window and 1170 <= window.end-window.start <= 1200
                and sha256(Path(mint.__file__).read_bytes()).hexdigest() == provider.MINT_SHA256
                and type(api) is mint.Api and api.account == mint.ACCOUNT_ID == provider.ACCOUNT
                and api.base == provider.BASE and api.curl == mint.CURL)
        self.window, self.attempt, self.api = window, attempt, api
        self.pin = window.check(attempt)
        self.end = time.monotonic() + window.end - time.time()
        self.principal = provider._id(provider.PRINCIPAL)
        self.group = provider._id(provider.GROUP)
        self.lock = threading.Lock()
        self.before = self.parent = self.binding = None
        self.failed = self.removed = False
        self._check()
        # Reconstruct the one allowed policy, never trust a supplied name or ID.
        budget = self._budget()
        try:
            self.body = provider._body(SimpleNamespace(window=window, mint=mint, api=api), self.pin)
        finally:
            provider._BROKER_END.reset(budget)
        self._check()

    def _check(self):
        require(time.monotonic() < self.end and self.window.check(self.attempt) == self.pin
                and self.api.base == provider.BASE and self.api.account == provider.ACCOUNT
                and self.principal == provider.PRINCIPAL and self.group == provider.GROUP)

    def _budget(self):
        end = min(self.end, time.monotonic() + self.window.end - time.time())
        deadline = int(end * 1e9)
        outer = provider._BROKER_END.get()
        return provider._BROKER_END.set(deadline if outer is None else min(outer, deadline))

    def matches(self, binding, phase, parent):
        """Only return a boolean. A failed check cannot certify a later success."""
        with self.lock:
            if self.failed:
                return False
            budget = self._budget()
            try:
                self._check()
                require(type(binding) is str and phase in ("before", "active", "removed"))
                if self.binding is not None:
                    require(binding == self.binding)
                provider._verified(self.api, self.principal)
                rows = provider._inventory(self.api, self._check)
                self._check()
                require(self.principal in rows)
                matches = [k for k, name in rows.items() if name == self.body["name"]]
                if phase == "before":
                    require(parent is None and not matches and self.parent is None and not self.removed)
                    request = canonical(dict(pin=self.pin, principal=self.principal, account=provider.ACCOUNT,
                                             body=self.body, baseline=sorted(rows), end=self.window.end))
                    require(sha256(request).hexdigest() == binding and self.before in (None, rows))
                    self.binding, self.before = binding, rows
                else:
                    require(self.before is not None and provider._id(parent) not in self.before
                            and self.parent in (None, parent))
                    if phase == "active":
                        require(not self.removed and matches == [parent]
                                and rows == {**self.before, parent: self.body["name"]})
                        provider._readback(self.api, matches[0], self.body)
                        self.parent = parent
                    else:
                        require(self.parent == parent and not matches and rows == self.before)
                        self.removed = True
                self._check()
                return True
            except BaseException:
                self.failed = True
                return False
            finally:
                provider._BROKER_END.reset(budget)
