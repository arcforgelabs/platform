"""Independent, disabled Google worker preflight. No dispatcher-supplied release.

Qualified images require two independent signed transports in cloud_proof.
READ/GET are isolated fixtures for the disabled, unprovisioned source only.
Neither receives a channel callback.
"""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import time

import cloud_proof
import github_writer_dispatch as gh
from install_service import require
from job_delegation import SERVICES
import release_snapshot as rs
from supervised_install import digest
import writer_release as pins

READ = None
GET = None


@dataclass(frozen=True)
class Approval:
    lane: str
    source: str
    installed: dict
    terms: gh.WriterInputs
    review: rs.Review


def _pins(approved):
    require(not pins.RELEASES and not pins.VERIFY_LOGINS
            and pins.REMOVAL_DATABASE_SHA256 is pins.REMOVAL_OBSERVATION_SHA256 is None
            and digest(approved.installed) == pins.DELEGATION_SHA256
            and approved.installed["qualification"] == pins.ISSUER_QUALIFICATION)


def preflight(lane):
    require(lane in SERVICES and pins._active.get() is None)
    reader = None
    if cloud_proof.cloud_jobs.IDENTITY is not None:
        require(READ is GET is None)
        reader = cloud_proof.Reader(lane)
    elif READ is None and GET is None:
        require(len(pins.RELEASES) == 1 and gh.matches(gh.SHA256, pins.DELEGATION_SHA256))
        grant, plan, operation, compute = pins.RELEASES[0][:4]
        require(operation in ("create", "remove") and compute == "github")
        pins.check(grant, plan, operation, compute, time.time())
        return None
    def read(name):
        if reader is None:
            require(callable(READ) and callable(GET))
            return READ(name)
        row = reader.read(name)
        approval = Approval(name, row["source"], row["installed"], gh.WriterInputs(**row["terms"]),
                            rs.Review(**row["review"]))
        require(digest(asdict(approval)) == digest(row))
        return approval

    approved = read(lane)
    require(type(approved) is Approval and approved.lane == lane
            and type(approved.review) is rs.Review and type(approved.terms) is gh.WriterInputs)
    _pins(approved)
    review = approved.review
    order = dict(source=approved.source, delegation=pins.DELEGATION_SHA256, inputs=asdict(approved.terms))
    require(gh.matches(gh.SHA256, review.scope) and review.scope == digest(order))
    snapshot = rs.reviewed(reader.get if reader else GET, approved.source, approved.installed, approved.terms,
                           review.deploy, review.pull, review.ci_run, review.reviewed_sha256)
    require(snapshot.database == review.database)
    require(reader is None or not reader.pending)
    return approved, snapshot, reader, read


@contextmanager
def bind(prepared, service):
    require(pins._active.get() is None)
    if prepared is None:
        require(READ is GET is None)
        yield
        return
    approved, snapshot, reader, read = prepared
    terms, review = approved.terms, approved.review
    dispatch = service.dispatch
    require(type(dispatch) is gh.Dispatch and dispatch.source == snapshot.source
            and dispatch.inputs == terms and gh.positive_int(dispatch.run))
    require(reader is None or dispatch.run == reader.order["run"])
    proof = digest(asdict(approved))

    class Worker:
        open = worker = True
        api = None
        job = dispatch
        release = snapshot
        RELEASES = ((pins.PILOT, snapshot.plan, snapshot.operation, "github", snapshot.deploy,
                     snapshot.qualification, snapshot.start, snapshot.end),)
        REMOVAL_DATABASE_SHA256 = snapshot.database
        REMOVAL_OBSERVATION_SHA256 = snapshot.observation

        def check(self, grant, plan, operation, compute, now, *, probe="", probe_end=""):
            _pins(approved)
            fresh = read(approved.lane)
            window = service.receipt["window"]
            require(type(fresh) is Approval and digest(asdict(fresh)) == proof
                    and pins.current(snapshot.source, dispatch=service.dispatch) is self
                    and digest(asdict(snapshot)) == review.reviewed_sha256
                    and terms == gh.WriterInputs(grant, plan, operation, compute, probe, probe_end)
                    and gh.positive_int(window["deploy"]) and window["deploy"] == snapshot.deploy
                    and type(window["start"]) is type(window["end"]) is int
                    and snapshot.start <= window["start"] < window["end"] <= snapshot.end)
            return snapshot.check(dispatch.source, service.installed, terms, review.deploy, max(now, time.time()))

    worker = Worker()
    token = pins._active.set(worker)
    try:
        worker.check(terms.grant, terms.plan_sha256, terms.operation, terms.compute, time.time())
        yield
    finally:
        worker.open = False
        pins._active.reset(token)
