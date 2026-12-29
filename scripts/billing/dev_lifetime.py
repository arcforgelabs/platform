"""Dev-only host lifecycle. The private provider owns the approved plan and independent timer.

Supply authenticated provider reads under the gateway's existing account lock.
The expiry worker must run independently of Console, grant and quote availability.
A lost provider response permits observation only, never a second mutation.
"""
from dataclasses import asdict
import json
import re

from dev_credit import ACCOUNT
from dev_resources import Resources, check_plan
from prepaid_wallet import amount
from router_runtime import canonical, require


class Lifetime:
    def __init__(self, wallet, pin, provider):
        pin.validate()
        require(pin.account_id == ACCOUNT and pin.build and pin.backup_hourly_e8 is None)
        self.w, self.p, self.ops = wallet, pin, provider
        self.key = "dev_" + pin.order_id
        self.db = wallet.db
        self.db.execute("""CREATE TABLE IF NOT EXISTS dev_lifetime(
            reservation TEXT PRIMARY KEY, box TEXT UNIQUE NOT NULL, binding TEXT NOT NULL,
            deadline INTEGER NOT NULL, creation INTEGER, instance TEXT UNIQUE,
            removal INTEGER, absent INTEGER, CHECK(removal IS NULL OR instance IS NOT NULL),
            CHECK(absent IS NULL OR removal IS NOT NULL)) STRICT""")

        self.db.execute("""CREATE TABLE IF NOT EXISTS dev_compute_outbox(
            reservation TEXT PRIMARY KEY, body TEXT) STRICT""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS dev_resources(
            reservation TEXT PRIMARY KEY, instance TEXT UNIQUE NOT NULL,
            disk TEXT UNIQUE NOT NULL, firewall TEXT UNIQUE NOT NULL) STRICT""")

    def _resources(self):
        row = self.db.execute("SELECT instance,disk,firewall FROM dev_resources WHERE reservation=?",
                              (self.key,)).fetchone()
        require(row and row["instance"] == self._row()["instance"])
        return Resources(*row)

    def _row(self):
        row = self.db.execute("SELECT * FROM dev_lifetime WHERE reservation=?", (self.key,)).fetchone()
        require(row and row["binding"] == canonical(asdict(self.p)) and row["box"] == self.p.box_id)
        return row

    def _now(self):
        now = amount(self.ops.now_ms())
        require(now > 0 and self.ops.authoritative_time(now) is True)
        return now

    def _ticket(self, deadline, dispatched):
        p = self.p
        row = self.db.execute("""SELECT o.*,h.quote AS held,h.outstanding FROM dev_credit_orders o
            JOIN holds h ON h.request=o.id WHERE o.id=? AND o.box=? AND h.reservation=?
            AND h.grant_id=? AND h.policy='dev_credit' AND h.service='compute'
            AND h.receipt IS NULL AND h.reflected=0""",
            (p.order_id, p.box_id, self.key, p.grant_id)).fetchone()
        require(row and row["dispatched"] == dispatched and row["deadline"] == deadline)
        q = json.loads(row["intent"])
        require(q["state"] == "requested" and q["backups"] is False and q["account_id"] == ACCOUNT
                and q["buyer_uid"] == p.buyer_uid and q["box_id"] == p.box_id and q["order_id"] == p.order_id
                and q["hourly_e8"] == p.hourly_e8 and q["duration_minutes"] == p.duration_minutes
                and row["outstanding"] == (p.hourly_e8 * p.duration_minutes + 59) // 60
                and row["held"] == canonical(dict(q, deadline=deadline, revision=p.revision)))
        return dict(q, state="claimed", reservation=self.key, deadline=deadline)

    def arm(self, pin, reservation, deadline):
        require(pin == self.p and reservation == self.key)
        with self.w.runtime._write():
            self._ticket(deadline, 0)
            require(self._now() < deadline)
            self.db.execute("INSERT INTO dev_compute_outbox(reservation) VALUES(?)", (reservation,))
            self.db.execute("INSERT INTO dev_lifetime(reservation,box,binding,deadline) VALUES(?,?,?,?)",
                            (reservation, pin.box_id, canonical(asdict(pin)), deadline))
        return self.armed(pin, reservation, deadline)

    def armed(self, pin, reservation, deadline):
        require(pin == self.p and reservation == self.key and self._row()["deadline"] == deadline)
        return self.ops.timer_verified(pin, reservation, deadline) is True

    def _plan(self, resources=None):
        # The trusted gateway owns the immutable plan file and verifies its
        # private approval, build and supplier cap independently of the ticket.
        phase = "create" if resources is None else "delete"
        plan, file_sha = self.ops.saved_plan(self.p, self.key, phase)
        sku, digest, approved_file = self.ops.approved_terms(self.p, self.key, phase)
        require(type(file_sha) is str and re.fullmatch("[0-9a-f]{64}", file_sha) and file_sha == approved_file)
        stack = check_plan(self.ops.runner, self.p, plan, sku=sku,
                           expected_digest=digest, resources=resources)
        return stack, file_sha

    def launch_once(self, pin, ticket):
        require(pin == self.p)
        deadline = ticket["deadline"]
        require(self.ops.fresh_plan_verified(pin, dict(ticket)) is True)
        stack, file_sha = self._plan()
        with self.w.runtime._write():
            require(self.armed(pin, self.key, deadline))
            require(canonical(ticket) == canonical(self._ticket(deadline, 1)))
            now = self._now()
            require(now < deadline and self.db.execute("""UPDATE dev_lifetime SET creation=?
                WHERE reservation=? AND creation IS NULL""", (now, self.key)).rowcount == 1)
        # The saved-plan executor rechecks expiry and the supplier cap at dispatch.
        self.ops.apply_once(pin, dict(ticket), stack, file_sha)
        return self.observe()

    def observe(self):
        row = self._row()
        require(row["creation"] is not None and row["removal"] is None)
        # Must prove sole instance from saved state AND provider inventory, never a display name.
        resources = self.ops.applied_resources(self.p, self.key)
        require(type(resources) is Resources)
        resources.verify(self.p.box_id, self.ops.read_vultr, gone=False)
        instance = resources.instance
        with self.w.runtime._write():
            if row["instance"] is None:
                self.db.execute("INSERT INTO dev_resources VALUES(?,?,?,?)",
                                (self.key, instance, resources.disk, resources.firewall))
            else:
                require(self._resources() == resources)
            require(self.db.execute("""UPDATE dev_lifetime SET instance=? WHERE reservation=?
                AND (instance IS NULL OR instance=?) AND removal IS NULL""",
                (instance, self.key, instance)).rowcount == 1)
        return instance

    def sweep(self):
        row = self._row()
        if row["creation"] is None or self._now() < row["deadline"]:
            return False
        return self.remove()

    def remove(self):
        row = self._row()
        if row["removal"] is None:
            instance = self.observe()
            resources = self._resources()
            stack, file_sha = self._plan(resources)
            with self.w.runtime._write():
                now = self._now()
                require(now >= row["creation"])
                require(now >= row["deadline"] or self.ops.early_removal_verified(self.p, instance) is True)
                require(self.db.execute("""UPDATE dev_lifetime SET removal=? WHERE reservation=?
                    AND instance=? AND removal IS NULL""", (now, self.key, instance)).rowcount == 1)
            # Enforce exact single-instance scope again at the destructive boundary.
            self.ops.destroy_once(self.p, self.key, resources, stack, file_sha)
        row = self._row()
        self._resources().verify(self.p.box_id, self.ops.read_vultr, gone=True)
        require(self.ops.absence_verified(self.p, self.key, row["instance"]) is True)
        with self.w.runtime._write():
            now = self._now()
            require(now >= row["removal"])
            self.db.execute("UPDATE dev_lifetime SET absent=coalesce(absent,?) WHERE reservation=?", (now, self.key))
        return True

    def settle(self, envelope):
        row = self._row()
        require(row["absent"] is not None)
        require(self.ops.billing_stopped(self.p, self.key, self._resources(), row["absent"], envelope) is True)
        # Wallet independently authenticates exact cost, reservation and usage evidence.
        return self.w.settle(envelope, expected_reservation=self.key)
