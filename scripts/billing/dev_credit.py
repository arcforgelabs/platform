"""Dormant First Reply credit runner. No CLI, provider writer, or automatic enablement.

The host supplies RunnerAPI, the existing single-writer Wallet, and a private
authority. approved() must independently verify the reviewed deployment pin,
current sole owner, unused box, rate, payer, and bounded removal capability.
sign() MACs canonical bytes under a private server key. arm() durably registers
and verifies independent expiry before any launch handoff. No client flags.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import re

import payer_mapping as mapping
from prepaid_wallet import amount
from router_runtime import canonical, require
from verify_prepaid import _purchase_balance, identifier

ACCOUNT = "chqdyg"
UUID = re.compile("[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
ROOT = "/api/runner/dev-credit/"


@dataclass(frozen=True)
class Pin:
    account_id: str
    buyer_uid: str
    box_id: str
    order_id: str
    hourly_e8: int
    duration_minutes: int
    server_label: str
    customer: str
    contract: str
    grant_id: str
    purchase: str
    revision: int
    backup_hourly_e8: int | None = None
    build: str | None = None

    def validate(self):
        if self.build is not None:
            require(re.fullmatch("[a-f0-9]{40}", self.build))
        if self.backup_hourly_e8 is not None:
            require(self.build and amount(self.backup_hourly_e8) > 0)
            amount(self.hourly_e8 + self.backup_hourly_e8)
        require(self.account_id == ACCOUNT and UUID.fullmatch(self.buyer_uid)
                and UUID.fullmatch(self.order_id) and self.buyer_uid != self.order_id)
        require(re.fullmatch("b[0-9a-hjkmnp-tv-z]{5}", self.box_id))
        require(self.server_label.strip() == self.server_label and re.fullmatch("[ -~]{1,64}", self.server_label))
        require(amount(self.hourly_e8) and 0 < amount(self.duration_minutes) <= 60)
        require(re.fullmatch("award_[0-9a-f]{32}", self.purchase))
        require(amount(self.revision) and all(identifier(v) for v in
                (self.customer, self.contract, self.grant_id, self.purchase)))


@dataclass(frozen=True)
class OrderProof:
    """Pre-creation only. Never certifies ownership of an active resource."""
    account: str
    customer: str
    contract: str
    grant_id: str
    purchase: str
    evidence: tuple
    remaining_e8: int
    observed_at: int
    balance_evidence: str
    reflected_ids: tuple
    expires: int
    award_end: int | None

    def covers(self, deadline):
        return self.award_end is None or deadline <= self.award_end


class DevCredit:
    def __init__(self, wallet, api, authority, pin):
        pin.validate()
        self.wallet, self.api, self.authority, self.pin = wallet, api, authority, pin
        self.db = wallet.db
        self.db.execute("""CREATE TABLE IF NOT EXISTS dev_credit_orders(
            id TEXT PRIMARY KEY, box TEXT UNIQUE NOT NULL, quote TEXT NOT NULL,
            intent TEXT, deadline INTEGER, dispatched INTEGER NOT NULL DEFAULT 0
        ) STRICT""")

    def _now(self):
        return amount(self.wallet.readers.now_ms())

    def _funding(self, at):
        p, r = self.pin, self.wallet.readers
        require(at > 0 and r.authoritative_time(at) is True and self.authority.approved(p, at) is True)
        return self._balance(at)

    def _balance(self, at):
        p, r = self.pin, self.wallet.readers
        inv = r.inventory(at)
        window = mapping.Period(at // 1000, at // 1000 + 1)
        require(type(inv) is mapping.Inventory and inv.complete and inv.coverage.covers(window)
                and inv.coverage.end == window.end)
        payer = mapping._sole((x for x in inv.payers if x.account == ACCOUNT), window)
        require(payer and (payer.customer, payer.contract, payer.grant_id) == (p.customer, p.contract, p.grant_id))
        require(all(x.account == ACCOUNT or (x.customer != p.customer and x.contract != p.contract
                    and x.grant_id != p.grant_id) for x in inv.payers))
        binding = dict(account=ACCOUNT, customer=p.customer, contract=p.contract, grantId=p.grant_id,
                       purchase=p.purchase, revision=p.revision)
        payment, grant, expires, reflected, award_end = _purchase_balance(binding, payer, at, r, "compute")
        proof = OrderProof(ACCOUNT, p.customer, p.contract, p.grant_id, p.purchase,
                           (payer.evidence, payment["evidence"], grant["evidence"]), grant["remaining"],
                           grant["observedAt"], grant["evidence"], tuple(sorted(reflected)), expires, award_end)
        return proof, amount(self.wallet._checkpoint(proof))

    def _signed(self, at, free):
        p = self.pin
        q = dict(account_id=ACCOUNT, buyer_uid=p.buyer_uid, box_id=p.box_id, order_id=p.order_id,
                 currency="AUD", hourly_e8=p.hourly_e8, backup_hourly_e8=p.backup_hourly_e8, available_e8=free,
                 issued_ms=at, expires_ms=amount(at + 900000), duration_minutes=p.duration_minutes,
                 server_label=p.server_label)
        signature = self.authority.sign(canonical(["dev-credit-v1", asdict(p), q]).encode())
        require(re.fullmatch("[0-9a-f]{64}", signature))
        return dict(q, quote_id=signature)

    def _row(self):
        return self.db.execute("SELECT * FROM dev_credit_orders WHERE id=?", (self.pin.order_id,)).fetchone()

    def _quote(self, row):
        q = json.loads(row["quote"])
        require(canonical(self._signed(q["issued_ms"], q["available_e8"])) == row["quote"])
        return q

    def _post(self, route, q, states):
        ids = dict(order_id=q["order_id"], quote_id=q["quote_id"])
        reply = self.api.call("POST", self.api.base + ROOT + route, self.api.headers,
                              dict(q) if route == "quote" else dict(ids))
        require(any(reply == dict(ids, state=s) for s in states))
        return reply["state"]

    def maximum(self, backups):
        require(type(backups) is bool)
        rate = self.pin.hourly_e8
        if backups:
            rate += amount(self.pin.backup_hourly_e8)
        return (rate * self.pin.duration_minutes + 59) // 60

    def _backup(self, deadline):
        rate = self.pin.backup_hourly_e8
        require(rate is not None and self.authority.backup_ready(self.pin, rate, deadline) is True)


    def offer(self):
        with self.wallet.runtime._write():
            at = self._now()
            proof, free = self._funding(at)
            end = amount(at + self.pin.duration_minutes * 60000)
            require(proof.covers(end))
            if self.pin.backup_hourly_e8 is not None:
                self._backup(end)
            row = self._row()
            if row:
                require(row["intent"] is None)
                q = self._quote(row)
            else:
                q = self._signed(at, free)
                self.db.execute("INSERT INTO dev_credit_orders(id,box,quote) VALUES(?,?,?)",
                                (self.pin.order_id, self.pin.box_id, canonical(q)))
            require(free == q["available_e8"] and free >= self.maximum(False) and q["issued_ms"] <= at)
            require(at <= self._now() < min(proof.expires, q["expires_ms"]))
        return self._post("quote", q, ("offered", "requested", "claimed"))

    def claim(self):
        """Only a fresh successful claim yields a one-use dispatch handoff.

        Timeout or process death leaves an encumbered order for reconciliation.
        A claimed readback alone can never authorize another provider request.
        """
        p = self.pin
        result = self.api.call("GET", self.api.base + ROOT + "intent?order_id=" + p.order_id, self.api.headers)
        require(type(result) is dict and set(result) == {"intent"})
        intent = result["intent"]
        if intent is None or intent["state"] == "claimed":
            return None
        reservation = "dev_" + p.order_id
        with self.wallet.runtime._write():
            row = self._row()
            require(row and row["intent"] is None)
            q = self._quote(row)
            at, requested = self._now(), amount(intent["requested_ms"])
            name, backups = intent["agent_name"], intent["backups"]
            maximum = self.maximum(backups)
            require(name == name.strip() and re.fullmatch("[A-Za-z0-9][A-Za-z0-9 -]{0,39}", name))
            require(q["issued_ms"] <= requested < q["expires_ms"] and requested <= at)
            require(canonical(intent) == canonical(dict(q, agent_name=name, backups=backups,
                                                       requested_ms=requested, state="requested")))
            proof, free = self._funding(at)
            require(free >= maximum)
            deadline = amount(at + p.duration_minutes * 60000)
            require(proof.covers(deadline))
            if backups:
                self._backup(deadline)
            month = datetime.fromtimestamp(at // 1000, timezone.utc).strftime("%Y-%m")
            self.db.execute("""INSERT INTO holds(request,reservation,grant_id,service,policy,month,
                proof,quote,outstanding,micros) VALUES(?,?,?,?,?,?,?,?,?,0)""",
                (p.order_id, reservation, p.grant_id, "compute", "dev_credit", month,
                 canonical(asdict(proof)), canonical(dict(intent, deadline=deadline, revision=p.revision)),
                 maximum))
            self.db.execute("UPDATE dev_credit_orders SET intent=?, deadline=? WHERE id=?",
                            (canonical(intent), deadline, p.order_id))
            require(at <= self._now() < min(proof.expires, deadline))
        require(self.authority.arm(p, reservation, deadline) is True)
        self._post("claim", q, ("claimed",))
        with self.wallet.runtime._write():
            now = self._now()
            require(at <= now < deadline)
            current, _ = self._funding(now)
            require(current.covers(deadline))
            require(self.db.execute("""SELECT 1 FROM holds WHERE reservation=? AND request=? AND grant_id=?
                AND outstanding=? AND receipt IS NULL AND reflected=0""",
                (reservation, p.order_id, p.grant_id, maximum)).fetchone())
            if backups:
                self._backup(deadline)
            require(self.authority.armed(p, reservation, deadline) is True)
            require(self.db.execute("""UPDATE dev_credit_orders SET dispatched=1
                WHERE id=? AND dispatched=0 AND intent=? AND deadline=?""",
                (p.order_id, canonical(intent), deadline)).rowcount == 1)
            require(now <= self._now() < min(current.expires, deadline))
        return dict(intent, state="claimed", reservation=reservation, deadline=deadline)
