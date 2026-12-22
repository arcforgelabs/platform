"""Restore host only. Keep the deployment disabled until independent audit is available.

The trusted service holds the global lock through the entire pause, Staff login,
change and sign-out. Its independent authenticated observer must cover every
event since isolation, including pending operations. No operator-supplied evidence.
"""
import time
import math
from uuid import uuid4

from install_service import require
from supervised_install import digest
import writer_control as control


class Barrier:
    def __init__(self, plan, pin, host, audit):
        require(digest(plan) == pin and plan["address"] != plan["restore_address"])
        control.role(plan["installation"]["subject"], plan["restore_address"], "restore")
        self.plan, self.pin, self.host, self.audit = plan, pin, host, audit
        self.start = None
        self.watermark = None
        self.failed = False

    def sample(self):
        """Stop on any observation gap. A restart begins an entirely new wait."""
        require(not self.failed)
        self.failed = True
        challenge = str(uuid4())
        before = time.monotonic()
        row = self.audit(self.pin, challenge)
        address = self.host()
        now = time.time()
        tick = time.monotonic()
        require(row["nonce"] == challenge and row["installation"] == self.pin
                and type(row["as_of"]) is int and 0 <= now - row["as_of"] <= 5
                and 0 <= tick - before <= 5 and row["complete"] is True
                and row["github_paused"] is True and row["issuer_paused"] is True
                and row["signers_paused"] is True and row["policy_absent"] is True
                and row["pending"] == [] and row["uncertain"] == []
                and type(row["since"]) is int and 0 < row["since"] <= row["as_of"])
        ends = row["last_expiry"]
        require(set(ends) == {"assertions", "sessions", "providers"}
                and all(type(v) is int and v >= 0 for v in ends.values()))
        anchor = dict(installation=self.pin, since=row["since"], last_expiry=ends,
                      pause_id=row["pause_id"], address=self.plan["restore_address"])
        require(type(anchor["pause_id"]) is str and anchor["pause_id"]
                and address == self.plan["restore_address"] and digest(self.plan) == self.pin)
        if self.start is None:
            self.start = tick
            self.evidence = digest(anchor)
        else:
            require(digest(anchor) == self.evidence and self.watermark <= row["as_of"]
                    and tick >= self.previous)
        self.previous = tick
        self.watermark = row["as_of"]
        self.pause_id = row["pause_id"]
        self.since = row["since"]
        ready = (tick - self.start >= 490 and self.watermark - self.since >= 490
                 and self.watermark > max(ends.values()))
        if ready and not hasattr(self, "ready_at"):
            self.ready_at = math.ceil(time.time())
        require(0 <= time.time() - self.watermark <= 5 and 0 <= time.monotonic() - before <= 5)
        self.failed = False
        return ready

    def wait(self):
        while not self.sample():
            time.sleep(2)
        return self.evidence

    def restore(self, event, approved, journal, observer, display):
        """Only after independently authenticating the exact fresh event."""
        require(hasattr(self, "ready_at"))
        saved = self.plan["installation"]

        def attest(candidate):
            control.validate_event(candidate, approved)
            require(self.sample() and candidate["action"] == "restore"
                    and candidate["installation"] == saved["proof"] and candidate["paused_at"] == self.since
                    and candidate["evidence"] == self.evidence
                    and candidate["start"] >= max(self.since + 490, self.ready_at)
                    and candidate["deploy"] == self.plan["deploy"]
                    and candidate["source"] == self.plan["source"]
                    and all(candidate[k] == saved[k] for k in ("entity","cluster","accessors")))
            return self.evidence

        try:
            attest(event)
            control.attended(event, approved, journal, observer, display, attest)
        finally:
            self.failed = True
