#!/usr/bin/python3
"""Verify public package bytes offline. No extraction, execution or admission."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import tarfile

HERE = Path(__file__).resolve().parent
NAMES = {"platform-c0test-inspect", "c0test-host-native.json", "modules.txt",
         "manifest.json", "SHA256SUMS"}
MAX_ARCHIVE = 64 << 20
MAX_EXPANDED = 96 << 20


class Refused(ValueError):
    pass


def require(condition):
    if not condition:
        raise Refused("package verification refused")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pairs(items):
    result = {}
    for name, value in items:
        require(name not in result)
        result[name] = value
    return result


def strict_json(data):
    return json.loads(data, object_pairs_hook=pairs)


def extent(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def read_package(path):
    fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= MAX_ARCHIVE)
        # Hash and parse the same retained bytes, never a reopened pathname.
        with os.fdopen(os.dup(fd), "rb") as stream:
            data = stream.read(MAX_ARCHIVE + 1)
        require(len(data) == before.st_size and extent(before) == extent(os.fstat(fd)))
        return data
    finally:
        os.close(fd)


def verify(data, pins):
    """Pure byte check. Pins come from reviewed source, not package contents.

    Return public identities only. This result grants no release, installation,
    source custody, input/state correspondence, plan review or apply authority.
    """
    require(type(pins) is dict and pins.get("schema_version") == 1)
    require(pins.get("component") == "platform-c0test-inspect")
    require(type(pins.get("archive_size")) is int
            and 0 < pins["archive_size"] <= MAX_ARCHIVE)
    require(type(data) is bytes and len(data) == pins["archive_size"])
    require(digest(data) == pins.get("archive_sha256"))
    require(re.fullmatch(r"[0-9a-f]{40}", pins.get("source_commit", "")) is not None)
    require(re.fullmatch(r"[0-9a-f]{64}", pins.get("source_closure_sha256", "")) is not None)
    require(type(pins.get("files")) is dict and set(pins["files"]) == NAMES)
    total = 0
    for name, spec in pins["files"].items():
        require(type(spec) is dict and set(spec) == {"sha256", "size", "mode"})
        require(type(spec["size"]) is int and 0 < spec["size"] <= MAX_EXPANDED)
        require(re.fullmatch(r"[0-9a-f]{64}", spec["sha256"]) is not None)
        require(spec["mode"] == ("0755" if name == "platform-c0test-inspect" else "0644"))
        total += spec["size"]
    require(total <= MAX_EXPANDED)
    members = {}
    # Streaming traversal limits entry count before a large metadata list exists.
    # The archive checksum is checked before any decompression.
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as archive:
        for member in archive:
            require(len(members) < len(NAMES) and member.name in NAMES
                    and member.name not in members and member.type == tarfile.REGTYPE)
            require(not member.pax_headers and not member.linkname
                    and member.uid == member.gid == member.mtime == 0
                    and member.uname == member.gname == "root")
            spec = pins["files"][member.name]
            require(member.size == spec["size"] and member.mode == int(spec["mode"], 8))
            payload = archive.extractfile(member).read(member.size + 1)
            require(len(payload) == member.size and digest(payload) == spec["sha256"])
            members[member.name] = payload
    require(set(members) == NAMES)
    expected_sums = "".join(pins["files"][name]["sha256"] + "  " + name + "\n"
                            for name in sorted(NAMES - {"SHA256SUMS"})).encode()
    require(members["SHA256SUMS"] == expected_sums)
    manifest = strict_json(members["manifest.json"])
    require(manifest.get("schema_version") == 1 and manifest.get("api_version") == 1
            and manifest.get("component") == pins["component"]
            and manifest.get("scope") == "EFFECTIVE_PATHS_ONLY"
            and manifest.get("platform") == "linux/amd64"
            and manifest.get("source_closure_sha256") == pins["source_closure_sha256"])
    require(manifest.get("files") == {name: pins["files"][name]
                                      for name in NAMES - {"manifest.json", "SHA256SUMS"}})
    return {"status": "VERIFIED_PACKAGE_ONLY", "archive_sha256": digest(data),
            "source_commit": pins["source_commit"],
            "source_closure_sha256": pins["source_closure_sha256"],
            "members_verified": len(members)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        # No caller pin override, download, installation or helper execution.
        pins = strict_json((HERE / "pins.json").read_bytes())
        print(json.dumps(verify(read_package(args.archive), pins), sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, EOFError, tarfile.TarError):
        raise SystemExit("package verification refused") from None


if __name__ == "__main__":
    main()
