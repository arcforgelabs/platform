"""Fail an order runner pull request that changes anything but one customer file.

The order runner (ansible/roles/gateway-runner/files/platform-order-runner) opens each pull request from a branch named
order-runner/<order id> (order-runner/removal-<id> for a box delete, order-runner/resize-<id> for a box resize) and merges it when platform/ci-gate passes. Its only
allowed change is one added or modified customers/c<5>.yaml. Any other path,
a second file, a delete or a rename fails here, so the required check stops
the merge. Other branches are not checked. Prints the reason; no output on
pass.
"""
import os
import re
import subprocess
import sys

PREFIX = "order-runner/"
# order-runner/<order id>, or order-runner/removal-<id> for an Owner's box
# delete (platform#819) and order-runner/resize-<id> for an Owner's box
# resize (platform#814): the same one changed customer file.
BRANCH = re.compile(r"order-runner/(removal-|resize-|archive-|unarchive-|abort-archive-)?[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
CUSTOMER_FILE = re.compile(r"customers/c[0-9a-hjkmnp-tv-z]{5}\.yaml")


def problems(head_ref: str, changes: list) -> list:
    """changes: (status, path) pairs from git diff --name-status --no-renames."""
    if not head_ref.startswith(PREFIX):
        return []
    if not BRANCH.fullmatch(head_ref):
        return [f"an order runner branch must be order-runner/<order id>, not {head_ref!r}"]
    if len(changes) != 1:
        return [f"an order runner pull request changes exactly one file, not {len(changes)}"]
    status, path = changes[0]
    out = []
    if status not in ("A", "M"):
        out.append(f"an order runner pull request only adds or changes a file, not status {status!r}")
    if not CUSTOMER_FILE.fullmatch(path):
        out.append(f"an order runner pull request changes only customers/c*.yaml, not {path!r}")
    return out


def main() -> int:
    if os.environ.get("EVENT") != "pull_request":
        return 0
    head_ref = os.environ.get("HEAD_REF", "")
    if not head_ref.startswith(PREFIX):
        return 0
    diff = subprocess.run(
        ["git", "diff", "--name-status", "--no-renames", f"{os.environ['BASE']}...{os.environ['HEAD']}"],
        check=True, capture_output=True, text=True).stdout
    changes = [tuple(line.split("\t", 1)) for line in diff.splitlines() if line]
    bad = problems(head_ref, changes)
    for reason in bad:
        print("order-runner-scope: " + reason, file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
