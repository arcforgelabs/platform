#!/usr/bin/python3 -I
"""Actual upstream schema + runner contract, without provider credentials."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("migrate", ROOT / "scripts/octopool/migrate.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Migrations(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.entries = m.migrations(ROOT / "tofu/octopool/migrations")

    def query(self, sql):
        if sql.startswith("SELECT"):
            return [{"results": [dict(r) for r in self.db.execute(sql)]}]
        # D1's query endpoint commits a request atomically. Exercise real SQLite SQL.
        try:
            self.db.executescript("BEGIN;" + sql + "COMMIT;")
        except Exception:
            self.db.rollback()
            raise
        return [{"results": []}]

    def test_complete_schema_and_resume_without_replay(self):
        m.apply(self.query, self.entries[:12])
        m.apply(self.query, self.entries)
        self.db.execute("INSERT INTO pools (id, name, policy_json) VALUES ('fixture', 'fixture', '{}')")
        self.db.commit()
        m.apply(self.query, self.entries)
        self.assertEqual(self.db.execute("SELECT count(*) FROM pools WHERE id='fixture'").fetchone()[0], 1)
        self.assertIn("timings_json", [r[1] for r in self.db.execute("PRAGMA table_info(audit_events)")])
        self.assertIn("idx_callers_active_github_org", [r[1] for r in self.db.execute("PRAGMA index_list(callers)")])
        self.assertEqual(self.db.execute("SELECT count(*) FROM d1_migrations").fetchone()[0], 26)
        self.assertEqual(self.db.execute("SELECT count(*) FROM callers").fetchone()[0], 0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO caller_tokens (id, caller_id, client_name, token_hash) VALUES ('a','none','host.local','hash')")

    def test_failed_migration_has_no_receipt_and_unknown_history_refuses(self):
        with self.assertRaises(sqlite3.OperationalError):
            m.apply(self.query, [('0001_broken.sql', 'CREATE TABLE temporary_fixture(id); INVALID SQL;')])
        self.assertEqual(self.db.execute("SELECT count(*) FROM d1_migrations").fetchone()[0], 0)
        self.assertIsNone(self.db.execute("SELECT name FROM sqlite_master WHERE name='temporary_fixture'").fetchone())
        self.db.execute("INSERT INTO d1_migrations(name) VALUES ('unknown.sql')")
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "pinned prefix"):
            m.apply(self.query, self.entries)

    def test_dashboard_admin_changes_only_the_fixed_active_caller(self):
        m.apply(self.query, self.entries)
        def caller(name, user, org, status):
            self.db.execute("INSERT INTO callers (id, name, token_hash, github_login, github_user_id, org_login, status) VALUES (?,?,?,?,?,?,?)",
                            (name, name, "hash-" + name, name, user, org, status))
            self.db.commit()
        roles = lambda: {r[0]: r[1] for r in self.db.execute("SELECT id, dashboard_role FROM callers")}
        user = m.DASHBOARD_ADMINS[0]
        caller("other", 1, m.ORG, "active")
        caller("elsewhere", user, "openclaw", "active")
        caller("disabled", user, m.ORG, "disabled")
        with self.assertRaisesRegex(ValueError, "one active caller"):
            m.grant_dashboard_admin(self.query)
        self.assertEqual(set(roles().values()), {"none"})
        caller("samuel", user, "ArcForgeLabs", "active")
        for _ in range(2):
            m.grant_dashboard_admin(self.query)
            self.assertEqual(roles(), {"other": "none", "elsewhere": "none", "disabled": "none", "samuel": "admin"})
        with self.assertRaisesRegex(ValueError, "unknown job"):
            m.main(["--sql"])

    def test_tampered_input_refuses_before_provider(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder)
            (f / "SHA256SUMS").write_text("0" * 64 + "  0001_init.sql\n")
            (f / "0001_init.sql").write_text("SELECT 1;")
            with self.assertRaisesRegex(ValueError, "checksum"):
                m.migrations(f)
        with patch.object(m.os, "geteuid", return_value=1000), self.assertRaisesRegex(ValueError, "root"):
            m.main()


if __name__ == "__main__":
    unittest.main()
