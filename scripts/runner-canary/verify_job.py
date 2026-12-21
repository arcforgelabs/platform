"""Non-purchasing proof for two individually approved protected GitHub jobs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener

from github_plan import MAX_PLAN_BYTES, check_pointer, fetch, metadata, oidc_url
from github_writer import AUDIENCE, PSQL, database_identity, job_identity, pg_environment
from github_writer_dispatch import REPOSITORY, WORKFLOW_PATH, require
from job_delegation import custody
from recovery import NoRedirect
import writer_release


def check_login(db, host, recheck):
    """Only authenticate a temporary login without pilot schema privileges."""
    require(db["host"] == host and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.psdb\.cloud", host),
            "wrong database host")
    user, branch = database_identity(db["user"])
    require(branch and re.fullmatch("pscale_api_[a-z0-9]+", user), "dedicated test login required")
    with tempfile.TemporaryDirectory() as directory:
        env = pg_environment(db, Path(directory), "verify")
        sql = """SELECT session_user, current_user, current_database(),
            current_setting('transaction_read_only'),
            has_schema_privilege(session_user, 'runner_canary', 'USAGE'),
            has_schema_privilege(session_user, 'runner_canary', 'CREATE')"""
        recheck()
        reply = subprocess.run([str(PSQL), "-XAtw", "-v", "ON_ERROR_STOP=1", "-c", sql],
                               stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=12,
                               env=env | {"PGOPTIONS": "-c default_transaction_read_only=on"})
        require(reply.stdout == f"{user}|{user}|runner_canary|on|f|f\n".encode(), "unexpected database login")


def check_record(row, run_id, source, grant, digest, probe, end):
    require(set(row) == {"operation", "source", "run", "grant", "plan_sha256", "plan_pointer",
                         "probe_db", "expires_at", "challenge", "staff_sha256"}
            and row["run"] == run_id and row["source"] == source and row["operation"] == "verify"
            and set(row["probe_db"]) == {"host", "user", "password"}
            and set(row["plan_pointer"]) == {"download_url", "expires_at", "grant_id", "plan_sha256"}
            and row["grant"] == grant and row["plan_sha256"] == digest
            and re.fullmatch("[0-9a-f]{64}", row["challenge"]) and re.fullmatch("[0-9a-f]{64}", row["staff_sha256"])
            and type(row["expires_at"]) is int and time.time() < row["expires_at"] <= time.time() + 300
            and row["plan_pointer"]["expires_at"] <= row["expires_at"] <= end
            and sha256(row["probe_db"]["user"].encode("ascii")).hexdigest() == probe, "unexpected proof bundle")
    return check_pointer(row["plan_pointer"], grant, digest)


def publish(dispatch, get, installed, receipt, api, inspector, publisher, staff_sha256, row):
    """Called only after an independent operator verifies the private native Staff receipt."""
    from github_custody import create_once
    from job_delegation import verify_admission
    terms = dispatch.inputs
    run_id = str(dispatch.run)
    require(terms.operation == "verify" and inspector and publisher and inspector != publisher
            and row["staff_sha256"] == staff_sha256 and int(terms.probe_end) == receipt["end"],
            "unexpected check approval")
    expected = dict(operation="verify", run=run_id, source=dispatch.source, approval=receipt["approval"],
                    plan_sha256=terms.plan_sha256, probe=terms.probe_sha256, end=receipt["end"],
                    staff_sha256=staff_sha256)
    admission, target = verify_admission(dispatch, get, installed, receipt, inspector, api, time.time())
    observed = api("GET", admission, publisher)["data"]
    require(observed["metadata"]["version"] == 1 and observed["data"] == expected,
            "independent read-only receipt did not match")
    require((admission, target) == verify_admission(dispatch, get, installed, receipt, inspector, api, time.time()),
            "admission changed")
    check_record(row, run_id, dispatch.source, terms.grant, terms.plan_sha256, terms.probe_sha256, receipt["end"])
    create_once(api, publisher, target, row)


def run(env, opener):
    run_id, source = job_identity(env)
    grant, digest, probe = env["GRANT"], env["PLAN_SHA256"], env["PROBE_SHA256"]
    require(env["GITHUB_WORKFLOW_REF"] == f"{REPOSITORY}/{WORKFLOW_PATH}@refs/heads/main"
            and env["GITHUB_WORKFLOW_SHA"] == source and env["GITHUB_JOB"] == "writer"
            and env["OPERATION"] == "verify" and env["COMPUTE"] == "github"
            and env["RUNNER_ENVIRONMENT"] == "github-hosted", "incorrect verification job")

    end = int(env["PROBE_END"])

    def release():
        now = time.time()
        writer_release.check(grant, digest, "verify", "github", now, probe=probe, probe_end=env["PROBE_END"])
        require(now < end <= min(now + 300, writer_release.RELEASES[0][-1]), "expired check")

    release()
    identity = metadata(opener, oidc_url(env["ACTIONS_ID_TOKEN_REQUEST_URL"], AUDIENCE),
        "verification identity", headers={"Authorization": "Bearer " + env["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})["value"]
    release()
    row = custody(opener, identity, run_id, source, metadata, operation="verify", recheck=release)
    release()
    check_record(row, run_id, source, grant, digest, probe, end)

    def current():
        release()
        require(time.time() < row["expires_at"], "expired proof")
        return check_pointer(row["plan_pointer"], grant, digest)

    url = current()
    saved = fetch(opener, url, "read-only plan", limit=MAX_PLAN_BYTES)
    require(saved and sha256(saved).hexdigest() == digest, "plan content differs")
    # No extraction, provider write token, OpenTofu command, admission or box claim.
    current()
    check_login(row["probe_db"], env["RUNNER_CANARY_JOBS_HOST"], current)
    current()
    return {"run": run_id, "source": source, "proof": sha256(
        ("verify:" + run_id + ":" + source + ":" + digest + ":" + probe + ":" + row["challenge"] + ":" +
         row["staff_sha256"]).encode()).hexdigest()}


if __name__ == "__main__":
    try:
        print(json.dumps(run(os.environ, build_opener(ProxyHandler({}), NoRedirect())), sort_keys=True))
    except Exception:
        sys.exit("Writer access check failed. Leave the run closed and reconcile.")
