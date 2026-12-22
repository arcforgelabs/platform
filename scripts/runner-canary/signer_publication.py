"""Private Cloud Run admission and publication. No dispatch entry point.

The verifier receives only independent admission terms. Only the publisher
receives the sealed provider bundle. The engine authenticates the exact SQL,
Staff, inspection, provider expiry and fence evidence before every write.
"""
from hashlib import sha256
from http.client import HTTPSConnection
import json
import re
import time

import cloud_task
from github_writer_dispatch import WORKFLOW_PATH
from hosted_admission import validated_record
from hosted_removal import publication_terms
from install_service import NODES, require
from job_delegation import PILOT, paths
from supervised_install import canonical, digest


def terms(dispatch, installed, receipt, record, approval, settings):
    if receipt["operation"] == "remove":
        require(settings is None)
        return publication_terms(dispatch, installed, receipt, record, approval)
    require(receipt["operation"] == "create" and record["expires_at"] <= receipt["end"])
    proof = record["staff_proof"].encode()
    require(sha256(proof).hexdigest() == approval)
    scope = json.loads(proof)
    require(scope["deploy"] == receipt["window"]["deploy"] == settings["deploy"]
            and scope["staff_entity_id"] == installed["entity"] == receipt["window"]["entity"]
            and scope["staff_entity_id"] == settings["staff_entity_id"]
            and type(scope["github_run_attempt"]) is int and scope["github_run_attempt"] == 1
            and scope["github_workflow"] == WORKFLOW_PATH
            and record["plan_receipt"]["source"] == scope["source"])
    bundle = {k: record[k] for k in ("runner_db", "writer_db", "plan_env", "read_env", "write_env",
                                     "plan_pointer", "expires_at")}
    require(digest(validated_record(dispatch, proof, record["plan_receipt"], settings, bundle)) == digest(record))
    return dict(operation="create", run=str(dispatch.run), source=dispatch.source, approval=receipt["approval"],
                plan_sha256=dispatch.inputs.plan_sha256, staff_sha256=approval, bundle_sha256=digest(record))


def execute(lane, node, pin, installed, dispatch, get, receipt, authenticate, reserve, record, channel,
            *, admission, confirm, bundle=None, settings=None):
    """confirm authenticates independent evidence for the two exact digests, never a workflow flag."""
    require(lane in ("verifier", "publisher") and type(node) is int and node in NODES)
    require(receipt["operation"] in ("create", "remove") and dispatch.inputs.grant == PILOT)
    require(dispatch.inputs.operation == receipt["operation"] and receipt["run"] == str(dispatch.run)
            and receipt["source"] == dispatch.source)
    require(set(admission) == {"operation", "run", "source", "approval", "plan_sha256", "staff_sha256", "bundle_sha256"}
            and all(admission[k] == receipt[k] for k in ("operation", "run", "source", "approval"))
            and admission["plan_sha256"] == dispatch.inputs.plan_sha256
            and all(re.fullmatch("[a-f0-9]{64}", admission[k]) for k in ("staff_sha256", "bundle_sha256")))
    if lane == "verifier":
        require(bundle is settings is None)
    else:
        require(type(bundle) is dict)
    bound, expected = digest(receipt), digest(admission)
    first, second = paths(receipt["run"], receipt["source"])
    used = False

    def consume(token, context):
        nonlocal used
        require(not used and digest(context) == bound)
        used = True

        def current():
            require(digest(context) == digest(receipt) == bound and digest(admission) == expected
                    and context["start"] <= time.time() < context["start"] + 45)
            if lane == "publisher":
                require(digest(terms(dispatch, installed, context, bundle, admission["staff_sha256"], settings)) == expected)

        def transfer(method, path, body=None):
            current()
            conn = HTTPSConnection("127.0.0.1", 1055, timeout=4)
            try:
                conn.set_tunnel(NODES[node], 8200)
                conn.connect()
                require(confirm(lane, bound, expected) is True)
                current()
                conn.request(method, "/v1/" + path, body,
                             {"Host": NODES[node] + ":8200", "Content-Type": "application/json", "X-Vault-Token": token})
                reply = conn.getresponse()
                require(reply.status == 200)
                raw = reply.read(65537)
                require(len(raw) <= 65536)
                result = json.loads(raw)
                require(not result.get("warnings") and not result.get("errors"))
                current()
                return result["data"]
            finally:
                conn.close()

        if lane == "publisher":
            observed = transfer("GET", first)
            meta = observed["metadata"]
            require(type(meta["version"]) is int and meta["version"] == 1 and meta["destroyed"] is False
                    and digest(observed["data"]) == expected)
        current()
        value = admission if lane == "verifier" else bundle
        payload = canonical({"options": {"cas": 0}, "data": value})
        require(digest(json.loads(payload)["data"]) == (expected if lane == "verifier" else admission["bundle_sha256"]))
        created = transfer("POST", first if lane == "verifier" else second, payload)
        require(type(created["version"]) is int and created["version"] == 1)
        return bound

    return cloud_task.execute(lane, node, pin, installed, dispatch, get, receipt, authenticate,
                              reserve, consume, record, channel)
