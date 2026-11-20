"""Private substep of the root-owned c235hc observation; no CLI target."""
import http.client
import json
import re
import sys


HOST = "prod-gw-c235hc-01"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def unique_server(page):
    rows = page["bare_metals"]
    meta = page["meta"]
    if (not isinstance(rows, list) or type(meta["total"]) is not int
            or len(rows) != meta["total"] or meta["links"]["next"] != ""):
        raise ValueError("incomplete inventory")
    matches = [row for row in rows if row["label"] == HOST]
    if len(matches) != 1 or not UUID.fullmatch(matches[0]["id"]):
        raise ValueError("no unique binding")
    return matches[0]["id"]


def observe(profile):
    keys = [line.rstrip("\n").partition("=")[2] for line in profile
            if line.startswith("TF_VAR_vultr_api_key=")]
    if len(keys) != 1 or not keys[0]:
        raise ValueError("no unique customer plan read credential")
    conn = http.client.HTTPSConnection("api.vultr.com", timeout=20)
    try:
        conn.request("GET", "/v2/bare-metals?per_page=500",
                     headers={"Authorization": "Bearer " + keys[0]})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("provider read refused")
        limit = 4 * 1024 * 1024
        payload = response.read(limit + 1)
        if len(payload) > limit:
            raise ValueError("inventory too large")
        return unique_server(json.loads(payload))
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        if len(sys.argv) != 1:
            raise ValueError("no arguments accepted")
        print(observe(sys.stdin))
    except (ValueError, TypeError, KeyError, OSError, http.client.HTTPException):
        sys.exit("c235hc provider binding unavailable")
