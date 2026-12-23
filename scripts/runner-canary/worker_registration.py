"""Offline release tool for the one public Windows registration, never a worker.

Use reviewed builder source and independently authenticated inventory, registry
digests and fresh Cloud Run v2 job GETs. Never derive approved image digests
from the jobs themselves. This module cannot fetch data, sign, send or deploy.
"""
from copy import deepcopy
import re

import cloud_jobs as jobs
import host_registry as registry
from install_service import require
from supervised_install import digest
import worker_images


# Separate source review after image publication. Pins the entire fixed public
# host record plus five reviewed image digests, independent of generated job IDs.
# digest([registry._fixed(host), images]) with images keyed by jobs.LANES.
APPROVED = None


def _release(host, images, number, subjects):
    reviewed = worker_images._validated()
    require(type(host) is registry.Pins and type(images) is dict
            and jobs.LANES == registry.LANES
            and jobs.inventory(number, subjects) == registry.INVENTORY == jobs.APPROVED_INVENTORY
            and reviewed.identity == jobs.Identity(registry.INVENTORY, host.network, host.certificate,
                                                   host.dispatch, host.observer, host.delegation)
            and (reviewed.qualification, reviewed.owner, reviewed.github) ==
                (host.qualification, host.owner, host.github))
    keys = [getattr(host, name) for name in registry._KEYS]
    require(len(set(keys)) == len(keys) and all(type(k) is bytes and len(k) == 32 and any(k) for k in keys))
    require(re.fullmatch("[0-9a-f]{40}", host.source) and host.source != "0"*40
            and host.host_sha256 != host.device_sha256
            and host.client_certificate_sha256 != host.server_certificate_sha256)
    for value in (host.bundle, host.host_sha256, host.device_sha256,
                  host.client_certificate_sha256, host.server_certificate_sha256):
        require(re.fullmatch("[0-9a-f]{64}", value) and value != "0"*64)
    fixed = registry._fixed(host)
    require(type(APPROVED) is str and digest([fixed, images]) == APPROVED
            and "sha256:"+"0"*64 not in images.values())
    jobs.requests(images)
    return fixed


def prepare(host, images, number, subjects, readbacks):
    """Return only the canonical public body. Sign registry.DOMAIN + body separately."""
    require(type(images) is dict and type(readbacks) is dict and set(readbacks) == set(jobs.LANES))
    images, readbacks = images.copy(), deepcopy(readbacks)
    fixed = _release(host, images, number, subjects)
    identities = {}
    for lane in jobs.LANES:
        job = readbacks[lane]
        require(type(job) is dict and jobs.verify_job(lane, images, job) is True
                and type(job.get("executionCount", 0)) is int
                and "latestCreatedExecution" not in job
                and type(job["uid"]) is str and re.fullmatch("[a-zA-Z0-9_-]{1,128}", job["uid"])
                and type(job["etag"]) is str and 0 < len(job["etag"]) < 512)
        identities[lane] = job["uid"]
    require(len(set(identities.values())) == len(jobs.LANES))
    body = registry._canonical(dict(fixed, pins=images, jobs=identities))
    require(0 < len(body) <= registry.MAX_BODY)
    return body


def verify_signed(host, images, number, subjects, readbacks, body, signature):
    """Compare fresh readbacks and run the exact receiver check before spending enrollment."""
    require(type(body) is bytes and body == prepare(host, images, number, subjects, readbacks))
    registry._verify(host, body, signature)
    return registry._digest(body)
