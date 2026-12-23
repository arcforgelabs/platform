"""Disabled operator-side bridge. Never install in a boot payload or job.

One trusted supervisor installs the same Link as stage_owner.PLAN_LINK and
stage_native.INSTALLATION before delivery. PRIVATE_PLAN must stay unset.
No unlock, retry, purchase or boot success path.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import time

import stage_native as native
import stage_owner as owner

require = native.require
OFFER = {"intent", "reserved", "probe", "qualified", "offered"}


def _public(source, bundle, binding, plan):
    return native.canonical(dict(source=source, bundle=bundle, attempt=binding,
        saved_plan_sha256=plan, stack="tofu/writer-restore", workspace="default",
        creates=["linode_firewall.restore", "linode_instance.restore", "tailscale_tailnet_key.join"],
        updates=0, destroys=0, host="prod-writer-restore", region="ap-southeast",
        size="g6-nanode-1", image="linode/ubuntu26.04", backups=False, ingress="DROP",
        join_tag="tag:writer-restore"))


@dataclass(frozen=True)
class Pins:
    source: str
    bundle: str
    core: str
    core_sha256: str
    verifier_sha256: str
    device: str
    end: int


class Link:
    """custody is a separate authenticated service, never the plan reader.

    current verifies continuous supervision, role lock, exact source/profile,
    backend, workspace and lease for this attempt. empty and device independently
    attest empty state and the attended device. All three must check the same
    window and fail permanently on evidence gaps. present accepts only the
    native public receipt, under a hard deadline enforced outside this process.
    """
    def __init__(self, pins, custody):
        require(type(pins) is Pins and re.fullmatch("[0-9a-f]{40}", pins.source)
                and all(re.fullmatch("[0-9a-f]{64}", x) for x in
                        (pins.bundle, pins.core_sha256, pins.verifier_sha256, pins.device))
                and Path(pins.core).is_absolute() and type(pins.end) is int
                and custody is not None)
        self.pins, self.custody = pins, custody
        self._installed = pins, custody
        self.used = self.closed = self.claimed = False
        self.plan = self.ticket = None

    source = property(lambda self: self.pins.source)
    bundle = property(lambda self: self.pins.bundle)
    core = property(lambda self: self.pins.core)
    core_sha256 = property(lambda self: self.pins.core_sha256)
    verifier_sha256 = property(lambda self: self.pins.verifier_sha256)

    def matches(self, ticket):
        try:
            require(self.used and not self.closed and type(ticket) is dict
                    and all(type(k) is type(v) is str for k, v in ticket.items())
                    and native.canonical(ticket) == self.__original)
            return True
        except BaseException:
            self.closed = True
            raise

    def _live(self):
        a, journal = self.attempt, self.journal
        expected = OFFER | ({"plan-claimed"} if self.claimed else set())
        if self.plan is not None:
            expected.add("plan-bound")
        require(not self.closed and os.getpid() == self.pid
                and self.pins is self._installed[0] and self.custody is self._installed[1]
                and owner.PLAN_LINK is native.INSTALLATION is self and owner.PRIVATE_PLAN is None
                and owner.AUTHORITY is self.authority and owner.RETIREMENT is self.retirement
                and journal.attempt is a and journal.records.keys() == expected
                and owner.SOURCE == a.source == self.source and owner.DIGEST == a.digest == self.bundle
                and journal.current(a.nonce) is True)
        native.locked()
        require(self.issued <= time.time() < self.end and time.monotonic() < self.limit
                and self.matches(self.ticket) and self.matches(self.__offered))

    def _check(self):
        self._live()
        args = (self.pins, self.attempt, self.binding, self.plan)
        require(self.custody.current(*args) is True and self.custody.empty(*args) is True
                and self.custody.device(*args) is True)
        self._live()

    def __call__(self, journal, ticket, original):
        try:
            require(not self.used and not self.closed and type(journal) is owner._Owner)
            self.used = True
            self.__original, self.__offered = original, ticket
            require(type(original) is bytes and self.matches(ticket))
            self.authority, self.retirement = owner.AUTHORITY, owner.RETIREMENT
            require(self.authority is not None and self.retirement is not None
                    and all(self.custody is not other for other in
                            (self, self.authority, self.retirement, journal,
                             self.authority.issuer, self.authority.fence)))
            self.pid, self.journal, self.attempt = os.getpid(), journal, journal.attempt
            a = self.attempt
            require(type(a) is owner.Attempt and re.fullmatch("[0-9a-f]{64}", a.nonce)
                    and a.host == owner.delivery.HOST and a.path == owner.delivery.PREFIX + self.bundle + ".json"
                    and ticket["digest"] == self.bundle
                    and re.fullmatch("[0-9a-f]{64}", ticket["signature"])
                    and re.fullmatch("[A-Za-z0-9_-]{16,128}", ticket["key_id"])
                    and re.fullmatch("[A-Za-z0-9._~+/=-]{16,2048}", ticket["session_token"]))
            self.binding = native.digest(native.canonical(dict(source=a.source, bundle=a.digest, nonce=a.nonce)))
            self.issued = datetime.strptime(ticket["issued"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
            self.end = min(self.pins.end, self.issued + 300)
            self.limit = time.monotonic() + min(300, self.end - time.time())
            self.ticket = dict(ticket)
            self._check()
            with native.review(self.source) as receipt:
                self._check()
                require(self.plan is not None and type(receipt) is bytes
                        and receipt == _public(self.source, self.bundle, self.binding, self.plan))
                self.custody.present(receipt, self.end)
                self._check()
        finally:
            self.closed, self.ticket = True, None
            self.__original = self.__offered = None
        return False

    def claim(self, source, bundle):
        try:
            require(self.used and not self.closed and not self.claimed and self.ticket is not None
                    and (source, bundle) == (self.source, self.bundle))
            self._check()
            self.journal._record("plan-claimed", binding=self.binding)
            self.claimed = True
            self._check()
            return self.attempt, self.ticket
        except BaseException:
            self.closed = True
            raise

    def current(self, source, bundle, binding, plan):
        try:
            require(self.claimed and not self.closed and
                    (source, bundle, binding, plan) == (self.source, self.bundle, self.binding, self.plan))
            self._check()
            return True
        except BaseException:
            self.closed = True
            raise

    def bind(self, binding, plan, fd):
        try:
            require(self.current(self.source, self.bundle, binding, None) is True
                    and type(plan) is str and native.digest(native.sealed(fd)) == plan)
            self.journal._record("plan-bound", binding=self.binding, saved_plan_sha256=plan)
            self.plan = plan
            return self.current(self.source, self.bundle, binding, plan)
        except BaseException:
            self.closed = True
            raise
