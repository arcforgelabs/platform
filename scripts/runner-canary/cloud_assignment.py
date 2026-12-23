"""Disabled supervisor-to-reader bridge. No worker-supplied input or credentials.

Install AUTHORITY only in the launch owner. Each responder installs READER
instead, with its own authenticated challenge transport, pinned lane, local
installation and read-only provider client. Neither reader gets a journal
handle, signing capability for launch evidence or permission to invoke jobs.
"""
from dataclasses import asdict
import re
import time
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

import cloud_invoke
import cloud_jobs
import cloud_peer
import cloud_responder
import dispatch_evidence
from dispatch_fence import private
import github_writer_dispatch as gh
from install_service import record, require
from pilot_engine import SERVICES, read
from release_snapshot import Review
from supervised_install import canonical, digest
import writer_release

AUTHORITY = READER = None
_DOMAIN = b"writer-2059/accepted-cloud-assignment/v1\0"


def _key(key, scope):
    require(set(key) == {"scope", "generation", "pause_id", "fence"} and key["scope"] == scope
            and type(key["generation"]) is int and key["generation"] > 0
            and str(UUID(key["pause_id"])) == key["pause_id"] and UUID(key["pause_id"]).int
            and gh.matches(gh.SHA256, key["fence"]))


def _registry(local):
    trust = cloud_jobs.identity()
    require(digest(local.installed) == trust.delegation == writer_release.DELEGATION_SHA256
            and local.installed["qualification"] == writer_release.ISSUER_QUALIFICATION
            and digest([trust.inventory, local.pins]) == cloud_responder.REGISTRY
            and digest([trust.inventory, local.pins, local.jobs, trust.delegation]) == cloud_invoke.REGISTRY)
    return trust


def _check(receipt, job, lane):
    parent = cloud_jobs.PARENT + "/jobs/writer-" + lane + "/executions/"
    require(re.fullmatch(re.escape(parent + "writer-" + lane + "-") + "[a-z0-9]{1,32}", receipt["name"])
            and re.fullmatch("[a-zA-Z0-9_-]{1,128}", receipt["uid"])
            and re.fullmatch(re.escape(cloud_jobs.PARENT) + "/operations/[a-zA-Z0-9_-]{1,256}",
                             receipt["provider_operation"]))
    binding = dict(registry=cloud_invoke.REGISTRY, scope=digest(asdict(job)), lane=lane,
                   operation=job.inputs.operation, run=job.run)
    require(canonical(receipt) == canonical(dict(binding, name=receipt["name"], uid=receipt["uid"],
                                                 provider_operation=receipt["provider_operation"])))
    return binding


def _accepted(local, job, lane, context):
    prefix = "cloud-" + job.inputs.operation + "-" + lane + "-"
    row = read(local.directory, prefix + "accepted")
    require(canonical(read(local.directory, prefix + "intent")) == canonical(_check(row, job, lane))
            and canonical(read(local.directory, prefix + "received")) == canonical(row)
            and canonical(read(local.directory, prefix + "assignment")) == canonical(context))
    return row


def _context(local, job):
    op = job.inputs.operation
    require(op in ("create", "remove") and job.inputs.compute == "github"
            and job.inputs.grant == writer_release.PILOT and gh.positive_int(job.run)
            and gh.matches(gh.SOURCE, job.source))
    trust = _registry(local)
    order = dict(source=job.source, delegation=trust.delegation, inputs=asdict(job.inputs))
    scope = digest(order)
    sent = read(local.journal, "dispatch-" + op)
    key = sent["key"]
    _key(key, scope)
    release = read(local.journal, "release-" + op)
    review = sent["review"]
    require(gh.matches(gh.SHA256, review) and gh.matches(gh.SHA256, release["release"])
            and canonical(release["order"]) == canonical(order)
            and canonical(read(local.journal, "intent-" + op)) == canonical(dict(order=order, key=key))
            and canonical(sent) == canonical(dict(order=order, key=key, run=str(job.run),
                environment=asdict(job.environment), review=review)))
    return dict(key=key, review=review, release=release["release"], dispatch=digest(asdict(job)))


def _previous(local, job, context):
    prior = read(local.journal, "complete-create")
    sent = read(local.journal, "dispatch-create")
    order = sent["order"]
    first = gh.Dispatch(int(sent["run"]), order["source"], gh.WriterInputs(**order["inputs"]),
                        gh.ProtectedEnvironment(**sent["environment"]))
    earlier = _context(local, first)
    run = sent["run"]
    require(first.inputs.operation == "create" and run == str(first.run)
            and not any((local.journal / (k + run)).exists() for k in ("uncertain-", "reconcile-"))
            and canonical(prior) == canonical(read(local.journal, "observed-create"))
            and set(prior) == set(earlier["key"]) | {"run", "order", "effect", "plan", "proof",
                                                   "provider_id", "credentials", "created"}
            and gh.positive_int(prior["provider_id"]) and gh.matches(gh.SHA256, prior["created"])
            and gh.matches(gh.SHA256, prior["credentials"]))
    receipt = read(local.journal, "retired-" + run)
    require(receipt["run"] == run and receipt["operation"] == "create" and receipt["source"] == first.source
            and all(canonical(read(local.journal, p + run)) == canonical(receipt)
                    for p in ("reserved-", "watching-", "staged-")))
    proof = dict(key=earlier["key"], run=run, receipt=digest(receipt), order=order,
                 provider_id=prior["provider_id"], credentials=prior["credentials"], created=prior["created"],
                 channels=sorted(["github", "issuer", *SERVICES]), gateway_used=False,
                 independent_cleanup=True, all_signed_out=True, cumulative_audit=True,
                 provider_credentials_revoked=True, pending=[], uncertain=[], provider_present=True,
                 state_verified=True, success=True, effect=prior["effect"])
    require(prior["proof"] == digest(proof) and first.run != job.run and first.source != job.source
            and first.inputs.plan_sha256 != job.inputs.plan_sha256 and prior["plan"] == first.inputs.plan_sha256
            and prior["run"] == sent["run"] and canonical(prior["order"]) == canonical(order)
            and all(prior[k] == v for k, v in earlier["key"].items())
            and prior["generation"] < context["key"]["generation"]
            and prior["pause_id"] == context["key"]["pause_id"]
            and prior["fence"] != context["key"]["fence"]
            and local.previous_verified(prior) is True)
    seen = set()
    for lane in cloud_jobs.LANES:
        receipt = _accepted(local, first, lane, earlier)
        require(receipt["uid"] not in seen and local.retired(digest(receipt), context["dispatch"]) is True)
        seen.add(receipt["uid"])


