"""Report allocated bytes for the gateway and its role copies during a role check."""

import collections
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

ROLE_ROOT = Path("/var/lib/platform-role")
COPY_NAME = re.compile(r"(?:check-)?[0-9a-f]{40}")
SHA = re.compile(r"[0-9a-f]{40}")
RETAINED_RELEASE_SOURCE = "aba85749b4943efe44e22c89d4331be5f578fefd"
PINS = {
    "installed-floor": ROLE_ROOT / "installed",
    "last-successful-full-role": ROLE_ROOT / "successful-full-role",
    "box-user-sync": Path("/etc/arcforge/platform/box-users-sync.ref"),
}
LIMIT = 10
CUSTOMER_WORK = "/var/lib/platform-customer-gateway"
CUSTOMER_DATA = ("backups", "imports", "devices", "device-refused")
CUSTOMER_JOB_DIR = re.compile(r"[bc][a-z0-9]{5}")
CUSTOMER_CHECKOUT = re.compile(r"[0-9a-f]{40}(?:\.(read|data)-[a-z0-9_]+)?")

# Keep paths in the job receipt limited to shared system locations. The totals
# include private subtrees without exposing their directory names.
ROOT_BUCKETS = frozenset({
    "/", "/boot", "/etc", "/home", "/opt", "/opt/platform-tools",
    "/opt/platform-tools/releases", "/opt/platform-tools/sources", "/root", "/srv", "/tmp", "/usr", "/var",
    "/var/cache", "/var/cache/apt", "/var/lib", "/var/lib/arcforge", "/var/lib/containerd", "/var/lib/docker",
    "/var/lib/platform-box-users-sync", "/var/lib/platform-clawrouter", CUSTOMER_WORK,
    "/var/lib/platform-island", "/var/lib/platform-keycloak", "/var/lib/platform-openbao",
    "/var/lib/platform-operator-journal", "/var/lib/platform-order-runner", "/var/lib/platform-public-guard",
    "/var/lib/platform-role", "/var/lib/platform-runner", "/var/lib/platform-staff-keycloak",
    "/var/lib/platform-testbox", "/var/lib/platform-tofu", "/var/lib/platform-tofu-applied",
    "/var/lib/platform-tofu-c0test-reset", "/var/lib/platform-tofu-c0test-retire", "/var/lib/platform-tofu-leak-guard",
    "/var/lib/platform-tofu-source", "/var/lib/platform-workstation", "/var/lib/private", "/var/lib/systemd",
    "/var/lib/tailscale", "/var/log", "/var/log/journal", "/var/spool", "/var/tmp",
})


