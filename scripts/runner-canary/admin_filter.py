"""Disabled source for #2059. No query, file, network, credential or installer.

select() runs ONLY inside the existing logging boundary. No complete line or
unmatched field may cross that boundary. Actual pre-bound request IDs, HTTP
receipt capture, cursor continuity and withdrawal are independent inputs.
"""
from datetime import datetime, timezone
from time import monotonic, time
from admin_projection import EXPECTED, SOURCE, VOTERS, _validate
from admin_retirement import _same
from install_service import require
from owner_inventory import _uuid
from reconcile_grant import _hash
from restore_service import authenticated
from supervised_install import canonical, digest

HOSTS = tuple("prod-forge-openbao" + ("" if n == 1 else f"-{n}") for n in VOTERS)
ROUTES = (("sys/generate-root/update", "update"),
          ("auth/token/revoke-self", "update"),
          ("auth/token/lookup-self", "read"))


def select(row, identities):
    """Fixed in-pipeline predicate. Never forward bodies, accessors or error text."""
    request = row.get("request")
    require(type(request) is dict)
    rid = request.get("id")
    _uuid(rid)
    key = digest(rid)
    if key not in identities:
        return None
    i = identities.index(key)
    require((request["path"], request["operation"]) == ROUTES[i]
            and row["type"] in ("request", "response"))
    stamp = datetime.fromisoformat(row["time"])
    require(stamp.tzinfo == timezone.utc)
    return dict(request=key, phase=row["type"], at=int(stamp.timestamp()),
                path=request["path"], verb=request["operation"])


class Source:
    """One independently controlled, pinned source. No owner-supplied outcomes.

    pipeline is the trusted, already armed logging service for this binding.
    Its fixed operations accept neither selectors nor arbitrary destinations.
    Normal log forwarding remains untouched. The independent emergency cutoff
    must retire it even if this process does not return.
    """
    def __init__(self, binding, *, deadline, pipeline, source_key, sign, current):
        _validate(binding)
        require(type(deadline) is int and binding["reserved"] < deadline <= binding["reserved"] + 300
                and type(source_key) is bytes and len(source_key)==32 and any(source_key))
        self.binding, self.pin = dict(binding), digest(binding)
        self.pipeline, self.deadline = pipeline, deadline
        self.source_key, self.sign, self.current = source_key, sign, current
        self.spent = False

    def _check(self):
        require(self.current() is True and self.pin == digest(self.binding)
                and 0 <= monotonic()-self.start <= 5
                and self.binding["reserved"] <= self.through <= time() < self.deadline
                and 0 <= time()-self.through <= 5)

    def _events(self, challenge):
        # HTTP observer independently correlates the actual request ID and
        # subject, including on the denied operation. No inference from a 403.
        receipts = self.pipeline.http()
        require(type(receipts) is list and len(receipts)==3)
        ids = []
        for op, receipt in zip(EXPECTED, receipts, strict=True):
            rid = receipt["request"]
            _hash(rid)
            require(rid not in ids)
            _same(receipt, dict(binding=self.pin, subject=self.binding["subject"],
                                request=rid, operation=op, response=EXPECTED[op]))
            ids.append(rid)
        events = [[] for _ in HOSTS]
        matched = {}
        for voter, host in enumerate(HOSTS):
            self._check()
            window = self.pipeline.matched(host, self.through)
            require(time() >= self.through+1)
            rows = window["rows"]
            require(type(rows) is list and len(rows)<=6)
            # Exactly the reserved interval, including a complete final second.
            _same(window, dict(binding=self.pin, host=host, since=challenge["since"],
                until=self.through+1, active=HOSTS[0], leadership_unchanged=True,
                source="openbao-audit", continuous=True, dropped=0, rows=rows))
            require(len(rows)==(6 if voter==0 else 0))
            for index,row in enumerate(rows):
                rid, phase, at = row["request"], row["phase"], row["at"]
                require(rid in ids and phase in ("request", "response")
                        and type(at) is int and challenge["since"] <= at <= self.through)
                i = ids.index(rid)
                require(i==index//2)
                path, verb = ROUTES[i]
                _same(row, dict(request=rid, phase=phase, at=at, path=path, verb=verb))
                parts = matched.setdefault(i, [])
                require(len(parts)<2 and phase == ("request","response")[len(parts)])
                parts.append((voter, at))
        require(set(matched)=={0,1,2} and time() >= self.through+1)
        prior = challenge["since"]
        for i, op in enumerate(EXPECTED):
            require(len(matched[i])==2)
            (n, start), (end_node, end) = matched[i]
            require(n==end_node and prior<=start<=end)
            prior = end
            events[n].append(dict(id=ids[i], at=end, operation=op,
                                  subject=self.binding["subject"], response=EXPECTED[op]))
        return events

    def collect(self, challenge):
        require(not self.spent)
        self.spent = True
        self.start = monotonic()
        try:
            self.through = challenge["through"]
            require(type(self.through) is int)
            _hash(challenge["collection"])
            _same(challenge, dict(self.binding, since=self.binding["reserved"],
                                  through=self.through, collection=challenge["collection"]))
            challenge = dict(challenge)
            self._check()
            events = self._events(challenge)
        finally:
            require(self.pipeline.withdraw_once() is True)
            for host in HOSTS:
                _same(self.pipeline.restored(host), dict(binding=self.pin, host=host,
                      filter_absent=True, reader_denied=True, original_logging_verified=True))
        replies = []
        for n, subset in zip(VOTERS, events, strict=True):
            self._check()
            packet = canonical(dict(challenge, voter=n, complete=True, no_gaps=True,
                                    correlated=True, events=subset))
            signed = packet, self.sign(b"writer-2059/"+SOURCE+b"\0"+packet)
            authenticated(self.source_key, SOURCE, signed)
            replies.append(signed)
        self._check()
        return tuple(replies)
