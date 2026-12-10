#!/usr/bin/python3 -I
"""Restore gate and restore switch for one customer Gateway. Runs on the host as the OpenClaw user.

    restore-test.py --namespace <host> --port <throwaway port> [--point <backup key> --switch]
    restore-test.py --namespace <host> --port <throwaway port> --archive <file> --switch
    restore-test.py --namespace <host> --point <backup key> --inspect-only
    restore-test.py --namespace archive-<request id> --capture-archive

1. `openclaw backup create --verify --to offsite --namespace <host>`: a fresh, verified archive in R2.
2. `openclaw backup restore --from offsite --namespace <host> latest --target <fresh folder>`.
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

The restored data never leaves the restore host. It prints counts only, as one JSON
line; no file content, key or log line.
"""
import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import re
import tempfile
import time

HOME = os.path.expanduser("~")
LIVE = os.path.join(HOME, ".openclaw")
WORKTREES = Path("/srv/openclaw-worktrees")
WORKTREE_IMAGE = "/var/lib/openclaw-worktrees.img"
WORKTREE_LABEL = "openclaw-worktrees"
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


def state_asset(target: str, source: list | None = None) -> tuple:
    manifests = [os.path.join(target, d, "manifest.json") for d in os.listdir(target)]
    manifests = [m for m in manifests if os.path.isfile(m)]
    if len(manifests) != 1:
        raise Failed(f"the restore has {len(manifests)} manifests, not 1")
    with open(manifests[0]) as f:
        assets = json.load(f).get("assets") or []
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
            for kind, name, schema in db.execute("SELECT type, name, sql FROM sqlite_schema ORDER BY type, name"):
                digest.update(row_bytes((kind, name, schema)))
                if kind == "table":
                    quoted = '"' + name.replace('"', '""') + '"'
                    rows = db.execute(f"SELECT * FROM {quoted}")
                    for row_hash in sorted(hashlib.sha256(row_bytes(row)).digest() for row in rows):
                        digest.update(row_hash)
    except sqlite3.Error as exc:
        raise Failed("a durable SQLite database could not be compared") from exc
    return digest.hexdigest()


def fingerprint(root: Path, assets: list, *, allow_links: bool = True,
                durable_only: bool = False, workspaces: tuple = ()) -> str:
    def raise_walk_error(error):
        raise error

    def keep(path):
        relative = path.relative_to(root)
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
        if path.name.endswith(sidecars):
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


def workspace_paths(root: Path) -> tuple:
    config = json.loads(restored_path(root, Path("openclaw.json")).read_text(encoding="utf-8"))
    agents = config.get("agents") or {}
    entries = [agents.get("defaults") or {}, *(agents.get("entries") or {}).values(),
               *(agents.get("list") or [])]
    return tuple(source_relative(entry["workspace"], root) for entry in entries if entry.get("workspace"))


def inspect_archive(target: str, *, portable: bool, compare_live: bool = False) -> tuple:
    source_paths = []
    state, assets, outside = state_asset(target, source_paths)
    source = source_paths[0]
    if not isinstance(source, str) or not Path(source).is_absolute() or source == "/":
        raise Failed("the manifest does not name the source state folder")
    if portable and (outside or Path(source) != Path(LIVE)):
        raise Failed("the archive has external state or a different service home")
    root = restored_path(Path(target).resolve(), Path(state).relative_to(target), directory=True)
    restored_assets = []
    evidence = {"assets": assets, **recovery_components(root, Path(source), restored_assets)}
    if compare_live:
        live = Path(LIVE)
        source_assets = []
        recovery_components(live, live, source_assets)
        if fingerprint(root, restored_assets, allow_links=False, durable_only=True) != fingerprint(
                live, source_assets, allow_links=False, durable_only=True):
            raise Failed("the backup omits or changes stopped Knowledge or Lossless data")
        workspaces = workspace_paths(live)
        if fingerprint(root, [root], durable_only=True, workspaces=workspaces) != fingerprint(
                live, [live], durable_only=True, workspaces=workspaces):
            raise Failed("the backup omits or changes stopped workspace or other agent state")
    if portable:
        evidence["sha256"] = fingerprint(root, [root])
    return root, evidence


def fetch_point(namespace, point, cli, target, env=None):
    run(["backup", "restore", "--from", "offsite", "--namespace", namespace,
         point, "--target", target], cli=cli, env=env, timeout=3600)


def inspect_point(namespace: str, point: str, cli: list, *, portable: bool = False,
                  compare_live: bool = False) -> dict:
    # Use a separate prefix so another restore job cannot remove an active inspection.
    with tempfile.TemporaryDirectory(prefix=".openclaw-inspect-", dir=HOME) as target:
        fetch_point(namespace, point, cli, target)
        _, evidence = inspect_archive(target, portable=portable, compare_live=compare_live)
        return {"result": "ok", "inspection": "storage", "namespace": namespace, "point": point, **evidence}


