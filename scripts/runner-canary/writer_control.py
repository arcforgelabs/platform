"""Held, direct Staff control of the single delegated GitHub read policy.

Requires external authenticated plan, serialization, independent cutoff and audit.
Never issue a credential here. No production command or emergency access.
"""
from ipaddress import IPv4Address
import json
import re
import secrets
from urllib.parse import parse_qs, urlsplit
import time

from enroll import TAILNET, STAFF_ISSUER
from install_service import NODES, api, record, require
from job_delegation import STORE, LANES, mount, PREFIX, inspect, rules
from pilot_owner import CLIENT, STAFF, absent, active, confirm_staff, post, read, staff_role
from supervised_install import ACL, digest, verify

NAME = PREFIX + "control"
ROLE = STAFF + "/role/" + NAME
ACTIONS = ("stop", "restore")
TARGET = ACL + PREFIX + "github"


def policy(accessors, action):
    require(action in ACTIONS)
    text = rules(accessors)[TARGET]
    require("*" not in text and "+" not in text)
    base = 'path "auth/token/revoke-self" { capabilities = ["update"] }\n'
    if action == "stop":
        return base + 'path "' + TARGET + '" { capabilities = ["delete"] }\n'
    return (base +
            'path "' + TARGET + '" { capabilities = ["update"]\n'
            ' required_parameters = ["cas", "policy"]\n'
            ' allowed_parameters = { "cas" = [0], "policy" = [' + json.dumps(text) + '] }\n}\n')


def role(subject, address, action):
    require(action in ACTIONS)
    require(IPv4Address(address) in TAILNET and str(IPv4Address(address)) == address)
    return staff_role(subject) | dict(token_policies=[NAME + "-" + action], token_ttl=60, token_max_ttl=60,
        token_explicit_max_ttl=60, token_bound_cidrs=[address + "/32"], token_num_uses=2)


def install(plan, approved, journal, request):
    """Inside the same attended owner window, before handing back the admin."""
    require(set(plan) == {"installation", "address", "restore_address", "start", "end", "deploy", "source"}
            and approved == digest(plan) and type(plan["deploy"]) is int and plan["deploy"] > 0
            and len(plan["source"]) == 40 and all(c in "0123456789abcdef" for c in plan["source"]))
    require(plan["address"] != plan["restore_address"])
    addresses = {"stop":plan["address"], "restore":plan["restore_address"]}
    saved = plan["installation"]
    logins = {k:role(saved["subject"], addresses[k], k) for k in ACTIONS}
    policies = {k:policy(saved["accessors"], k) for k in ACTIONS}

    def check():
        active(request, saved["cluster"])
        receipt = json.loads((journal / "delegate-installed").read_bytes())
        require(receipt == {k:saved[k] for k in ("approval","proof","accessors","store")})
        require(read(request, "sys/mounts")[STORE+"/"]["uuid"] == saved["store"])
        for lane in LANES:
            require(read(request, "sys/"+mount(lane))["accessor"] == saved["accessors"][lane])
        confirm_staff(request, saved["subject"], saved["entity"], True)
        require(inspect(request, saved["keys"], PREFIX + saved["approval"], saved["accessors"]) == saved["proof"])
        require(digest(plan) == approved and type(plan["start"]) is int and type(plan["end"]) is int
                and plan["start"] <= time.time() < plan["end"] <= plan["start"] + 300)

    check()
    for action in ACTIONS:
        absent(request, ACL + NAME + "-" + action)
        absent(request, ROLE + "-" + action)
    record(journal, "control-reserved", {"approval": approved})
    for action in ACTIONS:
        name = NAME + "-" + action
        path = ROLE + "-" + action
        acl = {"policy": policies[action], "cas": 0}
        login = logins[action]
        check()
        post(request, ACL + name, acl)
        verify(ACL + name, acl, read(request, ACL + name))
        absent(request, path)
        check()
        post(request, path, login)
        verify(path, login | dict(bound_claims_type="string", clock_skew_leeway=0, expiration_leeway=0,
               not_before_leeway=0, token_bound_cidrs=[addresses[action]]), read(request, path))
        verify(ACL + name, acl, read(request, ACL + name))
    check()
    for action in ACTIONS:
        login = logins[action]
        verify(ROLE+"-"+action, login | dict(bound_claims_type="string", clock_skew_leeway=0,
               expiration_leeway=0, not_before_leeway=0, token_bound_cidrs=[addresses[action]]),
               read(request, ROLE+"-"+action))
        verify(ACL+NAME+"-"+action, {"policy":policy(saved["accessors"],action)},
               read(request, ACL+NAME+"-"+action))
    check()
    record(journal, "control-ready", {"approval": approved})


