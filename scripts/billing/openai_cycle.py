"""Private single-grant coordinator. No public entry point or credential defaults."""
from uuid import UUID

import allowance_sync
import daily_fx
import daily_reconciliation
from balance_receipts import BalanceReceipts
from manual_funding import ManualFunding
from metronome_delivery import Delivery
from prepaid_wallet import Wallet, Insufficient
from router_runtime import require
from supplier_reader import Reports


class OpenAICycle:
    """One protected writer, one dedicated runtime DB, one exclusive manual grant.

    The operator supplies immutable pins, authenticated readers and signing
    authority. Never construct these from a request. Network reads run outside
    the wallet lock. Provider exceptions must never be logged by the scheduler.
    """

    def __init__(self, runtime, authority, pin, metric, *, dev_order=None):
        self.auth, self.pin, self.metric = authority, pin, metric
        self.funding = ManualFunding(self, pin)
        self.awards = self.funding
        self.purchase = self.funding.purchase
        self.metronome = self.funding.metronome
        reports = Reports(authority)
        self.complete_key_day = reports.complete_key_day
        self.read_costs = reports.read_costs
        self.wallet = Wallet(runtime, self)
        if dev_order is not None:
            require(self._bound(dict(account=dev_order.account_id, customer=dev_order.customer,
                                     contract=dev_order.contract, grantId=dev_order.grant_id,
                                     purchase=dev_order.purchase, project=pin.project)))
        self.receipts = BalanceReceipts(Delivery(self.wallet, self, metric), authority.read, dev_order=dev_order)
        self.confirmed_ids = self.receipts.confirmed_ids
        # Keep provider/edge authority separate from wallet-owned projections.
        self.read = authority.read
        self.now_ms = authority.now_ms
        self.authoritative_time = authority.authoritative_time
        self.production_scope = authority.production_scope
        self.owner_grant_receipt = authority.owner_grant_receipt
        self.shared_product_verified = authority.shared_product_verified
        self.inventory = authority.inventory
        self.active_version = authority.active_version
        self.rate_and_unit_verified = authority.rate_and_unit_verified
        self.verified_reservation = authority.verified_reservation
        self.router_control_credentials = authority.router_control_credentials
        self.authenticated_observation = authority.authenticated_observation
        self.sign_ed25519_once = authority.sign_ed25519_once

    def sync_dev_wallet(self, api, *, report_compute=False):
        """Scheduled private entry. Default to Console-only, with no charge authority."""
        import dev_compute_delivery
        require(type(report_compute) is bool and api.base == "https://platform.arcforge.au")
        state = dev_compute_delivery.report(self) if report_compute else "disabled"
        return dict(compute=state, published=self.publish_dev_wallet(api))

    def publish_dev_wallet(self, api):
        """Run on the private writer after reconciliation. Never creates an offer."""
        from dev_credit_host import DevHost
        self._exclusive()
        order = self.receipts.dev_order
        require(order is not None)
        return DevHost(self.wallet, api, self, self.pin, order).publish_wallet()

    def writer_verified(self, runtime, credit, order):
        return (runtime is self.wallet.runtime and credit == self.pin and order == self.receipts.dev_order
                and self.auth.writer_verified(runtime, credit, order) is True)

    def compute_product_verified(self, pin, order, at):
        return (pin == self.pin and order == self.receipts.dev_order
                and self.auth.compute_product_verified(pin, order, at) is True)

    def _bound(self, row):
        s = self.pin.scope
        return all(row[k] == v for k, v in dict(account=s.account, customer=s.customer,
            contract=s.contract, grantId=s.grant_id, purchase="award_" + UUID(s.grant_id).hex,
            project=self.pin.project).items())

    def _exclusive(self):
        s, db = self.pin.scope, self.wallet.db
        require(not db.in_transaction and self.production_scope(self.pin) is True)
        require(self.auth.exclusive_sender(self.pin, self.metric) is True)
        owner, = db.execute("SELECT account,customer,contract,grant_id,purchase FROM owners")
        require(tuple(owner) == (s.account, s.customer, s.contract, s.grant_id,
                                 "award_" + UUID(s.grant_id).hex))
        require(not db.execute("SELECT 1 FROM holds WHERE grant_id<>?", (s.grant_id,)).fetchone())
        require(not db.execute("SELECT 1 FROM chargeable_calls WHERE account<>?", (s.account,)).fetchone())

    def project_allowed(self, project):
        return project == self.pin.project and self.auth.project_allowed(project) is True

    def closed_inventory(self, project, key, start):
        require(self.project_allowed(project))
        return self.auth.closed_inventory(project, key, start)

    def production_token(self, role, metric):
        self._exclusive()
        require(metric == self.metric and role in ("reader", "ingest"))
        # Delivery requests the ingest token before it claims a queued event.
        # A lost response uses only reader access and must still be recoverable.
        if role == "ingest":
            s = self.pin.scope
            self.refresh_grant(s.account, s.grant_id)
        return self.auth.production_token(role, metric)

    def refresh_grant(self, account, grant_id):
        self.funding.current = None
        self._exclusive()
        s = self.pin.scope
        require((account, grant_id) == (s.account, s.grant_id))
        self.funding.refresh()
        return True

    def snapshot_verified(self, grant, binding, at):
        s = self.pin.scope
        return self._bound(binding) and grant == self.metronome(
            s.customer, s.contract, s.grant_id, at, service="ai")

    def final_day_verified(self, receipt, now):
        return self._bound(receipt) and self.auth.final_day_verified(receipt, now) is True

    def delivery_verified(self, receipt, event, now):
        s = self.pin.scope
        grant = self.metronome(s.customer, s.contract, s.grant_id, now, service="ai")
        pending = self.wallet.db.execute("""SELECT coalesce(sum(outstanding),0) FROM holds
            WHERE grant_id=? AND reflected=0""", (s.grant_id,)).fetchone()[0]
        return (self._bound(receipt) and receipt["amountE8"] <= pending <= grant["remaining"]
                and self.auth.exclusive_sender(self.pin, self.metric) is True
                and self.auth.delivery_verified(receipt, event, now) is True)

    def current_plan(self, account):
        require(account == self.pin.scope.account)
        plan = self.auth.current_plan(account)
        if plan is not None:
            require(self._bound(plan[0]))
        return plan

    def allowance_verified(self, binding, grant, proof):
        return (self._bound(binding) and self._bound(grant)
                and self.auth.allowance_verified(binding, grant, proof) is True)

    def install_verified(self, grant, now):
        return self._bound(grant) and self.auth.install_verified(grant, now) is True

    def _drain(self, now=None):
        db = self.wallet.db
        # A closed allowance can still have an unresolved, consumed slot.
        # Recover it before daily comparison, even when settlement is blocked.
        for row in db.execute("""SELECT id FROM edge_allowances
                WHERE account=? AND closed IS NULL AND (? IS NULL OR expires<=?)
                UNION SELECT e.pool FROM edge_imports e JOIN chargeable_calls c USING(reservation)
                WHERE c.account=? AND c.usage IS NULL AND ? IS NOT NULL""",
                (self.pin.scope.account, now, now, self.pin.scope.account, now)).fetchall():
            allowance_sync.drain(self.wallet, self, row[0])

    def tick(self):
        """Run periodically. A failed refresh stops renewal, never releases money."""
        result = {"admission": "held", "settlement": None}
        self.funding.current = None
        try:
            self._exclusive()
            s = self.pin.scope
            now = self.now_ms()
            require(self.authoritative_time(now) is True)
            db = self.wallet.db
            # Import expired slots before comparing a closed supplier day.
            self._drain(now)
            counts = daily_reconciliation.run(self.wallet, self, self.metric)
            result["settlement"] = counts
            require(not any(counts[k] for k in ("held", "expired", "awaiting_event", "awaiting_balance")))
            self.refresh_grant(s.account, s.grant_id)
            daily_fx.pin(db, self.auth.fetch_rate, self.now_ms)
            result["admission"] = allowance_sync.cycle(self.wallet, self, s.account)
            return result
        except Insufficient:
            result["admission"] = "insufficient"
        except Exception:
            pass
        self.funding.current = None
        try:
            self._exclusive()
            self._drain()
        except Exception:
            result["admission"] = "unconfirmed"
        return result