def stage_archive(namespace: str, point: str, digest: str, cli: list, storage_config: str) -> dict:
    live = Path(LIVE)
    marker = Path(".arcforge-unarchive.json")
    identity = {"namespace": namespace, "point": point, "sha256": digest}
    if live.is_symlink():
        raise Failed("the replacement service home is a symbolic link")
    if live.is_dir() and any(live.iterdir()):
        current = restored_path(live, marker)
        if json.loads(current.read_text(encoding="utf-8")) != identity:
            raise Failed("the replacement already contains different agent state")
        return {"result": "ok", "staged": False, **identity}

    with tempfile.TemporaryDirectory(prefix=".openclaw-unarchive-", dir=HOME) as scratch:
        target = os.path.join(scratch, "restored")
        isolated_cli = {**os.environ, "OPENCLAW_CONFIG_PATH": storage_config,
                        "OPENCLAW_STATE_DIR": os.path.join(scratch, "cli-state")}
        fetch_point(namespace, point, cli, target, env=isolated_cli)
        state, evidence = inspect_archive(target, portable=True)
        if evidence["sha256"] != digest:
            raise Failed("the replacement recovery payload differs from the verified archive")
        receipt = state / marker
        if receipt.is_symlink():
            raise Failed("the archive restoration receipt is a symbolic link")
        receipt.write_text(json.dumps(identity), encoding="utf-8")
        # State and scratch both live on the replacement's home filesystem.
        os.replace(state, live)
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


def check_archive_worktrees() -> None:
    # OpenClaw's state archive does not cover the separate bare-metal filesystem.
    if WORKTREES.is_symlink() or not WORKTREES.is_dir() or not worktree_mount_verified():
        raise Failed("mount and verify the separate worktree filesystem before archiving this server")
    if any(WORKTREES.iterdir()):
        raise Failed("save and verify the separate worktree filesystem before archiving this server")


