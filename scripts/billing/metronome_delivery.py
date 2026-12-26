"""Single-attempt delivery for the dedicated OpenAI outbox.

Gateway authority supplies verified production credentials and pins their
workspace, exact roles, approved metric and exclusive sender. It must check
historical contract, grant, pricing, finality and open billing window in
wallet.readers.delivery_verified. No launcher or credential lookup here.

https://docs.metronome.com/api-reference/usage/ingest-events
https://docs.metronome.com/api-reference/usage/search-events
"""

from datetime import datetime, timezone
import hashlib
import http.client
import json
import re

import key_day
from openai_provisioning import Held, require
from router_runtime import canonical


def _unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs))
    return data


def _post(token, path, payload):
    """HTTPSConnection never follows redirects or retries a failed POST."""
    try:
        conn = http.client.HTTPSConnection("api.metronome.com", timeout=15)
        try:
            conn.request("POST", path, canonical(payload).encode(), {
                "Authorization": "Bearer " + token, "Content-Type": "application/json",
                "Accept": "application/json"})
            response = conn.getresponse()
            require(response.status == 200)
            body = response.read(1_000_001)
            require(len(body) <= 1_000_000 and response.length in (None, 0))
            if path == "/v1/ingest":
                # The documented 200 has no response schema. Never infer rating.
                require(body.strip() in (b"", b"{}"))
                return True
            require(response.headers.get_content_type() == "application/json")
            rows = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
            require(type(rows) is list)
            return rows
        finally:
            conn.close()
    except Exception:
        raise Held("Metronome delivery unverified") from None


def _instant(value):
    require(type(value) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?Z", value))
    return datetime.fromisoformat(value[:-1] + "+00:00")


class Delivery:
    """Never call the transport separately. key_day owns the durable claim."""

    def __init__(self, wallet, authority, metric_id):
        require(type(metric_id) is str and metric_id.strip())
        self.wallet, self.authority, self.metric = wallet, authority, metric_id

    def _token(self, role):
        token = self.authority.production_token(role, self.metric)
        require(type(token) is str and re.fullmatch(r"(?!sk-|sk_|rk_|whsec_)[!-~]{16,512}", token))
        return token

    def _event(self, tx, *, before_send=False):
        row = self.wallet.db.execute("""SELECT body, state, h.* FROM prepaid_outbox
            JOIN holds h ON h.reservation=transaction_id WHERE transaction_id=?""", (tx,)).fetchone()
        require(row and row["state"] in ("claimed", "accepted") and not row["reflected"])
        receipt = json.loads(row["receipt"], object_pairs_hook=_unique)
        start, amount = receipt["start"], receipt["amountE8"]
        now = self.wallet.readers.now_ms()
        require(self.wallet.readers.authoritative_time(now) is True)
        require(type(start) is int and start % key_day.reports.DAY == 0 and
                start + key_day.reports.DAY <= now < start + 34 * key_day.reports.DAY)
        source = hashlib.sha256(canonical(
            ["openai", receipt["project"], receipt["keyRef"], start]).encode()).hexdigest()
        require(receipt["sourceId"] == source and tx == row["source"] == "openai_day_" + source)
        owner = {k: receipt[k] for k in key_day.reports.IDS}
        require(canonical(owner) == row["proof"] and owner["account"] != "c8g5zq")
        require(row["grant_id"] == owner["grantId"] and row["policy"] == "key_day")
        require(type(amount) is int and 0 < amount == row["outstanding"])
        event = dict(transaction_id=tx, customer_id=owner["customer"], event_type="shared_aud_usage",
                     timestamp=datetime.fromtimestamp(start // 1000, timezone.utc).strftime("%Y-%m-%dT00:00:00Z"),
                     properties=dict(service="ai", amount_aud_1e8=str(amount)))
        require(row["body"] == row["quote"] == canonical(event))
        if before_send:
            # Search can take seconds. Recheck the live window at the actual send boundary.
            require(row["state"] == "claimed" and
                    self.wallet.readers.delivery_verified(receipt, json.loads(row["body"]),
                                                          now) is True)
        return event

    def _matched(self, event, reader):
        rows = _post(reader, "/v1/events/search", {"transactionIds": [event["transaction_id"]]})
        if not rows:
            return False
        try:
            record, = rows
            require(record["is_duplicate"] is False and record["id"])
            require(_instant(record["timestamp"]) == _instant(event["timestamp"]) <= _instant(record["processed_at"]))
            require(all(record[k] == event[k] for k in ("transaction_id", "customer_id", "event_type", "properties")))
            require(record["matched_customer"]["id"] == event["customer_id"])
            # The public reference says matched_billable_metrics. Sandbox receipts
            # cleared through billable_metrics. Accept either, never a conflict.
            found = [record[k] for k in ("matched_billable_metrics", "billable_metrics") if k in record]
            require(found and all(rows == found[0] for rows in found))
            metric, = found[0]
            require(metric["id"] == self.metric)
            return True
        except Exception:
            raise Held("Metronome event mismatch") from None

    def send(self, tx):
        """Attempt once. On any claimed outcome use only readback thereafter."""
        reader, ingest = self._token("reader"), self._token("ingest")
        require(reader != ingest)

        def once(batch):
            event = self._event(tx)
            require(batch == [event])
            if self._matched(event, reader):
                return True
            require(self._event(tx, before_send=True) == event)
            return _post(ingest, "/v1/ingest", batch)

        key_day.deliver(self.wallet, tx, once)

    def readback(self, tx):
        """A positive match proves processing only. Never release funds here."""
        event = self._event(tx)
        if not self._matched(event, self._token("reader")):
            return False
        with self.wallet.runtime._write():
            require(self._event(tx) == event)
            self.wallet.db.execute("UPDATE prepaid_outbox SET state='accepted' WHERE transaction_id=?", (tx,))
        return True
