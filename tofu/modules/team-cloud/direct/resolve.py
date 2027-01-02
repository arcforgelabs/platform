"""Join fresh, authorized readbacks. This is a consistency check, never a grant."""

import argparse
import ipaddress
import json
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit
from uuid import UUID


def require(condition):
    if not condition:
        raise ValueError("Missing, stale or inconsistent evidence")


def select(picker, account=None, agent=None, link=None):
    if link:
        require(not account and not agent)
        url = urlsplit(link)
        require((url.scheme, url.netloc, url.path, url.fragment) ==
                ("https", "platform.arcforge.au", "/customize", ""))
        query = parse_qs(url.query, strict_parsing=True, keep_blank_values=True)
        require(set(query) <= {"account", "agent", "section"})
        account, = query["account"]
        agent, = query["agent"]
    require(account and agent and picker["accountId"] == account)
    require(re.fullmatch(r"c[0-9a-hjkmnp-tv-z]{5}", account))
    require(picker["customize"] is True and not picker.get("denied") and not picker.get("unavailable"))
    require(time.time() * 1000 < picker["expiresAt"])
    # A link carries the Console agent ID. Never interpret a label as an ID.
    field = "agentId" if link else "label"
    matches = [a for a in picker["agents"] if a[field] == agent]
    if len(matches) != 1:
        raise ValueError("Use a unique Console Customize link")
    row = matches[0]
    require(row.get("canInspect", row.get("canOpen")) is True)
    return row


def resolve(data, **selector):
    now = time.time()
    require(0 <= now - data["readAt"] <= 60)
    row = select(data["picker"], **selector)
    box, generation = row["computerId"], row["generation"]
    require(re.fullmatch(r"[bc][0-9a-hjkmnp-tv-z]{5}", box))
    require(type(generation) is int and 1 <= generation <= 99)
    host = f"prod-gw-{box}-{generation:02}"
    inv = data["gateways"][box]
    require(inv["account"] == data["picker"]["accountId"])
    require(inv["host"] == host and inv["linode_id"] is None)
    require(inv["support_open"] is True and inv["ssh_group_support"] is False)
    until = datetime.strptime(inv["support_expiry"], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    require(until.timestamp() > now)
    ip, = inv["public_ips"]
    require(str(ipaddress.IPv4Address(ip)) == ip)
    for key in ("server_id", "tunnel_id"):
        require(str(UUID(inv[key])) == inv[key])
    owner, server, tunnel = data["ownership"], data["vultr"], data["tunnel"]
    require(owner["owner"] == "arcforgelabs" and owner["active"] is True)
    require(owner["account"] == inv["account"] and owner["box"] == box)
    require(owner["gatewayId"] == row["gatewayId"] and owner["generation"] == generation)
    require(owner["server_id"] == server["id"] == inv["server_id"])
    require(server["status"] == "active" and server["power_status"] == "running")
    require(server["label"] == host and server["main_ip"] == ip)
    require(tunnel["id"] == inv["tunnel_id"] and tunnel["status"] == "healthy")
    recovery = data["recovery"]
    require(recovery["server_id"] == server["id"] and recovery["host"] == host)
    require(recovery["admin"] is True and recovery["independent"] is True)
    require(re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", owner["hostKey"]))
    require(recovery["hostKey"] == owner["hostKey"])
    target = dict(host=host, ip=ip, tunnel_id=tunnel["id"], server_id=server["id"])
    # An explicit empty read permits preparation only. Never infer absence from a failed read.
    if data["access"] != []:
        current, = data["access"]
        require(current["hostname"] == host and current["ip"]["ipv4"]["ip_addr"] == ip)
        require(current["tags"]["instance"] == server["id"])
        require(data["route"]["network"] == ip + "/32" and data["route"]["tunnel_id"] == tunnel["id"])
    else:
        require(data["route"] is None)
    return dict(account=inv["account"], agent=row["agentId"], box=box,
                target=target, hostKey=owner["hostKey"], expiry=inv["support_expiry"],
                targetPresent=bool(data["access"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account")
    parser.add_argument("--agent")
    parser.add_argument("--link")
    args = parser.parse_args()
    try:
        print(json.dumps(resolve(json.load(sys.stdin), **vars(args)), sort_keys=True))
    except (KeyError, TypeError, ValueError, OverflowError):
        sys.exit("Stop. Check the exact account and agent, unique Customize link and fresh independent evidence.")
