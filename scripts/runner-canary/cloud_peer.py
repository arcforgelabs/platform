"""Read-only identity proofs for a private pilot task. No forwarded headers."""
from http.client import HTTPSConnection
from ipaddress import ip_address, ip_network
import json
import re
import subprocess
import time

import jwt

from cloud_jobs import PARENT, requests
from cloud_transport import AUDIENCE
from install_service import require
from supervised_install import canonical

ISSUER = "https://accounts.google.com"


def _get(host, path, token=None):
    conn = HTTPSConnection(host, timeout=3)
    try:
        headers = {}
        if token is not None:
            require(re.fullmatch(r"[a-zA-Z0-9._~+/=-]{1,8192}", token))
            headers["Authorization"] = "Bearer " + token
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        require(response.status == 200)
        raw = response.read(65537)
        require(0 < len(raw) <= 65536)
        return json.loads(raw)
    finally:
        conn.close()


def google(token, subject, email):
    """Never select a key URL, algorithm or audience from token data."""
    require(type(token) is str and 0 < len(token) <= 16384 and re.fullmatch("[1-9][0-9]{9,24}", subject))
    header = jwt.get_unverified_header(token)
    require(set(header) <= {"alg", "kid", "typ"} and header["alg"] == "RS256"
            and header.get("typ", "JWT") == "JWT" and re.fullmatch("[a-f0-9]{40}", header["kid"]))
    keys = _get("www.googleapis.com", "/oauth2/v3/certs")["keys"]
    key, = [item for item in keys if item.get("kid") == header["kid"]]
    require(key["alg"] == "RS256" and key["kty"] == "RSA" and key["use"] == "sig")
    claims = jwt.decode(token, jwt.PyJWK.from_dict(key).key, algorithms=["RS256"],
                        issuer=ISSUER, audience=AUDIENCE, options={"strict_aud": True,
                        "require": ["iss", "aud", "iat", "exp", "sub", "email", "email_verified"]})
    require(claims["iss"] == ISSUER and claims["aud"] == AUDIENCE and claims["sub"] == subject
            and claims["email_verified"] is True and claims["email"] == email
            and type(claims["iat"]) is type(claims["exp"]) is int
            and claims["iat"] <= time.time() < claims["exp"] <= claims["iat"] + 3600)
    return claims["exp"]


def device(sock, peer):
    """The direct Tailscale TLS socket supplies both address and port."""
    require(sock.server_side and sock.version() == "TLSv1.3" and sock.getsockname()[1] == 9443)
    address, port = sock.getpeername()[:2]
    ip = ip_address(address)
    require(ip in ip_network("100.64.0.0/10") and 0 < port <= 65535)
    result = subprocess.run(["/usr/bin/tailscale", "whois", "--json", f"{ip}:{port}"],
                            timeout=2, check=True, env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    require(0 < len(result.stdout) <= 131072)
    node = json.loads(result.stdout)["Node"]
    require(node["StableID"] == peer["device"] and node["Tags"] == ["tag:writer-signers"]
            and str(ip) + "/32" in node["Addresses"]
            and node["Hostinfo"]["Hostname"] == peer["execution"])


def execution(peer, uid, pins, read_token, *, ended=False):
    """Match the exact execution from the trusted dispatcher's run receipt."""
    lane = peer["lane"]
    template = requests(pins)[lane][1]["template"]["template"]
    parent = PARENT + "/jobs/writer-" + lane
    require(re.fullmatch("writer-" + lane + "-[a-z0-9]{1,32}", peer["execution"])
            and template["serviceAccount"] == peer["identity"])
    name = parent + "/executions/" + peer["execution"]
    token = read_token()
    require(type(token) is str and token)
    row = _get("run.googleapis.com", "/v2/" + name, token)
    require(row["name"] == name and row["uid"] == uid and uid and row["job"] == parent
            and row["generation"] == row["observedGeneration"] == "1" and row["startTime"]
            and not row.get("deleteTime") and canonical(row["template"]) == canonical(template))
    for field in ("taskCount", "parallelism", "runningCount", "retriedCount", "failedCount",
                  "cancelledCount", "succeededCount"):
        expected = int(field in ("taskCount", "parallelism", "succeededCount" if ended else "runningCount"))
        require(type(row.get(field, 0)) is int and row.get(field, 0) == expected)
    require(bool(row.get("completionTime")) is ended)
    if ended:
        require(row.get("reconciling", False) is False and any(
            item.get("type") == "Completed" and item.get("state") == "CONDITION_SUCCEEDED"
            for item in row["conditions"]))
