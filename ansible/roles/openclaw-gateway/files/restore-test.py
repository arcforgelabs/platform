#!/usr/bin/python3 -I
"""Restore gate and restore switch for one customer Gateway.

    restore-test.py --namespace <host> --port <throwaway port> [--point <backup key> --switch]
    restore-test.py --namespace <host> --port <throwaway port> --archive <file> --switch
    restore-test.py --namespace <host> --point <backup key> --inspect-only
    restore-test.py --restore-new-machine  (private job on stdin, no activation)
    restore-test.py --namespace archive-<request id> --point <backup key> --inspect-only --inspect-worktrees
    restore-test.py --namespace archive-<request id> --capture-archive

Backup and restore read agent data as the OpenClaw user. The Archive role
freezes and thaws the exact worktree mount as root, between service-user steps.

1. `openclaw backup create --verify --to offsite --namespace <host>`: a fresh, verified archive in R2.
2. `openclaw backup restore --from offsite --namespace <host> <key from step 1> --target <fresh folder>`.
3. A throwaway Gateway on the same host, from the restored state only (upstream "Multiple
   gateways": own state dir, own config, own loopback port). Channels, automations, the Gmail
   watcher and the browser control server are off, so it sends nothing and runs no job.
   Its paths are moved from the live state folder to the restored one first (upstream
   "Restore a full archive": map the manifest's paths to their new place).
4. `gateway status --require-rpc` on its port must pass, and the restored agent ids must equal
   the live ones.
5. The throwaway Gateway stops and the folder is removed, also on a failure or a stop signal.
   A folder left by a killed run is removed at the start of the next run.

With --switch (a restore the box's Owner or Admin asked for in the console, platform#1052):
step 1 is the safety backup of the box as it is now, step 2 restores --point (a listed key, not
latest), and after step 4 passes the restored state goes live, as upstream "Restore a full
archive" says: the throwaway stops, the restored config gets its own paths back, `gateway
stop`, the live folder moves to ~/.openclaw-before-restore, the restored state moves to
~/.openclaw, `doctor --fix --non-interactive`, `gateway start`, and `gateway status
--require-rpc` must pass. If any step after the stop fails, the old folder goes back and the
Gateway starts again. The switch refuses an archive with a part outside the state folder (a
custom agent root or workspace): V0 moves only the state folder. The box keys are in
~/.arcforge, outside the state folder, so they stay as they are.

With --archive (an import, docs/plans/agent-backup-import.md "V0 import"): the same switch,
but step 2 is `backup verify <file>` and `backup restore <file>` of a stock archive that the
box's Owner or Admin uploaded, made on another machine by stock `openclaw backup create`. The
archive must hold exactly one agent, and every part must be inside its state folder. Its paths
point to the other machine's state folder (the manifest's sourcePath): they move to this box's.
The box's own `gateway` settings and widget port replace the archive's, so the Gateway starts
on the box's port with the box's sign-in; the role's config run then writes the rest of our
settings on top. The result names the agent and lists the plugin and channel names in the
archive's config (names only), for the import report.

With --inspect-only, restore one existing offsite point into private scratch and read its
Knowledge and Lossless state. This check never creates a backup or starts a Gateway.
It reports storage evidence only. Search, retrieval, and access still need a runtime drill.
With --inspect-worktrees, also extract and verify the embedded worktree files in
scratch. This drill works on a separate Linux host with read access to the point.

The restored data never leaves the restore host. It prints counts only, as one JSON
line; no file content, key or log line.
"""
import argparse
import base64
import secrets
import socket
from contextlib import closing, contextmanager
import hashlib
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import re
import tarfile
import tempfile
import time

