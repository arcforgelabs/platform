"""Render create-only Cloud Run v2 job requests for reviewed signer image pins.

No release pins, provider client, invoker grants or activation. The trusted
operator supplies a separately reviewed lane -> image digest map. Only job
creation uses these requests. Never use an update, run override or retry.
"""
from typing import NamedTuple
import json
import re

from install_service import require
from job_delegation import SERVICES
from kms_exchange import PROJECT
from supervised_install import digest

REGION = "australia-southeast1"
PARENT = f"projects/{PROJECT}/locations/{REGION}"
REPOSITORY = f"{REGION}-docker.pkg.dev/{PROJECT}/writer-2059"
LANES = ("requester", "verifier", "publisher", "cleanup", "inspector")


class Identity(NamedTuple):
    inventory: str
    network: str
    certificate: str
    dispatch: bytes
    observer: bytes
    delegation: str


# Public pins in reviewed source only. No CLI, remote input or environment.
IDENTITY = None
# Attended project and five service account GETs on 2026-12-23.
# This public inventory digest grants no invocation or deployment rights.
APPROVED_INVENTORY = "a71160108d6049f2e866565acd34a0d3411d80b12cb8de7a6c7ac8e48366f812"


def inventory(number, subjects):
    """Compute from independent project and service account GETs in LANES order."""
    require(type(number) is str and re.fullmatch("[1-9][0-9]{0,19}", number))
    require(type(subjects) is dict and set(subjects) == set(LANES)
            and all(type(s) is str and re.fullmatch("[1-9][0-9]{9,24}", s) for s in subjects.values())
            and len(set(subjects.values())) == len(LANES))
    return digest([PROJECT, REGION, number, [
        [lane, f"writer-{lane}@{PROJECT}.iam.gserviceaccount.com", subjects[lane]] for lane in LANES]])


def identity():
    row = IDENTITY
    require(type(row) is Identity)
    hashes = (row.inventory, row.network, row.certificate, row.delegation)
    require(all(type(h) is str and re.fullmatch("[a-f0-9]{64}", h) and h != "0"*64 for h in hashes)
            and len(set(hashes)) == len(hashes))
    require(all(type(k) is bytes and len(k) == 32 and any(k) for k in (row.dispatch, row.observer))
            and row.dispatch != row.observer)
    return row


def requests(pins):
    """Return five named POST requests. Each image has a fixed lane entrypoint."""
    require(set(SERVICES) == set(LANES) and type(pins) is dict and set(pins) == set(LANES))
    require(all(type(pin) is str and re.fullmatch("sha256:[0-9a-f]{64}", pin)
                for pin in pins.values()) and len(set(pins.values())) == len(LANES))
    result = {}
    for lane in LANES:
        job = "writer-" + lane
        container = dict(name=job, image=f"{REPOSITORY}/{job}@{pins[lane]}",
                         command=['/usr/local/bin/python3', '-I', '-B', '/opt/writer/' + job],
                         resources=dict(limits=dict(cpu="1", memory="512Mi")))
        task = dict(containers=[container], maxRetries=0, timeout="600s",
                    serviceAccount=f"{job}@{PROJECT}.iam.gserviceaccount.com",
                    executionEnvironment="EXECUTION_ENVIRONMENT_GEN2")
        result[lane] = (f"https://run.googleapis.com/v2/{PARENT}/jobs?jobId={job}",
                        dict(template=dict(taskCount=1, parallelism=1, template=task)))
    return result


def verify_job(lane, pins, job):
    """Check authenticated v2 GET after creation, before granting invocation.

    Strict template equality rejects mutations or unknown provider defaults.
    Reconcile differences without retry. This does not verify IAM or execution.
    """
    require(not job.get("latestCreatedExecution") and job.get("executionCount", 0) == 0)
    return verify_template(lane, pins, job)


def verify_template(lane, pins, job):
    """Immutable job configuration. Caller must check execution history separately."""
    require(lane in LANES and job["name"] == f"{PARENT}/jobs/writer-{lane}")
    require(job.get("reconciling", False) is False and not job.get("deleteTime")
            and job["terminalCondition"]["state"] == "CONDITION_SUCCEEDED"
            and job["generation"] == job["observedGeneration"] == "1")
    expected = requests(pins)[lane][1]["template"]
    # Compare JSON types too. Python considers True == 1 and False == 0.
    require(json.dumps(expected, sort_keys=True) == json.dumps(job["template"], sort_keys=True))
    return True
