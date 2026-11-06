#!/usr/bin/env python3
"""Private raw capture for the fixed platform-keycloak owner; no adoption or PUT."""
import hashlib
import json
import os
import secrets
import stat
import sys

ROOT = "/var/lib"
DIRECTORY = "platform-keycloak-profile"


def store(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    profile = json.loads(raw, object_pairs_hook=pairs)
    if not isinstance(profile, dict) or not isinstance(profile.get("attributes"), list) or not profile["attributes"]:
        raise ValueError("not a complete profile object")
    if not all(isinstance(a, dict) and isinstance(a.get("name"), str) and a["name"] for a in profile["attributes"]):
        raise ValueError("invalid profile attributes")
    names = [a["name"] for a in profile["attributes"]]
    if len(set(names)) != len(names) or not {"username", "email", "firstName", "lastName"}.issubset(names):
        raise ValueError("missing or duplicate stock attributes")
    if "groups" in profile and not isinstance(profile["groups"], list):
        raise ValueError("invalid profile groups")
    # Preserve unknown extensions byte-for-byte, without approving their native
    # provider compatibility. This endpoint is schema, never user records.
    digest = hashlib.sha256(raw).hexdigest()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open("/", flags)
    try:
        # Hold descriptors through publication; reject symlink ancestors.
        for component in ROOT.strip("/").split("/"):
            child = os.open(component, flags, dir_fd=parent)
            os.close(parent)
            parent = child
            info = os.fstat(parent)
            if info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:
                raise ValueError("untrusted capture ancestor")
        try:
            os.mkdir(DIRECTORY, 0o700, dir_fd=parent)
        except FileExistsError:
            pass
        directory = os.open(DIRECTORY, flags, dir_fd=parent)
    finally:
        os.close(parent)
    temporary = ".capture-" + secrets.token_hex(16)
    try:
        info = os.fstat(directory)
        if info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("capture directory must be root-owned 0700")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "wb") as output:
                output.write(raw)
                output.flush()
                os.fsync(output.fileno())
            name = digest + ".json"
            try:
                # Publish atomically without replacing any existing destination.
                os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
            except FileExistsError:
                existing = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                with os.fdopen(existing, "rb") as source:
                    info = os.fstat(source.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600 or source.read() != raw:
                        raise ValueError("existing capture is unsafe or differs")
            os.fsync(directory)
        finally:
            os.unlink(temporary, dir_fd=directory)
    finally:
        os.close(directory)
    return ROOT + "/" + DIRECTORY + "/" + digest + ".json", digest


def main():
    if len(sys.argv) != 1 or os.geteuid() != 0:
        raise ValueError("fixed root-only capture; no arguments")
    path, digest = store(sys.stdin.buffer.read())
    print("profile schema retained privately: " + path + " sha256=" + digest)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        # No API data, JSON parser excerpts or file contents in diagnostics.
        print("profile-schema: capture refused (" + type(error).__name__ + ")", file=sys.stderr)
        sys.exit(1)
