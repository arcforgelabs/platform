#!/usr/bin/python3 -I
"""Fixed D1 migration and dashboard-admin executor. Invoked only by installed platform-octopool.

Uses Cloudflare's D1 query API: the complete unchanged SQL plus its migration
receipt is one transactional request, like Wrangler's D1 migration protocol.
No caller SQL, database, account, token or URL is accepted. Never prints bodies.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import urllib.request

ACCOUNT = "fdc03af65091401927c0557d895df743"
ENV = Path("/etc/arcforge/secrets/platform/apply/octopool.env")
# The calling job passes its own shelf's platform-tofu (platform-octopool).
TOFU = os.environ.get("PLATFORM_TOFU", "/usr/local/sbin/platform-tofu")

# Samuel's immutable GitHub user ID. Upstream seeds only its own maintainer and
# has no API that grants the dashboard role. Change this list through review.
DASHBOARD_ADMINS = (7961255,)
ORG = "arcforgelabs"


def migrations(folder):
    entries = []
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        if not re.fullmatch(r"[0-9]{4}_[a-z0-9_]+\.sql", name):
            raise ValueError("invalid migration name")
        sql = (folder / name).read_text()
        if hashlib.sha256(sql.encode()).hexdigest() != digest:
            raise ValueError("migration checksum mismatch")
        entries.append((name, sql))
    actual = sorted(p.name for p in folder.glob("*.sql"))
    if [n for n, _ in entries] != actual or not entries:
        raise ValueError("migration manifest is incomplete or unordered")
    return entries


def apply(query, entries):
    query("CREATE TABLE IF NOT EXISTS d1_migrations (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL);")
    rows = query("SELECT name FROM d1_migrations ORDER BY id;")[0]["results"]
    done = [row["name"] for row in rows]
    names = [name for name, _ in entries]
    if done != names[:len(done)]:
        raise ValueError("database migration history is not the pinned prefix")
    for name, sql in entries[len(done):]:
        query(sql + "\nINSERT INTO d1_migrations (name) VALUES ('" + name + "');")
        print("applied " + name)
    final = query("SELECT name FROM d1_migrations ORDER BY id;")[0]["results"]
    if [r["name"] for r in final] != names:
        raise ValueError("migration verification failed")
    print("verified complete pinned migration history")


def grant_dashboard_admin(query):
    for user in DASHBOARD_ADMINS:
        where = f"github_user_id = {user} AND org_login = '{ORG}' COLLATE NOCASE AND status = 'active'"
        # Refuse before the write unless this person already has one active login.
        if len(query(f"SELECT id FROM callers WHERE {where};")[0]["results"]) != 1:
            raise ValueError("expected one active caller; run octopool login first")
        query(f"UPDATE callers SET dashboard_role = 'admin', updated_at = CURRENT_TIMESTAMP WHERE {where} AND dashboard_role <> 'admin';")
        rows = query(f"SELECT dashboard_role FROM callers WHERE {where};")[0]["results"]
        if [row["dashboard_role"] for row in rows] != ["admin"]:
            raise ValueError("dashboard role verification failed")
    print("verified dashboard admin role")


def main(argv=()):
    if list(argv) not in ([], ["dashboard-admin"]):
        raise ValueError("unknown job")
    if os.geteuid() != 0:
        raise ValueError("root gateway job only")
    st = ENV.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or stat.S_IMODE(st.st_mode) != 0o600:
        raise ValueError("apply credential file must be root-owned 0600 regular file")
    # Parse, never source: credentials cannot execute a shell or override the target.
    fields = dict(line.split("=", 1) for line in ENV.read_text().splitlines() if line and not line.startswith("#"))
    token = fields["CLOUDFLARE_API_TOKEN"]
    result = subprocess.run([TOFU, "list-outputs", "tofu/octopool"], check=True, capture_output=True, text=True)
    match = re.search(r'^database_id = "([0-9a-f-]{36})"$', result.stdout, re.MULTILINE)
    if not match:
        raise ValueError("state database output missing")
    database = match.group(1)
    if not re.fullmatch(r"[0-9a-f-]{36}", database):
        raise ValueError("invalid state database ID")
    url = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/d1/database/{database}/query"
    def query(sql):
        req = urllib.request.Request(url, data=json.dumps({"sql": sql}).encode(), headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=120) as response:
            payload = json.load(response)
        if not payload.get("success") or not all(r.get("success") for r in payload.get("result", [])):
            raise ValueError("D1 query failed; inspect private provider diagnostics, keep ingress closed")
        return payload["result"]
    if argv:
        grant_dashboard_admin(query)
    else:
        apply(query, migrations(Path("tofu/octopool/migrations")))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as error:
        # HTTP/provider errors can carry SQL or authentication data: type only.
        raise SystemExit("octopool database job refused: " + type(error).__name__)
