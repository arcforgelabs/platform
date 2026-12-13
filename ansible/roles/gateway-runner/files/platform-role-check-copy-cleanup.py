"""Remove a named batch of old gateway role check copies."""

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
PROC_ROOT = Path("/proc")
CHECK_COPY = re.compile(r"check-[0-9a-f]{40}")
INVENTORY_STARTED_NS = 1797153600 * 1_000_000_000
RECEIPT = "check-copy-cleanup-2296.jsonl"
QUARANTINE = "check-copy-cleanup-2296.pending"
# Measured in direct-2296-disk-inventory-20261213. The run still checks
# each directory's identity, age, mounts and references before it moves.
CHECK_COPIES = frozenset({
    "check-03397d8f54621241876ba7f978f6acd148c21bec",
    "check-bddbda7129250fb5b5784ac1bc95ffa14d0d7722",
    "check-626eaebaa40bd54059cc703e4e7e1a6e0cc5b2e6",
    "check-a60d39b90714c86509434509902f44678f7f2acf",
    "check-a82e0ec20c670ad647c6354f4c33930911e50b75",
    "check-437f0996fff870ca7184dc04bbc0c4a4b102996d",
    "check-c10753b1919d4a99f18fcc6821a3771f038c6a01",
    "check-244f26df252722a18a8165e225887df389d4251e",
})
# Keep the earlier protections, the previous rollback copy and the active
# #2296 inventory copy even if their live references have changed.
PRESERVE = {
    "check-088f532a9a05938565841690aa6219f29cbf7461",
    "check-beb5c63be135a4495288d22ffbf883614ebe988c",
    "check-4ae5cca144f29e4811619fd98006fc79ea73c65f",
    "check-4535bcd574f1d7cdb41029634d2370b7f318bf6f",
    "check-7e9a0a28c1b560dc79da7ddf05500feb2fcbe1d5",
    "check-80d57984f070b7f74883adab730de6e163a82544",
    "check-" + inventory["RETAINED_RELEASE_SOURCE"],
}


class CleanupRefused(ValueError):
    """A fixed, safe-to-report cleanup refusal."""


def live_references(device):
    """Count held blocks once and protect check copies referenced by processes."""
    protected = set()
    unlinked = {}
    unreadable_references = 0
    unreadable_sizes = 0
    prefix = str(ROLE_ROOT) + "/"
    staged_prefix = str(ROLE_ROOT / QUARANTINE) + "/"

    def protect(target):
        if target.startswith(prefix):
            base = staged_prefix if target.startswith(staged_prefix) else prefix
            name = target[len(base):].split("/", 1)[0].removesuffix(" (deleted)")
            if CHECK_COPY.fullmatch(name):
                protected.add(name)

    for process in PROC_ROOT.iterdir():
        if not process.name.isdecimal():
            continue
        try:
            threads = list((process / "task").iterdir())
        except (FileNotFoundError, ProcessLookupError):
            # A thread-group leader can exit before the rest of its group.
            # Missing task entries then do not prove the process is gone.
            unreadable_references += int(process.exists())
            continue
        except OSError:
            unreadable_references += 1
            continue
        if not threads:
            unreadable_references += int(process.exists())
            continue
        links = [(process / "exe", True)]
        for thread in threads:
            # An exiting thread can expose an empty map while a sibling
            # still maps a file. Threads can also have their own fd table.
            try:
                with (thread / "maps").open(errors="surrogateescape") as mappings:
                    for mapping in mappings:
                        fields = mapping.rstrip("\n").split(maxsplit=5)
                        if len(fields) == 6:
                            protect(fields[5])
            except OSError:
                unreadable_references += int(thread.exists())
            links.extend((thread / name, True) for name in ("cwd", "root"))
            try:
                links.extend((link, True) for link in (thread / "fd").iterdir())
            except (FileNotFoundError, ProcessLookupError):
                unreadable_references += int(thread.exists())
            except OSError:
                unreadable_references += 1
                unreadable_sizes += 1
        try:
            links.extend((link, False) for link in (process / "map_files").iterdir())
        except (FileNotFoundError, ProcessLookupError):
            pass
        except OSError:
            unreadable_sizes += 1

        for link, needed_for_references in links:
            try:
                target = os.readlink(link)
            except (FileNotFoundError, ProcessLookupError):
                continue
            except OSError:
                unreadable_references += int(needed_for_references)
                unreadable_sizes += 1
                continue
            protect(target)
            if not target.endswith(" (deleted)"):
                continue
            try:
                info = link.stat()
            except (FileNotFoundError, ProcessLookupError):
                continue
            except OSError:
                unreadable_sizes += 1
                continue
            if info.st_dev == device and stat.S_ISREG(info.st_mode) and info.st_nlink == 0:
                unlinked[(info.st_dev, info.st_ino)] = info.st_blocks * 512
    if unreadable_references:
        raise CleanupRefused("incomplete process references")
    return protected, {
        "file_count": len(unlinked),
        "allocated_bytes": sum(unlinked.values()),
        "unreadable_proc_entries": unreadable_sizes,
    }


def mount_points():
    with open("/proc/self/mountinfo", "rb") as source:
        return [os.fsdecode(line.split()[4]) for line in source]


def eligible(root_fd, device, protected):
    mounts = mount_points()
    root = str(ROLE_ROOT)
    if any(mount != "/" and (root == mount or root.startswith(mount + "/")) for mount in mounts):
        raise CleanupRefused("role root is below a mount")
    candidates = []
    for name in sorted(CHECK_COPIES - protected):
        if not CHECK_COPY.fullmatch(name):
            raise CleanupRefused("invalid name in cleanup batch")
        try:
            info = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
        except FileNotFoundError:
            continue
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022
                or info.st_dev != device or info.st_ctime_ns >= INVENTORY_STARTED_NS):
            continue
        path = str(ROLE_ROOT / name)
        if any(mount == path or mount.startswith(path + "/") for mount in mounts):
            continue
        candidates.append(name)
    return candidates


