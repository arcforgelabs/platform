"""Disabled independent SQL issuer. No workflow, signer or dispatch callbacks.

READ(run, source) must authenticate review, requester proof, exact admission,
live ownership of the exact fence, inspection and cleanup readiness on every call.
Return no approval on expiry, disconnect, pause, revocation or uncertainty.
GET is the issuer's authenticated repository reader. No CLI, retry or upsert.
A lost SQL reply or failed post-check always requires external reconciliation.
"""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID
import time

from admit import admit, reviewed_inputs
import github_writer_dispatch as gh
import hosted_admission as create
import hosted_removal as remove
from install_service import require
import issuer_journal
import job_delegation as jobs
import release_snapshot as rs
import os
import stat
import tempfile
from github_writer import pg_environment, database_identity
from github_evidence import _deadline
from supervised_install import canonical, digest
import writer_release as pins

READ = GET = None


@dataclass(frozen=True)
class AdmissionLogin:
    host: str
    branch: str
    username: str
    acquire: object
    current: object


# Only the isolated issuer receives this installed client. No administrative
# provider token, caller-selected database or permanent password files.
LOGIN = None
RUNTIME = Path("/run/writer-issuer")


@contextmanager
def _connection(run, operation, evidence, owned):
    cfg = LOGIN
    require(type(cfg) is AdmissionLogin and RUNTIME.resolve(strict=True) == RUNTIME)
    info = RUNTIME.lstat()
    require(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
            and info.st_uid == issuer_journal._uid() and not any(RUNTIME.iterdir()))
    require(owned() is True)
    stamp = digest(evidence)
    with _deadline():
        bundle = cfg.acquire(str(run), operation, stamp)
    require(type(bundle) is dict and set(bundle) == {"database"})
    db = dict(bundle["database"])
    require(db["host"] == cfg.host and cfg.branch
            and database_identity(db["user"]) == (cfg.username, cfg.branch))

    def fresh():
        require(LOGIN is cfg and owned() is True)
        with _deadline():
            require(cfg.current(str(run), operation, stamp, digest(dict(database=db))) is True)

    with tempfile.TemporaryDirectory(dir=RUNTIME) as directory:
        env = pg_environment(db, Path(directory), "admission")
        env.update(PGGSSENCMODE="disable", PGSSLMINPROTOCOLVERSION="TLSv1.2")
        fresh()
        yield env
        fresh()


@dataclass(frozen=True)
class Approval:
    dispatch: gh.Dispatch
    review: rs.Review
    receipt_sha256: str
    staff_sha256: str
    admission_sha256: str
    key: dict


