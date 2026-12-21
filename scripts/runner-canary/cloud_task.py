"""One authenticated Cloud Run execution. There is no CLI or live release.

The trusted dispatcher supplies the pinned network digest, fixed lane, independent
audit store, and the lane's private in-process consumer. Writes are create-only.
A missing final receipt requires external reconciliation, even on process loss.
"""
import os
import time

import cloud_network
import cloud_signer
import job_delegation as jobs
from install_service import NODES, require
from supervised_install import digest


def execute(lane, node, pin, installed, dispatch, get, receipt, authenticate, reserve,
            consume, record, retired):
    """Return the lane receipt only after logout and independent retirement.

    record commits a unique (lane,run,event) before returning True. retired checks
    the specific node against the independent inventory. Neither is supplied by
    the workflow. No retry on a missing receipt or an ambiguous result.
    """
    try:
        require(type(node) is int and node in NODES and lane in jobs.SERVICES)
        identity = cloud_signer._identity(lane)
        execution = os.environ["CLOUD_RUN_EXECUTION"]
        proposal = jobs.proposal_for(dispatch, get, installed)
        window = receipt["window"]
        jobs.verify_window(dispatch, get, installed, window, proposal)
        expected = dict(run=proposal["run"], source=proposal["source"],
                        approval=digest([proposal, window, installed]), start=window["start"],
                        end=window["end"], cluster=window["cluster"], store=installed["store"],
                        proof=installed["proof"], window=window, operation=proposal["operation"])
        fingerprint = digest(expected)
        require(digest(receipt) == fingerprint and 290 <= expected["end"] - expected["start"] <= 300)
        run = expected["run"]

        def bound():
            require(os.environ["CLOUD_RUN_EXECUTION"] == execution
                    and digest(receipt) == fingerprint and digest(expected) == fingerprint)

        def check(service, proof):
            bound()
            require(service == lane and proof == fingerprint and authenticate(lane, fingerprint) is True)
            bound()
            return True

        def current():
            check(lane, fingerprint)
            require(expected["start"] <= time.time() < expected["start"] + 45)

        def claim(service, job, proof):
            require((service, job, proof) == (lane, run, fingerprint))
            current()
            require(reserve(lane, run, fingerprint) is True)
            current()
            return True

        def deliver(token, context):
            # Cleanup sends its separate ready signal from supervise, before
            # sleeping. Return its final receipt only after supervision ends.
            bound()
            require(digest(context) == fingerprint)
            result = consume(token, context)
            bound()
            return result

        def mark(event, device=None):
            bound()
            require(record(lane, run, event, dict(execution=execution, identity=identity,
                           receipt=fingerprint, device=device, network=pin, voter=node)) is True)
            bound()

        current()
        mark("starting")
        current()
        with cloud_network.connected(lane, pin) as device:
            mark("joined", device)
            current()
            result = cloud_signer.exchange(lane, node, installed, dispatch, get, receipt,
                                           check, claim, deliver)
            require(result == (digest([expected, installed["proof"]]) if lane == "inspector" else fingerprint))
            mark("consumed", device)
        mark("signed-out", device)
        bound()
        require(retired(lane, run, execution, device, fingerprint) is True)
        mark("retired", device)
        return result
    except Exception:
        pass
    raise RuntimeError("Signer task incomplete. Reconcile the execution and device before proceeding.")