def _current(local, lane):
    private(local.directory)
    private(local.journal)
    job = local.dispatch
    require(type(job) is gh.Dispatch and type(job.inputs) is gh.WriterInputs
            and type(lane) is str and lane in cloud_jobs.LANES)
    op = job.inputs.operation
    require(op in ("create", "remove") and not (local.journal / ("complete-" + op)).exists()
            and (op == "remove" or not (local.journal / "intent-remove").exists())
            and not any((local.journal / (k + str(job.run))).exists() for k in ("uncertain-", "reconcile-")))
    context = _context(local, job)
    key = context["key"]
    require(local.current_attempt(dict(key)) is True)
    review = local.reviewed_release(key["scope"])
    require(type(review) is Review and review.scope == key["scope"]
            and all(gh.positive_int(v) for v in (review.deploy, review.pull, review.ci_run))
            and digest(asdict(review)) == context["review"] and review.reviewed_sha256 == context["release"]
            and (review.database is None if job.inputs.operation == "create"
                 else gh.matches(gh.SHA256, review.database)))
    if job.inputs.operation == "remove":
        _previous(local, job, context)
    require(local.current(context["dispatch"], lane, cloud_invoke.REGISTRY) is True
            and local.current_attempt(dict(key)) is True and digest(asdict(local.dispatch)) == context["dispatch"])
    return context


def launch(lane):
    """One installed launch. Hold any uncertain assignment across process loss."""
    local = AUTHORITY
    require(local is not None and READER is None)
    context = _current(local, lane)
    name = "cloud-" + local.dispatch.inputs.operation + "-" + lane + "-assignment"
    record(local.directory, name, context)

    class Bound:
        directory, pins, jobs, dispatch = local.directory, local.pins, local.jobs, local.dispatch
        read_token = staticmethod(local.read_token)
        run_token = staticmethod(local.run_token)
        retired = staticmethod(local.retired)

        @staticmethod
        def current(scope, target, registry):
            require(registry == cloud_invoke.REGISTRY and scope == context["dispatch"] and target == lane
                    and _current(local, lane) == context and read(local.directory, name) == context)
            return True

    result = cloud_invoke.launch(Bound(), lane)
    require(_current(local, lane) == context and _accepted(local, local.dispatch, lane, context) == result)
    return result


def evidence(lane):
    """Only the installed owner's fixed lane adapter receives a random challenge."""
    local = AUTHORITY
    require(local is not None and READER is None and type(lane) is str and lane in cloud_jobs.LANES)

    def reply(challenge):
        context = _current(local, lane)
        job = local.dispatch
        receipt = _accepted(local, job, lane, context)
        data = dict(context=context, receipt=receipt, source=job.source)
        signed = dispatch_evidence._reply(_DOMAIN, challenge, data, local.sign_original)
        require(_current(local, lane) == context and _accepted(local, job, lane, context) == receipt)
        return signed
    return reply


def reader():
    """Return local.assignment for one reader. Never rebind to a later attempt."""
    local = READER
    require(local is not None and AUTHORITY is None)
    lane = local.lane
    require(lane in cloud_jobs.LANES)
    public = Ed25519PublicKey.from_public_bytes(cloud_responder.ORIGINAL_KEY)
    pin = None
    held = False

    def assignment():
        nonlocal pin, held
        require(not held)
        held = True
        start = time.monotonic()
        _registry(local)
        data = dispatch_evidence._query(_DOMAIN, public, local.accepted)
        receipt, context = data["receipt"], data["context"]
        fence = context["key"]["fence"]
        require(gh.matches(gh.SHA256, fence))
        lookup = dispatch_evidence.reader(cloud_responder.ORIGINAL_KEY, cloud_responder.REVIEW_KEY,
                                          local.original, local.review, expected_fence=fence)
        approved = lookup(receipt["run"], data["source"])
        job, review = approved.dispatch, approved.review
        _check(receipt, job, lane)
        _key(context["key"], review.scope)
        require(canonical(context) == canonical(dict(key=context["key"], review=digest(asdict(review)),
                    release=review.reviewed_sha256, dispatch=digest(asdict(job)))))
        candidate = digest(data)
        require(pin is None or candidate == pin)
        execution = receipt["name"].split("/")[-1]
        if pin is None:
            # Responder also checks the actual running task on every proof request.
            template = cloud_jobs.requests(local.pins)[lane][1]["template"]["template"]
            peer = dict(lane=lane, identity=template["serviceAccount"], execution=execution)
            cloud_peer.execution(peer, receipt["uid"], local.pins, local.google_token)
            require(digest(dispatch_evidence._query(_DOMAIN, public, local.accepted)) == candidate)
        require(0 <= time.monotonic() - start < 5)
        pin = candidate
        held = False
        return cloud_responder.Assignment(lane, execution, receipt["uid"], local.pins.copy(),
                                          local.installed.copy(), job, context["review"])

    return assignment
