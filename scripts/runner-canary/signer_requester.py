"""One native Staff request through the private signer network. No CLI."""
from http.client import HTTPSConnection
import json
import runpy
import secrets
import time

import cloud_task
from github_writer_dispatch import hosted_create_request
import hosted_removal
from install_service import NODES, require
from job_delegation import PILOT
from staff_approval import NATIVE
from supervised_install import canonical, digest


def execute(node, pin, installed, dispatch, get, receipt, authenticate, reserve, record, retired,
            *, inputs, authorize, retain):
    """The independent Staff client handles its own login. It gets only terms and accessor."""
    require(type(node) is int and node in NODES)
    require(receipt["operation"] == dispatch.inputs.operation in ("create", "remove")
            and dispatch.inputs.grant == PILOT and receipt["window"]["entity"] == installed["entity"])
    native = runpy.run_path(str(NATIVE))
    nonce = secrets.token_hex(32)
    entity = installed["entity"]
    bound = digest(receipt)
    prefix = "runner-canary/data/jobs/" + PILOT

    def proposal():
        require(get("commits/main")["sha"] == dispatch.source)
        if receipt["operation"] == "create":
            require(set(inputs) == {"manifest", "plan_receipt", "plan_path", "checkout"})
            terms = hosted_create_request(dispatch, get, **inputs, entity=entity, nonce=nonce)
            require(terms["deploy"] == receipt["window"]["deploy"])
            return terms
        require(set(inputs) == {"created", "observed", "journal", "state", "plan", "saved", "inspect_saved", "expires"})
        removal = hosted_removal.request(dispatch, get, installed=installed, **inputs)
        data = dict(operation="runner-canary-remove", removal=removal, staff_entity_id=entity,
                    deploy=receipt["window"]["deploy"], expires_at=removal["expires"])
        return dict(data, request_sha256=digest(dict(data, nonce=nonce)))

    def consume(token, context):
        require(digest(context) == bound)
        terms = proposal()
        original = digest(terms)
        require(terms["expires_at"] <= context["end"])
        path = prefix + "/" + terms["request_sha256"]
        metadata = path.replace("/data/", "/metadata/")
        sequence = [("POST", path), ("GET", path), ("POST", "sys/control-group/request"),
                    ("POST", "sys/control-group/request"), ("POST", "sys/wrapping/unwrap")]
        wrap = {}
        deleted = False

        def current():
            require(digest(receipt) == digest(context) == bound and digest(terms) == original
                    and context["start"] <= time.time() < min(terms["expires_at"], context["start"] + 45))

        def api(method, target, bearer, body=None):
            nonlocal deleted
            require(not deleted)
            cleanup = (method, target) == ("DELETE", metadata)
            if cleanup:
                require(bearer == token and body is None)
                deleted = True
            else:
                current()
                require(sequence and sequence.pop(0) == (method, target))
                if target == path:
                    require(bearer == token and (body is None if method == "GET" else
                            canonical(body) == canonical(dict(options=dict(cas=0), data=terms))))
                elif target == "sys/control-group/request":
                    require(bearer == token and body == {"accessor": wrap["accessor"]})
                else:
                    require(bearer == wrap["token"] != token and body == {})
            conn = HTTPSConnection("127.0.0.1", 1055, timeout=4)
            try:
                conn.set_tunnel(NODES[node], 8200)
                conn.connect()
                if not cleanup:
                    current()
                conn.request(method, "/v1/" + target, None if body is None else native["encode"](body),
                             {"Host": NODES[node] + ":8200", "Content-Type": "application/json", "X-Vault-Token": bearer})
                reply = conn.getresponse()
                if cleanup:
                    require(reply.status == 204)
                    return {}
                require(reply.status == 200)
                raw = reply.read(32769)
                require(len(raw) <= 32768)
                result = json.loads(raw, object_pairs_hook=native["exact_json"])
                require(not result.get("warnings") and not result.get("errors"))
                if method == "GET":
                    wrap.update(result["wrap_info"])
                if target == path and method == "POST":
                    require(type(result["data"]["version"]) is int and result["data"]["version"] == 1)
                return result
            finally:
                conn.close()

        def approve(request, accessor):
            current()
            require(digest(request) == original == digest(proposal()) and accessor == wrap["accessor"])
            current()
            require(authorize(bound, request, accessor) is True)
            current()

        proof = native["wait_for_approval"](api, token, entity, terms, approve, path_prefix=prefix)
        current()
        require(deleted and not sequence and digest(proof) == original == digest(proposal()))
        current()
        require(retain(bound, native["encode"](proof)) is True)
        current()
        return bound

    return cloud_task.execute("requester", node, pin, installed, dispatch, get, receipt, authenticate,
                              reserve, consume, record, retired)
