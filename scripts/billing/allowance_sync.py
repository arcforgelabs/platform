"""Gateway-initiated allowance handoff. No inbound gateway service.

Install only after the issuer committed the full hold. A failed install
leaves the pool open. Close the same pool on the same tenant object and
import every used slot before releasing any of the remaining balance.
"""
import http.client
import json
import re
import secrets

import edge_allowance
from allowance_import import import_call
from router_runtime import Held, canonical, require
from wallet_bridge import unique


def _post(creds, operation, body):
    require(operation in ("install", "close", "slot", "identity"))
    require(set(creds) == {"access_client_id", "access_client_secret", "admin_token"})
    require(all(type(v) is str and re.fullmatch("[!-~]{1,4096}", v) for v in creds.values()))
    conn = http.client.HTTPSConnection("clawrouter.arcforge.au", timeout=10)
    try:
        headers = {"CF-Access-Client-Id": creds["access_client_id"],
                   "CF-Access-Client-Secret": creds["access_client_secret"],
                   "Authorization": "Bearer " + creds["admin_token"],
                   "Cache-Control": "no-store", "Content-Type": "application/json"}
        conn.request("POST", "/v1/admin/prepaid/" + operation, body, headers)
        response = conn.getresponse()
        require(response.status == 200 and response.headers.get_content_type() == "application/json"
                and not response.getheader("Location"))
        raw = response.read(16385)
        require(0 < len(raw) <= 16384 and response.length in (0, None))
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    finally:
        conn.close()


class _Receipt:
    """One single-writer operation. Accept only the exact authenticated RPC reply."""
    def __init__(self, authority, account, pool):
        self.authority = authority
        self.account, self.pool = account, pool
        self.replies = {}

    def rpc(self, operation, payload):
        nonce = secrets.token_hex(16)
        body = canonical(dict(account=self.account, nonce=nonce, payload=payload)).encode("ascii")
        require(len(body) <= 16384)
        response = _post(self.authority.router_control_credentials(self.account), operation, body)
        require(set(response) == {"nonce", "account", "result"} and response["nonce"] == nonce
                and response["account"] == self.account)
        result = response["result"]
        require(type(result) is dict and result["allowanceId"] == self.pool)
        if operation == "slot":
            require(result["slot"] == payload["slot"])
        self.replies[operation] = (result, canonical(result))
        return result

    def _match(self, operation, value):
        original, encoded = self.replies[operation]
        require(value is original and canonical(value) == encoded)
        return json.loads(encoded)

    def authenticate_import(self, value):
        return self._match("slot", value)

    def authenticate_close(self, value):
        return self._match("close", value)

    def slot_verified(self, grant, record, value):
        return (grant["account"] == self.account and grant["allowanceId"] == self.pool
                and canonical(record) == canonical(self.authenticate_import(value)))

    def terminal_verified(self, grant, end, value):
        return (grant["account"] == self.account and grant["allowanceId"] == self.pool
                and canonical(end) == canonical(self.authenticate_close(value)))

    def authenticated_observation(self, receipt):
        require(canonical(receipt) == canonical(self.replies["slot"][0]["receipt"]))
        return self.authority.authenticated_observation(receipt)


def _load(wallet, pool):
    require(not wallet.db.in_transaction)
    row = wallet.db.execute("""SELECT a.account,a.closed,h.quote FROM edge_allowances a
        JOIN holds h ON h.reservation=a.id WHERE a.id=?""", (pool,)).fetchone()
    require(row)
    grant = json.loads(row["quote"])
    edge_allowance.message(grant)
    require(grant["account"] == row["account"] and grant["allowanceId"] == pool)
    return row, grant


def drain(wallet, authority, pool):
    """Fence installs and sends before reading the terminal slot count.

    Replay this operation after an interrupted transfer or to retrieve late
    observations. Never infer a zero count from a timeout or missing object.
    """
    try:
        row, grant = _load(wallet, pool)
        client = _Receipt(authority, row["account"], pool)
        end = client.rpc("close", dict(allowanceId=pool))
        require(set(end) == {"allowanceId", "closed", "consumed"} and end["closed"] is True)
        count = end["consumed"]
        require(type(count) is int and 0 <= count <= grant["calls"])
        require(row["closed"] is None or row["closed"] == canonical(end))
        for slot in range(1, count + 1):
            result = client.rpc("slot", dict(allowanceId=pool, slot=slot))
            import_call(wallet, client, result)
        return edge_allowance.close(wallet, client, end)
    except Exception:
        pass
    raise Held("allowance readback required")


def install(wallet, authority, envelope):
    """Only send the exact signed grant retained against a live wallet hold."""
    try:
        data = json.loads(canonical(envelope))
        require(set(data) == {"allowance", "signature"} and re.fullmatch("[0-9a-f]{128}", data["signature"]))
        pool = data["allowance"]["allowanceId"]
        row, grant = _load(wallet, pool)
        require(row["closed"] is None and canonical(data["allowance"]) == row["quote"])
        now = wallet.readers.now_ms()
        require(type(now) is int and wallet.readers.authoritative_time(now) is True
                and grant["at"] <= now < grant["expires"])
        require(authority.install_verified(dict(grant), now) is True)
        result = _Receipt(authority, row["account"], pool).rpc("install", data)
        require(set(result) == {"allowanceId", "closed", "consumed"} and result["closed"] is False)
        require(type(result["consumed"]) is int and 0 <= result["consumed"] <= grant["calls"])
        return result["consumed"]
    except Exception:
        pass
    raise Held("allowance installation unconfirmed")


def cycle(wallet, authority, account):
    """One background tick for an approved tenant. No inference or payment.

    The sole wallet writer supplies fresh terms, or None to revoke. Recovery
    never needs a new grant to fence a previously committed allowance.
    """
    db = wallet.db
    require(not db.in_transaction)
    now = wallet.readers.now_ms()
    require(type(now) is int and wallet.readers.authoritative_time(now) is True)
    row = db.execute("SELECT id,expires FROM edge_allowances WHERE account=? AND closed IS NULL",
                     (account,)).fetchone()
    if row:
        if now < row["expires"]:
            _, grant = _load(wallet, row["id"])
            if (authority.current_plan(account) is not None
                    and authority.install_verified(dict(grant), now) is True and now >= grant["at"]):
                return "reserved"
        drain(wallet, authority, row["id"])
    else:
        pending = db.execute("""SELECT DISTINCT e.pool FROM edge_imports e
            JOIN chargeable_calls c USING(reservation)
            WHERE c.account=? AND c.usage IS NULL""", (account,)).fetchall()
        for prior in pending:
            drain(wallet, authority, prior["pool"])
    if db.execute("SELECT 1 FROM chargeable_calls WHERE account=? AND usage IS NULL",
                  (account,)).fetchone():
        return "awaiting_usage"
    plan = authority.current_plan(account)
    if plan is None:
        return "stopped"
    job, revision, terms = plan
    require(job["account"] == account)
    envelope = edge_allowance.issue(wallet, job, revision, terms, authority)
    install(wallet, authority, envelope)
    return "installed"
