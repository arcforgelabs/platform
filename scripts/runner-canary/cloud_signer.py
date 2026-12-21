"""Google identity adapter for the five private Cloud Run jobs.

The reviewed image selects the lane. Its trusted operator supplies the approved
dispatch and the independent reservation and cleanup backends. Neither a job
name nor metadata is a substitute for their checks or a deployment receipt.
"""
from http.client import HTTPConnection
import json
import os
import re

import kms_exchange as kms
from install_service import require


def _metadata(path):
    # Fixed link-local service. Never use a proxy, follow a redirect or fall
    # back to a local login. Only fixed paths below reach this function.
    conn = HTTPConnection("metadata.google.internal", timeout=2)
    try:
        conn.request("GET", "/computeMetadata/v1/" + path, headers={"Metadata-Flavor": "Google"})
        response = conn.getresponse()
        require(response.status == 200 and response.getheader("Metadata-Flavor") == "Google")
        raw = response.read(16385)
        require(0 < len(raw) <= 16384)
        return raw.decode("ascii")
    finally:
        conn.close()


def _identity(lane):
    require(lane in kms.jobs.SERVICES)
    job = "writer-" + lane
    require(os.environ.get("CLOUD_RUN_JOB") == job
            and os.environ.get("CLOUD_RUN_TASK_COUNT") == "1"
            and os.environ.get("CLOUD_RUN_TASK_INDEX") == "0"
            and os.environ.get("CLOUD_RUN_TASK_ATTEMPT") == "0"
            and re.fullmatch(job + "-[a-z0-9]{1,32}", os.environ.get("CLOUD_RUN_EXECUTION", ""))
            and "GOOGLE_APPLICATION_CREDENTIALS" not in os.environ)
    require(_metadata("project/project-id") == kms.PROJECT)
    number = _metadata("project/numeric-project-id")
    require(re.fullmatch("[1-9][0-9]{0,19}", number))
    require(_metadata("instance/region") == f"projects/{number}/regions/australia-southeast1")
    account = f"{job}@{kms.PROJECT}.iam.gserviceaccount.com"
    require(_metadata("instance/service-accounts/default/email") == account)
    return account


def exchange(lane, node, installed, dispatch, get, receipt, authenticate, reserve, consume):
    """Fail before reservation on placement drift. Get a token only after reservation."""
    try:
        identity = _identity(lane)

        def access(expected):
            require(expected == identity)
            reply = json.loads(_metadata("instance/service-accounts/default/token"))
            require(reply["token_type"] == "Bearer" and type(reply["expires_in"]) is int
                    and reply["expires_in"] >= 15 and type(reply["access_token"]) is str)
            return reply["access_token"]

        return kms.exchange(lane, node, installed, dispatch, get, receipt, authenticate,
                            reserve, access, consume)
    except Exception:
        # Do not propagate a response body, headers, bearer or private job input.
        pass
    raise RuntimeError("Cloud signer stopped. Reconcile before proceeding.")
