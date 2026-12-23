"""Disabled private projection for admin_observer. Receives no raw logs.

Trusted deployment wiring binds a single prefiltered source and separately
held Ed25519 signer to this attempt. The only consumer argument is voter
index. The source may return only signed, matched records for this attempt.
"""
from hashlib import sha256
from secrets import token_hex
from time import monotonic, time
from admin_observer import policy
from admin_retirement import _same
from install_service import QUALIFIED_VERSION, require
from owner_inventory import _uuid
from reconcile_grant import _hash
from restore_service import authenticated
from supervised_install import canonical, digest


VOTERS = (1, 2, 3, 4, 5)
PURPOSE = b"admin-matching-events"
SOURCE = b"admin-matched-source"
EXPECTED = {
    "issued": "known",
    "POST auth/token/revoke-self": [204, None],
    "GET auth/token/lookup-self": [403, {"errors": ["permission denied"]}],
}


def _validate(binding):
    require(set(binding) == {"approval", "attempt", "fence", "cluster", "node", "version",
                             "reserved", "nonce", "subject", "policy", "retirement_pin"})
    _uuid(binding["cluster"])
    for name in ("approval", "attempt", "fence", "nonce", "subject", "retirement_pin"):
        _hash(binding[name])
    require(type(binding["node"]) is int and binding["node"] == 1
            and binding["version"] == QUALIFIED_VERSION and binding["policy"] == digest(policy())
            and type(binding["reserved"]) is int and binding["reserved"] > 0)


class Projection:
    """A single ordered read of five matching sets. No executable or transport.

    The source must independently establish the subject correlation, complete
    coverage and actual replies. Never sign a supplied outcome by default.
    Signer custody, identity pins, grant binding, expiry and interlock are
    outside the consumer and must not be provisioned by this class.
    """
    def __init__(self, binding, *, deadline, source_key, observer_key, owner_key,
                 supervisor_key, collect, sign, current):
        _validate(binding)
        keys = (source_key, observer_key, owner_key, supervisor_key)
        require(all(type(k) is bytes and len(k) == 32 and any(k) for k in keys)
                and len(set(keys)) == len(keys))
        require(type(deadline) is int and binding["reserved"] < deadline <= binding["reserved"] + 300)
        self.binding = binding.copy()
        self.pin = digest(binding)
        self.deadline = deadline
        self.collect, self.sign, self.current = collect, sign, current
        self.source_key, self.observer_key = source_key, observer_key
        self.index, self.failed = 0, False
        self.start, self.through, self.rows = None, None, {}
        self._original={}

    def _check(self):
        require(self.current() is True and digest(self.binding) == self.pin
                and 0 <= monotonic() - self.start <= 5
                and self.binding["reserved"] <= self.through <= time() < self.deadline
                and 0 <= time() - self.through <= 5)

    def _capture(self):
        self.start, self.through = monotonic(), int(time())
        self._check()
        challenge = dict(self.binding, since=self.binding["reserved"], through=self.through,
                         collection=token_hex(32))
        # Fixed trusted service chooses its data source. No URL, arbitrary
        # filter, file, raw accessor, time override or query is accepted.
        seen = {}
        ids = set()
        for reply in self.collect(dict(challenge)):
            self._check()
            row = authenticated(self.source_key, SOURCE, reply)
            voter, events = row["voter"], row["events"]
            require(type(voter) is int and voter in VOTERS and voter not in self.rows
                    and type(events) is list and len(events) <= 3)
            _same(row, dict(challenge, voter=voter, complete=True, no_gaps=True,
                            correlated=True, events=events))
            require([item["operation"] for item in events] == (list(EXPECTED) if voter==1 else []))
            for event in events:
                op, at, event_id = event["operation"], event["at"], event["id"]
                _hash(event_id)
                require(op in EXPECTED and op not in seen and event_id not in ids
                        and type(at) is int and challenge["since"] <= at <= self.through)
                _same(event, dict(id=event_id, at=at, subject=self.binding["subject"],
                                  operation=op, response=EXPECTED[op]))
                seen[op] = at
                ids.add(event_id)
            self._original[voter]=tuple(reply)
            self.rows[voter] = canonical(dict(self.binding, voter=voter, since=challenge["since"],
                                               through=self.through, complete=True, no_gaps=True,
                                               events=events))
        require(set(self.rows) == set(VOTERS) and set(seen) == set(EXPECTED))
        stamps = [seen[op] for op in EXPECTED]
        require(stamps == sorted(stamps))
        self.pins = tuple(sha256(self.rows[n]).digest() for n in VOTERS)
        self._check()

    def matching(self, voter):
        """Return one existing admin_observer projection. Failure is sticky."""
        require(not self.failed)
        self.failed = True
        require(type(voter) is int and self.index < len(VOTERS) and voter == VOTERS[self.index])
        if self.index == 0:
            self._capture()
        self._check()
        raw = self.rows.pop(voter)
        require(type(raw) is bytes and sha256(raw).digest() == self.pins[self.index])
        reply = raw, self.sign(b"writer-2059/" + PURPOSE + b"\0" + raw)
        authenticated(self.observer_key, PURPOSE, reply)
        self._check()
        self.index += 1
        self.failed = False
        return reply

    def originals(self):
        require(not self.failed and self.index==5 and set(self._original)==set(VOTERS))
        return tuple(self._original.pop(n) for n in VOTERS)
