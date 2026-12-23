"""Disabled installation bindings for signed worker preflight.

Use proof as the private Exchange's services.proof callback. Install exactly
one responder in each separate reader process. No listener or user inputs.
Owner, repository and launch capabilities must belong to different principals.
The dispatcher sees signed replies only. Never populate cloud_release.READ/GET.
"""
from dataclasses import asdict
from types import SimpleNamespace

import cloud_assignment as launch
import cloud_jobs
import cloud_proof
import cloud_relay
import cloud_release
import cloud_responder
from cloud_server import Stream
from install_service import require
from pilot_engine import read
from supervised_install import canonical, digest


def _pins():
    require(cloud_release.READ is cloud_release.GET is None)
    trust = cloud_proof.configured()
    require((cloud_proof.OWNER_KEY, cloud_proof.GITHUB_KEY)
            == (cloud_responder.OWNER_KEY, cloud_responder.GITHUB_KEY)
            == (cloud_relay.OWNER_KEY, cloud_relay.REPO_KEY))
    return trust


def responder():
    """Process-local entry. Require the same accepted dispatch for every challenge."""
    _pins()
    local = launch.READER
    require(local is not None and launch.AUTHORITY is None and local.kind in ("owner", "github"))
    token = getattr(local, "repository_token", None)
    require(token is None if local.kind == "owner" else callable(token))
    bound = SimpleNamespace(directory=local.directory, sign=local.sign, google_token=local.google_token,
                            original=local.original, review=local.review, assignment=launch.reader())
    if local.kind == "owner":
        return cloud_responder.owner(bound)
    return cloud_responder.github(bound, token)


def proof(stream):
    """services.order is the local order used to construct this exact Stream.

    owner_reader and github_reader are fixed private transports selected by
    installation. Their only request parameter is a canonical challenge.
    """
    trust = _pins()
    local = launch.AUTHORITY
    require(local is not None and launch.READER is None and type(stream) is Stream)
    stream._current()
    order = stream.services.order
    require(digest(order) == stream.pin and stream.phase == "challenge" and stream.seq == 0
            and stream.dispatch_key == trust.dispatch and stream.observer_key == trust.observer)
    lane = stream.peer["lane"]
    context = launch._current(local, lane)
    job = local.dispatch
    accepted = launch._accepted(local, job, lane, context)
    review = local.reviewed_release(context["key"]["scope"])
    receipt = read(local.journal, "reserved-" + str(job.run))
    account = cloud_jobs.requests(local.pins)[lane][1]["template"]["template"]["serviceAccount"]
    require(order["lane"] == lane and order["dispatch"] == context["dispatch"]
            and canonical(order["key"]) == canonical(context["key"])
            and order["delegation"] == trust.delegation and order["network"] == trust.network
            and order["receipt"] == digest(receipt) and receipt["run"] == str(job.run)
            and receipt["source"] == job.source and receipt["operation"] == job.inputs.operation
            and digest(asdict(review)) == context["review"] and stream.uid == accepted["uid"]
            and order["execution"] == stream.peer["execution"] == accepted["name"].split("/")[-1]
            and order["identity"] == stream.peer["identity"] == account and stream.pins == local.pins)
    approval = cloud_release.Approval(lane, job.source, local.installed, job.inputs, review)
    cloud_release._pins(approval)
    relay = cloud_relay.Relay(stream, job, asdict(approval), stream.services.owner_reader,
                              stream.services.github_reader)
    stream._current()
    require(launch._current(local, lane) == context and digest(order) == stream.pin)
    return relay
