#!/usr/bin/env python3
"""Fixed private schema review/delivery owner. No credential or remote API access."""
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys

CAPTURES = "/var/lib/platform-keycloak-profile"
DELIVERIES = "/etc/arcforge/secrets/platform"
KEY = "TF_VAR_application_user_profile_json"
SPEC = importlib.util.spec_from_file_location("profile_compatibility", Path(__file__).with_name("profile-compatibility.py"))
compatibility = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compatibility)


def directory(path, private=False):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.strip("/").split("/"):
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            info = os.fstat(fd)
            if info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022:
                raise ValueError("untrusted directory")
        if private and stat.S_IMODE(os.fstat(fd).st_mode) != 0o700:
            raise ValueError("private directory must be 0700")
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_file(fd, name):
    opened = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(opened, "rb") as source:
        info = os.fstat(source.fileno())
        if info.st_uid != 0 or not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError("private file must be root regular 0600")
        return source.read()


def baseline(digest):
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("expected captured raw digest")
    fd = directory(CAPTURES, private=True)
    try:
        raw = read_file(fd, digest + ".json")
    finally:
        os.close(fd)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("capture hash mismatch")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    profile = json.loads(raw, object_pairs_hook=pairs)
    names = [a["name"] for a in profile["attributes"]]
    if len(names) != len(set(names)) or not {"username", "email", "firstName", "lastName"}.issubset(names):
        raise ValueError("incomplete profile")
    return profile


def differences(left, right, prefix=""):
    if isinstance(left, dict) and isinstance(right, dict):
        result = []
        for key in sorted(left.keys() | right.keys()):
            path = prefix + "/" + key
            if key not in left or key not in right:
                result.append(path)
            else:
                result.extend(differences(left[key], right[key], path))
        return result
    if left != right:
        return [prefix]
    return []


def deliver(profile):
    # Hold the established plan/apply folder locks. Validate BOTH before any
    # replacement, never create provider files or invent missing credentials.
    value = json.dumps(profile, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    with contextlib.ExitStack() as held:
        targets = []
        for mode in ("plan", "apply"):
            fd = directory(DELIVERIES + "/" + mode, private=True)
            held.callback(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            raw = read_file(fd, "keycloak.env")
            lines = raw.decode().splitlines()
            keys = [line.split("=", 1)[0] for line in lines if line and not line.startswith("#")]
            if len(keys) != len(set(keys)):
                raise ValueError("duplicate delivery keys")
            kept = [line for line in lines if line.split("=", 1)[0] != KEY]
            text = "\n".join(kept + [KEY + "=" + value]) + "\n"
            targets.append((fd, text.encode()))
        # Per-file atomicity, not a two-file transaction. Interrupted partial
        # placement is repaired by rerunning the same reviewed digest; no apply.
        for fd, raw in targets:
            temporary = ".keycloak-profile-" + secrets.token_hex(16)
            opened = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            try:
                with os.fdopen(opened, "wb") as out:
                    out.write(raw)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(temporary, "keycloak.env", src_dir_fd=fd, dst_dir_fd=fd)
                os.fsync(fd)
            finally:
                try:
                    os.unlink(temporary, dir_fd=fd)
                except FileNotFoundError:
                    pass
        for fd, raw in targets:
            if read_file(fd, "keycloak.env") != raw:
                raise ValueError("delivery verification failed")


def main():
    if os.geteuid() != 0 or sys.argv[1:] not in (["review"], ["adopt"]):
        raise ValueError("fixed root-only review/adopt operation")
    digest = sys.stdin.readline().rstrip("\n")
    if sys.stdin.read():
        raise ValueError("one digest only")
    profile = baseline(digest)
    represented, scalar_count = compatibility.representation(profile)
    protected, _ = compatibility.representation(profile, protect=True)
    if sys.argv[1] == "review":
        stock = json.loads((Path(__file__).resolve().parents[2] / "tofu/keycloak/tests/fixtures/keycloak-26.8.1-user-profile.json").read_text())
        # No values or names from private extensions are printed. Paths could
        # contain private names, so return only count + structural diff hash.
        delta = differences(stock, profile)
        print("profile review: sha256=" + digest + " attributes=" + str(len(profile["attributes"])) + " stock_difference_count=" + str(len(delta)) + " difference_paths_sha256=" + hashlib.sha256(json.dumps(delta).encode()).hexdigest())
        stock_represented, _ = compatibility.representation(stock)
        report = {"provider": "5.10.0", "compatibility": "supported-subset",
                  "classes": compatibility.classifications(stock_represented, represented),
                  "validator_scalar_normalizations": scalar_count,
                  "baseline_representation_sha256": hashlib.sha256(compatibility.canonical_bytes(represented)).hexdigest(),
                  "protected_representation_sha256": hashlib.sha256(compatibility.canonical_bytes(protected)).hexdigest()}
        print("profile compatibility: " + json.dumps(report, sort_keys=True, separators=(",", ":")))
        print("Source codec compatibility only; private extension intent, fresh drift and reviewed plan remain owner gates.")
    else:
        deliver(profile)
        print("reviewed profile delivered to existing plan/apply inputs: sha256=" + digest)


if __name__ == "__main__":
    try:
        main()
    except compatibility.Unsupported as error:
        print("profile-schema: refused (" + str(error) + ")", file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print("profile-schema: refused (" + type(error).__name__ + ")", file=sys.stderr)
        sys.exit(1)
