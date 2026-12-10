"""Remove only old check copies from the inventory approved in PR #2157."""

import json
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import sys

inventory = runpy.run_path(str(Path(__file__).with_name("platform-role-disk-inventory.py")))
ROLE_ROOT = inventory["ROLE_ROOT"]
CHECK_COPY = re.compile(r"check-[0-9a-f]{40}")
INVENTORY_STARTED_NS = 1796861477 * 1_000_000_000
MAX_COPIES = 57
RECEIPT = "check-copy-cleanup-2157.jsonl"
PRESERVE = {
    "check-088f532a9a05938565841690aa6219f29cbf7461",
    "check-beb5c63be135a4495288d22ffbf883614ebe988c",
    "check-" + inventory["RETAINED_RELEASE_SOURCE"],
}


def live_references(device):
    """Count held blocks once and protect check copies referenced by processes."""
    protected = set()
    unlinked = {}
    unreadable = 0
    prefix = str(ROLE_ROOT) + "/"

    def protect(target):
        if target.startswith(prefix):
            name = target[len(prefix):].split("/", 1)[0].removesuffix(" (deleted)")
            if CHECK_COPY.fullmatch(name):
                protected.add(name)

    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            with (process / "maps").open(errors="surrogateescape") as mappings:
                for mapping in mappings:
                    fields = mapping.rstrip("\n").split(maxsplit=5)
                    if len(fields) == 6:
                        protect(fields[5])
        except (FileNotFoundError, ProcessLookupError):
            continue
        except OSError:
            unreadable += 1

        links = [process / "cwd", process / "exe", process / "root"]
        for directory in (process / "fd", process / "map_files"):
            try:
                links.extend(directory.iterdir())
            except FileNotFoundError:
                continue
            except OSError:
                unreadable += 1

        for link in links:
            try:
                target = os.readlink(link)
            except (FileNotFoundError, ProcessLookupError):
                continue
            except OSError:
                unreadable += 1
                continue
            protect(target)
            if not target.endswith(" (deleted)"):
                continue
            try:
                info = link.stat()
            except (FileNotFoundError, ProcessLookupError):
                continue
            except OSError:
                unreadable += 1
                continue
            if info.st_dev == device and stat.S_ISREG(info.st_mode) and info.st_nlink == 0:
                unlinked[(info.st_dev, info.st_ino)] = info.st_blocks * 512
    return protected, {
        "file_count": len(unlinked),
        "allocated_bytes": sum(unlinked.values()),
        "unreadable_proc_entries": unreadable,
    }


def mount_points():
    with open("/proc/self/mountinfo", "rb") as source:
        return [os.fsdecode(line.split()[4]) for line in source]


def eligible(root_fd, device, protected):
    mounts = mount_points()
    candidates = []
    for name in sorted(os.listdir(root_fd)):
        if not CHECK_COPY.fullmatch(name) or name in protected:
            continue
        info = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022
                or info.st_dev != device or info.st_ctime_ns >= INVENTORY_STARTED_NS):
            continue
        path = str(ROLE_ROOT / name)
        if any(mount == path or mount.startswith(path + "/") for mount in mounts):
            continue
        candidates.append(name)
    if len(candidates) > MAX_COPIES:
        raise ValueError("candidate count exceeds approved inventory")
    return candidates


def available(root_fd):
    info = os.fstatvfs(root_fd)
    return info.f_bavail * info.f_frsize


def record(receipt, event):
    receipt.write(json.dumps(event) + "\n")
    receipt.flush()
    os.fsync(receipt.fileno())


def clean(root_fd):
    mode = os.fstat(root_fd)
    if (mode.st_uid != os.geteuid() or mode.st_mode & 0o022 or mode.st_dev != os.stat("/").st_dev
            or not shutil.rmtree.avoids_symlink_attacks):
        raise ValueError("role root custody")
    try:
        os.stat(RECEIPT, dir_fd=root_fd, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        return {"status": "already-attempted", "removed": []}

    # A missing or invalid pin stops the run before any deletion.
    pinned = {"check-" + inventory["read_pin"](path) for path in inventory["PINS"].values()}
    live, unlinked = live_references(mode.st_dev)
    candidates = eligible(root_fd, mode.st_dev, PRESERVE | pinned | live)
    before = available(root_fd)
    fd = os.open(RECEIPT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=root_fd)
    with os.fdopen(fd, "w") as receipt:
        record(receipt, {"status": "started", "planned": candidates, "root_available_before": before})
        os.fsync(root_fd)
        for name in candidates:
            shutil.rmtree(name, dir_fd=root_fd)
            record(receipt, {"removed": name})
        result = {
            "status": "complete",
            "removed": candidates,
            "root_available_before": before,
            "root_available_after": available(root_fd),
            "deleted_open_files": unlinked,
        }
        record(receipt, result)
        return result


def main():
    if os.geteuid() != 0:
        raise ValueError("root required")
    root_fd = os.open(ROLE_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        print(json.dumps(clean(root_fd)))
    finally:
        os.close(root_fd)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "unavailable", "reason": type(error).__name__}))
        sys.exit(1)