def write_archive_record(path: Path, record: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as pending:
        try:
            json.dump(record, pending)
            pending.flush()
            os.fsync(pending.fileno())
            os.replace(pending.name, path)
        finally:
            Path(pending.name).unlink(missing_ok=True)


def capture_archive(namespace: str, cli: list) -> dict:
    custody = Path(HOME) / ".arcforge"
    receipt = custody / f"{namespace}.json"
    intent = custody / f"{namespace}.pending.json"
    if receipt.is_file():
        saved = json.loads(receipt.read_text(encoding="utf-8"))
        if (saved.get("namespace") != namespace or saved.get("inspection") != "storage"
                or not POINT.fullmatch(saved.get("point", "")) or not SHA256.fullmatch(saved.get("sha256", ""))
                or saved.get("service_epoch") != archive_gateway_epoch()):
            raise Failed("the previous archive receipt needs reconciliation")
        check_archive_worktrees()
        listing = json.loads(run(["backup", "list", "--from", "offsite", "--namespace", namespace, "--json"], cli=cli))
        if (listing.get("namespace") != namespace or not any(
                row.get("key") == saved["point"] and row.get("storedBytes") == saved.get("stored_bytes")
                for row in listing.get("backups", []))):
            raise Failed("the pinned archive is missing or its stored size changed")
        check = inspect_point(namespace, saved["point"], cli, portable=True, compare_live=True)
        if check["sha256"] != saved["sha256"] or saved["service_epoch"] != archive_gateway_epoch():
            raise Failed("the archive or its source service changed after verification")
        check_archive_worktrees()
        return saved

    if intent.exists():
        resume_after_archive(namespace)
    check_archive_worktrees()
    enabled = gateway_service("is-enabled").stdout.strip()
    if enabled not in ("enabled", "disabled"):
        raise Failed("the Gateway service is not in a known state")
    was_active = gateway_service("is-active").stdout.strip() == "active"
    original = {"namespace": namespace, "was_enabled": enabled == "enabled", "was_active": was_active}
    write_archive_record(intent, original)
    try:
        if gateway_service("disable", "--now").returncode:
            raise Failed("the Gateway did not stop before archive capture")
        epoch = archive_gateway_epoch()
        check_archive_worktrees()
        backup = json.loads(run(["backup", "create", "--to", "offsite", "--namespace", namespace,
                                 "--verify", "--json"], cli=cli, timeout=3600))
        location = backup.get("location") or {}
        point = location.get("key")
        stored = location.get("storedBytes")
        if (location.get("namespace") != namespace or location.get("name") != "offsite"
                or type(stored) is not int or stored <= 0
                or not isinstance(point, str) or not POINT.fullmatch(point) or backup.get("verified") is not True):
            raise Failed("offsite backup did not report a verified key in the archive namespace")
        if any(row.get("reason") == "vanished" for row in backup.get("skipped", [])):
            raise Failed("files disappeared during the final archive capture")
        result = inspect_point(namespace, point, cli, portable=True, compare_live=True)
        if epoch != archive_gateway_epoch():
            raise Failed("the Gateway restarted during archive verification")
        check_archive_worktrees()
        result.update(original, service_epoch=epoch, stored_bytes=stored)
        write_archive_record(receipt, result)
        return result
    except BaseException:
        resume_after_archive(namespace)
        raise


def resume_after_archive(namespace: str) -> dict:
    custody = Path(HOME) / ".arcforge"
    receipt = custody / f"{namespace}.json"
    intent = custody / f"{namespace}.pending.json"
    record = receipt if receipt.exists() else intent
    if record.exists():
        saved = json.loads(record.read_text(encoding="utf-8"))
        if (saved.get("namespace") != namespace or type(saved.get("was_enabled")) is not bool
                or type(saved.get("was_active")) is not bool):
            raise Failed("the archive cannot prove the original service state")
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
    p = argparse.ArgumentParser()
    p.add_argument("--namespace", required=True)
    p.add_argument("--port", type=int)
    p.add_argument("--cli-json", type=json.loads, default=CLI)
    p.add_argument("--point", default="latest")
    p.add_argument("--sha256", default="")
    p.add_argument("--switch", action="store_true")
    p.add_argument("--inspect-only", action="store_true")
    p.add_argument("--capture-archive", action="store_true")
    p.add_argument("--resume-archive", action="store_true")
    p.add_argument("--stage-archive")
    p.add_argument("--archive")
    a = p.parse_args(argv)
    cli = a.cli_json
    archive = a.archive
    if a.inspect_only and (a.switch or archive is not None or a.port is not None
                           or not POINT.fullmatch(a.point)):
        print(json.dumps({"result": "failed", "reason": "inspection needs one listed offsite backup key"}))
        return 1
    if (a.capture_archive or a.resume_archive) and (a.inspect_only or a.switch or archive is not None or a.port is not None
                              or a.point != "latest" or not ARCHIVE_NAMESPACE.fullmatch(a.namespace)):
        print(json.dumps({"result": "failed", "reason": "archive capture needs its own namespace"}))
        return 1
    if a.stage_archive and (a.inspect_only or a.capture_archive or a.resume_archive or a.switch or archive is not None
                            or a.port is not None or not POINT.fullmatch(a.point)
                            or not SHA256.fullmatch(a.sha256)
                            or not ARCHIVE_NAMESPACE.fullmatch(a.namespace)
                            or not os.path.isabs(a.stage_archive)):
        print(json.dumps({"result": "failed", "reason": "archive staging needs the exact recovery point and storage config"}))
        return 1
    if not (a.inspect_only or a.capture_archive or a.resume_archive or a.stage_archive) and a.port is None:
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
    if a.inspect_only or a.capture_archive or a.resume_archive or a.stage_archive:
        try:
            if a.stage_archive:
                result = stage_archive(a.namespace, a.point, a.sha256, cli, a.stage_archive)
            elif a.capture_archive:
                result = capture_archive(a.namespace, cli)
            elif a.resume_archive:
                result = resume_after_archive(a.namespace)
            else:
                result = inspect_point(a.namespace, a.point, cli)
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
        run(["backup", "create", "--verify", "--to", "offsite", "--namespace", a.namespace], cli=cli)
        if archive is None:
            run(["backup", "restore", "--from", "offsite", "--namespace", a.namespace, a.point, "--target", target], cli=cli)
        else:
            run(["backup", "verify", archive], cli=cli)
            run(["backup", "restore", archive, "--target", target], cli=cli)
        source = []
        state, assets, outside = state_asset(target, source)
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
        gateway = subprocess.Popen(cli + ["gateway", "--port", str(a.port)], env=env, start_new_session=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_ready(env, a.port, gateway, cli=cli)
        files, size = tree(state)
        if a.switch:
            stop(gateway)
            gateway = None
            switch(state, original, cli)
        print(json.dumps({"result": "ok", "assets": assets, "state_files": files, "state_bytes": size,
                          "agents": len(restored_ids),
                          **({"switched": a.point} if a.switch and archive is None else {}),
                          **({"imported": restored_ids[0], **names} if archive is not None else {})}))
        return 0
    except (Failed, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as e:
        print(json.dumps({"result": "failed", "reason": str(e)}))
        return 1
    finally:
        try:
            stop(gateway)
        finally:
            shutil.rmtree(target, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
