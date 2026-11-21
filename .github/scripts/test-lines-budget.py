#!/usr/bin/env python3
"""Test-line budget (upstream OpenClaw docs/ci/local-proof.md#test-line-budget).

A change may add up to 400 net test lines. Above that, the change adds a
config/test-lines-allocations/<change>.txt record: one non-negative integer
(lines may hold # comments) that covers the excess, and the pull request
says why the tests are needed. Only records that this change adds or raises
give credit. CI reports an excess as a warning, not a failure.

    python3 -I .github/scripts/test-lines-budget.py BASE HEAD
"""
import re
import subprocess
import sys

ALLOWANCE = 400
RECORDS = "config/test-lines-allocations/"
TEST = re.compile(r"(^|/)(tests?/|test[-_][^/]*$|[^/]*[-_.]test\.[a-z]+$|[^/]*\.spec\.[a-z]+$)")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def is_test(path):
    return not path.startswith(RECORDS) and bool(TEST.search(path))


def record_value(text):
    body = "\n".join(line.split("#", 1)[0] for line in text.splitlines()).split()
    if len(body) != 1 or not body[0].isdigit():
        raise ValueError("a record holds one non-negative integer")
    return int(body[0])


def net_test_lines(base, head):
    net = 0
    for line in git("diff", "--numstat", "--no-renames", f"{base}...{head}").splitlines():
        added, deleted, path = line.split("\t", 2)
        if added == "-" or not is_test(path):  # binary
            continue
        net += int(added) - int(deleted)
    return net


def credit(base, head):
    total = 0
    for path in git("diff", "--name-only", "--diff-filter=AM", f"{base}...{head}", "--", RECORDS).splitlines():
        if not path.endswith(".txt"):
            continue
        new = record_value(git("show", f"{head}:{path}"))
        try:
            old = record_value(git("show", f"{git('merge-base', base, head).strip()}:{path}"))
        except (subprocess.CalledProcessError, ValueError):
            old = 0
        total += max(0, new - old)
    return total


def main(argv):
    base, head = argv[1], argv[2]
    net, got = net_test_lines(base, head), credit(base, head)
    over = net - ALLOWANCE - got
    print(f"net test lines {net}, allowance {ALLOWANCE}, record credit {got}")
    if over > 0:
        print(f"::warning title=Test-line budget::This change adds {net} net test lines, "
              f"{over} over the {ALLOWANCE}-line allowance. Remove {over} lines or add a "
              f"{RECORDS}<change>.txt record of at least {over} and say why in the pull request.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
