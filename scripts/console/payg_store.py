"""Fixed Target 2 D1 operations for the admitted Console owner under its lock.

No CLI, token loading or arbitrary target. The owner supplies the authenticated
account-relative transport and a durable single-use journal. Its retirement
approval must attest unbinding, reconciliation and exclusive ownership.
"""
import hashlib
from pathlib import Path
import sqlite3
from uuid import UUID


FILES = {
    "migrations/0004_credit_topups.sql": "336977137b05727eb9b9c2598b72a6247992b0edd3222674ed375fbf3479be58",
    "billing/credit-sandbox.sql": "975557123deb563e9f1e0060dd6a84edc26ff927ec0ea946f78f56e285ec509c",
}
CATALOG = """SELECT type,name,sql FROM sqlite_schema
WHERE name NOT GLOB 'sqlite_*' AND NOT (type = 'table' AND name = '_cf_KV') ORDER BY type,name"""
FOREIGN = """SELECT
 (SELECT count(*) FROM credit_topups WHERE id IS NOT ? OR account_id IS NOT 'cmanat' OR created_by IS NOT ?)
 + (SELECT count(*) FROM credit_accounts WHERE account_id IS NOT 'cmanat')
 + (SELECT count(*) FROM credit_events WHERE topup_id IS NOT ?) AS other"""
EMPTY = """SELECT (SELECT count(*) FROM credit_topups) + (SELECT count(*) FROM credit_accounts)
 + (SELECT count(*) FROM credit_events) AS used"""


def require(ok):
    if ok is not True:
        raise ValueError("Target 2 store evidence missing or different")


def identifier(value):
    require(isinstance(value, str) and str(UUID(value)) == value and UUID(value).version == 4)
    return value


def schema():
    parts = []
    for path, digest in FILES.items():
        raw = (Path(__file__).resolve().parents[2] / "ui/worker" / path).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == digest)
        parts.append(raw.decode())
    sql = "\n".join(parts)
    db = sqlite3.connect(":memory:")
    try:
        db.row_factory = sqlite3.Row
        db.executescript(sql)
        return sql, [dict(row) for row in db.execute(CATALOG)]
    finally:
        db.close()


class TrialStore:
    def __init__(self, owner, order, buyer, orders_db):
        self.owner = owner
        self.order = identifier(order)
        self.buyer = identifier(buyer)
        self.orders = identifier(orders_db)
        require(len({order, buyer, orders_db}) == 3)
        self.name = "target2-" + order
        self.key = ("cmanat", order, buyer, orders_db)

    def call(self, method, tail="", body=None):
        reply = self.owner.request(method, "/d1/database" + tail, body)
        require(reply["success"])
        return reply["result"]

    def match(self, info):
        require(info["name"] == self.name)
        db = identifier(info["uuid"])
        require(db not in self.key)
        return db

    def check(self, db):
        require(identifier(db) not in self.key)
        require(self.match(self.call("GET", "/" + db)) == db)

    def query(self, db, sql, params=None):
        body = {"sql": sql}
        if params:
            body["params"] = params
        results = self.call("POST", "/" + db + "/query", body)
        require(bool(results) and all(row["success"] is True for row in results))
        if params or sql in (CATALOG, EMPTY):
            require(len(results) == 1)
            return results[0]["results"]

    def prepare(self):
        sql, expected = schema()
        db = self.owner.created(self.key)
        if db is None:
            # A lost create receipt must never lead to adoption by name or replay.
            require(self.owner.claim_create(self.key))
            db = self.match(self.call("POST", body={"name": self.name, "primary_location_hint": "oc"}))
            self.owner.record_created(self.key, db)
            require(self.owner.created(self.key) == db)
        require(self.owner.retirement_claimed(self.key, db) is False)
        self.check(db)
        actual = self.query(db, CATALOG)
        if actual == []:
            self.query(db, sql)
            actual = self.query(db, CATALOG)
        require(actual == expected)
        require(self.query(db, EMPTY) == [{"used": 0}])
        return db

    def retire(self):
        db = self.owner.created(self.key)
        require(identifier(db) not in self.key)
        claimed = self.owner.retirement_claimed(self.key, db)
        require(type(claimed) is bool)
        if not claimed:
            self.check(db)
            require(self.query(db, CATALOG) == schema()[1])
            require(self.query(db, FOREIGN, [self.order, self.buyer, self.order]) == [{"other": 0}])
            require(self.owner.claim_reconciled_unbound_retirement(self.key, db))
            self.call("DELETE", "/" + db)
        require(self.owner.verified_absent(self.key, db))
        self.owner.record_absent(self.key, db)
