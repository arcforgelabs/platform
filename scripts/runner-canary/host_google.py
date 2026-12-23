"""Host bootstrap only. Never ship this module inside a Cloud Run image."""
from threading import Lock, current_thread, main_thread
import os

import cloud_assignment
import cloud_https
import cloud_invoke
import cloud_jobs
import cloud_listener
import cloud_proof
import cloud_readers
import cloud_relay
import cloud_responder
import host_registry
import writer_release
from install_service import require
from supervised_install import digest


_ONCE = Lock()


def _check(local, pins, installed):
    require(local is not None and local is host_registry.INSTALLATION
            and pins is host_registry.validate()
            and host_registry.INVENTORY == cloud_jobs.APPROVED_INVENTORY
            and host_registry.LANES == cloud_jobs.LANES
            and type(installed) is dict
            and digest(installed) == pins.delegation == writer_release.DELEGATION_SHA256
            and installed["qualification"] == pins.qualification == writer_release.ISSUER_QUALIFICATION
            and cloud_assignment.AUTHORITY is cloud_assignment.READER is cloud_listener.INSTALLATION is None)


def bind_once(installed, project_number, subjects):
    """Run before dispatcher threads. Supply the independently verified installation.

    The release and issuer must already be qualified. This cannot set those pins,
    issue a credential, install a reader, enable an invocation or start a listener.
    Caller terminates on failure. Keep the listener's live Google checks intact.
    """
    require(current_thread() is main_thread() and len(os.listdir("/proc/self/task")) == 1
            and _ONCE.acquire(blocking=False))
    local, pins = host_registry.INSTALLATION, host_registry.validate()
    _check(local, pins, installed)
    row = host_registry.load()
    _check(local, pins, installed)
    identity = cloud_jobs.Identity(host_registry.INVENTORY, pins.network, pins.certificate,
                                   pins.dispatch, pins.observer, pins.delegation)
    require(cloud_jobs.inventory(project_number, subjects) == identity.inventory)
    images, jobs = row["pins"], row["jobs"]
    images_digest = digest([identity.inventory, images])
    registry = digest([identity.inventory, images, jobs, identity.delegation])
    bindings = (
        (cloud_jobs, "IDENTITY", identity),
        (cloud_relay, "OWNER_KEY", pins.owner),
        (cloud_relay, "REPO_KEY", pins.github),
        (cloud_proof, "OWNER_KEY", pins.owner),
        (cloud_proof, "GITHUB_KEY", pins.github),
        (cloud_responder, "OWNER_KEY", pins.owner),
        (cloud_responder, "GITHUB_KEY", pins.github),
        (cloud_responder, "ORIGINAL_KEY", pins.original),
        (cloud_responder, "REVIEW_KEY", pins.review),
        (cloud_https, "REGISTRY", images_digest),
        (cloud_responder, "REGISTRY", images_digest),
        (cloud_invoke, "REGISTRY", registry),
    )
    require(all(getattr(module, name) is None for module, name, _ in bindings))
    try:
        for module, name, value in bindings:
            setattr(module, name, value)
        require(cloud_readers._pins() is identity)
        cloud_https.deployment(project_number, subjects, images)
        require(host_registry.load() == row)
        _check(local, pins, installed)
        require(all(getattr(module, name) is value for module, name, value in bindings))
        return images.copy(), jobs.copy()
    except BaseException:
        for module, name, _ in reversed(bindings):
            setattr(module, name, None)
        raise
