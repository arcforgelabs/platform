#!/usr/bin/python3 -I
"""The console order table's pinned migrations on real SQLite, without credentials."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("migrate", ROOT / "scripts/console/migrate.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Migrations(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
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

    def test_every_migration_once_and_resume(self):
        m.apply(self.query, self.entries[:2])
        m.apply(self.query, self.entries)
        m.apply(self.query, self.entries)
        names = [r[0] for r in self.db.execute("SELECT name FROM d1_migrations ORDER BY id")]
        self.assertEqual(names, [n for n, _ in self.entries])
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"checkout_orders", "stripe_events", "runner_orders"} <= tables)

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


if __name__ == "__main__":
    unittest.main()