def change(request, event, journal, approval, observer, attest):
    """Use one fresh, independently authenticated control login per action.
    Caller holds the lock, verifies the event and drains existing grants before restore.
    """
    try:
        validate_event(event, approval)
        action, accessors = event["action"], event["accessors"]
        active(observer, event["cluster"])
        expected = {"policy": rules(accessors)[TARGET], "cas": 0}
        if action == "stop":
            verify(TARGET, expected, read(observer, TARGET))
        else:
            absent(observer, TARGET)
        record(journal, "reserved", {"approval": approval})
        require(attest(event) == event["evidence"])
        validate_event(event, approval)
        if action == "stop":
            require(request("DELETE", TARGET, None) == (204, None))
            absent(observer, TARGET)
        else:
            post(request, TARGET, expected)
            verify(TARGET, expected, read(observer, TARGET))
        record(journal, "changed", {"approval": approval})
    finally:
        post(request, "auth/token/revoke-self", {})
    record(journal, "signed-out", {"approval": approval})


def validate_event(event, approved):
    require(set(event) == {"action", "accessors", "cluster", "entity", "deploy", "source", "start", "end",
                           "nonce", "evidence", "node", "installation", "paused_at"} and digest(event) == approved
            and event["action"] in ACTIONS and type(event["node"]) is int and event["node"] in NODES
            and type(event["deploy"]) is int and event["deploy"] > 0
            and type(event["start"]) is int and type(event["end"]) is int
            and event["start"] <= time.time() < event["end"] <= event["start"] + 180
            and re.fullmatch("[0-9a-f]{40}", event["source"])
            and type(event["paused_at"]) is int
            and (event["action"] == "stop" or 0 < event["paused_at"] <= event["start"] - 490)
            and all(re.fullmatch("[0-9a-f]{64}", event[k]) and int(event[k],16) for k in ("nonce","evidence","installation")))
    from uuid import UUID
    require(event["entity"] != event["cluster"] and all(str(UUID(event[k])) == event[k]
            and UUID(event[k]).int for k in ("entity", "cluster")))
    rules(event["accessors"])


def attended(event, approved, journal, observer, display, attest):
    """Caller authenticates approval and evidence, pins installed identity, owns the lock and private display."""
    validate_event(event, approved)
    node = event["node"]
    action = event["action"]
    nonce = secrets.token_hex(32)
    redirect = f"https://{NODES[node]}:8200/v1/{STAFF}/oidc/callback"
    name = NAME + "-" + action
    active(observer, event["cluster"])
    require(attest(event) == event["evidence"])
    record(journal, "started-" + event["nonce"], {"approval": approved})
    code, result = api(node, "POST", STAFF+"/oidc/auth_url", None,
                       dict(role=name, client_nonce=nonce, redirect_uri=redirect))
    require(code == 200)
    data = result["data"]
    url = data["auth_url"]
    require(0 < len(url) <= 4096 and url.isascii() and url.isprintable())
    link = urlsplit(url)
    query = parse_qs(link.query, max_num_fields=32, keep_blank_values=True)
    require(link.scheme + "://" + link.netloc + link.path == STAFF_ISSUER + "/protocol/openid-connect/auth"
            and not link.fragment and query.get("client_id") == [CLIENT]
            and query.get("state") == [data["state"]] and data["state"]
            and query.get("max_age") == ["1"] and query.get("redirect_uri") == [redirect]
            and query.get("response_type") == ["code"])
    interval = int(data["poll_interval"])
    require(1 <= interval <= 15)
    validate_event(event, approved)
    display(action, approved, url)
    while True:
        time.sleep(interval)
        validate_event(event, approved)
        if action == "restore":
            require(attest(event) == event["evidence"])
            validate_event(event, approved)
        code, result = api(node, "POST", STAFF+"/oidc/poll", None, dict(state=data["state"],client_nonce=nonce))
        if code == 400 and result.get("errors") in (["authorization_pending"], ["slow_down"]):
            if result["errors"] == ["slow_down"]:
                interval += 5
            continue
        require(code == 200)
        auth = result["auth"]
        token = auth["client_token"]
        require(isinstance(token,str) and token)
        if not (auth.get("entity_id") == event["entity"] and auth.get("policies") == [name]
                and auth.get("token_policies") == [name] and not auth.get("identity_policies")
                and type(auth.get("lease_duration")) is int and 0 < auth["lease_duration"] <= 60
                and auth.get("token_type") == "service" and not result.get("warnings")):
            require(api(node,"POST","auth/token/revoke-self",token,{}) == (204,None))
            raise RuntimeError("Unexpected control login")
        change(lambda method,path,body: api(node,method,path,token,body),event,journal,approved,observer,attest)
        return
