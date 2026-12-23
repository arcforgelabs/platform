"""Independent read-only responders. No listener, production pins or credential creation.

Run each reader in its own single-threaded process and private durable directory.
Installation supplies its own live launch receipt, read-only execution observer,
isolated signing callback and authenticated original-dispatch/review transports.
The relay only submits bytes and receives signed observations. It cannot set
the assignment, verification keys, read credentials, operation or target.
"""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re
from threading import Lock
import time

import cloud_jobs
import cloud_peer
import cloud_proof
import cloud_release
import dispatch_evidence
from dispatch_fence import private
import github_evidence
import github_writer_dispatch as gh
from install_service import record, require
from restore_service import authenticated
from supervised_install import canonical, digest


# Independent reader keys and original dispatch/review keys are installation pins.
REGISTRY = None
OWNER_KEY = GITHUB_KEY = ORIGINAL_KEY = REVIEW_KEY = None


@dataclass(frozen=True)
class Assignment:
    """Local approved launch record, never taken from the relay or a challenge."""
    lane: str
    execution: str
    uid: str
    pins: dict
    installed: dict
    dispatch: gh.Dispatch
    review: str


def _project(value, spec):
    if type(spec) is dict:
        require(type(value) is dict)
        return {name: _project(value[name], field) for name, field in spec.items()}
    if type(spec) is list:
        require(type(value) is list and len(value) == 1)
        return [_project(value[0], spec[0])]
    require(type(value) is spec)
    return value


def owner(local):
    return _reader(local, "owner", None)


def github(local, repository_token):
    require(callable(repository_token))
    return _reader(local, "github", repository_token)


def _reader(local, kind, repository_token):
    trust = cloud_jobs.identity()
    keys = OWNER_KEY, GITHUB_KEY, ORIGINAL_KEY, REVIEW_KEY, trust.dispatch, trust.observer
    require(all(type(k) is bytes and len(k) == 32 and any(k) for k in keys)
            and len(set(keys)) == len(keys))
    public = OWNER_KEY if kind == "owner" else GITHUB_KEY
    lookup = dispatch_evidence.reader(ORIGINAL_KEY, REVIEW_KEY, local.original, local.review)
    directory = local.directory
    private(directory)
    assignment = local.assignment()
    require(type(assignment) is Assignment and type(assignment.dispatch) is gh.Dispatch
            and assignment.lane in cloud_jobs.LANES and gh.matches(gh.SHA256, assignment.review)
            and digest(assignment.installed) == trust.delegation
            and type(assignment.uid) is str and 0 < len(assignment.uid) <= 128)
    job, lane = assignment.dispatch, assignment.lane
    require(gh.positive_int(job.run) and gh.matches(gh.SOURCE, job.source)
            and re.fullmatch("writer-" + lane + "-[a-z0-9]{1,32}", assignment.execution))
    require(type(assignment.pins) is dict and digest([trust.inventory, assignment.pins]) == REGISTRY)
    template = cloud_jobs.requests(assignment.pins)[lane][1]["template"]["template"]
    peer = dict(lane=lane, identity=template["serviceAccount"], execution=assignment.execution)
    identity = digest(trust._asdict() | dict(dispatch=trust.dispatch.hex(), observer=trust.observer.hex()))
    pin = digest(asdict(assignment))
    prefix = kind + "-" + digest([lane, assignment.execution]) + "-"
    gate = Lock()
    held = False
    count = 0

    def current():
        current = local.assignment()
        require(type(current) is Assignment and digest(asdict(current)) == pin == digest(asdict(assignment))
                and cloud_jobs.identity() == trust)

    def observe(raw):
        nonlocal count
        start = time.monotonic()
        require(type(raw) is bytes and 0 < len(raw) <= 4096)
        request = json.loads(raw)
        nonce, stamp = request["nonce"], request["issued"]
        require(gh.matches(gh.SHA256, nonce) and type(stamp) is int and 0 <= time.time() - stamp < 5)
        current()
        approved = lookup(job.run, job.source)
        require(canonical(asdict(approved.dispatch)) == canonical(asdict(job))
                and digest(asdict(approved.review)) == assignment.review)
        approval = cloud_release.Approval(lane, job.source, assignment.installed, job.inputs, approved.review)
        cloud_release._pins(approval)
        order = dict(run=job.run, source=job.source, approval=digest(asdict(approval)))
        path = None
        if kind == "github":
            routes = cloud_proof.routes(job.source, approved.review.pull, approved.review.ci_run)
            require(count < len(routes))
            path, spec = routes[count]
        expected = dict(lane=lane, account=peer["identity"], execution=assignment.execution, identity=identity,
                        repository=gh.REPOSITORY, kind=kind, issued=stamp, nonce=nonce, path=path,
                        order=order if count or kind == "github" else None)
        require(raw == canonical(expected))
        private(directory)
        if not count:
            # One reader lifetime per execution. An interrupted process cannot restart.
            record(directory, prefix + "started", dict(assignment=pin))
        challenge = sha256(raw).hexdigest()
        record(directory, prefix + nonce, dict(assignment=pin, challenge=challenge))
        cloud_peer.execution(peer, assignment.uid, assignment.pins, local.google_token)
        if kind == "owner":
            value = dict(run=job.run, approval=asdict(approval))
        else:
            fetched = github_evidence.reader(repository_token())(path)
            value = _project(fetched, spec)
            cloud_proof.fields(value, spec)
        current()
        # A provider read can outlive revocation of the current attempt.
        require(canonical(asdict(lookup(job.run, job.source))) == canonical(asdict(approved)))
        if kind == "github":
            cloud_peer.execution(peer, assignment.uid, assignment.pins, local.google_token)
        current()
        observed = int(time.time())
        statement = canonical(dict(challenge=challenge, observed=observed, value=value))
        require(len(statement) <= 16384 and stamp <= observed <= time.time() < stamp + 5
                and 0 <= time.monotonic() - start < 5)
        purpose = ("worker-" + kind).encode()
        signed = statement, local.sign(b"writer-2059/" + purpose + b"\0" + statement)
        authenticated(public, purpose, signed)
        current()
        require(observed <= time.time() < stamp + 5 and 0 <= time.monotonic() - start < 5)
        count += 1
        return signed

    def receive(raw):
        nonlocal held
        with gate:
            require(not held)
            held = True
            try:
                result = observe(raw)
            except Exception:
                pass
            else:
                held = False
                return result
        raise RuntimeError("Independent worker proof unavailable")

    return receive
