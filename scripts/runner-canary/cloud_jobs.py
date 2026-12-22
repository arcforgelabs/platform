"""Render create-only Cloud Run v2 job requests for reviewed signer image pins.

No release pins, provider client, invoker grants or activation. The trusted
operator supplies a separately reviewed lane -> image digest map. Only job
creation uses these requests. Never use an update, run override or retry.
"""
import json
import re

from install_service import require
from job_delegation import SERVICES
from kms_exchange import PROJECT

REGION = "australia-southeast1"
PARENT = f"projects/{PROJECT}/locations/{REGION}"
REPOSITORY = f"{REGION}-docker.pkg.dev/{PROJECT}/writer-2059"
LANES = ("requester", "verifier", "publisher", "cleanup", "inspector")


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
    require(lane in LANES and job["name"] == f"{PARENT}/jobs/writer-{lane}")
    require(job.get("reconciling", False) is False and not job.get("deleteTime")
            and job["terminalCondition"]["state"] == "CONDITION_SUCCEEDED"
            and job["generation"] == job["observedGeneration"] == "1"
            and not job.get("latestCreatedExecution") and job.get("executionCount", 0) == 0)
    expected = requests(pins)[lane][1]["template"]
    # Compare JSON types too. Python considers True == 1 and False == 0.
    require(json.dumps(expected, sort_keys=True) == json.dumps(job["template"], sort_keys=True))
    return True
