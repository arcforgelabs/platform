"""Operator-side Cloud Run invocation. No installed authority or public entry point.

Use one durable, rollback-protected directory for both approved orders.
The independent supervisor binds current() to the active order, fence,
reviewed dispatch and prior retirement. A reservation survives every exit.
"""
from dataclasses import asdict
from http.client import HTTPSConnection
import json
import re

import cloud_jobs
import cloud_peer
import github_writer_dispatch as gh
from writer_release import PILOT
from dispatch_fence import private
from install_service import record, require
from pilot_engine import read
from supervised_install import canonical, digest

REGISTRY = None
HOST = "run.googleapis.com"


def _invoke(parent, etag, token):
    require(type(token) is str and re.fullmatch(r"[a-zA-Z0-9._~+/=-]{1,8192}", token))
    conn = HTTPSConnection(HOST, timeout=5)
    try:
        conn.request("POST", "/v2/" + parent + ":run", canonical(dict(etag=etag)),
                     {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        response = conn.getresponse()
        require(response.status == 200)
        body = response.read(131073)
        require(len(body) <= 131072)
        return json.loads(body)
    finally:
        conn.close()


def launch(owner, lane):
    """One immutable attempt per operation and lane. Never guess the last execution."""
    try:
        return _start(owner, lane)
    except Exception:
        pass
    raise RuntimeError("Cloud Run launch incomplete. Reconcile without resubmission.")


def _start(owner, lane):
    root = owner.directory
    private(root)
    require(type(lane) is str and lane in cloud_jobs.LANES)
    trust = cloud_jobs.identity()
    pins, jobs = owner.pins.copy(), owner.jobs.copy()
    require(type(jobs) is dict and set(jobs) == set(cloud_jobs.LANES)
            and all(type(uid) is str and re.fullmatch("[a-zA-Z0-9_-]{1,128}", uid) for uid in jobs.values())
            and len(set(jobs.values())) == len(jobs)
            and digest([trust.inventory, pins, jobs, trust.delegation]) == REGISTRY)
    job = owner.dispatch
    op = job.inputs.operation
    require(type(job) is gh.Dispatch and gh.positive_int(job.run) and gh.matches(gh.SOURCE, job.source)
            and type(job.inputs) is gh.WriterInputs and job.inputs.grant == PILOT
            and job.inputs.compute == "github" and op in ("create", "remove"))
    scope = digest(asdict(job))
    binding = dict(registry=REGISTRY, scope=scope, lane=lane, operation=op, run=job.run)
    name = "cloud-" + op + "-" + lane

    def current():
        private(root)
        require(owner.current(scope, lane, REGISTRY) is True and digest(asdict(owner.dispatch)) == scope)

    current()
    parent = cloud_jobs.PARENT + "/jobs/writer-" + lane
    row = cloud_peer._get(HOST, "/v2/" + parent, owner.read_token())
    require(row["uid"] == jobs[lane] and type(row["etag"]) is str and 0 < len(row["etag"]) < 512)
    count = row.get("executionCount", 0)
    require(type(count) is int and count == int(op == "remove"))
    if op == "remove":
        prior = read(root, "cloud-create-" + lane + "-accepted")
        last = row["latestCreatedExecution"]
        require(prior["registry"] == REGISTRY and prior["lane"] == lane and prior["operation"] == "create"
                and prior["run"] != job.run and prior["scope"] != scope
                and last["name"] == prior["name"] and last["completionStatus"] == "EXECUTION_SUCCEEDED"
                and last["completionTime"] and not last.get("deleteTime")
                and owner.retired(digest(prior), scope) is True)
        peer = dict(lane=lane, identity=cloud_jobs.requests(pins)[lane][1]["template"]["template"]["serviceAccount"],
                    execution=prior["name"].split("/")[-1])
        cloud_peer.execution(peer, prior["uid"], pins, owner.read_token, ended=True)
    verify = cloud_jobs.verify_job if op == "create" else cloud_jobs.verify_template
    require(verify(lane, pins, row) is True)
    current()
    record(root, name + "-intent", binding)
    token = owner.run_token(lane)
    current()
    result = _invoke(parent, row["etag"], token)
    require(result.get("done", False) is False and "error" not in result and "response" not in result
            and re.fullmatch(re.escape(cloud_jobs.PARENT) + "/operations/[a-zA-Z0-9_-]{1,256}", result["name"]))
    meta = result["metadata"]
    require(meta["@type"] == "type.googleapis.com/google.cloud.run.v2.Execution"
            and re.fullmatch(re.escape(parent + "/executions/writer-" + lane + "-") + "[a-z0-9]{1,32}", meta["name"])
            and type(meta["uid"]) is str and re.fullmatch("[A-Za-z0-9_-]{1,128}", meta["uid"]))
    if op == "remove":
        require(meta["name"] != prior["name"] and meta["uid"] != prior["uid"])
    receipt = dict(binding, name=meta["name"], uid=meta["uid"], provider_operation=result["name"])
    record(root, name + "-received", receipt)
    current()
    # No work is handed out on the operation reply alone.
    execution = cloud_peer._get(HOST, "/v2/" + meta["name"], owner.read_token())
    require(execution["name"] == meta["name"] and execution["uid"] == meta["uid"]
            and execution["job"] == parent and not execution.get("deleteTime")
            and not execution.get("completionTime") and execution["generation"] == "1"
            and canonical(execution["template"]) == canonical(row["template"]["template"]))
    current()
    record(root, name + "-accepted", receipt)
    current()
    return receipt