def read_pin(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError("invalid pin file")
        raw = source.read(65)
    value = raw.strip().decode("ascii")
    if len(raw) > 64 or not SHA.fullmatch(value):
        raise ValueError("invalid pin content")
    return value


def process_references():
    """Report visible references without exposing process names or file paths."""
    names = set()
    prefix = str(ROLE_ROOT) + "/"
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        links = [process / "cwd", process / "exe"]
        try:
            links.extend((process / "fd").iterdir())
        except OSError:
            pass
        for link in links:
            try:
                target = os.readlink(link)
            except OSError:
                continue
            if target.startswith(prefix):
                name = target[len(prefix):].split("/", 1)[0].removesuffix(" (deleted)")
                if COPY_NAME.fullmatch(name):
                    names.add(name)
    return names


def sizes():
    # GNU du counts allocated blocks and stays on this filesystem. Use NUL
    # delimiters because arbitrary names below the role root need not be printable.
    output = subprocess.run(
        ["/usr/bin/nice", "-n", "19", "/usr/bin/du", "-x", "-B1", "-d1", "--null",
         "--", str(ROLE_ROOT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=120,
    ).stdout
    rows = {}
    for line in output.split(b"\0"):
        if line:
            allocated, name = line.split(b"\t", 1)
            rows[Path(os.fsdecode(name))] = int(allocated)
    return rows


def customer_workspace_usage(rows, total):
    """Summarize service storage without reporting customer or checkout names."""
    data = dict.fromkeys(CUSTOMER_DATA, 0)
    jobs = 0
    checkouts = dict.fromkeys(("source", "read", "data"), 0)
    for relative, allocated in rows:
        parent, _, child = relative.partition("/")
        if not child:
            if parent in data:
                data[parent] += allocated
            elif CUSTOMER_JOB_DIR.fullmatch(parent):
                jobs += allocated
        elif CUSTOMER_JOB_DIR.fullmatch(parent):
            checkout = CUSTOMER_CHECKOUT.fullmatch(child)
            if checkout:
                checkouts[checkout.group(1) or "source"] += allocated
    return {
        "allocated_bytes": total,
        "service_data_allocated_bytes": data,
        "job_directories_allocated_bytes": jobs,
        "checkout_allocated_bytes_by_kind": checkouts,
        "other_customer_work_allocated_bytes": total - jobs - sum(data.values()),
        "other_job_allocated_bytes": jobs - sum(checkouts.values()),
    }


def root_usage(filesystem):
    """Measure the root filesystem once, returning only known directory names."""
    buckets = {}
    customer_rows = []
    try:
        output = subprocess.run(
            ["/usr/bin/nice", "-n", "19", "/usr/bin/du", "-x", "-B1", "-d5",
             "--threshold=16777216", "--null", "--", "/"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=180,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"status": "unavailable", "reason": type(error).__name__}
    *lines, incomplete = output.stdout.split(b"\0")
    partial = output.returncode != 0 or bool(incomplete)
    for line in lines:
        allocated, separator, raw_path = line.partition(b"\t")
        if not separator or not allocated.isdigit():
            partial = True
            continue
        path = os.fsdecode(raw_path)
        if path in ROOT_BUCKETS:
            buckets[path] = int(allocated)
        elif path.startswith(CUSTOMER_WORK + "/"):
            customer_rows.append((path[len(CUSTOMER_WORK) + 1:], int(allocated)))
    used = (filesystem.f_blocks - filesystem.f_bfree) * filesystem.f_frsize
    complete = not partial and "/" in buckets
    var_lib_unlisted = None
    if complete and "/var/lib" in buckets:
        listed_children = sum(size for path, size in buckets.items() if path.rpartition("/")[0] == "/var/lib")
        var_lib_unlisted = buckets["/var/lib"] - listed_children
    report = {
        "status": "complete" if complete else "partial",
        "root_used_bytes": used,
        "allocated_bytes_by_path": dict(sorted(buckets.items())),
        "var_lib_unlisted_allocated_bytes": var_lib_unlisted,
        "used_minus_scanned_bytes": used - buckets["/"] if "/" in buckets else None,
    }
    if complete and CUSTOMER_WORK in buckets:
        report["customer_gateway_workspace"] = customer_workspace_usage(customer_rows, buckets[CUSTOMER_WORK])
    return report


def inventory(current_source):
    filesystem = os.statvfs("/")
    available = filesystem.f_bavail * filesystem.f_frsize
    if filesystem.f_bavail * 10 >= filesystem.f_blocks:
        return {"status": "skipped", "root_available_bytes": available}

    info = ROLE_ROOT.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError("invalid role root")

    protected = collections.defaultdict(list)
    protected[RETAINED_RELEASE_SOURCE].append("retained-release-source")
    protected[f"check-{RETAINED_RELEASE_SOURCE}"].append("retained-release-source")
    if COPY_NAME.fullmatch(current_source):
        protected[current_source].append("current-role-check")
    for name in process_references():
        protected[name].append("process-reference")
    unreadable_pins = []
    for label, path in PINS.items():
        try:
            sha = read_pin(path)
        except (OSError, ValueError):
            unreadable_pins.append(label)
        else:
            protected[sha].append(label)
            protected[f"check-{sha}"].append(label)

    directories = sizes()
    total = directories.pop(ROLE_ROOT)
    copies = {"role": [], "check": []}
    for path, allocated in sorted(directories.items(), key=lambda row: (-row[1], row[0])):
        if COPY_NAME.fullmatch(path.name):
            kind = "check" if path.name.startswith("check-") else "role"
            copies[kind].append({
                "name": path.name,
                "allocated_bytes": allocated,
                "protected_by": protected.get(path.name, []),
            })
    return {
        "status": "complete",
        "root_available_bytes": available,
        "root_filesystem": root_usage(filesystem),
        "role_root_allocated_bytes": total,
        "unclassified_allocated_bytes": total - sum(
            row["allocated_bytes"] for entries in copies.values() for row in entries
        ),
        "unreadable_pins": unreadable_pins,
        "protected_sources": dict(sorted(protected.items())),
        "source_copies": {
            kind: {
                "count": len(entries),
                "allocated_bytes": sum(row["allocated_bytes"] for row in entries),
                "largest": entries[:LIMIT],
            }
            for kind, entries in copies.items()
        },
    }


if __name__ == "__main__":
    try:
        print(json.dumps(inventory(sys.argv[1])))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "unavailable", "reason": type(error).__name__}))
        sys.exit(1)
