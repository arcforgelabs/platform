"""Attended customer maintenance. Internal gateway library, no standalone admission."""

import os
import re
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from uuid import UUID


HOST = "prod-gw-brtnrg-01"
OPERATION = "attended-maintenance"
ACCOUNT = "samuel-direct-maintenance"
JOB = re.compile(r"maintenance-[a-z0-9]{12,32}")
REASON = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,:_/-]{0,119}")


@dataclass(frozen=True)
class Session:
    job: str
    instance: str
    source: str
    reason: str

    def __post_init__(self):
        if (not JOB.fullmatch(self.job) or not REASON.fullmatch(self.reason)
                or not re.fullmatch("[0-9a-f]{40}", self.source)
                or str(UUID(self.instance)) != self.instance or not UUID(self.instance).int):
            raise ValueError("invalid maintenance request")


@dataclass(frozen=True)
class Status:
    session: Session
    grant_active: bool
    connected: bool


@contextmanager
def serialized(role):
    # Never hold the receipt lock while an operator is attached.
    fd = role.host_lock("attended-maintenance-journal")
    try:
        yield
    finally:
        os.close(fd)


def migration_complete(approval):
    entries = approval.journal_owner().journal_entries("samuel-direct-stage-2835", strict=True)
    if len(entries) != 20:
        raise ValueError("Gandalf migration incomplete")
    start, end = entries[-2:]
    approval.check_maintenance_history(entries[:-2], start["source"])
    if (start.get("event") != "start" or end.get("event") != "end"
            or start.get("journal") != "stage-2835-relink"
            or start.get("operation") != "stage-relink"
            or start.get("target") != "prod-forge-gateway"
            or not re.fullmatch("[a-f0-9]{40}", start["source"])
            or start.get("command") != "stage-relink " + start["source"]
            or start.get("staff_subject") != entries[-3]["staff_subject"]
            or not re.fullmatch("[a-f0-9]{64}", start.get("proof_sha256", ""))
            or any(old.get("job") == start.get("job") or old.get("proof_sha256") == start["proof_sha256"]
                   for old in entries[:-2])
            or end.get("result") != "done" or type(end.get("exit")) is not int or end["exit"] != 0
            or any(k in row for k in ("retry_of", "recovery_of") for row in (start, end))
            or any(not start.get(k) or start[k] != end.get(k)
                   for k in ("journal", "job", "target", "source", "operation", "staff_subject", "proof_sha256"))):
        raise ValueError("unverified migration receipt")


def read_jobs(journals):
    jobs = {}
    for row in journals.journal_entries(ACCOUNT, strict=True):
        key = row["journal"]
        if row["operation"] != OPERATION or row["target"] != "prod-forge-gateway":
            raise ValueError("unexpected maintenance receipt")
        if row["event"] == "start" and key not in jobs:
            session = Session(key, row["instance"], row["source"], row["reason"])
            jobs[key] = (session, row, None)
        elif row["event"] == "end" and key in jobs:
            session, start, end = jobs[key]
            if (end or row.get("result") != "access-closed"
                    or any(row.get(k) != start[k] for k in ("source", "instance", "reason", "job",
                                                           "staff_subject", "proof_sha256"))):
                raise ValueError("unmatched close")
            jobs[key] = (session, start, row)
        else:
            raise ValueError("unexpected maintenance event")
    return jobs


def report(journals):
    # Opening time refers to the access decision. It does not claim a repair succeeded.
    return [(s.job, s.instance, s.reason, start["at"], end["at"] if end else None)
            for s, start, end in read_jobs(journals).values()]


def close_job(role, journals, job, host):
    """For the session owner or an independently authenticated manual close."""
    with serialized(role):
        session, start, end = read_jobs(journals)[job]
        if end:
            return
        try:
            host.revoke(session)
        finally:
            host.terminate(session)
        state = host.status(session)
        if (not isinstance(state, Status) or state.session != session
                or state.grant_active is not False or state.connected is not False):
            raise RuntimeError("closure unverified")
        receipt = {k: v for k, v in start.items() if k not in ("at", "event", "command")}
        journals.journal_append(ACCOUNT, {**receipt, "event": "end", "result": "access-closed",
                                          "exit": 0}, durable=True)


def attend(approval, native, host, session):
    """Caller owns source verification and the pinned, enrolled host adapter."""
    if (approval.mode != OPERATION or approval.account != ACCOUNT
            or approval.argv != [OPERATION, session.source, session.job]
            or approval.journal != session.job or approval.sha != session.source):
        raise ValueError("wrong maintenance approval")
    role = approval.role
    with ExitStack() as locks:
        for name in ("customer-brtnrg", "customers@box-brtnrg"):
            locks.callback(os.close, role.host_lock(name))
        migration_complete(approval)
        journals = approval.journal_owner()

        def check():
            if (approval.admitted_session(native) != approval.session
                    or role.installed_source().selected() != session.source
                    or host.eligible_instance(HOST) != session.instance):
                raise ValueError("workstation, release or target changed")

        started = False
        try:
            with serialized(role):
                jobs = read_jobs(journals)
                if session.job in jobs or any(end is None for _, _, end in jobs.values()):
                    raise ValueError("job reused or previous closure unresolved")
                check()
                # This mode has no retry or recovery path. Refresh the direct
                # ledger under the writer lock before consuming an approval.
                approval.qualify(None, None, None)
                approval.maintenance_scope = (session.instance, session.reason)
                approval.authorize("prod-forge-gateway", session.source)
                started = True
                if read_jobs(journals)[session.job][0] != session:
                    raise RuntimeError("approval does not match session")
                check()
                state = host.open(session)
                if (not isinstance(state, Status) or state.session != session
                        or state.grant_active is not True or state.connected is not True):
                    raise RuntimeError("launch unverified")
                check()
            # Attach consumes only the existing channel. Revocation must be terminal.
            host.attach(session)
        finally:
            if started:
                close_job(role, journals, session.job, host)
