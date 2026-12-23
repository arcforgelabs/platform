"""Disabled writer-restore Linode leases. No parent credential in the executor."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import re
import time

import stage_link as link
import stage_native as native
from stage_native import require

INSTALLATION = None
MINT_SHA256 = "82eb2fee72dd069cdf3af43e08927a2282c19fd59b3694271e46a209c7e34e6f"


def _inventory(port):
    rows, count, pages, page = {}, None, None, 1
    while True:
        data = port.inventory(page)
        require(type(data) is dict and type(data["data"]) is list
                and all(type(data[k]) is int for k in ("page", "pages", "results"))
                and data["page"] == page and 0 <= data["results"] <= 10000)
        if page == 1:
            count, pages = data["results"], data["pages"]
        require((data["results"], data["pages"]) == (count, pages)
                and pages == max(1, (count+99)//100)
                and len(data["data"]) == min(100, count-len(rows)))
        for row in data["data"]:
            ident = row["id"]
            require(type(ident) is int and ident > 0 and ident not in rows
                    and type(row["label"]) is str)
            rows[ident] = row
        if page == pages:
            require(len(rows) == count)
            return rows
        page += 1


def _labels(port):
    return {i: row["label"] for i, row in _inventory(port).items()}


def _exact(row, request):
    scopes = row["scopes"]
    require(type(scopes) is str and " ".join(sorted(scopes.split())) == request["scopes"]
            and row["label"] == request["label"] and row["expiry"] == request["expiry"])


class Leases:
    def __init__(self):
        self.site = INSTALLATION
        self.started = self.ready = self.spent = False

    def _check(self, write):
        o, p = self.owner, self.policy
        require(self.site is INSTALLATION and self.site is not None
                and type(o) is link.Link and native.INSTALLATION is o
                and type(p) is link.Spend and p is link.SPEND is o.policy
                and p.executor.linode is self and self.site.account == p.account
                and all(self.site is not x for x in (p.executor, p.executor.local, p.approval,
                        p.pricing, o.custody, o.authority, o.retirement, o.authority.issuer,
                        o.authority.fence, o.journal, o))
                and o.claimed is True and o.completed is False and o.consumed is write
                and type(o.authority.window.end) is int
                and o.binding == self.binding and o.authority.window.end == self.expiry
                and 0 < self.expiry-time.time() <= 1200)
        o.separate(o.authority, o.retirement, o.journal)
        o._check()
        if write:
            fd, receipt, proof, end = self.order
            message, signature = proof
            r = p.executor.reader
            require(type(proof) is tuple and type(message) is bytes and type(signature) is bytes
                    and type(receipt) is bytes and type(end) is int and end == o.end
                    and "spend-claimed" in o.journal.records)
            challenge = json.loads(message)["challenge"]
            require(re.fullmatch("[0-9a-f]{64}", challenge))
            quote = link._quote(p, receipt)
            o._validate((message, signature, challenge, self.limits, p.public_key, p), receipt, quote)
            o._live()
            claim = dict(vars(o.attempt), binding=self.binding, approval=self.approval,
                         saved_plan_sha256=o.plan)
            require(r is p.executor.reader and fd == r.fd and r.owner is o
                    and native.digest(native.sealed(fd)) == o.plan and native.sealed(fd) == r.saved
                    and o.journal.records["spend-claimed"][1] == json.dumps(claim, sort_keys=True).encode("ascii")
                    and proof == o.proof and self.approval == o.approved)
        else:
            require(o.plan is None)
        o._budget(60)

    @contextmanager
    def plan_once(self):
        require(not self.started)
        self.started = True
        o = self.owner = native.INSTALLATION
        self.policy, self.binding, self.expiry = o.policy, o.binding, o.authority.window.end
        self.limits = o.end, o.limit, self.expiry, o.authority.limit
        with self._lease(False) as token:
            yield token
        self.ready = True

    @contextmanager
    def apply_once(self, fd, receipt, proof, end):
        require(self.ready and not self.spent)
        self.spent = True
        self.order = fd, receipt, proof, end
        self.approval = self.owner.approved
        with self._lease(True) as token:
            yield token

    @contextmanager
    def _lease(self, write):
        self._check(write)
        phase = "apply" if write else "plan"
        mode = "read_write" if write else "read_only"
        require(type(self.expiry) is int and re.fullmatch("[0-9a-f]{64}", self.binding))
        request = dict(label=f"writer-2059-{phase}-{self.binding}",
                       scopes=f"firewall:{mode} linodes:{mode}",
                       expiry=datetime.fromtimestamp(self.expiry, timezone.utc).replace(tzinfo=None).isoformat())
        # A separate supervisor arms durable, account-bound cleanup before POST.
        # It owns the parent and never returns its API or any unrelated token.
        port = self.site.reserve(MINT_SHA256, self.policy.account, self.binding,
                                 phase, native.canonical(request), self.approval if write else None)
        require(port is not None)
        verified = False
        try:
            before = _labels(port)
            require(request["label"] not in before.values() and port.armed() is True)
            self._check(write)
            created = port.issue_once()
            ident = created["id"]
            require(type(ident) is int and ident > 0 and ident not in before
                    and created["label"] == request["label"])
            token = None
            try:
                token = created.pop("token")
                require(type(token) is str and re.fullmatch("[A-Za-z0-9]{32,128}", token))
                _exact(created, request)
                rows = _inventory(port)
                require({i: row["label"] for i, row in rows.items()} == {**before, ident: request["label"]})
                _exact(rows[ident], request)
                require(port.status_once(ident, "before") == 200 and port.armed() is True)
                self._check(write)
                yield token
            finally:
                token = None
                # Never require continued plan validity, approval or time to revoke.
                try:
                    deleted = port.delete_once(ident)
                finally:
                    try:
                        absent = _labels(port) == before
                    finally:
                        try:
                            denied = port.status_once(ident, "after") == 401
                        finally:
                            witnessed = port.retired(ident)
                require(deleted is True and absent and denied and witnessed is True)
                verified = True
        finally:
            if not verified:
                port.hold()
