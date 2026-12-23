"""Independent supervisor implementation. Never instantiate inside plan executor."""
from datetime import datetime, timezone
from http.client import HTTPSConnection
import os
import re
import time

from stage_native import canonical, require


class Port:
    """One armed reservation. Pinned supervisor owns API and serializes calls."""

    def __init__(self, mint, api, guard, binding, phase, encoded, approval):
        require(os.path.samestat(os.fstat(2), os.stat("/dev/null"))
                and type(api) is mint.Api and api.curl == "/usr/bin/curl"
                and mint.API == "https://api.linode.com/v4"
                and type(guard.end) is int and phase in ("plan", "apply")
                and re.fullmatch("[0-9a-f]{64}", binding)
                and ((phase == "plan" and approval is None)
                     or (phase == "apply" and re.fullmatch("[0-9a-f]{64}", approval))))
        mode = "read_only" if phase == "plan" else "read_write"
        self.end = guard.end
        self.request = dict(label=f"writer-2059-{phase}-{binding}",
                            scopes=mint.check_scopes([f"linodes:{mode}", f"firewall:{mode}"]),
                            expiry=datetime.fromtimestamp(self.end, timezone.utc).replace(tzinfo=None).isoformat())
        require(canonical(self.request) == encoded and 0 < self.end-time.time() <= 1200
                and guard.reserve(binding, phase, encoded, approval) is True)
        self.guard, self.api = guard, api
        self.token = self.ident = None
        self.sent = self.deleted = self.denied = False
        self.deleting = self.witnessed = False
        self.checked = set()

    def armed(self):
        return (self.guard.current() is True and type(self.guard.end) is int
                and self.guard.end == self.end and 0 < self.end-time.time() <= 1200)

    def inventory(self, page):
        require(type(page) is int and 1 <= page <= 100)
        row = self.api.request("GET", f"profile/tokens?page={page}&page_size=100")
        return dict(page=row["page"], pages=row["pages"], results=row["results"],
                    data=[{k: r[k] for k in ("id", "label", "scopes", "expiry")}
                          for r in row["data"]])

    def issue_once(self):
        require(not self.sent and self.armed())
        self.sent = True
        require(self.guard.claim_issue() is True and self.armed())
        row = self.api.request("POST", "profile/tokens", dict(self.request))
        ident = row["id"]
        require(type(ident) is int and ident > 0 and row["label"] == self.request["label"])
        self.ident = ident
        self.token = row.get("token")
        require(self.guard.record(ident) is True)
        return dict(row)

    def status_once(self, ident, phase):
        require(type(ident) is int and ident == self.ident and phase in ("before", "after")
                and phase not in self.checked and self.deleted == (phase == "after")
                and type(self.token) is str and re.fullmatch("[A-Za-z0-9]{32,128}", self.token))
        self.checked.add(phase)
        conn = HTTPSConnection("api.linode.com", timeout=10)
        try:
            conn.set_debuglevel(0)
            conn.request("GET", "/v4/linode/instances?page=1&page_size=25",
                         headers={"Authorization": "Bearer " + self.token})
            status = conn.getresponse().status
            if phase == "after":
                self.denied = status == 401
            return status
        finally:
            conn.close()

    def delete_once(self, ident):
        require(type(ident) is int and ident == self.ident and not self.deleting)
        self.deleting = True
        require(self.guard.claim_delete(ident) is True)
        self.deleted = True
        return self.api.request("DELETE", f"profile/tokens/{ident}") == {}

    def retired(self, ident):
        require(type(ident) is int and ident == self.ident and not self.witnessed)
        self.witnessed = True
        try:
            return self.guard.verify_absence(ident) is True and self.deleted and self.denied
        finally:
            self.token = None
            self.api.close()

    def hold(self):
        # Also called directly by the supervisor on IPC loss. Never reissue a
        # DELETE if the first claim or reply is missing.
        try:
            if self.ident is not None and not self.witnessed:
                try:
                    if not self.deleting:
                        self.delete_once(self.ident)
                finally:
                    try:
                        if self.deleted and "after" not in self.checked:
                            self.status_once(self.ident, "after")
                    finally:
                        self.retired(self.ident)
        finally:
            try:
                self.guard.hold()
            finally:
                self.token = None
                self.api.close()
