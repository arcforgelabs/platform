"""Observer-only isolation input. No configured transport, private keys or live entry point."""
import re
import time
from uuid import UUID, uuid4

from install_service import require
from restore_service import CHANNELS, authenticated
from supervised_install import canonical
from writer_control import TARGET

SOURCES = (*CHANNELS, "openbao")
EXPIRIES = ("assertions", "sessions", "providers")


def _uuid(value):
    require(type(value) is str and str(UUID(value)) == value and UUID(value).int)


def _verify(source, key, challenge, reply):
    row = authenticated(key, b"isolation-source", reply)
    ends = row.pop("last_expiry")
    require(type(ends) is dict and set(ends) == set(EXPIRIES)
            and all(type(value) is int and value >= 0 for value in ends.values()))
    expected = dict(challenge, source=source, complete=True, cumulative=True,
                    interruptions=[], pending=[], uncertain=[])
    if source == "openbao":
        expected.update(policy=TARGET, policy_absent=True)
    else:
        expected.update(paused=True)
    require(canonical(row) == canonical(expected))
    return ends


class Collector:
    """One trusted pause per instance. Only the merged restore client supplies the challenge."""

    def __init__(self, *, installation, fence, pause_id, since, pins, audit_key, collect, sign):
        require(all(type(value) is str and re.fullmatch("[0-9a-f]{64}", value) and int(value, 16)
                    for value in (installation, fence)))
        _uuid(pause_id)
        require(type(since) is int and since > 0)
        require(type(pins) is dict and set(pins) == set(SOURCES))
        keys = (*pins.values(), audit_key)
        require(all(type(key) is bytes and len(key) == 32 and any(key) for key in keys)
                and len(set(keys)) == len(keys))
        self.installation, self.fence = installation, fence
        self.pause_id, self.since = pause_id, since
        self.pins, self.audit_key = pins.copy(), audit_key
        self.collect, self.sign = collect, sign
        self.watermark = since
        self.expiries = None
        self.failed = False

    def audit(self, pin, nonce, fence):
        """Fail closed for this pause on any gap, including transport or signing failure."""
        require(not self.failed)
        self.failed = True
        start = time.monotonic()
        now = int(time.time())
        require(pin == self.installation and fence == self.fence and now >= self.watermark)
        _uuid(nonce)
        common = dict(installation=self.installation, nonce=nonce, fence=self.fence,
                      pause_id=self.pause_id, since=self.since, as_of=now)
        challenge = dict(common, collection=str(uuid4()))
        ends = {}
        for name, reply in self.collect(dict(challenge)):
            require(type(name) is str and name in SOURCES and name not in ends)
            ends[name] = _verify(name, self.pins[name], challenge, reply)
        require(set(ends) == set(SOURCES))
        # A changed individual high-water mark can be hidden by another source's higher expiry.
        require(self.expiries is None or ends == self.expiries)
        latest = {kind: max(values[kind] for values in ends.values()) for kind in EXPIRIES}
        interval = dict(since=self.since, through=now, paused=True, complete=True)
        row = dict(common, coverage={name: interval for name in CHANNELS}, policy_absent=True,
                   pending=[], uncertain=[], last_expiry=latest)

        def fresh():
            require(0 <= time.monotonic() - start <= 5 and 0 <= time.time() - now <= 5)

        fresh()
        raw = canonical(row)
        signature = self.sign(b"writer-2059/isolation\0" + raw)
        reply = raw, signature
        authenticated(self.audit_key, b"isolation", reply)
        fresh()
        self.watermark, self.expiries = now, ends
        self.failed = False
        return reply
