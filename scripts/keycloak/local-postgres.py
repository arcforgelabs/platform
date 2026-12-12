#!/usr/bin/env python3
"""Check or retire only the original fenced Customer Keycloak database."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile


STATE = Path("/var/lib/keycloak-cutover")
HOLD = Path("/etc/arcforge/secrets/keycloak/local-db-hold")
VOLUME = "keycloak_db"
DESTINATION = "/var/lib/postgresql"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def private_file(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077,
            "the local database custody record is not root-only")
    return path.read_text().strip()


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, stderr=subprocess.DEVNULL).strip()


def list_containers():
    return docker("container", "ls", "--all", "--quiet", "--no-trunc").splitlines()


def disk_state(db_id):
    volumes = docker("volume", "ls", "--format", "{{.Name}}").splitlines()
    return db_id in list_containers(), VOLUME in volumes


def check_attachments(db_id, container):
    ids = list_containers()
    attached = []
    if ids:
        for line in docker("container", "inspect", "--format", "{{.Id}} {{json .Mounts}}", *ids).splitlines():
            identifier, mounts = line.split(" ", 1)
            if any(item.get("Type") == "volume" and item.get("Name") == VOLUME for item in json.loads(mounts) or []):
                attached.append(identifier)
    require(attached == ([db_id] if container else []), "unexpected attachment to the old volume")


def check_container(db_id):
    lines = docker("container", "inspect", "--format", "{{json .State.Status}}\n"
                   "{{json .HostConfig.RestartPolicy.Name}}\n{{json .Config.Labels}}\n{{json .Mounts}}", db_id).splitlines()
    status, restart, labels, mounts = map(json.loads, lines)
    labels = labels or {}
    mounts = mounts or []
    require(status == "exited" and restart == "no", "the original database is not stopped with restart disabled")
    require(labels.get("com.docker.compose.project") == "keycloak" and labels.get("com.docker.compose.service") == "db",
            "the recorded container is not the Customer Keycloak database")
    require(len(mounts) == 1 and mounts[0].get("Type") == "volume" and mounts[0].get("Name") == VOLUME
            and mounts[0].get("Destination") == DESTINATION, "unexpected database mount")


def read_volume():
    metadata = docker("volume", "inspect", "--format", "{{json .}}", VOLUME)
    volume = json.loads(metadata)
    labels = volume.get("Labels") or {}
    require(volume.get("Name") == VOLUME and volume.get("Driver") == volume.get("Scope") == "local"
            and not volume.get("Options") and labels.get("com.docker.compose.project") == "keycloak"
            and labels.get("com.docker.compose.volume") == "db", "unexpected Docker volume ownership")
    return volume, hashlib.sha256(metadata.encode()).hexdigest()


def read_record(path, db_id):
    record = json.loads(private_file(path))
    require(record["container"] == db_id and record["volume"] == VOLUME
            and re.fullmatch(r"[a-f0-9]{64}", record["fingerprint"])
            and type(record["bytes"]) is int and record["bytes"] >= 0, "invalid local database retirement record")
    return record


def retire(db_id, intent, done, container, volume):
    if container:
        check_container(db_id)
    check_attachments(db_id, container)
    if intent.exists():
        record = read_record(intent, db_id)
    else:
        require(container and volume, "the original container or volume is missing before retirement")
        metadata, fingerprint = read_volume()
        size = subprocess.check_output(["du", "--summarize", "--block-size=1", "--", metadata["Mountpoint"]], text=True)
        record = dict(container=db_id, volume=VOLUME, fingerprint=fingerprint, bytes=int(size.split()[0]))
        with tempfile.NamedTemporaryFile(mode="w", dir=STATE, prefix=".retirement-") as stream:
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
            os.link(stream.name, intent)
        sync_state()
    if volume:
        require(read_volume()[1] == record["fingerprint"], "the volume changed since the retirement intent")
    if container:
        docker("container", "rm", db_id)
    if volume:
        require(read_volume()[1] == record["fingerprint"], "the volume changed before removal")
        docker("volume", "rm", VOLUME)
    require(disk_state(db_id) == (False, False), "the old database is still present")
    os.replace(intent, done)
    sync_state()
    return record


def sync_state():
    fd = os.open(STATE, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def main(mode):
    require(os.geteuid() == 0 and mode in ("check", "retire"), "expected an installed root database check or retirement")
    directory = STATE.lstat()
    require(stat.S_ISDIR(directory.st_mode) and directory.st_uid == 0 and not directory.st_mode & 0o077,
            "the local database recovery directory is not root-only")
    private_file(HOLD)
    private_file(STATE / "managed-writer")
    db_id = private_file(STATE / "db-id")
    require(re.fullmatch(r"[a-f0-9]{64}", db_id), "invalid original database container ID")
    intent, done = STATE / "db-retire-intent.json", STATE / "db-retired.json"
    container, volume = disk_state(db_id)
    if done.exists():
        record = read_record(done, db_id)
        require(not container and not volume and not intent.exists(), "retired local database state changed")
        print(f"Verified retired local PostgreSQL volume ({record['bytes']} allocated bytes)")
    elif mode == "retire":
        record = retire(db_id, intent, done, container, volume)
        print(f"Retired local PostgreSQL volume ({record['bytes']} allocated bytes)")
    else:
        require(not intent.exists() and container and volume, "local database retirement is incomplete")
        check_container(db_id)
        print("Verified the original local PostgreSQL database is stopped")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Local Keycloak database: {error}" if type(error) is ValueError else "Local Keycloak database check failed")
