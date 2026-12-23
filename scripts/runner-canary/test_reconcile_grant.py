"""Synthetic packets only, no network or OpenBao sessions."""
import json
import time
from uuid import UUID

from reconcile_grant import reconcile, _expectations, owner, jobs, control
from test_owner_inventory import refused


def shape(path, spec):
    if path.startswith(jobs.ACL):
        return dict(name=path.split("/")[-1], policy=spec["policy"], version=1,
                    allow_slashes_in_identity_templates=False, allow_wildcards_in_identity_templates=False,
                    cas_required=False, modified="2026-12-01T10:10:10+00:00")
    return dict(allowed_redirect_uris=None, callback_mode="client", claim_mappings=None,
                groups_claim="", max_age=0, oauth2_metadata=None, oidc_disable_confirmation=False,
                oidc_scopes=None, token_bound_cidrs=[], token_num_uses=0, token_period=0,
                token_max_ttl=0, token_policies_template_claims=False, token_strictly_bind_ip=False,
                user_claim_json_pointer=False, verbose_oidc_logging=False) | spec


def sample():
    now = int(time.time())
    cluster, subject, store, entity, delegated, group = (str(UUID(int=i)) for i in range(1, 7))
    keys = {lane: "fixture-" + lane for lane in jobs.SERVICES}
    plan = dict(cluster=cluster, subject=subject, store=store, entity=entity, keys=keys, source="1"*40,
                deploy=1, start=now-60, end=now+60, inventory="2"*64)
    approval = jobs.digest(plan)
    accessors = {k: "auth_jwt_123" + str(i) for i, k in enumerate(jobs.LANES)}
    installed = dict(accessors=accessors, store=delegated)
    texts = jobs.rules(accessors) | {jobs.ACL + jobs.REQUESTER_POLICY: owner.policies()[jobs.ACL + jobs.REQUESTER_POLICY]}
    proof = jobs.digest([jobs.PREFIX + approval, accessors, texts, keys])
    receipt = dict(installed, approval=approval, proof=proof)
    controls = dict(installation=dict(receipt, keys=keys, cluster=cluster, subject=subject, entity=entity),
                    address="100.64.0.9", restore_address="100.64.0.10", source=plan["source"],
                    start=plan["start"], end=plan["end"], deploy=1)
    journal = {"delegate-reserved": {"approval": approval}, "delegate-installed": receipt,
               "control-reserved": {"approval": jobs.digest(controls)}, "control-ready": {"approval": jobs.digest(controls)}}
    mounts = {owner.AUTH_MOUNT + "/": {"type": "jwt"}}
    data = {
        "sys/auth": mounts,
        "sys/mounts": {owner.KV: dict(uuid=store, type="kv", options={"version": "2"}, local=False),
                       jobs.STORE + "/": dict(uuid=delegated, type="kv", options={"version": "2"}, local=False,
                                             description=jobs.PREFIX + approval)},
        owner.KV + "config": dict(cas_required=True, delete_version_after="10m0s"),
        jobs.STORE + "/config": dict(cas_required=True, delete_version_after="1m30s", max_versions=1),
        owner.GITHUB + "/config": owner.expected_staff(dict(bound_issuer=owner.DISCOVERY,
            oidc_discovery_url=owner.DISCOVERY, jwt_supported_algs=["RS256"], jwt_validation_pubkeys=[])),
        "sys/" + owner.STAFF: dict(type="oidc", local=False, accessor="staff"),
        owner.STAFF + "/config": owner.expected_staff(dict(oidc_client_id=owner.CLIENT,
            bound_issuer=owner.STAFF_ISSUER, oidc_discovery_url=owner.STAFF_ISSUER,
            jwt_supported_algs=["ES256"], jwt_validation_pubkeys=[])),
        owner.ENTITY: dict(id=entity, policies=[], disabled=False, inherited_group_ids=[],
            merged_entity_ids=[], group_ids=[group], direct_group_ids=[group],
            aliases=[dict(mount_accessor="staff", name=subject, canonical_id=entity)]),
        owner.GROUP: dict(id=group, type="internal", member_entity_ids=[entity], policies=[],
                          member_group_ids=[], parent_group_ids=[], alias=None),
        owner.ROLE: shape(owner.ROLE, owner.staff_role(subject) | dict(bound_claims_type="string",
            clock_skew_leeway=0, expiration_leeway=0, not_before_leeway=0, token_ttl=300,
            token_max_ttl=300, token_explicit_max_ttl=300)),
    }
    for lane in jobs.LANES:
        mount = jobs.mount(lane)
        row = dict(type="jwt", local=False, accessor=accessors[lane], description=jobs.PREFIX + approval)
        mounts[mount[5:] + "/"] = data["sys/" + mount] = row
        data[mount + "/config"] = jobs.expected_staff(dict(oidc_discovery_url="", jwt_validation_pubkeys=[])
                                                       | jobs.config(lane, keys))
    for path, text in owner.policies().items():
        data[path] = shape(path, {"policy": text})
    writes = []
    for i, (path, spec) in enumerate(_expectations(plan, approval, installed, controls, journal).items()):
        data[path] = shape(path, spec)
        writes.append(dict(path=path, reservation=approval if i < 11 else jobs.digest(controls),
                           before=[404, {"errors": []}], ack=[204, None], verified=jobs.digest(data[path]),
                           audit=jobs.digest(i)))
    observations = {p: [200, {"data": v}] for p, v in data.items()}
    mounts[owner.STAFF[5:] + "/"] = data["sys/" + owner.STAFF]
    observations[jobs.ACL + jobs.PREFIX + "requester"] = [404, {"errors": []}]
    observations["sys/health"] = [200, dict(cluster_id=cluster, version=owner.QUALIFIED_VERSION, initialized=True,
                                           sealed=False, standby=False, server_time_utc=now)]
    return json.loads(jobs.canonical(dict(nonce="3"*64, observed=now, plan=plan, approval=approval,
                           installed=installed, controls=controls, journal=journal, observations=observations,
                           writes=writes, staff_accessor="staff")))


def main():
    def check(packet):
        return reconcile(packet, independent_pin=jobs.digest(packet), nonce="3"*64, now=int(time.time()))

    packet = sample()
    result = check(packet)
    assert len(result["review_only"]) == 15 and not result["automatic_action"]
    assert not set(result["review_only"]).intersection({owner.ROLE, *owner.policies()})
    packet["writes"][0]["before"] = [200, {}]
    refused(lambda: check(packet))
    packet = sample()
    packet["observations"][owner.ENTITY][1]["data"]["disabled"] = True
    refused(lambda: check(packet))
    packet = sample()
    packet["observations"][control.ROLE + "-restore"][1]["data"]["token_num_uses"] = 3
    refused(lambda: check(packet))
    packet = sample()
    del packet["journal"]["control-ready"]
    packet["writes"][-1]["ack"] = None
    assert check(packet)["uncertain"] == [control.ROLE + "-restore"]
    packet = sample()
    packet["controls"] = None
    packet["journal"] = {"delegate-reserved": packet["journal"]["delegate-reserved"]}
    for write in packet["writes"][7:]:
        packet["observations"][write["path"]] = [404, {"errors": []}]
    packet["writes"] = packet["writes"][:7]
    result = check(packet)
    assert len(result["review_only"]) == 7 and len(result["untouched"]) == 4
    packet["nonce"] = "4"*64
    refused(lambda: check(packet))
    print("Synthetic grant reconciliation passed. No live evidence or authority.")


if __name__ == "__main__":
    main()
