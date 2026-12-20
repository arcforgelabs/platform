#!/usr/bin/python3 -I
"""Separate fixed 0042 and 0043 commands. Both this file and the shared D1 helpers are digest-pinned."""
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import urllib.request

spec = importlib.util.spec_from_file_location("console_pinned", Path(__file__).with_name("migrate.py"))
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)


def applied(query, entries):
    names = [name for name, _ in entries]
    if names[-2:] != ["0041_support_request_channel.sql", "0042_reef_diagnostics.sql"]:
        raise ValueError("expected the exact Reef migration list")
    done = shared.support_history(query, names)
    if done not in (names[:-1], names):
        raise ValueError("all migrations through 0041 must already be applied")
    rows = query("SELECT name, type, tbl_name FROM sqlite_master WHERE name IN "
                 "('rpc_grants','rpc_jobs','rpc_events','rpc_jobs_pending');")[0]["results"]
    expected = {(name, "table", name) for name in ("rpc_grants", "rpc_jobs", "rpc_events")}
    expected.add(("rpc_jobs_pending", "index", "rpc_jobs"))
    actual = {(r["name"], r["type"], r["tbl_name"]) for r in rows}
    if actual != (expected if done == names else set()) or len(rows) != len(actual):
        raise ValueError("Reef tables and migration history disagree")
    return done == names


def run(query, entries, status):
    complete = applied(query, entries)
    if status:
        print("verified Reef migration 0042" if complete else "Reef migration 0042 pending")
        return 0 if complete else 4
    if complete:
        raise ValueError("Reef migration already applied")
    query(entries[-1][1] + "\nINSERT INTO d1_migrations (name) VALUES ('0042_reef_diagnostics.sql');")
    if not applied(query, entries):
        raise ValueError("Reef migration verification failed")
    print("verified Reef migration 0042")
    return 0


def reason_status(query, entries):
    names = [name for name, _ in entries]
    if names[-2:] != ["0042_reef_diagnostics.sql", "0043_reef_reason.sql"]:
        raise ValueError("expected the exact Reef reason migration list")
    done = shared.support_history(query, names)
    if done not in (names[:-1], names):
        raise ValueError("all migrations through 0042 must already be applied")
    rows = query("SELECT sql FROM sqlite_master WHERE type='table' AND name='rpc_jobs';")[0]["results"]
    # SQLite updates the stored CREATE statement when adding the column.
    schema = "".join(rows[0]["sql"].split()) if len(rows) == 1 else ""
    base = entries[-2][1].split("CREATE TABLE rpc_jobs (")[1].split(");")[0]
    expected = "CREATETABLErpc_jobs(" + "".join(base.split())
    if done == names:
        column = "".join(entries[-1][1].split("ADD COLUMN ")[1].rstrip(";\n").split())
        expected = expected.replace(",CHECK(expires_ms", "," + column + ",CHECK(expires_ms")
    if schema != expected + ")":
        raise ValueError("Reef job schema and migration history disagree")
    return done == names


def add_reason(query, entries, status):
    complete = reason_status(query, entries)
    if status:
        print("verified Reef migration 0043" if complete else "Reef migration 0043 pending")
        return 0 if complete else 4
    if complete:
        raise ValueError("Reef migration already applied")
    query(entries[-1][1] + "\nINSERT INTO d1_migrations (name) VALUES ('0043_reef_reason.sql');")
    if not reason_status(query, entries):
        raise ValueError("Reef migration verification failed")
    print("verified Reef migration 0043")
    return 0


def main(argv):
    if argv not in (["--reef-only"], ["--reef-status"], ["--reason-status"], ["--reason-only"]):
        raise ValueError("invalid fixed D1 migration command")
    ENV, TOFU, ACCOUNT = shared.ENV, shared.TOFU, shared.ACCOUNT
    database_id, NoRedirect = shared.database_id, shared.NoRedirect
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

    entries = shared.migrations(shared.FOLDER)
    if argv in (["--reason-only"], ["--reason-status"]):
        return add_reason(query, entries, argv == ["--reason-status"])
    return run(query, entries, argv == ["--reef-status"])


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as error:
        raise SystemExit("Reef migration refused: " + type(error).__name__)
