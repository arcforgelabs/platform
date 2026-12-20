"""Admission for the first Reef channel check. No installed command.

Adapters are trusted runner code, never request parameters. The Console owns
the durable one-use claim, current grant and live support membership.
"""
from dataclasses import dataclass
import re
from typing import Protocol

REEF = "cw42km"
ACTION = "support.channels.status"
MAX_GRANT_MS = 7 * 24 * 60 * 60 * 1000
MAX_JOB_MS = 60_000
CHANNEL_STATES = ("connected", "disconnected", "unknown", "none_enabled", "mixed",
                  "unreported", "invalid_reply", "call_failed", "call_timeout", "setup_failed")


class Refused(Exception):
    """Do not send adapter errors to the customer."""


@dataclass(frozen=True)
class Job:
    id: str
    account: str
    box: str
    staff_subject: str
    grant_id: str
    action: str
    issued_ms: int
    expires_ms: int


@dataclass(frozen=True)
class Access:
    """Fresh authoritative answers. A grant replacement gets a new UUID."""
    owner_account: str
    box: str
    grant_account: str
    grant_box: str
    grant_id: str
    action: str
    starts_ms: int
    ends_ms: int
    customer_authorized: bool
    verified_staff_subject: str
    current_support_member: bool


class Console(Protocol):
    def claim(self, job: Job) -> bool:
        """Atomically consume the exact issued job once. Never release on error."""
        ...

    def current(self, job: Job) -> Access:
        """Look up the current owner, active customer grant and staff roster."""
        ...

    def record(self, job: Job, outcome: str) -> None:
        """Append only job metadata and outcome to the access log."""
        ...


def identifier(value):
    return isinstance(value, str) and re.fullmatch(
        r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", value
    ) and value != "00000000-0000-0000-0000-000000000000"


def permitted(job, access, now):
    return (
        access.box == access.grant_box == job.box == REEF
        and access.owner_account == access.grant_account == job.account
        and access.grant_id == job.grant_id
        and access.action == job.action == ACTION
        and access.customer_authorized is True
        and access.current_support_member is True
        and access.verified_staff_subject == job.staff_subject
        and type(access.starts_ms) is int and type(access.ends_ms) is int
        and access.starts_ms <= job.issued_ms <= now < job.expires_ms <= access.ends_ms
        and access.ends_ms - access.starts_ms <= MAX_GRANT_MS
    )


def run(job: Job, *, target_box, console: Console, read_channels, clock_ms):
    """target_box comes from pinned inventory. read_channels accepts no RPC input."""
    if not (
        type(job) is Job and job.box == target_box == REEF and job.action == ACTION
        and identifier(job.id) and identifier(job.grant_id)
        and isinstance(job.account, str) and re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", job.account)
        and identifier(job.staff_subject)
        and type(job.issued_ms) is int and type(job.expires_ms) is int
        and 0 < job.expires_ms - job.issued_ms <= MAX_JOB_MS
    ):
        raise Refused("invalid job")
    claimed = False
    try:
        if console.claim(job) is not True:
            raise Refused("unavailable job")
        claimed = True
        console.record(job, "claimed")
        access = console.current(job)
        start = clock_ms()
        if not permitted(job, access, start):
            raise Refused("access denied")
        result = read_channels()
        # Treat even the pinned host as untrusted. Never forward arbitrary JSON.
        if not (
            type(result) is dict and set(result) == {"state", "checkedAt"}
            and result["state"] in CHANNEL_STATES
            and type(result["checkedAt"]) is int
        ):
            raise Refused("invalid result")
        latest = console.current(job)
        finish = clock_ms()
        if (not permitted(job, latest, finish) or latest != access
                or not start <= result["checkedAt"] <= finish):
            raise Refused("stale result")
        console.record(job, "checked")
        # Audit writes can block. Do not release data on a stale grant.
        release = console.current(job)
        if release != access or not permitted(job, release, clock_ms()):
            raise Refused("access ended")
        return {"state": result["state"], "checkedAt": result["checkedAt"]}
    except Exception:
        if claimed:
            try:
                console.record(job, "withheld")
            except Exception:
                pass  # The durable claim remains spent, even if audit is unavailable.
        raise Refused("check unavailable") from None
