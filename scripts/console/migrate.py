#!/usr/bin/python3 -I
"""Fixed D1 migration executor for the console order table. Invoked only by
installed platform-console (sudo -n platform-console migrate main|<sha>).

The same protocol as scripts/octopool/migrate.py: each pinned migration of
ui/worker/migrations (SHA256SUMS) and its receipt in d1_migrations is one
transactional request to Cloudflare's D1 query API. The history must be a
prefix of the pinned list. No caller SQL, database, account, token or URL is
accepted. Never prints a body.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import urllib.request

ACCOUNT = "fdc03af65091401927c0557d895df743"
ENV = Path("/etc/arcforge/secrets/platform/apply/console.env")
# The calling job passes its own shelf's platform-tofu (platform-console).
TOFU = os.environ.get("PLATFORM_TOFU", "/usr/local/sbin/platform-tofu")
FOLDER = Path("ui/worker/migrations")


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


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("D1 API redirects are refused")


def database_id(outputs):
    """The order database's ID from `platform-tofu list-outputs tofu/console`."""
    match = re.search(r'^order_database_id = "([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"$', outputs, re.MULTILINE)
    if not match:
        raise ValueError("no order database yet: apply tofu/console with order_db = true first")
    return match.group(1)


def apply(query, entries):
    query("CREATE TABLE IF NOT EXISTS d1_migrations (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL);")
    done = [row["name"] for row in query("SELECT name FROM d1_migrations ORDER BY id;")[0]["results"]]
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


def main():
    if os.geteuid() != 0:
        raise ValueError("root gateway job only")
    st = ENV.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or stat.S_IMODE(st.st_mode) != 0o600:
        raise ValueError("apply credential file must be root-owned 0600 regular file")
    # Parse, never source: credentials cannot execute a shell or override the target.
    fields = dict(line.split("=", 1) for line in ENV.read_text().splitlines() if line and not line.startswith("#"))
    token = fields["CLOUDFLARE_API_TOKEN"]
    result = subprocess.run([TOFU, "list-outputs", "tofu/console"], check=True, capture_output=True, text=True)
    url = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/d1/database/{database_id(result.stdout)}/query"
    # Never follow a redirect with the bearer token.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def query(sql):
        req = urllib.request.Request(url, data=json.dumps({"sql": sql}).encode(),
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                                     method="POST")
        with opener.open(req, timeout=120) as response:
            payload = json.load(response)
        if not payload.get("success") or not all(r.get("success") for r in payload.get("result", [])):
            raise ValueError("D1 query failed; inspect private provider diagnostics")
        return payload["result"]

    apply(query, migrations(FOLDER))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # HTTP/provider errors can carry SQL or authentication data: type only.
        raise SystemExit("console migration refused: " + type(error).__name__)
