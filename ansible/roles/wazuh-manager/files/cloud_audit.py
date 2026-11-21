#!/usr/bin/env python3
"""Cloud audit poller for wazuh-1 (platform#185, step 6).

Every 2 minutes (cloud-audit.timer) it reads new audit records from Linode
(events, sign-ins and open support tickets),
Cloudflare and Tailscale and writes one JSON line per record to
/var/log/cloud-audit/<source>.json. The Wazuh manager reads those files
(log_format json) and the rules in files/rules/arcforge_cloud_audit.xml
turn them into alerts. Python standard library only.

Credentials come from systemd (LoadCredential, root 0600 files in
/etc/cloud-audit/), one per source, read-only scopes only:
  linode.env      LINODE_TOKEN (account:read_only, events:read_only)
                  LINODE_BREAKGLASS_PREFIX (default "breakglass-")
  cloudflare.env  CLOUDFLARE_TOKEN (account audit logs read), CLOUDFLARE_ACCOUNT_ID,
                  CLOUDFLARE_TOFU_ACTOR_IDS (comma list: tokens allowed to change DNS),
                  CLOUDFLARE_RETIRED_TOKEN_IDS (comma list of id@YYYY-MM-DD)
  tailscale.env   TAILSCALE_CLIENT_ID, TAILSCALE_CLIENT_SECRET (logs:configuration:read),
                  TAILSCALE_KNOWN_TOKEN_CLIENTS (comma list: OAuth clients that may mint
                  access tokens without an alert; this poller's own client is always one)
A source without its file is skipped. A secret is never logged: only record
fields go out, and record values that may hold secrets (old and new values)
are dropped.

Each source keeps a cursor in /var/lib/cloud-audit/<source>.cursor and writes
a heartbeat cloud_audit_last_success_timestamp{source} for Alloy.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

STATE = os.environ.get("CLOUD_AUDIT_STATE", "/var/lib/cloud-audit")
LOGS = os.environ.get("CLOUD_AUDIT_LOGS", "/var/log/cloud-audit")
TEXTFILE = os.environ.get("CLOUD_AUDIT_TEXTFILE", "/var/lib/arcforge/metrics")
# systemd LoadCredential=cloud-audit:/etc/cloud-audit loads each file of the
# directory as the credential "cloud-audit_<file>".
CREDS = os.environ.get("CREDENTIALS_DIRECTORY", "/etc/cloud-audit")
CRED_PREFIX = "cloud-audit_" if "CREDENTIALS_DIRECTORY" in os.environ else ""
TIMEOUT = 30
# A first run reads this far back, so a new box does not flood Wazuh.
FIRST_LOOKBACK = dt.timedelta(hours=1)
NEW_IP_WINDOW = dt.timedelta(days=30)


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s):
    s = s.replace("Z", "+00:00")
    t = dt.datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def load_env(name):
    path = os.path.join(CREDS, CRED_PREFIX + name)
    if not os.path.isfile(path):
        return None
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip("'\"")
    return env


def http(method, url, headers=None, data=None):
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=data)
    req.add_header("User-Agent", "arcforge-cloud-audit/1")
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, value):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(tmp, path)


def emit(source, records):
    path = os.path.join(LOGS, source + ".json")
    with open(path, "a", encoding="utf-8") as f:
        for r in records:
            r = {k: v for k, v in r.items() if v not in (None, "")}
            r["source"] = source
            f.write(json.dumps({"cloud_audit": r}, sort_keys=True) + "\n")


def heartbeat(source):
    if not os.path.isdir(TEXTFILE):
        return
    path = os.path.join(TEXTFILE, f"cloud_audit_{source}.prom")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(f'cloud_audit_last_success_timestamp{{source="{source}"}} {int(time.time())}\n')
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


# --- Linode -----------------------------------------------------------------

def poll_linode(env):
    headers = {"Authorization": "Bearer " + env["LINODE_TOKEN"]}
    prefix = env.get("LINODE_BREAKGLASS_PREFIX", "breakglass-")
    cur_path = os.path.join(STATE, "linode.cursor")
    cur = read_json(cur_path, {})
    since = cur.get("events_since") or iso(utcnow() - FIRST_LOOKBACK)
    seen_events = set(cur.get("event_ids", []))

    out = []
    filt = json.dumps({"created": {"+gte": since.rstrip("Z")}, "+order_by": "created", "+order": "asc"})
    page, newest = 1, since
    while True:
        r = http("GET", f"https://api.linode.com/v4/account/events?page={page}&page_size=100",
                 {**headers, "X-Filter": filt})
        for e in r.get("data", []):
            if e["id"] in seen_events:
                continue
            seen_events.add(e["id"])
            created = e.get("created", "") + ("Z" if e.get("created") and not e["created"].endswith("Z") else "")
            newest = max(newest, created)
            ent = e.get("entity") or {}
            out.append({
                "kind": "event", "id": str(e["id"]), "time": created, "action": e.get("action"),
                "actor": e.get("username"), "status": e.get("status"),
                "target_type": ent.get("type"), "target": ent.get("label"),
                "message": (e.get("message") or "")[:300],
                "breakglass": "yes" if (e.get("username") or "").startswith(prefix) else None,
            })
        if page >= r.get("pages", 1):
            break
        page += 1

    # Sign-ins: new ones since the last id, with a 30-day memory of addresses.
    ips = cur.get("ips", {})  # ip -> last seen ISO time
    last_login = cur.get("login_id", 0)
    first_run = "login_id" not in cur
    r = http("GET", "https://api.linode.com/v4/account/logins?page_size=100",
             {**headers, "X-Filter": json.dumps({"+order_by": "datetime", "+order": "desc"})})
    logins = sorted(r.get("data", []), key=lambda x: x["id"])
    for lg in logins:
        when = lg.get("datetime", "") + ("Z" if lg.get("datetime") and not lg["datetime"].endswith("Z") else "")
        ip = lg.get("ip")
        new_ip = ip not in ips
        if lg["id"] > last_login and not first_run:
            out.append({
                "kind": "login", "id": str(lg["id"]), "time": when, "action": "login",
                "actor": lg.get("username"), "ip": ip, "status": lg.get("status"),
                "restricted": "yes" if lg.get("restricted") else "no",
                "breakglass": "yes" if (lg.get("username") or "").startswith(prefix) else None,
                "first_seen_ip": "yes" if new_ip else None,
            })
        ips[ip] = max(ips.get(ip, when), when)
        last_login = max(last_login, lg["id"])
    cutoff = iso(utcnow() - NEW_IP_WINDOW)
    ips = {k: v for k, v in ips.items() if v >= cutoff}

    # Open support tickets. A fault on one Linode host shows only as a ticket
    # that Linode opens (17 Nov 2026, "Emergency Maintenance - Host Downtime"):
    # not on the status page, and the host event comes only at the end. The
    # first run learns the open tickets without an alert. A token that may
    # not read tickets skips this part; events and sign-ins still go out.
    tickets = cur.get("ticket_ids")
    try:
        r = http("GET", "https://api.linode.com/v4/support/tickets?page_size=100",
                 {**headers, "X-Filter": json.dumps({"status": "open", "+order_by": "opened", "+order": "desc"})})
    except urllib.error.HTTPError as err:
        if err.code not in (401, 403):
            raise
        print(f"cloud-audit: linode tickets skipped (HTTP {err.code})", file=sys.stderr)
    else:
        seen_tickets = set(tickets or [])
        for t in sorted(r.get("data", []), key=lambda x: x["id"]):
            if t["id"] in seen_tickets:
                continue
            seen_tickets.add(t["id"])
            if tickets is None:
                continue
            opened = t.get("opened", "") + ("Z" if t.get("opened") and not t["opened"].endswith("Z") else "")
            ent = t.get("entity") or {}
            out.append({
                "kind": "ticket", "id": str(t["id"]), "time": opened, "action": "ticket_open",
                "actor": t.get("opened_by"), "target_type": ent.get("type"), "target": ent.get("label"),
                "message": (t.get("summary") or "")[:300],
            })
        tickets = sorted(seen_tickets)[-200:]

    emit("linode", out)
    # Keep the ids from the newest second, since the filter is >=.
    write_json(cur_path, {"events_since": newest, "event_ids": sorted(seen_events)[-500:],
                          "login_id": last_login, "ips": ips,
                          **({"ticket_ids": tickets} if tickets is not None else {})})
    return len(out)


# --- Cloudflare ---------------------------------------------------------------

def poll_cloudflare(env):
    headers = {"Authorization": "Bearer " + env["CLOUDFLARE_TOKEN"]}
    account = env["CLOUDFLARE_ACCOUNT_ID"]
    tofu = {x for x in env.get("CLOUDFLARE_TOFU_ACTOR_IDS", "").split(",") if x}
    retired = {}
    for item in env.get("CLOUDFLARE_RETIRED_TOKEN_IDS", "").split(","):
        if "@" in item:
            tid, day = item.split("@", 1)
            retired[tid] = day
    cur_path = os.path.join(STATE, "cloudflare.cursor")
    cur = read_json(cur_path, {})
    since = cur.get("since") or iso(utcnow() - FIRST_LOOKBACK)
    seen = set(cur.get("ids", []))

    out, page, newest = [], 1, since
    while True:
        q = urllib.parse.urlencode({"since": since, "direction": "asc", "per_page": 100, "page": page})
        r = http("GET", f"https://api.cloudflare.com/client/v4/accounts/{account}/audit_logs?{q}", headers)
        rows = r.get("result") or []
        for a in rows:
            if a["id"] in seen:
                continue
            seen.add(a["id"])
            when = a.get("when", "")
            newest = max(newest, when)
            actor = a.get("actor") or {}
            action = a.get("action") or {}
            res = a.get("resource") or {}
            rtype = (res.get("type") or "")
            atype = action.get("type") or ""
            out.append({
                "kind": "audit", "id": a["id"], "time": when, "action": atype,
                "result": "success" if action.get("result") else "failure",
                "actor": actor.get("email") or actor.get("id"), "actor_id": actor.get("id"),
                "actor_type": actor.get("type"), "ip": actor.get("ip"),
                "target_type": rtype, "target": res.get("id"),
                "retired_token": "yes" if actor.get("id") in retired and when[:10] >= retired[actor.get("id")] else None,
                "dns_by_other": "yes" if "dns" in rtype.lower() and actor.get("id") not in tofu else None,
                "by_tofu": "yes" if actor.get("id") in tofu else "no",
                "zone": (a.get("metadata") or {}).get("zone_name") or None,
            })
        info = r.get("result_info") or {}
        if not rows or page >= info.get("total_pages", page):
            break
        page += 1

    emit("cloudflare", out)
    write_json(cur_path, {"since": newest, "ids": sorted(seen)[-1000:]})
    return len(out)


# --- Tailscale ----------------------------------------------------------------

def poll_tailscale(env):
    body = urllib.parse.urlencode({
        "client_id": env["TAILSCALE_CLIENT_ID"],
        "client_secret": env["TAILSCALE_CLIENT_SECRET"],
        "grant_type": "client_credentials",
    }).encode()
    tok = http("POST", "https://api.tailscale.com/api/v2/oauth/token",
               {"Content-Type": "application/x-www-form-urlencoded"}, body)["access_token"]
    headers = {"Authorization": "Bearer " + tok}
    cur_path = os.path.join(STATE, "tailscale.cursor")
    cur = read_json(cur_path, {})
    start = cur.get("since") or iso(utcnow() - FIRST_LOOKBACK)
    end = iso(utcnow())
    seen = set(cur.get("ids", []))
    q = urllib.parse.urlencode({"start": start, "end": end})
    r = http("GET", f"https://api.tailscale.com/api/v2/tailnet/-/logging/configuration?{q}", headers)
    known = {c for c in env.get("TAILSCALE_KNOWN_TOKEN_CLIENTS", "").split(",") if c}
    known.add(env["TAILSCALE_CLIENT_ID"])
    out, newest = [], start
    for e in sorted(r.get("logs") or [], key=lambda x: x.get("eventTime", "")):
        tgt = e.get("target") or {}
        # The verb is "action" (CREATE, UPDATE, DELETE); "type" is CONFIG on
        # every record (Tailscale configuration audit log reference).
        verb = e.get("action") or e.get("type")
        key = f'{e.get("eventGroupID")}/{tgt.get("type")}/{tgt.get("id")}/{tgt.get("property")}/{verb}'
        if key in seen:
            continue
        seen.add(key)
        newest = max(newest, e.get("eventTime", start))
        actor = e.get("actor") or {}
        rec = {
            "kind": "configuration", "id": key, "time": e.get("eventTime"),
            "action": f'{tgt.get("type")}.{tgt.get("property") or "-"}.{verb}',
            "actor": actor.get("loginName") or actor.get("id"), "actor_type": actor.get("type"),
            "origin": e.get("origin"), "target_type": tgt.get("type"), "target": tgt.get("name"),
            "details": (e.get("actionDetails") or "")[:300],
        }
        if tgt.get("type") == "OAUTH_ACCESS_TOKEN":
            # A token mint by a client that is not listed is a stolen-secret sign.
            rec["known_client"] = "yes" if {actor.get("id"), actor.get("loginName")} & known else "no"
        out.append(rec)
    emit("tailscale", out)
    write_json(cur_path, {"since": newest, "ids": sorted(seen)[-1000:]})
    return len(out)


SOURCES = {
    "linode": ("linode.env", poll_linode),
    "cloudflare": ("cloudflare.env", poll_cloudflare),
    "tailscale": ("tailscale.env", poll_tailscale),
}


def main(argv):
    os.umask(0o027)
    wanted = argv[1:] or list(SOURCES)
    failed = 0
    for name in wanted:
        fname, fn = SOURCES[name]
        env = load_env(fname)
        if env is None:
            print(f"{name}: no credential file, skipped")
            continue
        try:
            n = fn(env)
            heartbeat(name)
            print(f"{name}: {n} new records")
        except Exception as exc:  # noqa: BLE001  one source must not stop the others
            failed += 1
            # The type and the HTTP status only: never the request.
            status = getattr(exc, "code", "")
            print(f"{name}: failed: {type(exc).__name__} {status}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