HOME = os.path.expanduser("~")
LIVE = os.path.join(HOME, ".openclaw")
WORKTREES = Path("/srv/openclaw-worktrees")
WORKTREE_IMAGE = "/var/lib/openclaw-worktrees.img"
WORKTREE_LABEL = "openclaw-worktrees"
WORKTREE_PAYLOAD = ".arcforge-{namespace}-worktrees.tar"
WORKTREE_STAGE = ".arcforge-unarchive-worktrees"
MOUNTINFO = Path("/proc/self/mountinfo")
WORKTREE_FREEZE_RECORD = Path("/var/lib/arcforge-archive-worktrees.json")
FSTAB = Path("/etc/fstab")
BLOCK_DEVICES = Path("/sys/class/block")
BTRFS_FILESYSTEMS = Path("/sys/fs/btrfs")
DISK_LABELS = Path("/dev/disk/by-label")
PREFIX = ".openclaw-restore-"
# A stock offsite key: UTC time and eight hex characters (docs/cli/backup.md).
POINT = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{8}\.tar\.gz")
ARCHIVE_NAMESPACE = re.compile(r"archive-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
SHA256 = re.compile(r"[0-9a-f]{64}")
CLI = ["bash", "-lc", 'exec openclaw "$@"', "openclaw"]
# Upstream switches for a Gateway that only answers RPC (docs/gateway/embedding.md, heartbeat.md).
QUIET = {
    "OPENCLAW_SKIP_CHANNELS": "1",
    "OPENCLAW_SKIP_CRON": "1",
    "OPENCLAW_SKIP_GMAIL_WATCHER": "1",
    "OPENCLAW_SKIP_BROWSER_CONTROL_SERVER": "1",
    "OPENCLAW_SKIP_STARTUP_MODEL_PREWARM": "1",
    "OPENCLAW_ALLOW_MULTI_GATEWAY": "1",
}


class Failed(Exception):
    pass


def run(args, env=None, timeout=900, cli=None):
    cli = CLI if cli is None else cli
    out = subprocess.run(cli + args, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout, check=False)
    if out.returncode:
        raise Failed(f"openclaw {' '.join(args[:2])} exited {out.returncode}")
    return out.stdout


def state_asset(target: str, source: list | None = None, *, capture: list | None = None) -> tuple:
    manifests = [os.path.join(target, d, "manifest.json") for d in os.listdir(target)]
    manifests = [m for m in manifests if os.path.isfile(m)]
    if len(manifests) != 1:
        raise Failed(f"the restore has {len(manifests)} manifests, not 1")
    with open(manifests[0]) as f:
        manifest = json.load(f)
        assets = manifest.get("assets") or []
        if capture is not None and manifest.get("createdAt"):
            created = datetime.fromisoformat(manifest["createdAt"].replace("Z", "+00:00"))
            if created.tzinfo is not None:
                capture.append(int(created.timestamp() * 1000))
        for item in manifest.get("skipped", []) if capture is not None else ():
            path = Path(item.get("sourcePath", ""))
            if "sessions" in path.parts and path.suffix == ".jsonl" and item.get("reason") != "covered":
                raise Failed("the archive skipped a chat transcript")
    states = [a for a in assets if a.get("kind") == "state"]
    if len(states) != 1:
        raise Failed(f"the manifest lists {len(states)} state assets, not 1")
    if source is not None:
        source.append(states[0].get("sourcePath"))
    path = os.path.normpath(os.path.join(target, states[0]["archivePath"]))
    if not path.startswith(target + os.sep) or not os.path.isdir(path):
        raise Failed("the state asset is not a folder inside the restore")
    outside = [a for a in assets
               if not (os.path.normpath(os.path.join(target, a.get("archivePath", ""))) + os.sep)
               .startswith(path + os.sep)]
    return path, len(assets), len(outside)


def restored_path(root: Path, relative: Path, *, directory: bool = False) -> Path:
    # Read only regular files or real directories inside the extracted state.
    path = root / relative
    if relative.is_absolute() or ".." in relative.parts or path.resolve() != path:
        raise Failed("a recovery path leaves the restored state or uses a symbolic link")
    if not (path.is_dir() if directory else path.is_file()):
        raise Failed("a required recovery file or directory is missing")
    return path


def source_relative(value: str, source: Path) -> Path:
    if not isinstance(value, str):
        raise Failed("a recovery path is invalid")
    path = source / value.removeprefix("~/.openclaw/") if value.startswith("~/.openclaw/") else Path(value)
    if not path.is_absolute() or not path.is_relative_to(source) or ".." in path.parts:
        raise Failed("a recovery path is outside the archived state")
    return path.relative_to(source)


@contextmanager
def recovery_db(path: Path, component: str):
    # Opening a WAL database can use its sidecars. Check their paths before SQLite does.
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = path.with_name(path.name + suffix)
        if sidecar.is_symlink() or (sidecar.exists() and not sidecar.is_file()):
            raise Failed(f"{component} has an unsafe SQLite sidecar")
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise Failed(f"{component} SQLite integrity check failed")
            if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise Failed(f"{component} SQLite foreign key check failed")
            yield db
    except sqlite3.Error as exc:
        raise Failed(f"{component} SQLite could not be read using its expected schema") from exc


def knowledge_stores(root: Path, source: Path, assets: list) -> int:
    registry = restored_path(root, Path("knowledge/registry.sqlite"))
    identity_file = restored_path(root, Path("knowledge/registry.id"))
    sentinel = identity_file.read_text(encoding="utf-8").strip()
    assets.extend([identity_file, *database_assets(registry)])
    with recovery_db(registry, "Knowledge registry") as db:
        identity = db.execute("SELECT value FROM meta WHERE key = 'registry_id'").fetchone()
        if not sentinel or identity != (sentinel,):
            raise Failed("the Knowledge registry and its identity file do not match")
        stores = db.execute("SELECT vault_id, root, state_path, state FROM stores").fetchall()
    if not stores:
        raise Failed("the Knowledge registry contains no stores")
    for vault_id, vault_path, state_path, status in stores:
        if status != "ready":
            raise Failed("a Knowledge store was still being initialized")
        vault = source_relative(vault_path, source)
        manifest_path = restored_path(root, vault / "vault.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (not isinstance(manifest, dict) or manifest.get("format") != "knowledge-vault-v2"
                or manifest.get("vaultId") != vault_id):
            raise Failed("the Knowledge vault identity does not match the registry")
        database = restored_path(root, source_relative(state_path, source))
        assets.extend([manifest_path.parent, *database_assets(database)])
        with recovery_db(database, "Knowledge store") as db:
            checkpoint = db.execute("SELECT manifest FROM identities WHERE agent_key = ?",
                                    (f"store:{vault_id}",)).fetchone()
            if not checkpoint or json.loads(checkpoint[0]) != manifest:
                raise Failed("the Knowledge vault and database publication do not match")
            if db.execute("SELECT 1 FROM mutations WHERE state != 'published' LIMIT 1").fetchone():
                raise Failed("a Knowledge store has an unfinished publication")
    return len(stores)


def lossless_history(root: Path, source: Path, config: dict, assets: list) -> dict:
    plugins = config.get("plugins", {}).get("entries", {})
    settings = plugins.get("lossless-claw", {}).get("config", {})
    database = settings.get("dbPath") or settings.get("databasePath") or str(source / "lcm.db")
    database = restored_path(root, source_relative(database, source))
    assets.extend(database_assets(database))
    with recovery_db(database, "Lossless") as db:
        conversations, = db.execute("SELECT count(*) FROM conversations").fetchone()
        messages, = db.execute("SELECT count(*) FROM messages").fetchone()
        summaries, = db.execute("SELECT count(*) FROM summaries").fetchone()
        files = 0
        for uri, size in db.execute("SELECT storage_uri, byte_size FROM large_files"):
            artifact = restored_path(root, source_relative(uri, source))
            if size is not None and artifact.stat().st_size != size:
                raise Failed("a restored Lossless file has the wrong size")
            assets.append(artifact)
            files += 1
    return {"conversations": conversations, "messages": messages, "summaries": summaries, "files": files}


def database_assets(path: Path) -> list:
    return [path, *(sidecar for suffix in ("-wal", "-journal")
                    if (sidecar := path.with_name(path.name + suffix)).exists())]


def regenerable(relative: Path) -> bool:
    parts = relative.parts
    return (bool(parts) and parts[0] in {"npm", "npm-runtime", "plugin-runtime-deps", "plugin-skills", "tmp"}
            or len(parts) > 2 and parts[0] == "extensions" and "node_modules" in parts[2:]
            or parts[:2] == ("sandbox", "skills-workspaces")
            or len(parts) >= 4 and parts[0] == "browser" and parts[2] == "user-data"
            and parts[3] in {"SingletonCookie", "SingletonLock", "SingletonSocket"})


def sqlite_file(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    with path.open("rb") as stream:
        return stream.read(16) == b"SQLite format 3\x00"


def sqlite_contents(path: Path) -> str:
    # OpenClaw snapshots and vacuums its managed databases before upload.
    # Page layouts can differ while the schema and committed rows agree.
    digest = hashlib.sha256()

    def row_bytes(row):
        values = [["blob", value.hex()] if isinstance(value, bytes) else value for value in row]
        return json.dumps(values, ensure_ascii=True, separators=(",", ":")).encode() + b"\n"

    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            for setting in ("user_version", "application_id"):
                digest.update(str(db.execute(f"PRAGMA {setting}").fetchone()[0]).encode() + b"\n")
            schema_rows = db.execute(
                "SELECT type, name, rootpage, sql FROM sqlite_schema ORDER BY type, name"
            ).fetchall()
            stored_tables = {name for kind, name, page, _ in schema_rows if kind == "table" and page > 0}
            for kind, name, page, schema in schema_rows:
                digest.update(row_bytes((kind, name, schema)))
                if kind == "table":
                    quoted = '"' + name.replace('"', '""') + '"'
                    if page == 0 and re.fullmatch(
                            rf"CREATE\s+VIRTUAL\s+TABLE\s+(?:{re.escape(name)}|{re.escape(quoted)})\s+"
                            r"USING\s+vec0\s*\(\s*(?:(?:id|chunk_id)\s+(?:TEXT|INTEGER)\s+PRIMARY\s+KEY\s*,\s*)?"
                            r"embedding\s+FLOAT\s*\[\s*[1-9][0-9]*\s*\]\s*\)\s*",
                            schema or "", re.IGNORECASE):
                        # OpenClaw's single-vector index stores all its data in
                        # these ordinary tables. The loop hashes them with the DDL.
                        required = {f"{name}_{suffix}" for suffix in ("info", "chunks", "rowids", "vector_chunks00")}
                        if not required.issubset(stored_tables):
                            raise Failed("a durable SQLite database could not be compared")
                        continue
                    rows = db.execute(f"SELECT * FROM {quoted}")
                    for row_hash in sorted(hashlib.sha256(row_bytes(row)).digest() for row in rows):
                        digest.update(row_hash)
    except sqlite3.Error as exc:
        raise Failed("a durable SQLite database could not be compared") from exc
    return digest.hexdigest()


def fingerprint(root: Path, assets: list, *, allow_links: bool = True,
                durable_only: bool = False, workspaces: tuple = (),
                excluded_path: Path | None = None, map_live_links: bool = False) -> str:
    def raise_walk_error(error):
        raise error

    def keep(path):
        relative = path.relative_to(root)
        if path == excluded_path:
            return False
        return not regenerable(relative) or any(relative.is_relative_to(workspace)
                                               or workspace.is_relative_to(relative) for workspace in workspaces)

    paths = set(assets)
    for directory in assets:
        if directory.is_dir() and not directory.is_symlink():
            for parent, folders, files in os.walk(directory, onerror=raise_walk_error, followlinks=False):
                parent = Path(parent)
                if durable_only:
                    folders[:] = [name for name in folders if keep(parent / name)]
                    files = [name for name in files if keep(parent / name)]
                paths.update(parent / name for name in (*folders, *files))
    digest = hashlib.sha256()
    for path in sorted(paths):
        sidecars = ("-shm", "-wal", "-journal") if durable_only else ("-shm",)
        if path.name.endswith(sidecars) and (allow_links or durable_only):
            database_name = path.name.rsplit("-", 1)[0]
            if database_name and sqlite_file(path.with_name(database_name)):
                continue  # Compare committed rows, omitting only SQLite sidecars.
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            if not allow_links:
                raise Failed("a required recovery folder has a symbolic link")
            if durable_only and not path.resolve().is_relative_to(root):
                raise Failed("a recoverable agent path uses a link outside its archived state")
            kind, value = "link", os.readlink(path)
            if map_live_links:
                value = portable_link(root, path, value)
        elif path.is_dir():
            kind, value = "directory", None
        elif path.is_file():
            if durable_only and sqlite_file(path):
                kind, value = "sqlite", sqlite_contents(path)
            else:
                with path.open("rb") as stream:
                    kind, value = "file", hashlib.file_digest(stream, "sha256").hexdigest()
        else:
            raise Failed("the recovery payload contains an unsupported file type")
        digest.update(json.dumps([name, kind, value], ensure_ascii=True).encode() + b"\n")
    return digest.hexdigest()


def recovery_components(root: Path, source: Path, assets: list) -> dict:
    config = json.loads(restored_path(root, Path("openclaw.json")).read_text(encoding="utf-8"))
    return {"knowledge_stores": knowledge_stores(root, source, assets),
            "lossless": lossless_history(root, source, config, assets)}


def history_snapshot(root: Path, *, bounds: dict | None = None, cutoff: int | None = None) -> dict:
    """Read committed hot history in a single transaction per agent. Never log content."""
    digest = hashlib.sha256()
    stores = messages = 0
    config = json.loads(restored_path(root, Path("openclaw.json")).read_text())
    agents = config.get("agents") or {}
    entries = [agents.get("defaults") or {}, *(agents.get("entries") or {}).values(),
               *(agents.get("list") or [])]
    if any(entry.get("agentDir") for entry in entries):
        raise Failed("custom history locations require separate verification")
    directory = root / "agents"
    folders = []
    if os.path.lexists(directory):
        folders = sorted(restored_path(root, Path("agents"), directory=True).iterdir())
    for base in [root, *folders]:
        if base.is_symlink():
            raise Failed("history paths must not be links")
        legacy = base / "sessions"
        if legacy.is_symlink() or (legacy.is_dir() and any(legacy.rglob("*.jsonl"))):
            raise Failed("legacy chat files require migration before history verification")
    for folder in folders:
        if not folder.is_dir():
            continue
        path = folder / "agent" / "openclaw-agent.sqlite"
        if (folder / "agent").is_symlink():
            raise Failed("history paths must not be links")
        if not os.path.lexists(path):
            continue
        path = restored_path(root, path.relative_to(root))
        with recovery_db(path, "Chat history") as db:
            db.execute("BEGIN")
            for table in ("session_transcript_archives", "session_transcript_cold_archives"):
                if db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                    raise Failed("archived chats require separate history verification")
            # A later append must not invalidate a scheduled point. Include every
            # captured sequence and every live event predating archive creation.
            # Later edits, gaps and changes to existing branches remain failures.
            limit = {}
            if bounds is not None:
                if cutoff is None:
                    limit = dict(db.execute("SELECT session_id, max(seq) FROM transcript_events GROUP BY session_id"))
                    for sid, in db.execute("SELECT current_session_id FROM session_nodes"):
                        limit.setdefault(sid, -1)
                    bounds[folder.name] = limit
                else:
                    limit = dict(bounds.get(folder.name, {}))
                    for sid, seq in db.execute("SELECT session_id, max(seq) FROM transcript_events "
                                               "WHERE created_at <= ? OR created_at IS NULL GROUP BY session_id",
                                               (cutoff,)):
                        limit[sid] = max(limit.get(sid, -1), seq)
                    if folder.name not in bounds and not limit:
                        # The first message can create a store after the upload.
                        continue
            stores += 1
            digest.update(json.dumps(folder.name).encode() + b"\n")
            for table, fields, order in (
                ("session_nodes", "session_key,current_session_id", "session_key"),
                ("transcript_events", "session_id,seq,event_json,event_zstd,message_role,created_at", "session_id,seq"),
                ("transcript_event_identities", "session_id,seq,event_id,event_type,parent_id", "session_id,seq"),
                ("session_transcript_active_events", "session_id,active_position,event_seq,message_position,context_eligible",
                 "session_id,active_position"),
            ):
                digest.update(table.encode() + b"\n")
                for row in db.execute(f"SELECT {fields} FROM {table} ORDER BY {order}"):
                    if cutoff is not None:
                        if table == "session_nodes":
                            if row[1] not in limit:
                                continue
                        elif row[2 if table == "session_transcript_active_events" else 1] > limit.get(row[0], -1):
                            continue
                    if table == "transcript_events":
                        if row[2] is None and row[3] is None:
                            raise Failed("chat history is missing an event payload")
                        messages += int(row[4] is not None)
                    values = [["blob", v.hex()] if isinstance(v, bytes) else v for v in row]
                    digest.update(json.dumps(values, separators=(",", ":")).encode() + b"\n")
    return {"stores": stores, "messages": messages, "digest": digest.hexdigest()}


def history_receipt(namespace: str, point: str) -> Path:
    folder = Path(HOME) / ".arcforge-history"
    if folder.is_symlink():
        raise Failed("history receipt directory is a link")
    name = hashlib.sha256(json.dumps([namespace, point]).encode()).hexdigest()
    return folder / name


def check_history(root: Path, namespace: str, point: str | None, expected: dict | None = None,
                  *, capture: list | None = None) -> dict:
    receipt = history_receipt(namespace, point) if point else None
    if expected is None and capture is None and not (receipt and os.path.lexists(receipt)):
        # Old keys and user uploads predate our local receipts. Do not compare
        # a deliberate rollback with today's chats or block legacy migration.
        return {"status": "unreferenced"}
    bounds = {}
    actual = history_snapshot(root, bounds=bounds)
    if capture is not None:
        expected = history_snapshot(Path(LIVE), bounds=bounds, cutoff=capture[0] if capture else None)
    if receipt and os.path.lexists(receipt):
        if receipt.is_symlink() or not receipt.is_file():
            raise Failed("invalid history receipt")
        saved = json.loads(receipt.read_text())
        if saved != actual:
            raise Failed("restored chat history differs from the recorded backup")
        expected = saved if expected is None else expected
    if expected is not None and actual != expected:
        raise Failed("chat history changed or the backup is incomplete")
    if expected is not None and receipt and not receipt.exists():
        receipt.parent.mkdir(mode=0o700, exist_ok=True)
        write_archive_record(receipt, actual)
    status = "unreferenced" if expected is None else "matched" if actual["messages"] else "empty"
    return {"status": status, "stores": actual["stores"], "messages": actual["messages"]}


def recovery_inventory(target, namespace, point):
    # Retain only roles and a manifest fingerprint, never database paths or credentials.
    manifests = list(Path(target).glob("*/manifest.json"))
    if len(manifests) != 1:
        raise Failed("one recovery manifest is required")
    path = restored_path(Path(target), manifests[0].relative_to(target))
    return manifest_inventory(path.read_bytes(), namespace, point)


def manifest_inventory(raw, namespace, point):
    manifest = json.loads(raw)
    snapshots = manifest.get("sqliteSnapshots")
    if (manifest.get("postgresSnapshots") != [] or manifest.get("postgresAnchors", []) != []
            or manifest.get("profile") is not None or not isinstance(snapshots, list)):
        return None
    roles = {entry.get("role") for entry in snapshots if isinstance(entry, dict)}
    if not {"global", "agent"}.issubset(roles):
        return None
    return {"namespace": namespace, "point": point, "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "postgresSnapshots": [], "sqliteSnapshots": [{"role": "global"}, {"role": "agent"}]}


def creation_evidence(upload, namespace, point):
    # Volatile entries are only in the creation result, not necessarily in
    # manifest.json. Do not retain any skipped path in the transfer receipt.
    key, size = verified_upload(upload, namespace)
    skipped = upload.get("skipped")
    if key != point or not isinstance(skipped, list):
        return None
    for item in skipped:
        if not isinstance(item, dict) or not isinstance(item.get("sourcePath"), str):
            return None
        path = Path(item["sourcePath"])
        if (item.get("reason") == "vanished"
                or ("sessions" in path.parts and path.suffix == ".jsonl" and item.get("reason") != "covered")):
            return None
    return {"namespace": namespace, "point": point, "stored_bytes": size, "skipped_transcripts": 0}


def scheduled_history(archive, namespace, point):
    # Read only the two standard members needed for the existing history
    # comparison. No archive path is used as a filesystem destination.
    agents = agent_ids(os.path.join(LIVE, "openclaw.json"))
    if len(agents) != 1 or not AGENT_ID.fullmatch(agents[0]):
        raise Failed("scheduled capture requires one agent")
    root = archive.parent / "comparison"
    prefix = "payload/posix/" + LIVE.lstrip("/")
    database = Path("agents") / agents[0] / "agent" / "openclaw-agent.sqlite"
    members = {prefix + "/openclaw.json": root / "openclaw.json", f"{prefix}/{database}": root / database}
    roots = set()
    raw = None
    with tarfile.open(archive, "r|gz") as stream:
        for entry in stream:
            name, _, relative = entry.name.partition("/")
            if relative == "manifest.json":
                if raw is not None or not entry.isfile() or not 0 < entry.size <= 16 * 1024 * 1024:
                    raise Failed("invalid scheduled manifest")
                raw = stream.extractfile(entry).read()
                roots.add(name)
            elif relative in members:
                if not entry.isfile():
                    raise Failed("invalid history member")
                roots.add(name)
                output = members[relative]
                output.parent.mkdir(parents=True, exist_ok=True)
                with output.open("xb") as dest:
                    shutil.copyfileobj(stream.extractfile(entry), dest)
    if not raw or len(roots) != 1 or not (root / database).is_file():
        raise Failed("missing scheduled history or manifest")
    manifest = json.loads(raw)
    if (manifest["archiveRoot"] not in roots or agent_ids(str(root / "openclaw.json")) != agents
            or [a["archivePath"] for a in manifest["assets"] if a["kind"] == "state"]
            != [manifest["archiveRoot"] + "/" + prefix]):
        raise Failed("scheduled history layout differs")
    created = datetime.fromisoformat(manifest["createdAt"].replace("Z", "+00:00"))
    inventory = manifest_inventory(raw, namespace, point)
    if inventory is None or created.tzinfo is None:
        raise Failed("unsupported scheduled inventory")
    checked = check_history(root, namespace, point, capture=[int(created.timestamp() * 1000)])
    inventory["history"] = json.loads(history_receipt(namespace, point).read_text())
    return inventory, checked


def scheduled_capture(namespace, cli):
    # --output keeps the exact verified upload locally just for inspection.
    # Never unpack a payload, run restore or request retention here.
    with tempfile.TemporaryDirectory(prefix=".capture-", dir=HOME) as scratch:
        archive = Path(scratch) / "point.tar.gz"
        upload = json.loads(run(["backup", "create", "--verify", "--to", "offsite", "--namespace", namespace,
                                 "--output", str(archive), "--json"], cli=cli, timeout=3600))
        point, _ = verified_upload(upload, namespace)
        creation = creation_evidence(upload, namespace, point)
        if not creation:
            raise Failed("scheduled save lacks complete creation evidence")
        inventory, checked = scheduled_history(archive, namespace, point)
        inventory["creation"] = creation
        receipt = history_receipt(namespace, point).with_suffix(".capture")
        receipt.parent.mkdir(mode=0o700, exist_ok=True)
        if os.path.lexists(receipt):
            raise Failed("capture already exists")
        write_archive_record(receipt, inventory)
        sync_filesystem(receipt.parent)
        return {"result": "captured", "point": point, "history": checked}


def audit_history(namespace: str, cli: list, *, create: bool) -> dict:
    if create:
        upload = json.loads(run(["backup", "create", "--verify", "--to", "offsite", "--namespace", namespace,
                                 "--json"], cli=cli, timeout=3600))
        point, _ = verified_upload(upload, namespace)
    else:
        listing = json.loads(run(["backup", "list", "--from", "offsite", "--namespace", namespace, "--json"], cli=cli))
        if listing.get("namespace") != namespace:
            raise Failed("backup list returned a different namespace")
        keys = [row.get("key") for row in listing["backups"]]
        if not keys or not all(isinstance(k, str) and POINT.fullmatch(k) for k in keys):
            raise Failed("no valid offsite backup list for history verification")
        point = max(keys)
        receipt = history_receipt(namespace, point)
        if receipt.is_file() and not receipt.is_symlink():
            saved = json.loads(receipt.read_text())
            if (not SHA256.fullmatch(saved["digest"]) or type(saved["messages"]) is not int
                    or type(saved["stores"]) is not int):
                raise Failed("invalid history receipt")
            return {"result": "ok", "history": {"status": "already checked", "messages": saved["messages"]}}
    with tempfile.TemporaryDirectory(prefix=".openclaw-history-", dir=HOME) as target:
        fetch_point(namespace, point, cli, target)
        capture = []
        state, _, _ = state_asset(target, capture=capture)
        root = restored_path(Path(target).resolve(), Path(state).relative_to(target), directory=True)
        checked = check_history(root, namespace, point, capture=capture)
        inventory = recovery_inventory(target, namespace, point) if create else None
        if inventory is not None and (creation := creation_evidence(upload, namespace, point)):
            inventory["creation"] = creation
            path = history_receipt(namespace, point)
            inventory["history"] = json.loads(path.read_text())
            write_archive_record(path.with_suffix(".capture"), inventory)
        return {"result": "ok", "history": checked}


def workspace_paths(root: Path) -> tuple:
    return workspace_paths_from_source(restored_path(root, Path("openclaw.json")), root)


def workspace_paths_from_source(config_path: Path, root: Path) -> tuple:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    agents = config.get("agents") or {}
    entries = [agents.get("defaults") or {}, *(agents.get("entries") or {}).values(),
               *(agents.get("list") or [])]
    return tuple(source_relative(entry["workspace"], root) for entry in entries if entry.get("workspace"))


REEF_MOVE = "archive-4ef9c042-3608-4e9f-a460-752646cf75ce"
MOVE_FILE = REEF_MOVE + ".state.tar"
REEF_HANDOVER = "archive-0ca4333b-a0a5-4a0c-949c-12f4dd7b7691"


# A separate job and fence for an explicit historical restore. It must
# never claim that the historical point matches the current live files.
REEF_SNAPSHOT = "archive-33b05f20-8e73-4d46-a0b6-20178775c1dd"


def reef_point(key):
    return (isinstance(key, str) and POINT.fullmatch(key)
            and "20261229T044330Z" <= key[:16] <= "20261229T044833Z")


def reef_saved_snapshot(cli):
    raw = json.loads(run(["backup", "list", "--from", "offsite", "--namespace", REEF_HANDOVER, "--json"], cli=cli))
    if raw.get("namespace") != REEF_HANDOVER or len(raw.get("backups", [])) != 1:
        raise Failed("ambiguous Reef recovery point")
    item = raw["backups"][0]
    key, size = item.get("key"), item.get("storedBytes")
    if not reef_point(key) or type(size) is not int or not 0 < size < shutil.disk_usage(HOME).free:
        raise Failed("invalid Reef recovery point")
    with tempfile.TemporaryDirectory(prefix=".reef-verify-", dir=HOME) as target:
        fetch_point(REEF_HANDOVER, key, cli, target)
        state, evidence = inspect_archive(target, portable=True, transfer=REEF_HANDOVER)
        payload = worktree_payload_path(state, REEF_HANDOVER)
        count = 0
        if has_worktree_payload(payload):
            with payload.open("rb") as stream:
                saved = worktree_members(stream)
            with tempfile.TemporaryDirectory(dir=HOME, prefix=".reef-work-") as scratch:
                extract_archive_worktrees(payload, Path(scratch), saved)
            count = saved[1]
        elif worktree_names(WORKTREES):
            raise Failed("the offsite copy is missing the worktree payload")
        if evidence["knowledge_stores"] < 1 or not evidence["lossless"]:
            raise Failed("incomplete Reef history")
        return dict(evidence, result="ok", inspection="storage", point=key, stored_bytes=size,
                    worktree_entries=count, recovery_namespace=REEF_HANDOVER)


def portable_link(root, path, target):
    if not os.path.isabs(target):
        return target
    # Map only canonical, internal links. Never follow an absolute link
    # into the running home during verification on either host.
    absolute = Path(target)
    if (not absolute.is_relative_to(root) or ".." in absolute.parts
            or str(absolute) != target or not absolute.resolve().is_relative_to(root)):
        raise Failed("nonportable stopped link")
    return os.path.relpath(absolute, path.parent)



@contextmanager
def stopped_state(namespace, *, trial=False):
    # Carry the exact stopped tree, including empty directories and workspace
    # metadata, through the normal encrypted backup. Work disk travels separately.
    if namespace not in (REEF_MOVE, REEF_HANDOVER):
        yield
        return
    live = Path(LIVE)
    linked = live / (namespace + ".state.tar")
    workspaces = workspace_paths(live)
    payload = worktree_payload_path(live, namespace)

    def include(member):
        rel = Path(member.name)
        if live / rel == payload or (regenerable(rel) and not any(
                rel.is_relative_to(w) or w.is_relative_to(rel) for w in workspaces)):
            return None
        if member.issym():
            if namespace == REEF_HANDOVER:
                member.linkname = portable_link(live, live / rel, member.linkname)
            if os.path.isabs(member.linkname) or not (live / rel).resolve().is_relative_to(live):
                raise Failed("nonportable stopped link")
        elif not (member.isfile() or member.isdir()):
            raise Failed("unsupported stopped entry")
        # Store independent bytes for hard-linked regular files.
        bundle.inodes.clear()
        return member

    with tempfile.NamedTemporaryFile(dir=HOME) as scratch:
        with tarfile.open(fileobj=scratch, mode="w", dereference=False) as bundle:
            for item in sorted(live.iterdir()):
                bundle.add(item, arcname=item.name, filter=include)
        scratch.flush()
        if trial:
            with tempfile.TemporaryDirectory(dir=HOME) as probe:
                root = Path(probe) / "state"
                root.mkdir()
                os.link(scratch.name, root / linked.name)
                unpack_stopped(root, namespace)
            yield
            return
        os.link(scratch.name, linked)
        try:
            yield
        finally:
            if not linked.is_symlink() and linked.samefile(scratch.name):
                linked.unlink()


def unpack_stopped(root, namespace=REEF_MOVE):
    bundle = restored_path(root, Path(namespace + ".state.tar"))
    stage = Path(tempfile.mkdtemp(dir=root.parent))
    folders = {stage}
    links = []
    with tarfile.open(bundle, mode="r:") as stream:
        for item in stream:
            rel = Path(item.name)
            path = stage / rel
            if (not rel.parts or rel.is_absolute() or ".." in rel.parts or path.parent not in folders
                    or item.name != rel.as_posix()):
                raise Failed("unsafe stopped path")
            if item.isdir():
                path.mkdir(mode=0o700)
                folders.add(path)
            elif item.isfile():
                with stream.extractfile(item) as source, path.open("xb") as output:
                    os.fchmod(output.fileno(), item.mode & 0o700)
                    shutil.copyfileobj(source, output)
            elif item.issym() and not os.path.isabs(item.linkname):
                path.symlink_to(item.linkname)
                links.append(path)
            else:
                raise Failed("unsupported stopped member")
    if any(not link.resolve().is_relative_to(stage) for link in links):
        raise Failed("unsafe stopped link")
    payload = worktree_payload_path(root, namespace)
    if has_worktree_payload(payload):
        os.link(payload, stage / payload.name)
    return stage


def inspect_archive(target: str, *, portable: bool, worktree_namespace: str | None = None,
                    transfer: str | None = None) -> tuple:
    source_paths = []
    state, assets, outside = state_asset(target, source_paths)
    source = source_paths[0]
    if not isinstance(source, str) or not Path(source).is_absolute() or source == "/":
        raise Failed("the manifest does not name the source state folder")
    if portable and (outside or Path(source) != Path(LIVE)):
        raise Failed("the archive has external state or a different service home")
    root = restored_path(Path(target).resolve(), Path(state).relative_to(target), directory=True)
    # SQLite inspection can create sidecars. Bind both hosts to the same
    # unmodified extracted bytes before opening any database.
    supplemented = transfer in (REEF_MOVE, REEF_HANDOVER)
    if supplemented:
        root = unpack_stopped(root, transfer)
        stopped_digest = fingerprint(root, [root])
    restored_assets = []
    evidence = {"assets": assets, **recovery_components(root, Path(source), restored_assets)}
    if worktree_namespace is not None:
        live = Path(LIVE)
        source_assets = []
        recovery_components(live, live, source_assets)
        if fingerprint(root, restored_assets, allow_links=False, durable_only=True) != fingerprint(
                live, source_assets, allow_links=False, durable_only=True):
            raise Failed("the backup omits or changes stopped Knowledge or Lossless data")
        workspaces = workspace_paths(live)
        payload = worktree_payload_path(root, worktree_namespace)
        if fingerprint(root, [root], durable_only=True, workspaces=workspaces, excluded_path=payload) != fingerprint(
                live, [live], durable_only=True, workspaces=workspaces, map_live_links=transfer == REEF_HANDOVER):
            raise Failed("the backup omits or changes stopped workspace or other agent state")
        evidence["worktree_entries"] = verify_archive_worktrees(payload)
    if portable:
        evidence["sha256"] = stopped_digest if supplemented else fingerprint(root, [root])
    return root, evidence


def fetch_point(namespace, point, cli, target, env=None, *, timeout=3600):
    run(["backup", "restore", "--from", "offsite", "--namespace", namespace,
         point, "--target", target], cli=cli, env=env, timeout=timeout)


def destination_identity():
    instance = subprocess.run(["/usr/bin/cloud-init", "query", "instance_id"], check=True,
                              capture_output=True, text=True, timeout=15)
    return socket.gethostname(), instance.stdout.strip()


def require_sqlite_capture(job):
    # The trusted sender checks the captured point, not the source's current
    # default. Native restore can import PostgreSQL BEFORE returning files.
    record = job["capture"]
    creation = record["creation"]
    if (creation["namespace"] != job["namespace"] or creation["point"] != job["point"]
            or type(creation["stored_bytes"]) is not int or creation["stored_bytes"] <= 0
            or type(creation["skipped_transcripts"]) is not int or creation["skipped_transcripts"] != 0):
        raise Failed("incomplete source capture")
    binding = {key: job[key] for key in ("source_id", "namespace", "point", "account", "prefix")}
    if (record.get("binding") != binding or record.get("namespace") != job["namespace"]
            or record.get("point") != job["point"] or not SHA256.fullmatch(record["manifest_sha256"])
            or record.get("postgresSnapshots") != []
            or record.get("postgresAnchors", []) != [] or record.get("profile") is not None
            or not isinstance(record.get("sqliteSnapshots"), list)
            or not any(item["role"] == "agent" for item in record["sqliteSnapshots"])
            or not any(item["role"] == "global" for item in record["sqliteSnapshots"])):
        raise Failed("an exact SQLite-only capture is required")


def validate_delivery(job):
    import uuid

    source = job["namespace"]
    match = re.fullmatch(r"prod-gw-([bc][0-9abcdefghjkmnpqrstvwxyz]{5})-[0-9]{2}", source)
    target = job["target"]
    point = job["point"]
    if (os.geteuid() == 0 or not match or not POINT.fullmatch(point) or not point.isascii()
            or not re.fullmatch(r"prod-gw-[bc][0-9abcdefghjkmnpqrstvwxyz]{5}-[0-9]{2}", target)
            or target == source or job["source_id"] == job["target_id"]
            or not re.fullmatch(r"[0-9a-f]{32}", job["account"])
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", job["prefix"])
            or type(job["expires"]) is not int or job["expires"] <= time.time()):
        raise Failed("invalid new machine restore")
    for key in ("job", "source_id", "target_id"):
        if str(uuid.UUID(job[key])) != job[key]:
            raise Failed("invalid restore identity")
    require_sqlite_capture(job)
    return match


def empty_target(job):
    match = validate_delivery(job)
    if destination_identity() != (job["target"], job["target_id"]) or job["expires"] <= time.time():
        raise Failed("wrong restore destination")
    home = Path(HOME)
    stage = home / ".arcforge-recovery"
    if home.resolve() != home or os.path.lexists(LIVE) or os.path.lexists(stage):
        raise Failed("new machine must be empty")
    return match, stage


def restore_new_machine(job):
    """Receive an already authorized, temporary reader. Never start or switch a Gateway."""
    match, stage = empty_target(job)
    source, target, point = job["namespace"], job["target"], job["point"]

    # Construct only the stock R2 location. Never load the source's plugins,
    # pass a writer or interpolate credentials into argv or a saved manifest.
    secrets = {}

    def reference(field):
        value = job["reader"][field]
        if not isinstance(value, str) or not value.strip():
            raise Failed("missing recovery secret")
        name = "ARC_RESTORE_" + field.upper()
        secrets[name] = value
        return {"source": "env", "provider": "default", "id": name}

    location = {"provider": "r2", "settings": {
        "accountId": job["account"], "bucket": match[1] + "-gw-backups", "prefix": job["prefix"],
        "accessKeyId": reference("accessKeyId"), "secretAccessKey": reference("secretAccessKey"),
        "sessionToken": reference("sessionToken")}, "encryption": {"passphrase": reference("passphrase")}}
    binary = shutil.which("openclaw")
    if not binary or not os.path.isabs(binary):
        raise Failed("OpenClaw is unavailable")

    # mkdir reserves a single attempt. On interruption keep the directory
    # for reconciliation. A partial restore never has a completed receipt.
    stage.mkdir(mode=0o700)
    write_archive_record(stage / "attempt.json", {"job": job["job"], "target_id": job["target_id"]})
    sync_filesystem(stage)
    with tempfile.TemporaryDirectory(dir=stage) as scratch:
        config = Path(scratch) / "storage.json"
        config.write_text(json.dumps({"storage": {"locations": {"offsite": location}}}))
        env = dict(secrets, HOME=scratch, PATH=os.environ["PATH"], TMPDIR=scratch,
                   OPENCLAW_CONFIG_PATH=str(config), OPENCLAW_STATE_DIR=str(Path(scratch) / "cli"), **QUIET)
        extracted = Path(scratch) / "extracted"
        remaining = job["expires"] - time.time()
        if remaining <= 0:
            raise Failed("restore expired")
        fetch_point(source, point, [binary], str(extracted), env=env, timeout=min(3600, remaining))
        paths = []
        state, assets, outside = state_asset(str(extracted), paths, capture=[])
        inventory = recovery_inventory(extracted, source, point)
        if inventory is None or inventory != {k: v for k, v in job["capture"].items() if k not in ("binding", "creation", "history")}:
            raise Failed("restored manifest differs from the selected capture")
        if outside or paths != [LIVE]:
            raise Failed("unsupported source layout")
        root = restored_path(extracted, Path(state).relative_to(extracted), directory=True)
        history = "unverified"
        if "history" in job["capture"]:
            expected = job["capture"]["history"]
            actual = history_snapshot(root)
            if order_hash(actual) != order_hash(expected) or actual["stores"] != 1:
                raise Failed("restored history differs from the selected capture")
            history = "matched" if actual["messages"] else "empty"
        digest = fingerprint(root, [root], allow_links=False)
        config_path = restored_path(root, Path("openclaw.json"))
        agents = agent_ids(str(config_path))
        if len(agents) != 1 or not AGENT_ID.fullmatch(agents[0]):
            raise Failed("one agent is required")
        for workspace in workspace_paths_from_source(config_path, Path(LIVE)):
            restored_path(root, workspace, directory=True)
        if (destination_identity() != (target, job["target_id"]) or os.path.lexists(LIVE)
                or job["expires"] <= time.time()):
            raise Failed("restore target or authorization changed")
        root.rename(stage / "state")
    receipt = {key: job[key] for key in ("job", "namespace", "point", "source_id", "target", "target_id")}
    receipt.update(result="staged", sha256=digest, assets=assets, history=history,
                   account=job["account"], prefix=job["prefix"])
    sync_filesystem(stage)
    write_archive_record(stage / "staged.json", receipt)
    sync_filesystem(stage)
    return {"result": "staged", "assets": assets, "history": history}


def openssl(args, data=b"", fds=()):
    return subprocess.run(["/usr/bin/openssl", *args], input=data, pass_fds=fds, check=True,
                          env={"PATH": "/usr/bin:/bin"}, capture_output=True, timeout=30).stdout


def order_hash(order):
    return hashlib.sha256(json.dumps(order, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def seal_delivery(request):
    # recipient and order come over the authenticated job channel. The sender
    # independently supplies the approved order and pinned recipient digest.
    job, recipient = request["job"], request["recipient"]
    validate_delivery(job)
    order = {k: v for k, v in job.items() if k != "reader"}
    cert = recipient["certificate"].encode("ascii")
    if (recipient["order"] != order_hash(order)
            or hashlib.sha256(cert).hexdigest() != request["pin"]):
        raise Failed("wrong recipient")
    with tempfile.TemporaryFile() as public:
        public.write(cert)
        public.seek(0)
        sealed = openssl(["cms", "-encrypt", "-binary", "-aes-256-gcm", "-outform", "DER",
                          "-recip", f"/proc/self/fd/{public.fileno()}", "-keyopt", "rsa_padding_mode:oaep"],
                         json.dumps(job).encode(), (public.fileno(),))
    return {"sealed": base64.b64encode(sealed).decode(), "sha256": hashlib.sha256(sealed).hexdigest()}


def receive_delivery(order, exchange):
    empty_target(order)
    if "reader" in order:
        raise Failed("reader must be sealed")
    # No persisted key or listener. Only the admitted duplex job can respond.
    key = os.memfd_create("delivery")
    try:
        path = f"/proc/self/fd/{key}"
        cert = openssl(["req", "-x509", "-newkey", "rsa:3072", "-nodes", "-days", "1",
                        "-subj", "/CN=recovery", "-keyout", path], fds=(key,))
        with delivery_deadline(order["expires"]):
            envelope = exchange({"certificate": cert.decode("ascii"), "order": order_hash(order)})
        sealed = base64.b64decode(envelope["sealed"], validate=True)
        if hashlib.sha256(sealed).hexdigest() != envelope["sha256"]:
            raise Failed("delivery changed")
        raw = openssl(["cms", "-decrypt", "-binary", "-inform", "DER", "-inkey", path], sealed, (key,))
        job = json.loads(raw)
        if order_hash({k: v for k, v in job.items() if k != "reader"}) != order_hash(order):
            raise Failed("unexpected recovery order")
    finally:
        os.close(key)
    return restore_new_machine(job)


@contextmanager
def delivery_deadline(expires):
    def expired(*_):
        raise Failed("recipient expired")

    remaining = min(300, expires - time.time())
    if remaining <= 0:
        raise Failed("delivery expired")
    previous = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, remaining)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def private_boot(request):
    stage = Path(HOME) / ".arcforge-recovery"
    receipt = json.loads(restored_path(stage, Path("staged.json")).read_text())
    identity = (receipt["target"], receipt["target_id"])
    root = restored_path(stage, Path("state"), directory=True)

    def check():
        if (os.geteuid() == 0 or os.path.lexists(LIVE) or destination_identity() != identity
                or {name for _, name in socket.if_nameindex()} != {"lo"}
                or request["reader_closed"] is not True or receipt["result"] != "staged"
                or request["job"] != receipt["job"] or request["target_id"] != receipt["target_id"]
                or request["sha256"] != receipt["sha256"] or type(request["expires"]) is not int
                or request["expires"] <= time.time()
                or fingerprint(root, [root], allow_links=False) != receipt["sha256"]):
            raise Failed("private startup refused")

    check()
    config = restored_path(root, Path("openclaw.json"))
    agents = agent_ids(str(config))
    if len(agents) != 1 or not AGENT_ID.fullmatch(agents[0]):
        raise Failed("unexpected agent")
    agent = agents[0]
    settings = json.loads(config.read_text())["agents"]
    workspace = (settings["entries"][agent].get("workspace")
                 or settings.get("defaults", {}).get("workspace") or LIVE + "/workspace")
    relative = source_relative(workspace, Path(LIVE))
    if relative != Path("workspace"):
        raise Failed("missing workspace")
    restored_path(root, relative, directory=True)
    binary = shutil.which("openclaw")
    if not binary or not os.path.isabs(binary):
        raise Failed("missing stock CLI")
    # The verified state stays untouched. Never run archived config, plugins,
    # channel credentials, queued work or service hooks in the probe.
    (stage / "boot-attempt").mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=stage) as home:
        state = Path(home) / ".openclaw"
        state.mkdir(mode=0o700)
        # Agent SQLite may include credentials. Keep the original databases
        # offline until separate verification and credential replacement.
        shutil.copytree(root / relative, state / relative, symlinks=True)
        if os.path.lexists(root / "knowledge"):
            shutil.copytree(restored_path(root, Path("knowledge"), directory=True),
                            state / "knowledge", symlinks=True)
        cfg = state / "openclaw.json"
        cfg.write_text(json.dumps({
            "gateway": {"mode": "local", "bind": "loopback",
                        "auth": {"mode": "token", "token": secrets.token_urlsafe(32)}},
            "agents": {"entries": {agent: {}}, "defaults": {"workspace": str(state / relative),
                                                           "heartbeat": {"every": "0m"}}},
            "plugins": {"enabled": False}, "hooks": {"enabled": False},
            "cron": {"enabled": False}, "browser": {"enabled": False}, "tools": {"deny": ["*"]}}))
        env = dict(HOME=home, PATH=os.environ["PATH"], TMPDIR=home, OPENCLAW_STATE_DIR=str(state),
                   OPENCLAW_CONFIG_PATH=str(cfg), **QUIET)
        check()
        gateway = subprocess.Popen([binary, "gateway", "--port", "19789"], env=env, cwd=home,
                                   start_new_session=True, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            with delivery_deadline(request["expires"]):
                wait_ready(env, 19789, gateway, cli=[binary])
            if agent_ids(str(cfg)) != agents or gateway.poll() is not None:
                raise Failed("private Gateway changed")
        finally:
            stop(gateway)
    check()
    result = {"result": "rpc-checked", "reply": "unverified", "history": receipt["history"]}
    write_archive_record(stage / "private.json", dict(result, job=receipt["job"], sha256=receipt["sha256"]))
    return result


def exchange_recipient(recipient):
    print(json.dumps(recipient), flush=True)
    return read_request()


def read_request():
    raw = sys.stdin.buffer.readline(131073)
    if len(raw) > 131072:
        raise Failed("oversized recovery request")
    return json.loads(raw)



def new_machine_command(action):
    try:
        request = read_request()
        if action == "--seal-recovery":
            result = seal_delivery(request)
        elif action == "--private-boot":
            result = private_boot(request)
        else:
            result = receive_delivery(request, exchange_recipient)
    except (Failed, OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, subprocess.SubprocessError):
        print(json.dumps({"result": "failed", "reason": "new machine recovery needs review"}))
        return 1
    print(json.dumps(result))
    return 0



def inspect_point(namespace: str, point: str, cli: list, *, portable: bool = False,
                  compare_live: bool = False, inspect_worktrees: bool = False) -> dict:
    # Use a separate prefix so another restore job cannot remove an active inspection.
    with tempfile.TemporaryDirectory(prefix=".openclaw-inspect-", dir=HOME) as target:
        fetch_point(namespace, point, cli, target)
        state, evidence = inspect_archive(target, portable=portable or inspect_worktrees,
                                          worktree_namespace=namespace if compare_live else None, transfer=namespace)
        if inspect_worktrees:
            payload = worktree_payload_path(state, namespace)
            if not has_worktree_payload(payload):
                raise Failed("the offsite copy is missing the worktree payload")
            with payload.open("rb") as stream:
                saved = worktree_members(stream)
            with tempfile.TemporaryDirectory(prefix=".openclaw-worktrees-drill-", dir=HOME) as scratch:
                extract_archive_worktrees(payload, Path(scratch), saved)
            evidence["worktree_entries"] = saved[1]
        return {"result": "ok", "inspection": "storage", "namespace": namespace, "point": point, **evidence}


def reef_idle_folder(live: Path):
    if (socket.gethostname() != "prod-gw-cw42km-02" or live != Path(HOME) / ".openclaw"
            or live.parent.resolve() != live.parent or live.is_symlink() or not live.is_dir()):
        raise Failed("Reef folder identity")
    state = gateway_service("show", "--property=LoadState,ActiveState,UnitFileState,MainPID")
    fields = dict(line.split("=", 1) for line in state.stdout.splitlines() if "=" in line)
    if (state.returncode not in (0, 4) or fields.get("LoadState") != "not-found"
            or fields.get("ActiveState") != "inactive" or fields.get("UnitFileState") or fields.get("MainPID") != "0"
            or os.path.lexists(live.parent / ".config/systemd/user/openclaw-gateway.service")):
        raise Failed("Reef replacement service is not idle")
    check_archive_worktree_mount(writable=True)
    info = live.lstat()
    if (info.st_uid != os.geteuid() or info.st_dev != live.parent.stat().st_dev or not stat.S_ISDIR(info.st_mode)
            or any(WORKTREES.iterdir()) or any(os.path.lexists(live / name) for name in (
                ".arcforge-unarchive.json", "openclaw.json", "agents", "knowledge", "workspace", "cron"))):
        raise Failed("Reef replacement has existing state")
    return info


def reef_save_folder(live, expected):
    import ctypes
    saved = live.parent / ".arcforge-reef-2779-before-recheck"
    current = reef_idle_folder(live)
    if not os.path.samestat(expected, current) or expected.st_ctime_ns != current.st_ctime_ns:
        raise Failed("Reef folder changed")
    # Linux RENAME_NOREPLACE keeps both paths intact if the destination exists.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(live), -100, os.fsencode(saved), 1):
        raise Failed("Reef original folder not saved")
    sync_filesystem(live.parent)
    if not os.path.samestat(expected, saved.lstat()) or os.path.lexists(live):
        raise Failed("Reef folder preservation needs review")


def stage_archive(namespace: str, point: str, digest: str, cli: list, storage_config: str) -> dict:
    live = Path(LIVE)
    marker = Path(".arcforge-unarchive.json")
    identity = {"namespace": namespace, "point": point, "sha256": digest}
    if live.is_symlink():
        raise Failed("the replacement service home is a symbolic link")
    unmarked = None
    if (namespace == REEF_SNAPSHOT and live.is_dir() and any(live.iterdir())
            and not os.path.lexists(live / marker)):
        unmarked = reef_idle_folder(live)
    elif live.is_dir() and any(live.iterdir()):
        current = restored_path(live, marker)
        if json.loads(current.read_text(encoding="utf-8")) != identity:
            raise Failed("the replacement already contains different agent state")
        sync_filesystem(live)
        finish_worktree_restore(identity)
        return {"result": "ok", "staged": False, **identity}

    with tempfile.TemporaryDirectory(prefix=".openclaw-unarchive-", dir=HOME) as scratch:
        target = os.path.join(scratch, "restored")
        isolated_cli = {**os.environ, "OPENCLAW_CONFIG_PATH": storage_config,
                        "OPENCLAW_STATE_DIR": os.path.join(scratch, "cli-state")}
        origin = namespace
        if namespace == REEF_SNAPSHOT:
            if not reef_point(point):
                raise Failed("invalid Reef recovery point")
            origin = REEF_HANDOVER
        fetch_point(origin, point, cli, target, env=isolated_cli)
        state, evidence = inspect_archive(target, portable=True, transfer=origin)
        if evidence["sha256"] != digest:
            raise Failed("the replacement recovery payload differs from the verified archive")
        if namespace == REEF_SNAPSHOT:
            payload = worktree_payload_path(state, origin)
            if has_worktree_payload(payload):
                # Keep the custody marker bound to the new job.
                os.link(payload, worktree_payload_path(state, namespace))
                payload.unlink()
        if unmarked is not None:
            reef_save_folder(live, unmarked)
        restore_archive_worktrees(state, identity)
        receipt = state / marker
        if receipt.is_symlink():
            raise Failed("the archive restoration receipt is a symbolic link")
        receipt.write_text(json.dumps(identity), encoding="utf-8")
        sync_filesystem(state)
        # State and scratch both live on the replacement's home filesystem.
        os.replace(state, live)
        sync_filesystem(live)
        finish_worktree_restore(identity)
    return {"result": "ok", "staged": True, **identity}


def gateway_service(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args, "openclaw-gateway.service"],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          check=False, timeout=120, text=True)


def archive_gateway_epoch() -> str:
    state = gateway_service("show", "--property=ActiveState,UnitFileState,ActiveEnterTimestampMonotonic")
    values = dict(line.split("=", 1) for line in state.stdout.splitlines() if "=" in line)
    if state.returncode or values.get("ActiveState") != "inactive" or values.get("UnitFileState") != "disabled":
        raise Failed("the Gateway service is not inactive and disabled")
    epoch = values.get("ActiveEnterTimestampMonotonic", "")
    if not epoch.isdecimal():
        raise Failed("the Gateway service activation timestamp is unavailable")
    return epoch


def worktree_mount_verified() -> bool:
    try:
        entries = [line.partition("#")[0].split() for line in FSTAB.read_text().splitlines()]
        configured = [entry for entry in entries if len(entry) >= 3 and entry[1] == str(WORKTREES)]
        if len(configured) != 1 or configured[0][2] != "btrfs":
            return False
        source = configured[0][0]
        probe = subprocess.run(
            ["/usr/bin/findmnt", "--json", "--mountpoint", str(WORKTREES),
             "--output", "SOURCE,FSTYPE,FSROOT,UUID"],
            capture_output=True, text=True, timeout=10,
        )
        if probe.returncode:
            return False
        mounts = json.loads(probe.stdout)["filesystems"]
        if len(mounts) != 1 or mounts[0]["fstype"] != "btrfs" or mounts[0]["fsroot"] != "/":
            return False
        mount = mounts[0]
        if source == WORKTREE_IMAGE:
            match = re.fullmatch(r"/dev/(loop[0-9]+)", mount["source"])
            if not match:
                return False
            backing = BLOCK_DEVICES / match[1] / "loop" / "backing_file"
            return backing.read_bytes() == os.fsencode(source) + b"\n"
        if source != f"LABEL={WORKTREE_LABEL}":
            return False
        filesystem = str(mount.get("uuid") or "")
        if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", filesystem):
            return False
        members = BTRFS_FILESYSTEMS / filesystem / "devices"
        expected = (DISK_LABELS / WORKTREE_LABEL).resolve(strict=True)
        mounted = Path(mount["source"]).resolve(strict=True)
        return all((members / device.name).resolve(strict=True) ==
                   (BLOCK_DEVICES / device.name).resolve(strict=True)
                   for device in (expected, mounted))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return False


def check_archive_worktree_mount(*, writable: bool | None = None) -> None:
    if WORKTREES.is_symlink() or not WORKTREES.is_dir() or not worktree_mount_verified():
        raise Failed("mount and verify the separate worktree filesystem before archiving this server")
    correct_mode = False
    for line in MOUNTINFO.read_bytes().splitlines():
        fields = line.split()
        target = re.sub(rb"\\([0-7]{3})", lambda match: bytes([int(match[1], 8)]), fields[4])
        if target.startswith(os.fsencode(WORKTREES) + b"/"):
            raise Failed("the worktree filesystem contains a separate nested mount")
        if target == os.fsencode(WORKTREES):
            mode = b"rw" if writable else b"ro"
            correct_mode = mode in fields[5].split(b",") and mode in fields[-1].split(b",")
    if writable is not None and not correct_mode:
        raise Failed("the worktree filesystem is not in the required read/write mode")


def set_worktree_freeze(namespace: str, *, freeze: bool) -> dict:
    """A root-only operation on the exact provisioned worktree mount and its boot entry."""
    if os.geteuid() != 0:
        raise Failed("worktree freeze and thaw require the archive host role")
    record = WORKTREE_FREEZE_RECORD
    saved = json.loads(record.read_text()) if record.exists() else None
    if saved is not None and saved.get("namespace") != namespace:
        raise Failed("the worktree filesystem is held by a different archive")
    if not freeze and saved is None:
        return {"result": "ok", "changed": False}
    check_archive_worktree_mount()
    lines = FSTAB.read_text().splitlines(keepends=True)
    matches = [index for index, line in enumerate(lines)
               if line.partition("#")[0].split()[1:3] == [str(WORKTREES), "btrfs"]]
    if len(matches) != 1:
        raise Failed("the worktree boot mount entry is not unique")
    index = matches[0]
    entry = lines[index]
    if saved is None:
        check_archive_worktree_mount(writable=True)
        options = list(re.finditer(r"\S+", entry.partition("#")[0]))[3]
        original = options.group().split(",")
        if "ro" in original:
            raise Failed("the worktree boot mount is already read-only")
        frozen_options = ",".join([*(option for option in original if option != "rw"), "ro"])
        saved = {"namespace": namespace, "original": entry,
                 "frozen": entry[:options.start()] + frozen_options + entry[options.end():]}
        write_archive_record(record, saved)
        sync_filesystem(record.parent)
    if entry not in (saved["original"], saved["frozen"]):
        raise Failed("the worktree boot mount entry changed during Archive")
    desired = saved["frozen"] if freeze else saved["original"]
    if entry != desired:
        lines[index] = desired
        with tempfile.NamedTemporaryFile(mode="w", dir=FSTAB.parent, delete=False) as pending:
            try:
                os.fchmod(pending.fileno(), stat.S_IMODE(FSTAB.stat().st_mode))
                pending.writelines(lines)
                pending.flush()
                os.fsync(pending.fileno())
                os.replace(pending.name, FSTAB)
            finally:
                Path(pending.name).unlink(missing_ok=True)
        sync_filesystem(FSTAB.parent)
    mount_options = "remount,ro" if freeze else "remount,rw"
    result = subprocess.run(["/usr/bin/mount", "-o", mount_options, str(WORKTREES)],
                            capture_output=True, timeout=120)
    if result.returncode:
        raise Failed("the worktree filesystem could not be remounted for Archive")
    check_archive_worktree_mount(writable=not freeze)
    if not freeze:
        record.unlink()
        sync_filesystem(record.parent)
    return {"result": "ok", "changed": True}


def sync_filesystem(path: Path) -> None:
    result = subprocess.run(["/usr/bin/sync", "-f", str(path)], capture_output=True, timeout=3600)
    if result.returncode:
        raise Failed("the archive filesystem could not be synced")


def check_worktree_root() -> None:
    # The team role recreates the mounted root with the service owner and mode 0700.
    info = WORKTREES.stat()
    if (info.st_uid != os.geteuid() or info.st_gid != os.getegid()
            or stat.S_IMODE(info.st_mode) != 0o700 or os.listxattr(WORKTREES)):
        raise Failed("the worktree root differs from the provisioned permissions or has extra attributes")


def worktree_names(root: Path, *, staging: bool = False) -> list[str]:
    names = sorted((path.name for path in root.iterdir()), key=os.fsencode)
    if WORKTREE_STAGE in names:
        if not staging:
            raise Failed("the worktree filesystem has an unfinished restore")
        names.remove(WORKTREE_STAGE)
    return names


def worktree_members(stream) -> tuple[str, int, list[str]]:
    """Compare archive semantics without depending on tar padding or sparse block layout."""
    digest = hashlib.sha256()
    seen = {}
    roots = []
    try:
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            for member in archive:
                name = member.name
                path = Path(name)
                if (not path.parts or path.is_absolute() or ".." in path.parts
                        or path.as_posix() != name or name in seen
                        or path.parts[0] == WORKTREE_STAGE
                        or (path.parent != Path(".") and seen.get(path.parent.as_posix()) != tarfile.DIRTYPE)
                        or member.uid != 0 or member.gid != 0 or member.mode & 0o6000
                        or member.type not in (tarfile.REGTYPE, tarfile.DIRTYPE, tarfile.SYMTYPE, tarfile.LNKTYPE)):
                    raise Failed("the worktree archive contains an unsupported entry")
                if member.islnk() and seen.get(member.linkname) != tarfile.REGTYPE:
                    raise Failed("the worktree archive has a hardlink without its original file")
                if path.parent == Path("."):
                    roots.append(name)
                seen[name] = member.type
                metadata = {key: value for key, value in member.pax_headers.items()
                            if key.startswith(("SCHILY.acl.", "SCHILY.xattr."))}
                modified = member.pax_headers.get("mtime", str(member.mtime))
                content = None
                if member.isfile():
                    with archive.extractfile(member) as source:
                        content = hashlib.file_digest(source, "sha256").hexdigest()
                digest.update(json.dumps([name, member.type.decode("ascii"), member.linkname,
                                          member.mode, modified, member.size, metadata, content],
                                         sort_keys=True).encode() + b"\n")
    except (tarfile.TarError, EOFError, ValueError) as exc:
        raise Failed("the worktree archive could not be read") from exc
    return digest.hexdigest(), len(seen), roots


WORKTREE_TAR_METADATA = ["--acls", "--xattrs", "--xattrs-include=*"]
WORKTREE_TAR = ["/usr/bin/timeout", "3600", "/usr/bin/tar"]


@contextmanager
def worktree_tar(root: Path, names: list[str], output):
    def verify_entry(path):
        info = path.lstat()
        if (info.st_uid != os.geteuid() or info.st_gid != os.getegid()
                or info.st_mode & 0o6000
                or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode))):
            raise Failed("the worktree filesystem contains a file that cannot be restored by the service user")
        if stat.S_ISDIR(info.st_mode):
            for child in path.iterdir():
                verify_entry(child)

    with tempfile.TemporaryFile() as paths:
        for name in names:
            verify_entry(root / name)
            paths.write(os.fsencode(name) + b"\0")
        paths.seek(0)
        args = [*WORKTREE_TAR, "--create", "--file=-", "--format=pax", "--sparse",
                *WORKTREE_TAR_METADATA, "--sort=name", "--numeric-owner", "--owner=0", "--group=0",
                "--pax-option=delete=atime,delete=ctime", "-C", str(root), "--null", "-T", "-"]
        with subprocess.Popen(args, stdin=paths, stdout=output, stderr=subprocess.DEVNULL,
                              env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}) as tar:
            try:
                yield tar.stdout
                if tar.wait():
                    raise Failed("the worktree filesystem could not be saved in archive scratch")
            finally:
                if tar.poll() is None:
                    tar.kill()


