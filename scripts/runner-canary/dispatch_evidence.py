"""Disabled approval source. No listener, keys, credentials or fallback.

Installation supplies two isolated signers and bounded read transports.
The dispatcher reads its own durable journal. The independent review
service selects its original owner record by scope. Neither signs an
approval, request body, environment or run supplied by the workflow.
"""
from dataclasses import asdict
import json
import secrets
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from github_release import Approval
import github_writer_dispatch as gh
from install_service import require
from pilot_engine import read
from release_snapshot import Review
from supervised_install import canonical, digest
import writer_release as pins


_DISPATCH = b"writer-2059/original-dispatch/v1\0"
_REVIEW = b"writer-2059/owner-review/v1\0"


def _reply(domain, challenge, data, sign):
    require(gh.matches(gh.SHA256, challenge))
    raw = canonical(dict(challenge=challenge, data=data))
    require(len(raw) <= 4096)
    return raw, sign(domain + raw)


def original(service, operation, challenge, sign):
    """Operation is local configuration. Never accept a remote journal name."""
    require(operation in ("create", "remove"))
    journal = service.journal
    receipt = read(journal, "dispatch-" + operation)
    order, key = receipt["order"], receipt["key"]
    require(order["inputs"]["operation"] == operation and digest(order) == key["scope"])
    require(canonical(read(journal, "intent-" + operation)) == canonical(dict(order=order, key=key)))
    release = read(journal, "release-" + operation)
    require(canonical(release["order"]) == canonical(order))
    require(service.current_attempt(key) is True)
    require(gh.matches(gh.SHA256, key["fence"]))
    reply = _reply(_DISPATCH, challenge, dict(order=order, run=receipt["run"], fence=key["fence"],
                   environment=receipt["environment"], review=receipt["review"],
                   release=release["release"]), sign)
    require(service.current_attempt(key) is True)
    return reply


def owner(service, scope, challenge, sign):
    require(gh.matches(gh.SHA256, scope))
    review = service.reviewed_release(scope)
    require(type(review) is Review and review.scope == scope)
    return _reply(_REVIEW, challenge, asdict(review), sign)


def _query(domain, key, fetch, *args):
    challenge = secrets.token_hex(32)
    raw, signature = fetch(*args, challenge)
    require(type(raw) is bytes and len(raw) <= 4096 and type(signature) is bytes and len(signature) == 64)
    key.verify(signature, domain + raw)
    data = json.loads(raw)["data"]
    require(raw == canonical(dict(challenge=challenge, data=data)))
    return data


def reader(dispatch_key, review_key, fetch_dispatch, fetch_review, *, expected_fence=None):
    """Construct github_release.READ with installation-pinned raw public keys."""
    require(type(dispatch_key) is type(review_key) is bytes and dispatch_key != review_key)
    first, second = map(Ed25519PublicKey.from_public_bytes, (dispatch_key, review_key))

    def lookup(run, source):
        start = time.monotonic()
        require(gh.positive_int(run) and gh.matches(gh.SOURCE, source))
        data = _query(_DISPATCH, first, fetch_dispatch)
        require(set(data) == {"order", "run", "environment", "review", "release", "fence"}
                and gh.matches(gh.SHA256, data["fence"])
                and (expected_fence is None or data["fence"] == expected_fence))
        order = data["order"]
        terms = gh.WriterInputs(**order["inputs"])
        require(terms.operation in ("create", "remove") and terms.compute == "github"
                and terms.grant == pins.PILOT and gh.matches(gh.SHA256, pins.DELEGATION_SHA256)
                and data["run"] == str(run) and canonical(order) == canonical(dict(
                    source=source, delegation=pins.DELEGATION_SHA256, inputs=asdict(terms))))
        env = gh.ProtectedEnvironment(**data["environment"])
        require(gh.positive_int(env.id) and gh.matches(gh.REVISION, env.updated_at))
        scope = digest(order)
        review = Review(**_query(_REVIEW, second, fetch_review, scope))
        require(review.scope == scope and digest(asdict(review)) == data["review"]
                and gh.matches(gh.SHA256, review.reviewed_sha256)
                and review.reviewed_sha256 == data["release"]
                and all(gh.positive_int(i) for i in (review.deploy, review.pull, review.ci_run))
                and (review.database is None if terms.operation == "create" else
                     gh.matches(gh.SHA256, review.database))
                and time.monotonic() - start <= 10)
        return Approval(gh.Dispatch(run, source, terms, env), review)

    def verified(run, source):
        try:
            return lookup(run, source)
        except Exception:
            pass
        raise RuntimeError("Independent writer approval unavailable")

    return verified
