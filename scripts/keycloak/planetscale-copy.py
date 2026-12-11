#!/usr/bin/env python3
"""Move a frozen local Keycloak database to the fixed Sydney PlanetScale branch."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

LOCAL = [
    "docker", "compose", "--project-directory", "/opt/keycloak",
    "exec", "-T", "db",
]
TARGET_ENV = "/etc/arcforge/secrets/keycloak/planetscale.env"
DATABASE_LOCK = "/etc/arcforge/secrets/keycloak/local-db-hold"
TABLES = """
SELECT relname FROM pg_class JOIN pg_namespace ON relnamespace = pg_namespace.oid
WHERE nspname = 'public' AND relkind IN ('r','p')
  AND relname NOT IN ('jgroups_ping','jgroupsping')
ORDER BY relname COLLATE "C"
"""
OBJECTS = """
SELECT count(*) FROM pg_class JOIN pg_namespace ON relnamespace = pg_namespace.oid
WHERE nspname = 'public' AND relkind IN ('r','p','v','m','S','f')
"""
SEQUENCES = """
SELECT sequencename FROM pg_sequences WHERE schemaname = 'public'
ORDER BY sequencename COLLATE "C"
"""
SESSION = "SET statement_timeout = '120s'; SET TimeZone = 'UTC'; SET DateStyle = 'ISO, YMD'; SET bytea_output = 'hex';"
VERIFY_TABLES = {"realm", "client", "user_entity", "credential", "offline_user_session"}
PUBLIC_ENTRY = re.compile(rb"^\d+; \d+ \d+ (?:SCHEMA - public|COMMENT - SCHEMA public)(?: |$)")


class Refused(Exception):
    pass


def command(prefix, tool, *args):
    local = ["--username=keycloak", "--dbname=keycloak"] if prefix is LOCAL else []
    return [*prefix, tool, *local, *args]


def run(argv, *, inp=None, out=subprocess.PIPE):
    result = subprocess.run(argv, stdin=inp, stdout=out, stderr=subprocess.DEVNULL, timeout=600)
    if result.returncode:
        raise Refused("a PostgreSQL operation failed")
    return result.stdout


def psql(prefix, query):
    return command(prefix, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-c", SESSION + query)


def value(prefix, query):
    return run(psql(prefix, query)).decode().strip()


def ident(name):
    return '"' + name.replace('"', '""') + '"'


def fingerprint(prefix, table):
    # ORDER BY the serialized row with a bytewise collation on either provider.
    query = f'SELECT row_to_json(t)::text COLLATE "C" FROM public.{ident(table)} AS t ORDER BY 1'
    with subprocess.Popen(psql(prefix, query), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        digest = hashlib.sha256()
        rows = 0
        for line in proc.stdout:
            digest.update(line)
            rows += 1
        if proc.wait() != 0:
            raise Refused("a table could not be fingerprinted")
    return rows, digest.digest()


def manifest(prefix):
    tables = value(prefix, TABLES).splitlines()
    if not VERIFY_TABLES.issubset(tables):
        raise Refused("Keycloak schema invariants failed")
    sequences = value(prefix, SEQUENCES).splitlines()
    return (
        {table: fingerprint(prefix, table) for table in tables},
        {seq: value(prefix, f"SELECT last_value, is_called FROM public.{ident(seq)}") for seq in sequences},
    )


def preflight(target, pool_size, *, peer=False):
    # pg_stat_ssl describes the backend's connection. psql reports the TLS
    # session established by this client with the PlanetScale endpoint.
    connection = run(command(target, "env", "LC_ALL=C", "psql", "-XAtw", "-c", r"\conninfo"))
    if b"SSL Connection|true" not in connection.splitlines():
        raise Refused("the PostgreSQL client did not negotiate TLS with PlanetScale")
    if value(target, "SELECT current_setting('server_version_num')::int / 10000") != "18":
        raise Refused("the PlanetScale writer is not PostgreSQL 18")
    if value(target, "SELECT has_schema_privilege(current_user, 'public', 'CREATE')") != "t":
        raise Refused("the production login cannot create the Keycloak schema objects")
    available = value(target, """
SELECT current_setting('max_connections')::int
     - current_setting('reserved_connections')::int
     - current_setting('superuser_reserved_connections')::int
""")
    if int(available) < 2 * pool_size + 3:
        raise Refused("the writer does not have room for both Keycloak pools and maintenance")
    if not peer and value(LOCAL, "SELECT current_setting('server_version_num')::int / 10000") != "18":
        raise Refused("the local writer is not PostgreSQL 18")
    if value(target, OBJECTS) != "0":
        raise Refused("the destination public schema is not empty")
    print("Verified the encrypted PostgreSQL 18 connection and empty destination")


def copy(target, pool_size):
    if not Path(DATABASE_LOCK).is_file():
        raise Refused("the local database is missing its cutover hold")
    preflight(target, pool_size)
    if value(LOCAL, "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()") != "0":
        raise Refused("the original database still has client connections")
    before = manifest(LOCAL)
    with tempfile.TemporaryDirectory(prefix="keycloak-cutover-", dir="/run") as work:
        with tempfile.TemporaryFile(dir=work) as dump:
            run(command(LOCAL, "pg_dump", "--format=custom", "--schema=public", "--no-owner", "--no-acl",
                        "--exclude-table-data=public.jgroups_ping", "--exclude-table-data=public.jgroupsping"),
                out=dump)
            dump.seek(0)
            toc = run([*LOCAL, "pg_restore", "--list"], inp=dump)
            # The managed service already owns the public schema. Preserve every
            # data and object entry while omitting only that schema and its comment.
            Path(work, "restore.list").write_bytes(
                b"\n".join(row for row in toc.splitlines() if not PUBLIC_ENTRY.match(row)) + b"\n"
            )
            dump.seek(0)
            restore = [*target[:-1], "-v", f"{work}:/cutover:ro", target[-1]]
            run(command(restore, "pg_restore", "--dbname=postgres", "--single-transaction", "--exit-on-error",
                        "--no-owner", "--no-acl", "--use-list=/cutover/restore.list"), inp=dump)
    if manifest(target) != before or manifest(LOCAL) != before:
        raise Refused("data or sequence verification failed; review the destination before retrying")
    print(f"Verified {len(before[0])} table fingerprints and {len(before[1])} sequences after restore")


def main(operation, image, pool_size):
    if os.geteuid() != 0 or not re.fullmatch(r"docker\.io/library/postgres:18\.\d+-trixie@sha256:[a-f0-9]{64}", image):
        raise Refused("the cutover requires root and the pinned PostgreSQL 18 image")
    pool_size = int(pool_size)
    if not 1 <= pool_size <= 100:
        raise Refused("invalid database connection pool size")
    target = ["docker", "run", "--rm", "-i", "--pull=never", "--env-file", TARGET_ENV,
              "-v", "/etc/ssl/certs/ca-certificates.crt:/etc/keycloak-db-ca.pem:ro", image]
    if operation == "copy":
        copy(target, pool_size)
    elif operation in ("preflight", "peer"):
        preflight(target, pool_size, peer=operation == "peer")
    else:
        raise Refused("unknown operation")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (Refused, OSError, subprocess.TimeoutExpired, TypeError, ValueError) as error:
        sys.exit(f"Keycloak database cutover: {error}" if isinstance(error, Refused)
                 else "Keycloak database cutover: an operation could not run or timed out")