def worktree_fingerprint(root: Path, names: list[str]) -> tuple[str, int, list[str]]:
    with worktree_tar(root, names, subprocess.PIPE) as stream:
        result = worktree_members(stream)
        while stream.read(65536):
            pass  # Let tar finish writing the end-of-archive padding.
        return result


def worktree_payload_path(root: Path, namespace: str) -> Path:
    return root / WORKTREE_PAYLOAD.format(namespace=namespace)


def has_worktree_payload(payload: Path) -> bool:
    if payload.is_symlink() or (payload.exists() and not payload.is_file()):
        raise Failed("the archived worktree payload is not a regular file")
    return payload.is_file()


def verify_archive_worktrees(payload: Path) -> int:
    check_archive_worktree_mount(writable=False)
    check_worktree_root()
    names = worktree_names(WORKTREES)
    if not has_worktree_payload(payload):
        if names:
            raise Failed("the offsite copy is missing the worktree payload")
        return 0  # Early Archive points were allowed only with an empty worktree disk.
    with payload.open("rb") as stream:
        saved = worktree_members(stream)
    if saved != worktree_fingerprint(WORKTREES, names):
        raise Failed("the offsite copy differs from the stopped worktree filesystem")
    return saved[1]


def extract_archive_worktrees(payload: Path, directory: Path, saved: tuple) -> None:
    result = subprocess.run(
        [*WORKTREE_TAR, "--extract", "--file", str(payload), "--same-permissions", "--no-same-owner",
         *WORKTREE_TAR_METADATA, "-C", str(directory)],
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if result.returncode or saved != worktree_fingerprint(directory, worktree_names(directory)):
        raise Failed("the worktree files could not be restored and verified")


def restore_archive_worktrees(state: Path, identity: dict) -> None:
    check_archive_worktree_mount(writable=True)
    check_worktree_root()
    payload = worktree_payload_path(state, identity["namespace"])
    if not has_worktree_payload(payload):
        if worktree_names(WORKTREES):
            raise Failed("the replacement worktree filesystem is not empty")
        return
    with payload.open("rb") as stream:
        saved = worktree_members(stream)

    stage = WORKTREES / WORKTREE_STAGE
    names = worktree_names(WORKTREES, staging=True)
    # A retry after promotion but before committing the state may find the whole disk in place.
    if not stage.exists() and not stage.is_symlink() and names:
        if saved != worktree_fingerprint(WORKTREES, names):
            raise Failed("the replacement worktree filesystem already contains different data")
        sync_filesystem(WORKTREES)
        payload.unlink()
        return
    if not stage.exists() and not stage.is_symlink():
        stage.mkdir(0o700)
    if stage.is_symlink() or not stage.is_dir():
        raise Failed("the worktree restore scratch is not a directory")
    intent = stage / "intent.json"
    ready = stage / "ready"
    files = stage / "files"
    if not os.path.lexists(intent) and not names:
        # The only pre-intent file is our private atomic write. No files can have
        # been extracted yet. Recover a process interrupted while creating it.
        pending = stage / ".intent.pending"
        if set(stage.iterdir()) <= {pending}:
            pending.unlink(missing_ok=True)
            write_archive_record(intent, identity, pending_path=pending)
    marker = restored_path(stage, Path(intent.name))
    if json.loads(marker.read_text(encoding="utf-8")) != identity:
        raise Failed("the replacement has worktree scratch for a different archive")
    if not ready.exists():
        if names:
            raise Failed("the replacement worktree filesystem is not empty")
        if files.exists():
            for parent, folders, _ in os.walk(files, followlinks=False):
                for folder in folders:
                    directory = Path(parent) / folder
                    if not directory.is_symlink():
                        directory.chmod(0o700)
            shutil.rmtree(files)
        files.mkdir(0o700)
        extract_archive_worktrees(payload, files, saved)
        sync_filesystem(WORKTREES)
        ready.touch(mode=0o600, exist_ok=False)
        sync_filesystem(WORKTREES)

    # Each rename stays on the mounted disk. Resume with the same point after a partial move.
    if sorted(names + worktree_names(files), key=os.fsencode) != saved[2]:
        raise Failed("the replacement worktree files conflict with the staged archive")
    for name in worktree_names(files):
        (files / name).rename(WORKTREES / name)
    check_archive_worktree_mount(writable=True)
    if saved != worktree_fingerprint(WORKTREES, worktree_names(WORKTREES, staging=True)):
        raise Failed("the replacement worktree files differ from the verified archive")
    sync_filesystem(WORKTREES)
    payload.unlink()
    # Leave the empty, identity-bound staging directory until state activation commits.
    # Deleting its files here could make a retry mistake a partial cleanup for old data.


def finish_worktree_restore(identity: dict) -> None:
    check_archive_worktree_mount(writable=True)
    stage = WORKTREES / WORKTREE_STAGE
    if not os.path.lexists(stage):
        return
    if stage.is_symlink() or not stage.is_dir():
        raise Failed("the worktree restore scratch is not a directory")
    if any(stage.iterdir()):
        marker = restored_path(stage, Path("intent.json"))
        if json.loads(marker.read_text(encoding="utf-8")) != identity:
            raise Failed("the replacement has worktree scratch for a different archive")
        files = stage / "files"
        if os.path.lexists(files):
            files.rmdir()
        (stage / "ready").unlink(missing_ok=True)
        marker.unlink()
    stage.rmdir()
    sync_filesystem(WORKTREES)


def remove_worktree_scratch(namespace: str) -> None:
    staged = Path(HOME) / ".arcforge" / f"{namespace}.worktrees.tar"
    linked = worktree_payload_path(Path(LIVE), namespace)
    if staged.is_file() and not staged.is_symlink():
        if linked.is_file() and not linked.is_symlink() and linked.samefile(staged):
            linked.unlink()
        staged.unlink()


@contextmanager
def capture_worktree_payload(namespace: str):
    names = worktree_names(WORKTREES)
    linked = worktree_payload_path(Path(LIVE), namespace)
    if os.path.lexists(linked):
        raise Failed("the agent state already contains an archive worktree payload")
    if not names:
        yield
        return
    scratch = Path(HOME) / ".arcforge" / f"{namespace}.worktrees.tar"
    with scratch.open("xb") as output:
        try:
            os.fchmod(output.fileno(), 0o600)
            with worktree_tar(WORKTREES, names, output):
                pass
            os.link(scratch, linked)
            yield
        finally:
            remove_worktree_scratch(namespace)


def write_archive_record(path: Path, record: dict, *, pending_path: Path | None = None) -> None:
    if pending_path is not None:
        pending = os.fdopen(os.open(pending_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w")
    else:
        pending = tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False)
        pending_path = Path(pending.name)
    with pending:
        try:
            json.dump(record, pending)
            pending.flush()
            os.fsync(pending.fileno())
            os.replace(pending_path, path)
        finally:
            pending_path.unlink(missing_ok=True)


def prepare_archive(namespace: str, cli=None) -> dict:
    custody = Path(HOME) / ".arcforge"
    receipt = custody / f"{namespace}.json"
    intent = custody / f"{namespace}.pending.json"
    check_archive_worktree_mount()
    check_worktree_root()
    worktree_names(WORKTREES)
    recovery = {}
    if namespace == REEF_SNAPSHOT:
        if (os.path.lexists(intent) or os.path.lexists(receipt)
                or gateway_service("is-active").stdout.strip() != "active"):
            raise Failed("handover needs running original")
        check_archive_worktree_mount(writable=True)
        recovery = reef_saved_snapshot(cli)
    if receipt.is_file():
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        if saved.get("namespace") != namespace:
            raise Failed("the previous archive receipt needs reconciliation")
        return {"result": "ok", "verified": True}
    first = not intent.is_file()
    if namespace == REEF_HANDOVER:
        if not first or gateway_service("is-active").stdout.strip() != "active":
            raise Failed("handover needs running original")
        with stopped_state(namespace, trial=True):
            pass
    if not first:
        original = json.loads(intent.read_text(encoding="utf-8"))
        if not valid_archive_intent(original, namespace):
            raise Failed("the archive cannot prove the original service state")
        remove_worktree_scratch(namespace)
    else:
        check_archive_worktree_mount(writable=True)
        enabled = gateway_service("is-enabled").stdout.strip()
        if enabled not in ("enabled", "disabled"):
            raise Failed("the Gateway service is not in a known state")
        active = gateway_service("is-active").stdout.strip() == "active"
        if namespace == REEF_SNAPSHOT and not active:
            raise Failed("handover needs running original")
        original = {**recovery, "namespace": namespace, "was_enabled": enabled == "enabled", "was_active": active}
        write_archive_record(intent, original)
        sync_filesystem(custody)
    try:
        if gateway_service("disable", "--now").returncode:
            raise Failed("the Gateway did not stop before archive capture")
        write_archive_record(intent, dict(original, service_epoch=archive_gateway_epoch()))
    except BaseException:
        if first:
            resume_after_archive(namespace)
        raise
    return {"result": "ok", "verified": False}


def valid_archive_intent(saved: dict, namespace: str) -> bool:
    return (saved.get("namespace") == namespace and type(saved.get("was_enabled")) is bool
            and type(saved.get("was_active")) is bool)


def verified_upload(backup: dict, namespace: str) -> tuple[str, int]:
    location = backup.get("location") if isinstance(backup, dict) else None
    if not isinstance(location, dict):
        raise Failed("offsite backup did not report a verified key")
    point = location.get("key")
    stored = location.get("storedBytes")
    if (location.get("namespace") != namespace or location.get("name") != "offsite"
            or type(stored) is not int or stored <= 0
            or not isinstance(point, str) or not POINT.fullmatch(point) or backup.get("verified") is not True):
        raise Failed("offsite backup did not report a verified key in the requested namespace")
    return point, stored


def capture_archive(namespace: str, cli: list) -> dict:
    custody = Path(HOME) / ".arcforge"
    receipt = custody / f"{namespace}.json"
    intent = custody / f"{namespace}.pending.json"
    check_archive_worktree_mount(writable=False)
    if receipt.is_file():
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        if (saved.get("namespace") != namespace or saved.get("inspection") != "storage"
                or not POINT.fullmatch(saved.get("point", "")) or not SHA256.fullmatch(saved.get("sha256", ""))
                or saved.get("service_epoch") != archive_gateway_epoch()):
            raise Failed("the previous archive receipt needs reconciliation")
        listing = json.loads(run(["backup", "list", "--from", "offsite", "--namespace", namespace, "--json"], cli=cli))
        if (listing.get("namespace") != namespace or not any(
                row.get("key") == saved["point"] and row.get("storedBytes") == saved.get("stored_bytes")
                for row in listing.get("backups", []))):
            raise Failed("the pinned archive is missing or its stored size changed")
        check = inspect_point(namespace, saved["point"], cli, portable=True, compare_live=True)
        if check["sha256"] != saved["sha256"] or saved["service_epoch"] != archive_gateway_epoch():
            raise Failed("the archive or its source service changed after verification")
        check_archive_worktree_mount(writable=False)
        if saved.get("worktree_entries") != check["worktree_entries"]:
            if "worktree_entries" in saved or check["worktree_entries"] != 0:
                raise Failed("the worktree verification changed after the archive receipt")
            saved["worktree_entries"] = 0
            write_archive_record(receipt, saved)
        sync_filesystem(custody)
        return saved

    original = json.loads(intent.read_text(encoding="utf-8")) if intent.is_file() else {}
    epoch = archive_gateway_epoch()
    if not valid_archive_intent(original, namespace) or original.get("service_epoch") != epoch:
        raise Failed("the Gateway stop for this archive needs reconciliation")
    if namespace == REEF_SNAPSHOT:
        if (original.get("recovery_namespace") != REEF_HANDOVER or not reef_point(original.get("point"))
                or not SHA256.fullmatch(original.get("sha256", "")) or original.get("was_active") is not True):
            raise Failed("invalid Reef recovery point")
        check_archive_worktree_mount(writable=False)
        write_archive_record(receipt, original)
        sync_filesystem(custody)
        return original
    with capture_worktree_payload(namespace), stopped_state(namespace):
        backup = json.loads(run(["backup", "create", "--to", "offsite", "--namespace", namespace,
                                 "--verify", "--json"], cli=cli, timeout=3600))
    point, stored = verified_upload(backup, namespace)
    if any(row.get("reason") == "vanished" for row in backup.get("skipped", [])):
        raise Failed("files disappeared during the final archive capture")
    result = inspect_point(namespace, point, cli, portable=True, compare_live=True)
    if epoch != archive_gateway_epoch():
        raise Failed("the Gateway restarted during archive verification")
    check_archive_worktree_mount(writable=False)
    result.update(original, stored_bytes=stored)
    write_archive_record(receipt, result)
    sync_filesystem(custody)
    return result


def resume_after_archive(namespace: str) -> dict:
    custody = Path(HOME) / ".arcforge"
    receipt = custody / f"{namespace}.json"
    intent = custody / f"{namespace}.pending.json"
    record = receipt if receipt.exists() else intent
    if record.exists():
        saved = json.loads(record.read_text(encoding="utf-8"))
        if not valid_archive_intent(saved, namespace):
            raise Failed("the archive cannot prove the original service state")
        check_archive_worktree_mount(writable=True)
        remove_worktree_scratch(namespace)
        args = (["enable", "--now"] if saved["was_active"] else ["enable"]) if saved["was_enabled"] else (
            ["start"] if saved["was_active"] else [])
        if args and gateway_service(*args).returncode:
            raise Failed("the original Gateway service could not be resumed")
        receipt.unlink(missing_ok=True)
        intent.unlink(missing_ok=True)
    return {"result": "ok", "namespace": namespace}


def moved(value, state: str, roots: tuple = ()):
    """Every path into the live state folder (or into roots) now points into state."""
    if isinstance(value, dict):
        return {k: moved(v, state, roots) for k, v in value.items()}
    if isinstance(value, list):
        return [moved(v, state, roots) for v in value]
    if isinstance(value, str):
        for live in (*roots, LIVE, "~/.openclaw"):
            if value == live or value.startswith(live + "/"):
                return state + value[len(live):]
    return value


def agent_ids(config_path: str) -> list:
    """Onboarding writes agents.entries.<id> (2026.10.9)."""
    with open(config_path) as f:
        return sorted(((json.load(f).get("agents") or {}).get("entries") or {}).keys())


def key_names(value) -> list:
    """The keys of a config section: names only, never a value."""
    return sorted(k for k in value if isinstance(k, str))[:100] if isinstance(value, dict) else []


# A stock agent id (docs/cli/agents.md); the role keeps it as the box's agent.
AGENT_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def tree(path: str) -> tuple:
    files = size = 0
    for root, _, names in os.walk(path):
        for n in names:
            p = os.path.join(root, n)
            if not os.path.islink(p):
                files += 1
                size += os.path.getsize(p)
    return files, size


def wait_ready(env: dict, port: int, gateway: subprocess.Popen, tries: int = 24, cli=None) -> None:
    cli = CLI if cli is None else cli
    for _ in range(tries):
        if gateway.poll() is not None:
            raise Failed(f"the throwaway Gateway exited {gateway.returncode} before it answered")
        probe = subprocess.run(cli + ["gateway", "status", "--require-rpc", "--port", str(port)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
        if probe.returncode == 0:
            return
        time.sleep(5)
    raise Failed(f"the throwaway Gateway did not answer RPC on port {port}")


def stop(gateway) -> None:
    if gateway is None:
        return
    # The whole group, also when the Gateway itself has exited: its children may not have.
    try:
        os.killpg(gateway.pid, signal.SIGTERM)
        try:
            gateway.wait(timeout=60)
        except subprocess.TimeoutExpired:
            os.killpg(gateway.pid, signal.SIGKILL)
            gateway.wait()
    except ProcessLookupError:  # it exited between poll() and killpg()
        pass


def switch(state: str, original: bytes, cli) -> None:
    """The restored state goes live; on any failure after the stop, the old folder comes back."""
    global LIVE_MOVED
    LIVE_MOVED = False
    before = LIVE + "-before-restore"
    with open(os.path.join(state, "openclaw.json"), "wb") as f:
        f.write(original)  # the paths of the live folder, not of the throwaway
    shutil.rmtree(before, ignore_errors=True)  # the last restore's copy; its safety backup is offsite
    run(["gateway", "stop"], cli=cli, timeout=120)
    try:
        os.rename(LIVE, before)
        LIVE_MOVED = True
        shutil.move(state, LIVE)
        run(["doctor", "--fix", "--non-interactive"], cli=cli)
        run(["gateway", "start"], cli=cli, timeout=120)
        probe_live(cli)
    except (Failed, OSError, subprocess.TimeoutExpired):
        roll_back(cli)
        raise


def probe_live(cli, tries: int = 24) -> None:
    for _ in range(tries):
        probe = subprocess.run(cli + ["gateway", "status", "--require-rpc"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=60, check=False)
        if probe.returncode == 0:
            return
        time.sleep(5)
    raise Failed("the restored Gateway did not answer RPC")


LIVE_MOVED = False


def roll_back(cli) -> None:
    """Put the folder from before the restore back and start the Gateway again."""
    subprocess.run(cli + ["gateway", "stop"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=120, check=False)
    before = LIVE + "-before-restore"
    if LIVE_MOVED and os.path.isdir(before):
        failed = LIVE + ".failed-restore"
        shutil.rmtree(failed, ignore_errors=True)
        if os.path.exists(LIVE):
            os.rename(LIVE, failed)
        os.rename(before, LIVE)
        shutil.rmtree(failed, ignore_errors=True)
    subprocess.run(cli + ["gateway", "start"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=120, check=False)


def on_signal(signum, frame):
    raise SystemExit(f"stopped by signal {signum}")


def main(argv: list) -> int:
    if argv == ["--isolated-boot"]:
        return subprocess.call([
            "/usr/bin/systemd-run", "--wait", "--pipe", "--quiet", "--collect",
            "--unit=arcforge-private-boot.service", "--uid=openclaw",
            "--property=RuntimeMaxSec=300", "--property=PrivateNetwork=yes",
            "--property=PrivateTmp=yes", "--property=NoNewPrivileges=yes",
            "--property=ProtectSystem=strict", "--property=UMask=0077",
            "--property=ReadWritePaths=/home/openclaw/.arcforge-recovery",
            "--property=InaccessiblePaths=-/run/user -/run/dbus -/run/docker.sock -/run/systemd/private",
            "--setenv=HOME=/home/openclaw", "/usr/bin/python3", "-I",
            "/usr/local/bin/openclaw-restore-test", "--private-boot"],
            env={"PATH": "/usr/bin:/bin"}, stderr=subprocess.DEVNULL)
    if len(argv) == 1 and argv[0] in ("--restore-new-machine", "--seal-recovery", "--private-boot"):
        return new_machine_command(argv[0])
    p = argparse.ArgumentParser()
    p.add_argument("--namespace", required=True)
    p.add_argument("--port", type=int)
    p.add_argument("--cli-json", type=json.loads, default=CLI)
    p.add_argument("--point", default="latest")
    p.add_argument("--sha256", default="")
    p.add_argument("--switch", action="store_true")
    p.add_argument("--inspect-only", action="store_true")
    p.add_argument("--inspect-worktrees", action="store_true")
    lifecycle = p.add_mutually_exclusive_group()
    lifecycle.add_argument("--prepare-archive", action="store_true")
    lifecycle.add_argument("--freeze-archive-worktrees", action="store_true")
    lifecycle.add_argument("--thaw-archive-worktrees", action="store_true")
    lifecycle.add_argument("--capture-archive", action="store_true")
    lifecycle.add_argument("--resume-archive", action="store_true")
    lifecycle.add_argument("--stage-archive")
    p.add_argument("--archive")
    lifecycle.add_argument("--history", choices=["scheduled", "now", "capture"])
    a = p.parse_args(argv)
    cli = a.cli_json
    archive = a.archive
    if a.history:
        if a.switch or archive or a.port or a.point != "latest" or a.inspect_only or a.inspect_worktrees or a.sha256:
            p.error("history verification must run alone")
        try:
            result = (scheduled_capture(a.namespace, cli) if a.history == "capture"
                      else audit_history(a.namespace, cli, create=a.history == "now"))
            print(json.dumps(result))
            return 0
        except Failed as exc:
            print(json.dumps({"result": "failed", "reason": str(exc)}))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, subprocess.TimeoutExpired,
                tarfile.TarError, EOFError):
            print(json.dumps({"result": "failed", "reason": "backup history verification could not finish"}))
        return 1
    if a.inspect_worktrees and (not a.inspect_only or not ARCHIVE_NAMESPACE.fullmatch(a.namespace)):
        p.error("--inspect-worktrees requires an Archive namespace and --inspect-only")
    if a.inspect_only and (a.switch or archive is not None or a.port is not None
                           or not POINT.fullmatch(a.point)):
        print(json.dumps({"result": "failed", "reason": "inspection needs one listed offsite backup key"}))
        return 1
    archive_host = (a.capture_archive or a.resume_archive or a.prepare_archive
                    or a.freeze_archive_worktrees or a.thaw_archive_worktrees)
    if archive_host and (a.inspect_only or a.switch or archive is not None or a.port is not None
                         or a.point != "latest" or not ARCHIVE_NAMESPACE.fullmatch(a.namespace)):
        print(json.dumps({"result": "failed", "reason": "archive capture needs its own namespace"}))
        return 1
    if a.stage_archive and (a.inspect_only or a.switch or archive is not None
                            or a.port is not None or not POINT.fullmatch(a.point)
                            or not SHA256.fullmatch(a.sha256)
                            or not ARCHIVE_NAMESPACE.fullmatch(a.namespace)
                            or not os.path.isabs(a.stage_archive)):
        print(json.dumps({"result": "failed", "reason": "archive staging needs the exact recovery point and storage config"}))
        return 1
    if not (a.inspect_only or archive_host or a.stage_archive) and a.port is None:
        p.error("--port is required when running a restore Gateway")
    if archive is not None and (not a.switch or not os.path.isabs(archive) or not archive.endswith(".tar.gz")
                                or not os.path.isfile(archive)):
        print(json.dumps({"result": "failed", "reason": "an import names one uploaded .tar.gz file and switches"}))
        return 1
    if a.switch and archive is None and not POINT.fullmatch(a.point):
        print(json.dumps({"result": "failed", "reason": "a restore names one listed backup key"}))
        return 1
    # A stopped run still cleans up (the finally below); a killed one is cleaned by the next run.
    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, on_signal)
    if a.inspect_only or archive_host or a.stage_archive:
        try:
            if a.stage_archive:
                result = stage_archive(a.namespace, a.point, a.sha256, cli, a.stage_archive)
            elif a.prepare_archive:
                result = prepare_archive(a.namespace, cli)
            elif a.freeze_archive_worktrees or a.thaw_archive_worktrees:
                result = set_worktree_freeze(a.namespace, freeze=a.freeze_archive_worktrees)
            elif a.capture_archive:
                result = capture_archive(a.namespace, cli)
            elif a.resume_archive:
                result = resume_after_archive(a.namespace)
            else:
                result = inspect_point(a.namespace, a.point, cli, inspect_worktrees=a.inspect_worktrees)
        except Failed as exc:
            print(json.dumps({"result": "failed", "reason": str(exc)}))
            return 1
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, subprocess.TimeoutExpired):
            print(json.dumps({"result": "failed", "reason": "the offsite recovery inspection could not finish"}))
            return 1
        print(json.dumps(result))
        return 0
    for old in os.listdir(HOME):
        if old.startswith(PREFIX):
            shutil.rmtree(os.path.join(HOME, old), ignore_errors=True)
    target = tempfile.mkdtemp(prefix=PREFIX, dir=HOME)
    gateway = None
    try:
        capture = [] if a.point == "latest" and archive is None else None
        upload = json.loads(run(["backup", "create", "--verify", "--to", "offsite", "--namespace", a.namespace,
                                 "--json"], cli=cli))
        fresh, _ = verified_upload(upload, a.namespace)
        if archive is None:
            point = fresh if a.point == "latest" else a.point
            run(["backup", "restore", "--from", "offsite", "--namespace", a.namespace, point, "--target", target],
                cli=cli)
        else:
            run(["backup", "verify", archive], cli=cli)
            run(["backup", "restore", archive, "--target", target], cli=cli)
        source = []
        state, assets, outside = state_asset(target, source, capture=capture)
        root = restored_path(Path(target).resolve(), Path(state).relative_to(target), directory=True)
        if a.switch and outside:
            raise Failed(f"the archive has {outside} parts outside the state folder; V0 restores the state folder only")
        roots = ()
        if archive is not None:
            if not isinstance(source[0], str) or not os.path.isabs(source[0]) or source[0].rstrip("/") in ("", HOME):
                raise Failed("the manifest does not name the state folder it came from")
            roots = (source[0].rstrip("/"),)
        config = os.path.join(state, "openclaw.json")
        if not os.path.isfile(config):
            raise Failed("the restored state has no openclaw.json")
        with open(config, "rb") as f:
            original = f.read()
        with open(os.path.join(LIVE, "openclaw.json")) as f:
            live_config = json.load(f)
        history = check_history(root, a.namespace, None if archive else point, capture=capture)
        names = {}
        if archive is not None:
            # An import: the other machine's paths move to this box, and the
            # box keeps its own Gateway settings and widget port.
            imported = moved(json.loads(original), LIVE, roots)
            if not isinstance(imported, dict):
                raise Failed("the archive's config is not a JSON object")
            plugins = imported.get("plugins")
            names = {"plugins": key_names(plugins.get("entries") if isinstance(plugins, dict) else None),
                     "channels": key_names(imported.get("channels"))}
            imported["gateway"] = live_config.get("gateway", {})
            port = (live_config.get("mcp") or {}).get("apps", {}).get("sandboxPort")
            if port is not None:
                imported.setdefault("mcp", {}).setdefault("apps", {})["sandboxPort"] = port
            original = json.dumps(imported, indent=2).encode()
        restored = moved(json.loads(original), state, roots)
        # The live sandboxPort is pinned to the tunnel's port. The throwaway
        # uses its own port plus one, so it never takes the live widget port.
        restored.get("mcp", {}).get("apps", {}).pop("sandboxPort", None)
        if a.switch:
            # Pin the stock schedule command to the isolated copy before
            # replacing any live files. switch() restores the original config.
            restored.setdefault("gateway", {}).update(mode="local", port=a.port, bind="loopback")
        with open(config, "w") as f:
            json.dump(restored, f, indent=2)
        live_ids, restored_ids = agent_ids(os.path.join(LIVE, "openclaw.json")), agent_ids(config)
        if not live_ids:
            raise Failed("the live config lists no agent, so there is nothing to compare")
        if a.switch and not restored_ids:
            raise Failed("the restored config lists no agent")
        # One box is one agent (platform#199): an import brings exactly one.
        if archive is not None and len(restored_ids) != 1:
            raise Failed(f"the archive has {len(restored_ids)} agents; an import brings exactly 1")
        if archive is not None and not AGENT_ID.fullmatch(restored_ids[0]):
            raise Failed("the archive's agent id is not a stock agent id")
        # An older backup may hold other agents than today; only the gate compares them.
        if not a.switch and live_ids != restored_ids:
            raise Failed(f"restored agents ({len(restored_ids)}) differ from live agents ({len(live_ids)})")
        env = dict(os.environ, OPENCLAW_STATE_DIR=state, OPENCLAW_CONFIG_PATH=config, **QUIET)
        if a.switch:
            env["OPENCLAW_GATEWAY_PORT"] = str(a.port)
            env.pop("OPENCLAW_GATEWAY_URL", None)
        gateway = subprocess.Popen(cli + ["gateway", "--port", str(a.port)], env=env, start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_ready(env, a.port, gateway, cli=cli)
        files, size = tree(state)
        if a.switch:
            # Imported schedules must never get a first run on the live port.
            # Failure here still leaves the original in place.
            run(["backup", "disable", "--offsite"], env=env, cli=cli, timeout=120)
            marker = Path(state) / ".arcforge-backup-off"
            if os.path.lexists(marker):
                restored_path(Path(state), Path(marker.name))
            else:
                marker.touch(mode=0o600, exist_ok=False)
            stop(gateway)
            gateway = None
            switch(state, original, cli)
        print(json.dumps({"result": "ok", "assets": assets, "state_files": files, "state_bytes": size,
                          "agents": len(restored_ids), "history": history,
                          **({"switched": a.point} if a.switch and archive is None else {}),
                          **({"imported": restored_ids[0], **names} if archive is not None else {})}))
        return 0
    except (Failed, OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
        print(json.dumps({"result": "failed", "reason": str(e)}))
        return 1
    finally:
        try:
            stop(gateway)
        finally:
            shutil.rmtree(target, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
