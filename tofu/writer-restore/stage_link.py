"""Disabled operator-side bridge. Never install in a boot payload or job.

One trusted supervisor installs the same Link as stage_owner.PLAN_LINK and
stage_native.INSTALLATION before delivery. PRIVATE_PLAN must stay unset.
No unlock, retry, installed purchase authority or provider command.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import secrets
import time

import stage_native as native
import stage_purchase_key as purchase_key
import stage_owner as owner

require = native.require
OFFER = {"intent", "reserved", "probe", "qualified", "offered"}
SPEND = None


@dataclass(frozen=True)
class Spend:
    account: str
    public_key: bytes
    pricing: object
    approval: object
    executor: object


def _quote(policy, receipt):
    row = policy.pricing.quote(receipt)
    amounts = {"hourly", "monthly_cap", "one_time", "hourly_tax", "monthly_tax", "one_time_tax"}
    require(type(row) is dict and set(row) == amounts | {"account", "currency", "valid_until"}
            and row["account"] == policy.account and row["currency"] == "USD"
            and all(type(row[k]) is int and row[k] >= 0 for k in amounts)
            and 0 < row["hourly"] <= row["monthly_cap"]
            and type(row["valid_until"]) is int)
    return dict(row)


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
        self.policy = SPEND
        self.consumed = self.completed = False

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
        if self.consumed:
            expected.add("spend-claimed")
        if self.completed:
            expected.add("post-verified")
        require(not self.closed and os.getpid() == self.pid
                and self.policy is SPEND
                and self.pins is self._installed[0] and self.custody is self._installed[1]
                and owner.PLAN_LINK is native.INSTALLATION is self and owner.PRIVATE_PLAN is None
                and owner.AUTHORITY is self.authority and owner.RETIREMENT is self.retirement
                and journal.attempt is a and journal.records.keys() == expected
                and owner.SOURCE == a.source == self.source and owner.DIGEST == a.digest == self.bundle
                and journal.current(a.nonce) is True)
        require(native.locked() == self.lock)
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
            self.lock = native.locked()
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
            if self.policy is not None:
                self.reader_end = self.journal.reader_end
                self.end = min(int(self.end), self.reader_end - 855, self.authority.window.end - 960)
                self.limit = min(self.limit, self.authority.limit - 960, time.monotonic() + self.end - time.time())
                self._budget(60)
            self.ticket = dict(ticket)
            self._check()
            review = native.review(self.source) if self.policy is None else native.review(
                self.source, continuation=self)
            with review as receipt:
                self._check()
                require(self.plan is not None and type(receipt) is bytes
                        and receipt == _public(self.source, self.bundle, self.binding, self.plan))
                self.custody.present(receipt, self.end)
                self._check()
        finally:
            self.closed, self.ticket = True, None
            self.__original = self.__offered = None
        return self.completed

    def _budget(self, reserve):
        now = time.time()
        require(type(self.reader_end) is int and self.journal.reader_end == self.reader_end
                and now + reserve < self.end and time.monotonic() + reserve < self.limit
                and now + reserve + 750 + 45 + 60 < self.reader_end
                and now + reserve + 750 + 180 + 30 < self.authority.window.end
                and time.monotonic() + reserve + 750 + 180 + 30 < self.authority.limit
                and self.reader_end >= self.issued + 900)

    def separate(self, authority, retirement, journal=None):
        policy = self.policy
        if policy is None:
            return
        require(type(policy) is Spend and type(policy.public_key) is bytes and policy.public_key == purchase_key.KEY
                and re.fullmatch("[a-f0-9]{64}", policy.account))
        roles = (policy.pricing, policy.approval, policy.executor, self, self.custody,
                 authority, retirement, authority.issuer, authority.fence)
        require(all(x is not None and x is not journal for x in roles)
                and len({id(x) for x in roles}) == len(roles))

    def _message(self, receipt, quote, challenge):
        return native.canonical(dict(
            action="writer-restore.purchase.v1", receipt=receipt.decode("ascii"),
            quote_usd_micros=quote, device=self.pins.device, challenge=challenge,
            deadline=int(self.end), reader_end=self.reader_end, ticket_issued=int(self.issued)))

    def approve(self, receipt):
        self.separate(self.authority, self.retirement, self.journal)
        policy = self.policy
        self._budget(60)
        self.quote = _quote(policy, receipt)
        require(self.quote["valid_until"] >= self.end)
        challenge = secrets.token_hex(32)
        message = self._message(receipt, self.quote, challenge)
        limits = self.end, self.limit, self.authority.window.end, self.authority.limit
        key = policy.public_key
        self._check()
        signature = policy.approval.sign_exact(message)
        require(purchase_key.verify(key, message, signature) is True)
        self.approved = native.digest(message + signature)
        self.proof = message, signature
        self._check()
        return message, signature, challenge, limits, key, policy

    def _validate(self, authorization, receipt, quote):
        message, signature, challenge, limits, key, policy = authorization
        self.separate(self.authority, self.retirement, self.journal)
        require(self.policy is SPEND is policy and policy.public_key == key
                and self.proof == (message, signature) and self.approved == native.digest(message + signature)
                and limits == (self.end, self.limit, self.authority.window.end, self.authority.limit)
                and receipt == _public(self.source, self.bundle, self.binding, self.plan)
                and self.quote == quote and quote["valid_until"] >= self.end
                and self._message(receipt, quote, challenge) == message)
        require(purchase_key.verify(key, message, signature) is True)

    def commit(self, fd, identity, receipt, authorization):
        """Only from native.review after its second exact review, still under lock."""
        require(not self.consumed and self.policy is not None
                and receipt == _public(self.source, self.bundle, self.binding, self.plan))
        self._check()
        quote = _quote(self.policy, receipt)
        self._validate(authorization, receipt, quote)
        self._budget(60)
        self.consumed = True
        self.journal._record("spend-claimed", binding=self.binding, approval=self.approved,
                             saved_plan_sha256=self.plan)
        self._check()
        quote = _quote(self.policy, receipt)
        self._live()
        require(os.path.samestat(identity, os.fstat(fd)) and native.digest(native.sealed(fd)) == self.plan)
        self._budget(60)
        require(native.locked() == self.lock)
        self._validate(authorization, receipt, quote)
        # Hardware verification may have consumed the remaining launch budget.
        self._live()
        require(native.locked() == self.lock and os.path.samestat(identity, os.fstat(fd))
                and native.digest(native.sealed(fd)) == self.plan)
        self._budget(60)
        require(self.policy.executor.execute_once(fd, receipt, authorization[:2], self.end) is True)
        self._live()
        args = (self.pins, self.attempt, self.binding, self.plan)
        require(self.custody.current(*args) is True and self.custody.device(*args) is True
                and self.custody.post_verified(*args, self.approved) is True)
        self._live()
        self._budget(0)
        require(os.path.samestat(identity, os.fstat(fd)) and native.digest(native.sealed(fd)) == self.plan)
        self.journal._record("post-verified", binding=self.binding, approval=self.approved)
        self.completed = True
        self._live()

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
