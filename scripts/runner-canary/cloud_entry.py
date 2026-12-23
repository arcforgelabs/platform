"""One process per pilot signer. Installation and callbacks are image-owned.

Install modules in the isolated interpreter. Copy this file to exactly one
/opt/writer/writer-<lane> and run that file with python3 -I -B. No arguments.
A separate reviewed release must pin the signer endpoints and dispatch key.
"""
from dataclasses import asdict
from hashlib import sha256
import os
import re
import sys
import time
from uuid import UUID

import cloud_connect
import cloud_jobs
import cloud_release
import cloud_transport
from github_writer_dispatch import Dispatch, SOURCE, positive_int
from install_service import NODES, require
from job_delegation import SERVICES
import signer_publication
import signer_requester
import signer_runtime
from supervised_install import canonical, digest
import writer_release

# Installations must supply a trusted local adapter, never a job override.
# CONNECT(lane, authenticated_inputs, call) returns a local context manager.
# It must decode a fixed schema and provide lane-specific callbacks via call.
CONNECT = cloud_connect.connect
_TRUST = None if cloud_jobs.IDENTITY is None else cloud_jobs.identity()
CERT_PIN = _TRUST.certificate if _TRUST else None
DISPATCH_KEY = _TRUST.dispatch if _TRUST else None
NETWORK_PIN = _TRUST.network if _TRUST else None


def qualified():
    """Check immutable bindings before release reads, metadata and sign-in."""
    trusted = cloud_jobs.identity()
    require(trusted == _TRUST and (CERT_PIN, DISPATCH_KEY, NETWORK_PIN) ==
            (trusted.certificate, trusted.dispatch, trusted.network))
    require(writer_release.DELEGATION_SHA256 == trusted.delegation and not writer_release.RELEASES
            and cloud_release.READ is cloud_release.GET is None
            and cloud_release.cloud_proof.configured() == trusted)
    return trusted.network


def _payload(service, lane, operation):
    # Paths, callbacks and the cleanup journal are trusted local capabilities.
    # Bind the exact data consumed by each worker without exporting the data.
    if lane == "requester":
        data = service.inputs
        if operation == "create":
            return digest([data["manifest"], data["plan_receipt"]])
        return digest([data["created"], data["observed"], data["state"], data["plan"],
                       sha256(data["saved"]).hexdigest(), data["expires"]])
    if lane == "publisher":
        return digest([service.admission, service.bundle, service.settings])
    if lane == "verifier":
        return digest(service.admission)
    return digest(None)


def _order(service, lane, execution, identity):
    job, receipt, installed, key = service.dispatch, service.receipt, service.installed, service.key
    require(type(job) is Dispatch and positive_int(job.run) and SOURCE.fullmatch(job.source))
    inputs = job.inputs
    pin = digest(installed)
    require(inputs.grant == writer_release.PILOT and inputs.operation in ("create", "remove")
            and inputs.compute == "github" and pin == writer_release.DELEGATION_SHA256
            and receipt["operation"] == inputs.operation and receipt["run"] == str(job.run)
            and receipt["source"] == job.source and os.environ["CLOUD_RUN_EXECUTION"] == execution)
    now = time.time()
    require(receipt["start"] <= now < receipt["start"] + 45)
    release = writer_release.current(job.source, dispatch=job)
    require(release is writer_release or getattr(release, "worker", False) is True)
    require(release.check(inputs.grant, inputs.plan_sha256, inputs.operation, "github", now)
            == installed["qualification"])
    scope = digest(dict(source=job.source, delegation=pin, inputs=asdict(inputs)))
    require(set(key) == {"scope", "fence", "generation", "pause_id"} and key["scope"] == scope
            and re.fullmatch("[0-9a-f]{64}", key["fence"]) and type(key["generation"]) is int
            and key["generation"] > 0 and str(UUID(key["pause_id"])) == key["pause_id"]
            and UUID(key["pause_id"]).int and type(service.node) is int and service.node in NODES)
    return dict(lane=lane, execution=execution, identity=identity, delegation=pin,
                dispatch=digest(asdict(job)), receipt=digest(receipt), key=dict(key),
                voter=service.node, network=NETWORK_PIN, payload=_payload(service, lane, inputs.operation))


def _run(lane):
    require(lane in SERVICES and type(DISPATCH_KEY) is bytes and len(DISPATCH_KEY) == 32
            and re.fullmatch("[0-9a-f]{64}", NETWORK_PIN) and callable(CONNECT))
    submitted = False
    with cloud_transport.worker(lane, NETWORK_PIN, CERT_PIN, DISPATCH_KEY) as (channel, prepared), \
            CONNECT(lane, channel.call("input", None), channel.call) as service, \
            cloud_release.bind(prepared, service):
        execution, identity = channel.peer["execution"], channel.peer["identity"]
        order = _order(service, lane, execution, identity)
        channel.bind(order)

        def current(name, proof):
            require(name == lane and proof == order["receipt"] and
                    canonical(_order(service, lane, execution, identity)) == canonical(order))
            require(service.current(digest(order)) is True)
            require(canonical(_order(service, lane, execution, identity)) == canonical(order))
            return True

        current(lane, order["receipt"])
        args = (service.node, NETWORK_PIN, service.installed, service.dispatch, service.get,
                service.receipt, current, service.reserve, service.record, channel)
        if lane == "requester":
            result = signer_requester.execute(*args, inputs=service.inputs,
                                              authorize=service.authorize, retain=service.retain)
        elif lane == "verifier":
            result = signer_publication.execute(lane, *args, admission=service.admission, confirm=service.confirm)
        elif lane == "publisher":
            result = signer_publication.execute(lane, *args, admission=service.admission, confirm=service.confirm,
                                                bundle=service.bundle, settings=service.settings)
        elif lane == "cleanup":
            result = signer_runtime.execute(lane, *args, journal=service.journal,
                                            ready=service.ready, evidence=service.evidence)
        else:
            require(lane == "inspector")
            result = signer_runtime.execute(lane, *args)
        # Cleanup sends ready earlier and may finish outside the issuance window.
        require(digest(service.receipt) == order["receipt"] and digest(service.installed) == order["delegation"])
        expected_result = (digest([service.receipt, service.installed["proof"]])
                           if lane == "inspector" else order["receipt"])
        require(digest(service.key) == digest(order["key"])
                and _payload(service, lane, service.dispatch.inputs.operation) == order["payload"])
        require(result == expected_result and channel.call("pending", result) is True)
        submitted = True
    require(submitted)


def main():
    try:
        paths = {"/opt/writer/writer-" + name: name for name in SERVICES}
        require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.argv == [__file__])
        qualified()
        _run(paths[__file__])
    except Exception:
        raise SystemExit("Signer incomplete. Reconcile before proceeding.") from None


if __name__ == "__main__":
    main()
