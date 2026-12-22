"""Private readback and cleanup workers. No CLI, bearer export or generic proxy."""
from http.client import HTTPSConnection
import json
import time

import cloud_task
import job_delegation as jobs
import kms_exchange
from install_service import NODES, require
from pilot_owner import active
from supervised_install import digest


def _reader(lane, node, installed, receipt, token):
    require(type(node) is int and node in NODES and lane in ("inspector", "cleanup"))
    require(type(token) is str and token.isascii() and token.isprintable() and token.strip() == token and token)
    fingerprint = digest(receipt)
    start = receipt["start"]
    if lane == "cleanup":
        allowed = {p.replace("/data/", "/metadata/") for p in jobs.paths(receipt["run"], receipt["source"])}
    else:
        allowed = {*jobs.rules(installed["accessors"]), jobs.ACL + jobs.REQUESTER_POLICY, jobs.STORE + "/config"}
        for service in jobs.LANES:
            allowed.update(jobs.mount(service) + suffix for suffix in ("/config", "/role/job"))
    sent = set()

    def request(method, path, body):
        def check():
            now = time.time()
            require(digest(receipt) == fingerprint and body is None and start <= now < start + jobs.TTL[lane])
            if method == "DELETE":
                require(max(receipt["end"], start + 300) + 10 <= now < start + 460)

        check()
        if method == "GET" and path == "sys/health":
            result = kms_exchange.api(node, method, path, None)
            check()
            return result
        require(path in allowed)
        if method != "GET":
            require(method == "DELETE" and lane == "cleanup" and path not in sent)
            sent.add(path)
        conn = HTTPSConnection("127.0.0.1", 1055, timeout=4)
        try:
            conn.set_tunnel(NODES[node], 8200)
            conn.connect()
            check()
            conn.request(method, "/v1/" + path, headers={"Host": NODES[node] + ":8200", "X-Vault-Token": token})
            reply = conn.getresponse()
            if method == "DELETE":
                require(reply.status == 204)
                check()
                return 204, None
            require(reply.status == 200 or (lane == "cleanup" and reply.status == 404))
            raw = reply.read(65537)
            require(len(raw) <= 65536)
            data = json.loads(raw)
            check()
            return reply.status, data
        finally:
            conn.close()

    return request


def execute(lane, node, pin, installed, dispatch, get, receipt, authenticate, reserve,
            record, retired, *, journal=None, ready=None, evidence=None):
    """Only the authenticated task may deliver the batch token locally."""
    require(lane in ("cleanup", "inspector"))
    if lane == "cleanup":
        require(journal is not None and callable(ready) and callable(evidence))
    else:
        require(journal is ready is evidence is None)
    sealed = digest(installed)

    def consume(token, context):
        require(digest(installed) == sealed and context["proof"] == installed["proof"]
                and context["cluster"] == installed["cluster"] and context["store"] == installed["store"])
        request = _reader(lane, node, installed, context, token)
        if lane == "cleanup":
            jobs.supervise(context, journal, request, ready, evidence)
            return digest(context)
        active(request, context["cluster"])
        proof = jobs.inspect(request, installed["keys"], jobs.PREFIX + installed["approval"], installed["accessors"])
        require(digest(installed) == sealed and proof == context["proof"])
        return digest([context, proof])

    return cloud_task.execute(lane, node, pin, installed, dispatch, get, receipt, authenticate,
                              reserve, consume, record, retired)
