"""Synthetic metadata only. Use the approved runner-canary source as PYTHONPATH."""
import time
from uuid import UUID

import owner_inventory as probe
from owner_inventory import jobs, owner


def refused(call):
    try:
        call()
    except RuntimeError:
        return
    raise AssertionError("expected refusal")


def main():
    cluster, subject, store, entity = (str(UUID(int=i)) for i in range(1, 5))
    mounts = {"token/": {"type": "token"}, owner.AUTH_MOUNT + "/": {"type": "jwt"}}
    stores = {"sys/": {"type": "system"}}
    data = {
        "sys/auth": mounts,
        "sys/mounts": stores,
        owner.GITHUB + "/config": owner.expected_staff(dict(bound_issuer=owner.DISCOVERY,
            oidc_discovery_url=owner.DISCOVERY, jwt_supported_algs=["RS256"], jwt_validation_pubkeys=[])),
    }
    for path, text in owner.policies().items():
        data[path] = dict(name=path.split("/")[-1], policy=text, version=1, cas_required=False,
                          modified="2026-12-01T10:10:10+00:00", allow_slashes_in_identity_templates=False,
                          allow_wildcards_in_identity_templates=False)

    def fake(method, path, body):
        assert method == "GET" and body is None and "/data/" not in path and "token" not in path
        if path == "sys/health":
            return 200, dict(cluster_id=cluster, version=owner.QUALIFIED_VERSION, initialized=True,
                             sealed=False, standby=False, server_time_utc=time.time())
        return (200, {"data": data[path]}) if path in data else (404, {"errors": []})

    def inspect():
        return probe.inventory(fake, cluster=cluster, subject=subject,
                               expected_store=store if owner.KV in stores else None)

    assert inspect() == dict(staff="absent", requester_store="absent",
                              delegation_names="unused", authority="unproven")
    stores[owner.KV] = dict(uuid=store, type="kv", options={"version": "2"}, local=False)
    data[owner.KV + "config"] = dict(cas_required=True, delete_version_after="10m0s")
    assert inspect()["requester_store"] == "matched"
    data[owner.ENTITY] = {"id": entity}
    refused(inspect)
    del data[owner.ENTITY]
    for lane in jobs.LANES:
        data[probe._acl(lane)] = {}
        refused(inspect)
        del data[probe._acl(lane)]
    stores[jobs.STORE + "/"] = {}
    refused(inspect)
    del stores[jobs.STORE + "/"]
    data[owner.KV + "config"]["cas_required"] = False
    refused(inspect)

    def caps(method, path, body):
        assert (method, path) == ("POST", "sys/capabilities-self") and set(body) == {"paths"}
        return 200, {"data": {p: [permission] for p in body["paths"]}}

    permission = "read"
    assert probe.capability_sample(caps)["authority"] == "unproven"
    for permission in ("root", "deny", "update"):
        refused(lambda: probe.capability_sample(caps))
    print("Synthetic checks passed. No live identity or authorization verified.")


if __name__ == "__main__":
    main()
