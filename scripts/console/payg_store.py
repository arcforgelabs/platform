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


class StoreOwner:
    """One private gateway ledger. The caller holds the Console job lock.

    provision() is for first placement only. Never repair a missing ledger
    during a retry. The approval callback rechecks the installed release,
    assignment and unbinding evidence under the same lock before dispatch.
    """

    @staticmethod
    def provision(db, order, buyer, orders_db):
        store = TrialStore(None, order, buyer, orders_db)
        with db:
            db.execute("CREATE TABLE target2_store (slot INTEGER PRIMARY KEY CHECK(slot=1), "
                       "order_id TEXT, buyer TEXT, orders_db TEXT, phase TEXT, store_id TEXT)")
            db.execute("INSERT INTO target2_store VALUES (1,?,?,?,'new',NULL)", store.key[1:])

    def __init__(self, db, approval, token):
        self.dispatch = None
        self.db, self.approval, self.token = db, approval, token
        self.key = ("cmanat", *self.db.execute(
            "SELECT order_id,buyer,orders_db FROM target2_store WHERE slot=1").fetchone())
        self.store = TrialStore(self, *self.key[1:])

    def state(self, key):
        require(key == self.key)
        row = self.db.execute(
            "SELECT phase,store_id FROM target2_store WHERE slot=1 AND order_id=? AND buyer=? AND orders_db=?",
            key[1:]).fetchone()
        require(row is not None)
        return tuple(row)

    def move(self, key, old, new, db):
        require(key == self.key and not self.db.in_transaction)
        with self.db:
            count = self.db.execute(
                "UPDATE target2_store SET phase=?,store_id=? WHERE slot=1 AND order_id=? AND buyer=? "
                "AND orders_db=? AND phase=? AND store_id IS ?",
                (new, db, *key[1:], old, None if old in ('new', 'creating') else db)).rowcount
            require(count == 1)
        self.dispatch = new if new in ("creating", "retiring") else None
        return True

    def created(self, key):
        phase, db = self.state(key)
        if phase == "new" and db is None:
            return None
        require(phase in ("ready", "retiring", "absent"))
        return identifier(db)

    def claim_create(self, key):
        require(self.approval("create", key, None))
        return self.move(key, "new", "creating", None)

    def record_created(self, key, db):
        self.move(key, "creating", "ready", identifier(db))

    def retirement_claimed(self, key, db):
        phase, actual = self.state(key)
        require(actual == db and phase in ("ready", "retiring", "absent"))
        return phase != "ready"

    def claim_reconciled_unbound_retirement(self, key, db):
        require(self.approval("retire", key, db))
        return self.move(key, "ready", "retiring", db)

    def record_absent(self, key, db):
        if self.state(key) != ("absent", db):
            self.move(key, "retiring", "absent", db)

    def verified_absent(self, key, db):
        require(self.retirement_claimed(key, db))
        payload = self._send("GET", "/d1/database?page=1&per_page=100", None)
        rows, info = payload["result"], payload["result_info"]
        require(isinstance(rows, list) and info["page"] == 1 and
                info["count"] == info["total_count"] == len(rows))
        ids = {identifier(row["uuid"]) for row in rows}
        require(len(ids) == len(rows) and self.store.orders in ids)
        return db not in ids and all(row["name"] != self.store.name for row in rows)

    def request(self, method, path, body):
        phase, db = self.state(self.key)
        base = "/d1/database"
        if phase in ("creating", "retiring"):
            require(self.dispatch == phase)
            self.dispatch = None
        if phase == "creating":
            require(method == "POST" and path == base and body == {
                "name": self.store.name, "primary_location_hint": "oc"})
        else:
            require(identifier(db) not in self.key)
            target = base + "/" + db
            if phase == "retiring":
                require(method == "DELETE" and path == target and body is None)
            else:
                require(phase == "ready")
                if method == "GET":
                    require(path == target and body is None)
                else:
                    require(method == "POST" and path == target + "/query")
                    if body == {"sql": schema()[0]}:
                        require(self.approval("migrate", self.key, db))
                    require(body in ({"sql": CATALOG}, {"sql": EMPTY}, {"sql": schema()[0]},
                                     {"sql": FOREIGN, "params": [self.store.order, self.store.buyer, self.store.order]}))
        return self._send(method, path, body)

    def _send(self, method, path, body):
        import http.client
        import json
        client = http.client.HTTPSConnection("api.cloudflare.com", timeout=30)
        try:
            client.request(method, "/client/v4/accounts/fdc03af65091401927c0557d895df743" + path,
                           None if body is None else json.dumps(body),
                           {"Authorization": "Bearer " + self.token(), "Content-Type": "application/json"})
            response = client.getresponse()
            require(200 <= response.status < 300)
            raw = response.read(1048577)
            require(len(raw) <= 1048576)
            payload = json.loads(raw)
            require(payload["success"])
            return payload
        finally:
            client.close()
