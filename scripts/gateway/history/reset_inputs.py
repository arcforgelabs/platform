"""Read pinned private Git bundle evidence without a checkout or ref mutation."""
from pathlib import Path
import hashlib
import json
import re
from reset_types import digest, hex_id, require
from reset_record import check_private_inputs


def checksum_list(raw):
    out = {}
    for line in raw.splitlines():
        match = re.fullmatch(rb"([a-f0-9]{64})  (.+)", line)
        require(match is not None, "bad checksum entry")
        name = match[2].decode("utf8")
        require(name not in out, "duplicate checksum")
        out[name] = match[1].decode("ascii")
    return out


def read_bundle(path, expected):
    """Hash the entire pinned file through the same descriptor as its header."""
    hex_id(expected, 64)
    require(not path.is_symlink() and path.is_file(), "bundle source")
    h = hashlib.sha256()
    owned, seen = {}, set()
    with path.open("rb") as src:
        def line():
            value = src.readline(8192)
            require(value.endswith(b"\n"), "invalid bundle header")
            h.update(value)
            return value[:-1]
        require(line() in (b"# v2 git bundle", b"# v3 git bundle"), "bundle format")
        while True:
            entry = line()
            if not entry:
                break
            if entry == b"@object-format=sha1" and not seen:
                continue
            oid, sep, name = entry.partition(b" ")
            require(sep and name and name not in seen, "duplicate or malformed reference")
            seen.add(name)
            oid = oid.decode("ascii")
            hex_id(oid)
            if name.startswith((b"refs/heads/", b"refs/tags/")):
                owned[name.decode("utf8")] = oid
            else:
                require(name == b"HEAD" or re.fullmatch(rb"refs/pull/[0-9]+/(head|merge)", name),
                        "unclassified reference")
        marker = src.read(4)
        require(marker == b"PACK", "missing pack")
        h.update(marker)
        for chunk in iter(lambda: src.read(1024*1024),b""):
            h.update(chunk)
    require(h.hexdigest()==expected, "bundle bytes differ")
    return owned


def compare(snapshot, review, pins):
    """Return counts only. No approval, network access or release authority."""
    snapshot, review = Path(snapshot), Path(review)
    paths = [review/"offline-inventory.json",review/"reviewed-names.json",
             snapshot/"BUNDLE-SHA256SUMS",snapshot/"EXTRA-SHA256SUMS"]
    require(all(p.is_file() and not p.is_symlink() for p in paths), "missing evidence")
    inventory, reviewed, bundle, extra = [p.read_bytes() for p in paths]
    result = check_private_inputs(inventory,reviewed,bundle,extra,pins)
    nested = checksum_list(extra)
    require(nested.get("BUNDLE-SHA256SUMS")==digest(bundle)
            and nested.get("SHA256SUMS")==digest((snapshot/"SHA256SUMS").read_bytes()),
            "nested checksums differ")
    expected = checksum_list(bundle)
    require(set(expected)=={"recovery.bundle","rehearsal.bundle"}, "bundle set")
    names = json.loads(reviewed)
    for side, filename in (("before","recovery.bundle"),("after","rehearsal.bundle")):
        require(read_bundle(snapshot/filename,expected[filename])==names[side],
                "owned references differ")
    return result