def available(root_fd):
    info = os.fstatvfs(root_fd)
    return info.f_bavail * info.f_frsize


def record(receipt, event):
    receipt.write(json.dumps(event) + "\n")
    receipt.flush()
    os.fsync(receipt.fileno())


def previous_attempt(root_fd):
    try:
        fd = os.open(RECEIPT, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=root_fd)
    except FileNotFoundError:
        return None
    with os.fdopen(fd) as receipt:
        if not stat.S_ISREG(os.fstat(receipt.fileno()).st_mode):
            raise CleanupRefused("invalid cleanup receipt")
        last = receipt.read(64 * 1024).splitlines()
    try:
        state = json.loads(last[-1]).get("status") if last else None
    except ValueError:
        state = None
    return {"status": f"previous-{state}" if state in ("complete", "refused") else "previous-interrupted",
            "removed": []}


def remove_staged(root_fd, candidates, device, receipt):
    # The task runs in a private mount namespace with propagation disabled.
    # Move out of the live names before rechecking open and mapped references.
    os.mkdir(QUARANTINE, 0o700, dir_fd=root_fd)
    stage_fd = os.open(QUARANTINE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
    staged = []
    removing = False
    try:
        for name in candidates:
            os.rename(name, name, src_dir_fd=root_fd, dst_dir_fd=stage_fd)
            staged.append(name)
        protected, unlinked = live_references(device)
        if protected.intersection(staged):
            raise CleanupRefused("a staged source has a live reference")
        removing = True
        for name in staged:
            shutil.rmtree(name, dir_fd=stage_fd)
            record(receipt, {"removed": name})
        return unlinked
    finally:
        if not removing:
            for name in staged:
                os.rename(name, name, src_dir_fd=stage_fd, dst_dir_fd=root_fd)
            record(receipt, {"status": "refused"})
        empty = not os.listdir(stage_fd)
        os.close(stage_fd)
        if empty:
            os.rmdir(QUARANTINE, dir_fd=root_fd)


def check_custody(root_fd):
    mode = os.fstat(root_fd)
    if (mode.st_uid != os.geteuid() or mode.st_mode & 0o022 or mode.st_dev != os.stat("/").st_dev
            or not shutil.rmtree.avoids_symlink_attacks):
        raise CleanupRefused("role root custody")
    return mode.st_dev


def cleanup_candidates(root_fd, device, full_role=False):
    pinned = set()
    for label, path in inventory["PINS"].items():
        try:
            pinned.add("check-" + inventory["read_pin"](path))
        except FileNotFoundError:
            # The old installed launcher removes this receipt before Ansible.
            # Preserve the measured full-role and tools pins explicitly. Every
            # name in this fixed batch predates the measured installed floor.
            if not full_role or label != "last-successful-full-role":
                raise CleanupRefused(f"unreadable source pin: {label}") from None
        except (OSError, ValueError):
            raise CleanupRefused(f"unreadable source pin: {label}") from None
    live, _ = live_references(device)
    return eligible(root_fd, device, PRESERVE | pinned | live)


def quarantine_exists(root_fd):
    try:
        os.stat(QUARANTINE, dir_fd=root_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def inspect_cleanup(root_fd):
    device = check_custody(root_fd)
    result = {"root_available_bytes": available(root_fd),
              "quarantine_present": quarantine_exists(root_fd)}
    try:
        previous = previous_attempt(root_fd)
        if previous is not None:
            result["status"] = previous["status"]
        elif result["quarantine_present"]:
            result["status"] = "previous-interrupted"
        else:
            result["status"] = "ready"
            result["eligible_count"] = len(cleanup_candidates(root_fd, device))
    except CleanupRefused as error:
        result.update(status="refused", reason=str(error))
    return result


def clean(root_fd, full_role=False):
    device = check_custody(root_fd)
    previous = previous_attempt(root_fd)
    if previous is not None:
        if previous["status"] == "previous-complete":
            previous["root_available_after"] = available(root_fd)
        return previous
    if quarantine_exists(root_fd):
        raise CleanupRefused("cleanup quarantine needs reconciliation")
    candidates = cleanup_candidates(root_fd, device, full_role=full_role)
    before = available(root_fd)
    fd = os.open(RECEIPT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=root_fd)
    with os.fdopen(fd, "w") as receipt:
        record(receipt, {"status": "started", "planned": candidates, "root_available_before": before})
        os.fsync(root_fd)
        unlinked = remove_staged(root_fd, candidates, device, receipt)
        result = {
            "status": "complete",
            "removed": candidates,
            "root_available_before": before,
            "root_available_after": available(root_fd),
            "deleted_open_files_before_removal": unlinked,
        }
        record(receipt, result)
        return result


def main():
    if os.geteuid() != 0:
        raise CleanupRefused("root required")
    if sys.argv[1:] not in (["--full-role"], ["--inspect"]):
        raise CleanupRefused("expected --full-role or --inspect")
    root_fd = os.open(ROLE_ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if sys.argv[1:] == ["--inspect"]:
            print(json.dumps(inspect_cleanup(root_fd)))
            return 0
        result = clean(root_fd, full_role=True)
        print(json.dumps(result))
        return int(result["status"] == "previous-interrupted")
    finally:
        os.close(root_fd)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except CleanupRefused as error:
        print(json.dumps({"status": "unavailable", "reason": str(error)}))
        sys.exit(1)
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "unavailable", "reason": type(error).__name__}))
        sys.exit(1)
