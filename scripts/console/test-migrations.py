#!/usr/bin/python3 -I
"""The console order table's pinned migrations on real SQLite, without credentials."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("migrate", ROOT / "scripts/console/migrate.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Migrations(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.entries = m.migrations(ROOT / m.FOLDER)

    def query(self, sql):
        if sql.startswith("SELECT"):
            return [{"results": [dict(r) for r in self.db.execute(sql)]}]
        try:
            self.db.executescript("BEGIN;" + sql + "COMMIT;")
        except Exception:
            self.db.rollback()
            raise
        return [{"results": []}]

    def test_reef_only_requires_0041_and_never_runs_later_sql(self):
        spec = importlib.util.spec_from_file_location("reef", ROOT / "scripts/console/migrate-reef.py")
        reef = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reef)
        entries = [entry for entry in self.entries if entry[0] <= "0042_reef_diagnostics.sql"]
        m.apply(self.query, entries[:-2])
        before = self.db.total_changes
        with self.assertRaisesRegex(ValueError, "0041"):
            reef.run(self.query, entries, False)
        self.assertEqual(before, self.db.total_changes)
        m.apply(self.query, entries[:-1])
        with self.assertRaisesRegex(ValueError, "exact Reef"):
            reef.run(self.query, entries + [("0043_future.sql", "SELECT 1")], False)
        self.assertEqual(reef.run(self.query, entries, True), 4)
        self.query("CREATE TABLE rpc_events (id TEXT);")
        with self.assertRaisesRegex(ValueError, "disagree"):
            reef.run(self.query, entries, False)
        self.query("DROP TABLE rpc_events;")
        self.assertEqual(reef.run(self.query, entries, False), 0)
        self.assertEqual(reef.run(self.query, entries, True), 0)
        with self.assertRaisesRegex(ValueError, "already applied"):
            reef.run(self.query, entries, False)
        self.query("DROP INDEX rpc_jobs_pending;")
        with self.assertRaisesRegex(ValueError, "disagree"):
            reef.run(self.query, entries, True)

    def test_exact_reason_migration(self):
        spec = importlib.util.spec_from_file_location("reef", ROOT / "scripts/console/migrate-reef.py")
        reef = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reef)
        entries = [entry for entry in self.entries if entry[0] <= "0043_reef_reason.sql"]
        m.apply(self.query, entries[:-2])
        with self.assertRaisesRegex(ValueError, "0042"):
            reef.add_reason(self.query, entries, False)
        m.apply(self.query, entries[:-1])
        with self.assertRaisesRegex(ValueError, "exact Reef"):
            reef.add_reason(self.query, entries + [("0044_other.sql", "SELECT 1")], False)
        self.assertEqual(reef.add_reason(self.query, entries, True), 4)
        self.assertEqual(reef.add_reason(self.query, entries, False), 0)
        self.assertEqual(reef.add_reason(self.query, entries, True), 0)
        with self.assertRaisesRegex(ValueError, "already applied"):
            reef.add_reason(self.query, entries, False)
        self.query("ALTER TABLE rpc_jobs DROP COLUMN reason;")
        with self.assertRaisesRegex(ValueError, "disagree"):
            reef.add_reason(self.query, entries, True)

    def test_every_migration_once_and_resume(self):
        m.apply(self.query, self.entries[:2])
        m.apply(self.query, self.entries)
        m.apply(self.query, self.entries)
        names = [r[0] for r in self.db.execute("SELECT name FROM d1_migrations ORDER BY id")]
        self.assertEqual(names, [n for n, _ in self.entries])
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"checkout_orders", "stripe_events", "runner_orders"} <= tables)

    def test_attended_archive_migration_writes_only_0027_and_can_be_verified_again(self):
        previous = [entry for entry in self.entries if entry[0] < m.ARCHIVE_MIGRATION]
        candidate = [*self.entries, ("9999_future_test.sql", "CREATE TABLE later (id TEXT);")]
        m.apply(self.query, previous[:-1])
        before = self.db.total_changes
        with self.assertRaisesRegex(ValueError, "before 0027"):
            m.apply(self.query, candidate, archive_only=True)
        self.assertEqual(self.db.total_changes, before)

        m.apply(self.query, previous)
        before = self.db.total_changes
        self.assertFalse(m.archive_status(self.query, candidate))
        self.assertEqual(self.db.total_changes, before)
        m.apply(self.query, candidate, archive_only=True)
        before = self.db.total_changes
        self.assertTrue(m.archive_status(self.query, candidate))
        m.apply(self.query, candidate, archive_only=True)
        self.assertEqual(self.db.total_changes, before)
        self.assertEqual(self.db.execute("SELECT name FROM d1_migrations ORDER BY id DESC LIMIT 1").fetchone()[0],
                         m.ARCHIVE_MIGRATION)
        tables = {row[0] for row in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("box_archives", tables)
        self.assertNotIn("later", tables)

    def test_support_migration_requires_existing_archive_history(self):
        names = [name for name, _ in self.entries]
        archive = names.index(m.ARCHIVE_MIGRATION)
        with self.assertRaises(sqlite3.OperationalError):
            m.apply(self.query, self.entries, support_only=True)
        m.apply(self.query, self.entries[:archive])
        before = self.db.total_changes
        with self.assertRaisesRegex(ValueError, "history through 0027"):
            m.apply(self.query, self.entries, support_only=True)
        self.assertEqual(self.db.total_changes, before)
        m.apply(self.query, self.entries[:archive + 1])
        before = self.db.total_changes
        self.assertEqual(m.support_history(self.query, names), names[:archive + 1])
        self.assertEqual(self.db.total_changes, before)
        m.apply(self.query, self.entries, support_only=True)
        before = self.db.total_changes
        self.assertEqual(m.support_history(self.query, names), names)
        self.assertEqual(self.db.total_changes, before)
        self.db.execute("DELETE FROM d1_migrations WHERE name = ?", (names[archive + 1],))
        with self.assertRaisesRegex(ValueError, "pinned history"):
            m.support_history(self.query, names)

    def test_attended_migration_refuses_a_receipt_without_the_archive_table(self):
        archive_prefix = [entry for entry in self.entries if entry[0] <= m.ARCHIVE_MIGRATION]
        m.apply(self.query, archive_prefix)
        self.db.execute("DROP TABLE box_archives;")
        with self.assertRaisesRegex(ValueError, "table and migration history disagree"):
            m.apply(self.query, self.entries, archive_only=True)

    def test_archive_readback_allows_later_migrations_after_the_reviewed_prefix(self):
        later = ("9999_future_test.sql", "CREATE TABLE later (id TEXT);")
        m.apply(self.query, [*self.entries, later])
        before = self.db.total_changes
        self.assertTrue(m.archive_status(self.query, self.entries))
        self.assertEqual(self.db.total_changes, before)
        self.db.execute("DELETE FROM d1_migrations WHERE name = ?", (m.ARCHIVE_MIGRATION,))
        with self.assertRaisesRegex(ValueError, "reviewed prefix"):
            m.archive_status(self.query, self.entries)

    def test_legacy_identity_and_immutable_versioned_request(self):
        m.apply(self.query, self.entries[:7])
        self.db.execute("INSERT INTO checkout_orders(id,capability_hash,sku,price_id,created_at,origin) VALUES ('legacy','hash','personal','price_old',1,'https://example.test')")
        self.db.commit()
        m.apply(self.query, self.entries)
        old = self.db.execute("SELECT request_version,request_params,session_id FROM checkout_orders WHERE id='legacy'").fetchone()
        self.assertEqual(tuple(old), (1, None, None))
        self.db.execute("INSERT INTO checkout_orders(id,capability_hash,sku,price_id,created_at,origin,created_by,request_version,request_params,request_id,selection,request_livemode) VALUES ('new','hash','personal','price_new',2,'https://example.test','buyer',2,'{}','uuid','selection',0)")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
            self.db.execute("UPDATE checkout_orders SET request_params='changed' WHERE id='new'")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO checkout_orders(id,capability_hash,sku,price_id,created_at,origin,created_by,request_id) VALUES ('duplicate','hash','personal','price_new',2,'https://example.test','buyer','uuid')")
        self.db.execute("UPDATE checkout_orders SET account_id='c7k2mq',session_id='cs_existing',paid_at=3 WHERE id='new'")
        self.assertEqual(self.db.execute("SELECT request_params FROM checkout_orders WHERE id='new'").fetchone()[0], '{}')

    def test_live_history_after_deploy_1813_takes_only_the_connector(self):
        # Deploy #1813 applied 0020 and 0021 while the connector tables were
        # still numbered 0019. Live history is every migration up to 0021
        # with no 0019: it must be a prefix, and only 0022 is new.
        live = [e for e in self.entries if e[0] <= "0021"]
        self.assertNotIn("0019", " ".join(n for n, _ in live))
        m.apply(self.query, live)
        m.apply(self.query, self.entries)
        names = [r[0] for r in self.db.execute("SELECT name FROM d1_migrations ORDER BY id")]
        self.assertEqual(names[names.index("0021_ticket_agent_access.sql") + 1], "0022_box_connector.sql")
        self.assertEqual(names, [n for n, _ in self.entries])

    def test_the_manifest_lists_every_migration_file(self):
        on_disk = sorted(p.name for p in (ROOT / m.FOLDER).glob("*.sql"))
        self.assertEqual([n for n, _ in self.entries], on_disk)

    def test_unknown_history_and_tampered_files_refuse(self):
        self.db.execute("CREATE TABLE d1_migrations (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL)")
        self.db.execute("INSERT INTO d1_migrations(name) VALUES ('9999_unknown.sql')")
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "pinned prefix"):
            m.apply(self.query, self.entries)
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder)
            (f / "0001_a.sql").write_text("SELECT 1;")
            (f / "SHA256SUMS").write_text("0" * 64 + "  0001_a.sql\n")
            with self.assertRaisesRegex(ValueError, "checksum"):
                m.migrations(f)


class Outputs(unittest.TestCase):
    def test_reads_the_id_from_list_outputs_and_refuses_without_one(self):
        out = 'access_aud = "aud"\norder_database_id = "0f8b6c2e-1d2a-4b3c-9e8f-7a6b5c4d3e2f"\norder_runner_api_token = <sensitive>\n'
        self.assertEqual(m.database_id(out), "0f8b6c2e-1d2a-4b3c-9e8f-7a6b5c4d3e2f")
        for bad in ('access_aud = "aud"\n', 'order_database_id = "\x1b[0m0f8b6c2e-1d2a-4b3c-9e8f-7a6b5c4d3e2f"\n',
                    'order_database_id = "../../other"\n'):
            with self.assertRaises(ValueError):
                m.database_id(bad)

    def test_a_redirect_never_carries_the_token(self):
        with self.assertRaises(ValueError):
            m.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://other.example/")


store_spec = importlib.util.spec_from_file_location("payg_store", ROOT / "scripts/console/payg_store.py")
store = importlib.util.module_from_spec(store_spec)
store_spec.loader.exec_module(store)
TrialStore = store.TrialStore


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.owner = Mock()
        self.owner.request.side_effect = self.transport
        self.owner.created.return_value = None
        self.owner.retirement_claimed.return_value = False
        self.owner.claim_create.side_effect = [True, False]
        self.owner.record_created.side_effect = self.record
        self.owner.claim_reconciled_unbound_retirement.return_value = True
        self.owner.verified_absent.return_value = True
        self.store = TrialStore(self.owner, *(str(uuid4()) for _ in range(3)))
        self.id = str(uuid4())
        self.actions = []

    def record(self, key, db):
        self.assertEqual(key, self.store.key)
        self.owner.created.return_value = db

    def transport(self, method, path, body):
        self.actions.append(method)
        if path == "/d1/database":
            self.assertEqual(body["name"], self.store.name)
        elif path.endswith("/query"):
            self.assertEqual(path, "/d1/database/" + self.id + "/query")
            sql = body["sql"]
            if sql.startswith("--"):
                self.db.executescript(sql)
                rows = []
            else:
                rows = [dict(r) for r in self.db.execute(sql, body.get("params", []))]
            return {"success": True, "result": [{"success": True, "results": rows}]}
        else:
            self.assertEqual(path, "/d1/database/" + self.id)
        return {"success": True, "result": {"name": self.store.name, "uuid": self.id}}

    def test_prepare_resume_and_remove(self):
        self.assertEqual(self.store.prepare(), self.id)
        self.assertEqual(self.store.prepare(), self.id)
        self.owner.claim_create.assert_called_once()
        self.store.retire()
        self.assertEqual(self.actions.count("DELETE"), 1)
        self.owner.record_absent.assert_called_once_with(self.store.key, self.id)

    def test_lost_create(self):
        self.owner.record_created.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.store.prepare)
        self.assertRaises(ValueError, self.store.prepare)
        self.assertEqual(self.actions, ["POST"])

    def test_production_alias(self):
        self.id = self.store.orders
        self.assertRaises(ValueError, self.store.prepare)
        self.assertEqual(self.actions, ["POST"])

    def test_preexisting(self):
        self.db.execute("CREATE TABLE unrelated(id)")
        self.assertRaises(ValueError, self.store.prepare)
        self.assertEqual(self.actions, ["POST", "GET", "POST"])

    def test_foreign_record(self):
        self.store.prepare()
        self.db.execute("INSERT INTO credit_accounts VALUES ('other','id',NULL)")
        self.assertRaises(ValueError, self.store.prepare)
        self.assertRaises(ValueError, self.store.retire)
        self.assertNotIn("DELETE", self.actions)

    def test_no_release(self):
        self.store.prepare()
        self.owner.claim_reconciled_unbound_retirement.return_value = False
        self.assertRaises(ValueError, self.store.retire)
        self.assertNotIn("DELETE", self.actions)

    def test_no_absence_receipt(self):
        self.store.prepare()
        self.owner.verified_absent.return_value = False
        self.assertRaises(ValueError, self.store.retire)
        self.owner.record_absent.assert_not_called()

    def test_foreign_internal_name(self):
        self.db.execute("CREATE TABLE _cf_other(id)")
        self.assertRaises(ValueError, self.store.prepare)

    def test_lost_delete_reconciles_only(self):
        self.store.prepare()

        def lost(method, path, body):
            result = self.transport(method, path, body)
            if method == "DELETE":
                self.owner.retirement_claimed.return_value = True
                raise TimeoutError
            return result

        self.owner.request.side_effect = lost
        self.assertRaises(TimeoutError, self.store.retire)
        self.assertRaises(ValueError, self.store.prepare)
        TrialStore(self.owner, *self.store.key[1:]).retire()
        self.assertEqual(self.actions.count("DELETE"), 1)
        self.owner.record_absent.assert_called_once_with(self.store.key, self.id)


    def durable(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "private.db"
        ledger = sqlite3.connect(self.path)
        store.StoreOwner.provision(ledger, *self.store.key[1:])
        ledger.close()
        self.approval = Mock(return_value=True)
        return self.restart()

    def restart(self):
        ledger = sqlite3.connect(self.path)
        self.addCleanup(ledger.close)
        owner = store.StoreOwner(ledger, self.approval, None)
        owner._send = self.transport
        return owner

    def test_real_journal(self):
        owner = self.durable()
        self.assertEqual(owner.store.prepare(), self.id)
        resumed = self.restart()
        self.assertEqual(resumed.store.prepare(), self.id)
        original = self.transport

        def dispatch(method, path, body):
            if method == "DELETE":
                original(method, path, body)
                raise TimeoutError
            return original(method, path, body)

        resumed._send = dispatch
        self.assertRaises(TimeoutError, resumed.store.retire)
        check = self.restart()
        check._send = Mock(return_value={"result": [{"uuid": self.store.orders, "name": "orders"}],
                                         "result_info": {"page": 1, "total_count": 2, "count": 1}})
        self.assertRaises(ValueError, check.store.retire)
        check._send.return_value["result_info"]["total_count"] = 1
        check.store.retire()
        self.assertEqual(check.state(self.store.key), ("absent", self.id))
        self.assertEqual(self.actions.count("DELETE"), 1)
        self.assertRaises(ValueError, check.store.prepare)

    def test_no_replay_or_adoption(self):
        owner = self.durable()
        owner._send = Mock(side_effect=TimeoutError)
        self.assertRaises(TimeoutError, owner.store.prepare)
        resumed = self.restart()
        self.assertRaises(ValueError, resumed.store.prepare)
        self.assertRaises(ValueError, resumed.request, "POST", "/d1/database",
                          {"name": self.store.name, "primary_location_hint": "oc"})
        self.assertFalse(self.actions)

    def test_journal_approval_and_path(self):
        owner = self.durable()
        self.approval.return_value = False
        self.assertRaises(ValueError, owner.store.prepare)
        self.assertFalse(self.actions)
        self.approval.return_value = True
        owner.store.prepare()
        self.assertRaises(ValueError, owner.request, "GET", "/d1/database/" + self.store.orders, None)
        self.assertRaises(ValueError, owner.request, "POST", "/d1/database/" + self.id + "/query",
                          {"sql": "SELECT 1"})
        self.approval.return_value = False
        self.assertRaises(ValueError, owner.store.retire)
        self.assertNotIn("DELETE", self.actions)


    @patch("http.client.HTTPSConnection")
    def test_transport(self, connect):
        owner = self.durable()
        del owner._send
        owner.token = lambda: "fixture"
        response = connect.return_value.getresponse.return_value
        response.status = 302
        self.assertRaises(ValueError, owner.store.prepare)
        connect.assert_called_once_with("api.cloudflare.com", timeout=30)
        client = connect.return_value
        self.assertEqual(client.request.call_args.args[:2],
                         ("POST", "/client/v4/accounts/" + m.ACCOUNT + "/d1/database"))
        client.close.assert_called_once()
        self.assertRaises(ValueError, owner.store.prepare)
        client.request.assert_called_once()

    def test_schema_approval_separate(self):
        owner = self.durable()
        self.approval.side_effect = lambda action, *unused: action == "create"
        self.assertRaises(ValueError, owner.store.prepare)
        self.assertEqual(self.actions, ["POST", "GET", "POST"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM sqlite_schema").fetchone()[0], 0)


    def test_unbinding_must_be_stable_and_complete(self):
        import hashlib
        console = Mock()
        bindings = {"CHECKOUT_DB": {"type": "d1", "target_sha256": hashlib.sha256(self.store.orders.encode()).hexdigest()}}
        console.binding_summary.return_value = dict(bindings=bindings, billing_pilot_absent=True)
        current = [{"percentages": {"version": 100}}]
        console.deployment_rows.return_value = current
        store.unbound(console, self.store.orders, self.id)
        for name in ("PAYG_TEST_DB", "SANDBOX_ORDER", "ALIAS"):
            bindings[name] = dict(type="d1", target_sha256=hashlib.sha256(self.id.encode()).hexdigest())
            self.assertRaises(ValueError, store.unbound, console, self.store.orders, self.id)
            del bindings[name]
        console.deployment_rows.side_effect = [current, [{"percentages": {"other": 100}}]]
        self.assertRaises(ValueError, store.unbound, console, self.store.orders, self.id)

    def test_unsettled_grant_blocks_removal(self):
        import json
        owner = self.durable()
        db = owner.db
        db.execute("CREATE TABLE trial(slot,pin,grant_key,box,stop,settled)")
        pin = dict(account_id="cmanat", order_id=self.store.order, buyer_uid=self.store.buyer)
        db.execute("INSERT INTO trial VALUES(1,?,?,'box','stop',NULL)", (json.dumps(pin), '["grant"]'))
        self.assertRaises(ValueError, store.settled, db, self.store.order, self.store.buyer)
        db.execute("UPDATE trial SET settled=1")
        self.assertRaises(ValueError, store.settled, db, self.store.buyer, self.store.order)
        self.assertEqual(store.settled(db, self.store.order, self.store.buyer), ["grant"])


    def test_gateway_lifecycle_requires_matching_settlement(self):
        import json
        ledger = self.durable().db
        console = Mock()
        approval = Mock(return_value=True)

        def dispatch(method, path, body):
            if path == "/d1/database?page=1&per_page=100":
                return {"result": [{"uuid": self.store.orders, "name": "orders"}],
                        "result_info": {"page": 1, "total_count": 1, "count": 1}}
            return self.transport(method, path, body)

        def execute(retiring):
            return store.execute(ledger, console, self.store.orders, self.store.order, self.store.buyer,
                                 retiring, approval, None)

        with patch.object(store, "unbound"), patch.object(store.StoreOwner, "_send", side_effect=dispatch):
            self.assertEqual(execute(False), self.id)
            self.db.execute("INSERT INTO credit_accounts VALUES('cmanat','cust','contract')")
            self.db.execute("""INSERT INTO credit_topups(id,account_id,created_by,sku,price_id,price_cents,
                commit_cents,created_at,session_id,paid_at,commit_id)
                VALUES(?,'cmanat',?,'payg-sandbox-20','price_trial',2000,1818,1,'session',2,'grant')""",
                            (self.store.order, self.store.buyer))
            ledger.execute("CREATE TABLE trial(slot,pin,grant_key,box,stop,settled)")
            pin = dict(account_id="cmanat", order_id=self.store.order, buyer_uid=self.store.buyer)
            grant = ["session", "intent", "charge", 1818, "cust", "contract", "different"]
            with ledger:
                ledger.execute("INSERT INTO trial VALUES(1,?,?,'box','stop',1)", (json.dumps(pin), json.dumps(grant)))
            self.assertRaises(ValueError, execute, True)
            self.assertNotIn("DELETE", self.actions)
            grant[-1] = "grant"
            with ledger:
                ledger.execute("UPDATE trial SET grant_key=?", (json.dumps(grant),))
            self.assertEqual(execute(True), "absent")
            self.assertEqual(execute(True), "absent")
            self.assertEqual(self.actions.count("DELETE"), 1)


def load_tests(loader, tests, pattern):
    # Include the separate Target 2 plan checks in the existing Console CI lane.
    switch = importlib.util.spec_from_file_location("test_switch", Path(__file__).with_name("test-payg-switch.py"))
    suite = importlib.util.module_from_spec(switch)
    switch.loader.exec_module(suite)
    tests.addTests(loader.loadTestsFromModule(suite))
    return tests


if __name__ == "__main__":
    unittest.main()
