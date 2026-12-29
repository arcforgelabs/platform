"""Private dev-only bridge for the existing Metronome reader and RunnerAPI.

Host supplies trusted adapters, never an HTTP request. Use the existing wallet
writer and the independently pinned order build. No provider credentials here.
The launch adapter must enforce the absolute deadline and unique order ID at
the provider boundary, including on process restart. Uncertain outcomes require
reconciliation. Never release a hold based on elapsed time or a Console flag.
"""
from uuid import UUID

from dev_staff_credit import staff_credit
from dev_credit import ACCOUNT, ROOT, DevCredit
from manual_funding import ManualFunding
from prepaid_wallet import Wallet
from router_runtime import require


class ComputeFunding(ManualFunding):
    def __init__(self, authority, credit, order, *, staff_journal=None):
        order.validate()
        s = credit.scope
        require(order.build and (s.account, s.customer, s.contract, s.grant_id) ==
                (ACCOUNT, order.customer, order.contract, order.grant_id))
        self.staff_journal = staff_journal
        if staff_journal is None:
            require(order.purchase == "award_" + UUID(s.grant_id).hex)
        super().__init__(authority, credit)
        self.order = order
        self.now_ms = authority.now_ms
        self.authoritative_time = authority.authoritative_time
        self.inventory = authority.inventory
        self.rate_and_unit_verified = authority.rate_and_unit_verified

    def _credit(self, now):
        if self.staff_journal is None:
            return super()._credit(now)
        return staff_credit(self.auth.read, self.staff_journal, self.pin, self.order, now)

    def metronome(self, customer, contract, grant_id, at, *, service):
        require(service == "compute" and self.auth.compute_product_verified(self.pin, self.order, at) is True)
        return self._projection(customer, contract, grant_id, at, service)

    def snapshot_verified(self, grant, binding, at):
        p = self.order
        return binding == dict(account=ACCOUNT, customer=p.customer, contract=p.contract,
                               grantId=p.grant_id, purchase=p.purchase, revision=p.revision) and grant == (
            self.metronome(p.customer, p.contract, p.grant_id, at, service="compute"))


class DevHost:
    """No timer or command installed. The trusted host calls offer then poll."""

    def __init__(self, shared_wallet, api, authority, credit, order, *, staff_journal=None):
        self.source = ComputeFunding(authority, credit, order, staff_journal=staff_journal)
        self.authority = authority
        self.api = api
        self.base, self.headers = api.base, api.headers
        self.order = order
        require(authority.writer_verified(shared_wallet.runtime, credit, order) is True)
        self.runner = DevCredit(Wallet(shared_wallet.runtime, self.source), self, authority, order)

    def _refresh(self):
        require(self.authority.writer_verified(self.runner.wallet.runtime, self.source.pin, self.order) is True)
        self.source.refresh()

    def call(self, method, url, headers, *payload):
        reply = self.api.call(method, url, headers, *payload)
        # Provider reads stay outside the SQLite lock, including the last
        # balance recheck after Console has acknowledged the durable claim.
        if method == "POST" and url.endswith("/claim") and reply.get("state") == "claimed":
            self._refresh()
        return reply

    def offer(self):
        self._refresh()
        return self.runner.offer()

    def poll(self):
        row = self.runner._row()
        if row is None or row["intent"] is not None:
            return None
        self._refresh()
        ticket = self.runner.claim()
        if ticket is None:
            return None
        return self.authority.launch_once(self.order, ticket)

    def publish_wallet(self):
        """Publish one dedicated grant, no quote, order, payment or launch."""
        self._refresh()
        p, r = self.order, self.runner
        with r.wallet.runtime._write():
            now = r._now()
            require(self.authority.authoritative_time(now) is True)
            proof, free = r._balance(now)
            observed = proof.observed_at
            expires = min(proof.expires, observed + 30000)
            held = pending = posted = 0
            ended = None
            # This pilot has one award and one compute order. Never report
            # incomplete usage when another consumer shares the grant.
            for row in r.db.execute("SELECT * FROM holds WHERE grant_id=?", (p.grant_id,)):
                require(row["request"] == p.order_id and row["policy"] == "dev_credit"
                        and row["service"] == "compute" and p.backup_hourly_e8 is None)
                if row["receipt"] is None:
                    require(not row["reflected"])
                    held = row["outstanding"]
                else:
                    life = r.db.execute("SELECT absent FROM dev_lifetime WHERE reservation=?",
                                        (row["reservation"],)).fetchone()
                    require(life and life[0] and life[0] <= observed)
                    ended = life[0]
                    if row["reflected"]:
                        posted = row["outstanding"]
                    else:
                        pending = row["outstanding"]
            require(proof.remaining_e8 + posted == self.source.pin.cents * 1000000)
            require(proof.remaining_e8 - held - pending == free and observed <= r._now() < expires)
            data = dict(account_id=ACCOUNT, buyer_uid=p.buyer_uid, order_id=p.order_id, box_id=p.box_id,
                        currency="AUD", asOf=observed, expiresAt=expires, prepaidE8=proof.remaining_e8,
                        heldE8=held, settledNotPostedE8=pending, postedE8=posted, endedAt=ended)
        reply = self.call("POST", self.base + ROOT + "wallet", self.headers, data)
        require(reply == dict(asOf=observed))
        return observed