@contextmanager
def _bind(dispatch, installed, receipt, proof):
    require(pins._active.get() is None and callable(READ) and callable(GET)
            and type(dispatch) is gh.Dispatch and gh.positive_int(dispatch.run)
            and gh.matches(gh.SOURCE, dispatch.source) and type(proof) is bytes)
    run, source, terms = dispatch.run, dispatch.source, dispatch.inputs
    require(type(terms) is gh.WriterInputs and terms.operation in ("create", "remove")
            and terms.grant == pins.PILOT and terms.compute == "github")
    approval = READ(run, source)
    require(type(approval) is Approval and approval.dispatch == dispatch and type(approval.review) is rs.Review
            and digest(receipt) == approval.receipt_sha256 and sha256(proof).hexdigest() == approval.staff_sha256
            and gh.matches(gh.SHA256, approval.admission_sha256))
    review = approval.review
    scope = digest(dict(source=source, delegation=digest(installed), inputs=asdict(terms)))
    require(review.scope == scope and digest(installed) == pins.DELEGATION_SHA256)
    key = approval.key
    require(type(key) is dict and set(key) == {"scope", "generation", "pause_id", "fence"}
            and key["scope"] == scope and type(key["generation"]) is int and key["generation"] > 0
            and str(UUID(key["pause_id"])) == key["pause_id"] and UUID(key["pause_id"]).int
            and gh.matches(gh.SHA256, key["fence"]))
    expected = digest(asdict(approval))
    snapshot = rs.reviewed(GET, source, rs.PUBLIC_PINS, terms, review.deploy, review.pull,
                           review.ci_run, review.reviewed_sha256)
    require(snapshot.database == review.database and installed["qualification"] == snapshot.qualification)
    window = receipt["window"]
    require(receipt["run"] == str(run) and receipt["source"] == source and receipt["operation"] == terms.operation
            and all(receipt[k] == installed[k] for k in ("store", "proof", "cluster"))
            and all(receipt[k] == window[k] for k in ("start", "end", "cluster"))
            and 290 <= receipt["end"] - receipt["start"] <= 300)
    staff = json.loads(proof)
    require(canonical(staff) == proof and gh.matches(gh.SHA256, staff["request_sha256"])
            and staff["staff_entity_id"] == installed["entity"] and gh.positive_int(staff["deploy"])
            and staff["deploy"] == review.deploy and type(staff["expires_at"]) is int
            and staff["expires_at"] <= receipt["end"])

    class Issuer:
        open = issuer = True
        job = dispatch
        api = None
        release = snapshot
        admission = approval.admission_sha256
        RELEASES = ((pins.PILOT, snapshot.plan, snapshot.operation, "github", snapshot.deploy,
                     snapshot.qualification, snapshot.start, snapshot.end),)
        REMOVAL_OBSERVATION_SHA256 = snapshot.observation

        def check(self, grant, plan, operation, compute, now, *, probe="", probe_end=""):
            require(pins.current(source, dispatch=dispatch) is self and terms == gh.WriterInputs(
                grant, plan, operation, compute, probe, probe_end))
            fresh = READ(run, source)
            require(type(fresh) is Approval and digest(asdict(fresh)) == expected
                    and digest(installed) == snapshot.delegation and digest(receipt) == fresh.receipt_sha256
                    and digest(staff) == fresh.staff_sha256 and digest(asdict(snapshot)) == review.reviewed_sha256
                    and receipt["start"] <= time.time() < min(receipt["start"] + 45, staff["expires_at"]))
            return snapshot.check(source, rs.PUBLIC_PINS, terms, review.deploy, time.time())

        @contextmanager
        def once(self, admission):
            require(admission == self.admission and pins.current(source, dispatch=dispatch) is self)
            evidence = dict(approval=expected, admission=admission, attempt=digest(key), scope=scope,
                            receipt=approval.receipt_sha256, delegation=snapshot.delegation,
                            release=review.reviewed_sha256)
            def owned():
                self.check(terms.grant, terms.plan_sha256, terms.operation, terms.compute, time.time())
                return True

            with issuer_journal.once(terms.operation, run, evidence, owned):
                with _connection(run, terms.operation, evidence, owned) as env:
                    yield env

        def recheck(self):
            proposal = jobs.proposal_for(dispatch, GET, installed)
            require(digest([proposal, window, installed]) == receipt["approval"])
            jobs.verify_window(dispatch, GET, installed, window, proposal)
            self.check(terms.grant, terms.plan_sha256, terms.operation, terms.compute, time.time())

    owner = Issuer()
    token = pins._active.set(owner)
    try:
        owner.recheck()
        yield owner, staff
    finally:
        owner.open = False
        pins._active.reset(token)


def admit_removal(dispatch, installed, receipt, proof, **inputs):
    with _bind(dispatch, installed, receipt, proof) as (owner, staff):
        require(dispatch.inputs.operation == "remove" and staff["operation"] == "runner-canary-remove"
                and set(staff) == {"operation", "removal", "staff_entity_id", "deploy", "expires_at", "request_sha256"}
                and staff["expires_at"] == staff["removal"]["expires"]
                and digest(staff["removal"]) == owner.admission)

        def verify(approval):
            owner.recheck()
            return digest(staff["removal"]) == approval == owner.admission

        return remove.admit_once(dispatch, GET, installed=installed, approved=staff["removal"],
                                 verify_staff=verify, **inputs)


def admit_create(dispatch, installed, receipt, proof, *, manifest, plan_receipt, plan_path, checkout, settings):
    with _bind(dispatch, installed, receipt, proof) as (owner, staff):
        require(dispatch.inputs.operation == "create" and settings["runtime_sha"] == dispatch.source
                and settings["staff_entity_id"] == installed["entity"])

        def recheck():
            create.check_pilot(manifest, plan_receipt, settings)
            original = gh.hosted_create_terms(dispatch, GET, manifest, plan_receipt, plan_path,
                                              installed["entity"], checkout=checkout)
            require(canonical(original | {"request_sha256": staff["request_sha256"]}) == proof)
            fields = reviewed_inputs(manifest, proof, settings, hostname=gh.HOSTED_WRITER, now=int(time.time()))
            require(digest(fields) == owner.admission)
            owner.recheck()
            return fields

        fields = recheck()
        with owner.once(digest(fields)) as environment:
            require(admit(Path("/usr/bin/psql"), environment, fields) is True)
            recheck()
        return owner.admission
