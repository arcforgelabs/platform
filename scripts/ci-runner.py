#!/usr/bin/env python3
"""Select Platform's first-attempt CI runners using the signed-in gh account."""
import argparse
import json
import subprocess
import sys

REPO = "arcforgelabs/platform"
API = f"repos/{REPO}"
ORG = "orgs/arcforgelabs/actions/runner-groups"
GROUP = "platform-workstation-ci"
BOX = "PLATFORM_CI_BOX"
RUNNER = "PLATFORM_CI_RUNNER"
PAID = ("blacksmith", "boat-small", "boat")


def gh(*args):
    return subprocess.run(["gh", *args], check=True, stdout=subprocess.PIPE,
                          encoding="utf-8").stdout


def read(path):
    return json.loads(gh("api", path))


def settings():
    values = {}
    for scope in ("organization-variables", "variables"):
        pages = json.loads(gh("api", "--paginate", "--slurp",
                              f"{API}/actions/{scope}?per_page=100"))
        variables = [v for page in pages for v in page["variables"]]
        if not pages or len(variables) != pages[0]["total_count"]:
            raise ValueError("Incomplete variable list")
        values.update({v["name"]: v["value"] for v in variables
                       if v["name"] in (BOX, RUNNER)})
    return values.get(BOX, "off"), values.get(RUNNER, "off")


def effective(box, runner):
    if box == "on":
        return "legacy box"
    if runner.lower() == "local":
        return "local (extensions on main pushes only)"
    return runner if runner in PAID else "native"


def show(state):
    box, runner = state
    print(f"First eligible attempt: {effective(*state)} ({BOX}={box}, {RUNNER}={runner})")
    if box not in ("off", "on") or runner not in ("off", "local", *PAID) or (
            box == "on" and runner != "off"):
        print("Conflicting or unknown settings. Use native to reset.", file=sys.stderr)


def collection(path, key):
    data = read(path + "?per_page=100")
    if data["total_count"] != len(data[key]):
        raise ValueError(f"Incomplete {key} list")
    return data[key]


def require_local():
    repo = read(API)
    # Fork creation is independent of executing fork code. GitHub enforces
    # the group restriction even if a PR edits its own workflow.
    if repo["private"] is not True or repo["default_branch"] != "main":
        raise ValueError("Local blocked. Expected private Platform with main as default.")
    if read(f"{API}/branches/main")["protected"] is not True:
        raise ValueError("Local blocked. Main must be protected.")
    policy = read(f"{API}/actions/permissions/fork-pr-workflows-private-repos")
    if policy["run_workflows_from_fork_pull_requests"] is not False:
        raise ValueError("Local blocked. Fork workflows must be disabled.")
    groups = collection(ORG, "runner_groups")
    selected = [g for g in groups if g["name"] == GROUP]
    if len(selected) != 1:
        raise ValueError("Missing or ambiguous platform-workstation-ci runner group.")
    group = selected[0]
    path = f"{ORG}/{group['id']}"
    if (group["default"] is not False or group["inherited"] is not False
            or group["visibility"] != "selected" or group["allows_public_repositories"] is not False
            or group["restricted_to_workflows"] is not True
            or group["selected_workflows"] != [f"{REPO}/.github/workflows/ci.yml@refs/heads/main"]
            or [r["id"] for r in collection(path + "/repositories", "repositories")] != [repo["id"]]):
        raise ValueError("Local blocked. Check platform-workstation-ci repository and workflow restrictions.")
    runners = collection(path + "/runners", "runners")
    if len(runners) != 1:
        raise ValueError("Local requires a dedicated group with exactly one runner.")
    runner = runners[0]
    labels = {label["name"].lower() for label in runner["labels"]}
    if (labels != {"self-hosted", "linux", "x64", "platform-workstation"}
            or runner["status"] != "online" or runner["busy"] is not False
            or runner["ephemeral"] is not True):
        raise ValueError("No eligible one-job runner in platform-workstation-ci.")



def switch(mode, approved):
    before = settings()
    show(before)
    if mode == "status":
        return
    if mode in PAID and not approved:
        raise ValueError("Paid provider requires Samuel's approval and --approved-spend.")
    if mode == "local":
        require_local()
    target = ("off", "off" if mode == "native" else mode)
    state = before
    # Clear a hidden paid choice before releasing the box override.
    steps = [(0, "off"), (1, target[1])]
    if before[0] != "off":
        steps.insert(0, (1, "off"))
    for index, value in steps:
        if state == target:
            break
        if state[index] == value:
            continue
        if settings() != state:
            raise ValueError("Settings changed concurrently. Check status.")
        gh("variable", "set", (BOX, RUNNER)[index], "--repo", REPO, "--body", value)
        expected = list(state)
        expected[index] = value
        state = settings()
        if state != tuple(expected):
            raise ValueError("Write did not verify. Check status and reset to native.")
    show(state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="status",
                        choices=("status", "native", "local", *PAID))
    parser.add_argument("--approved-spend", action="store_true")
    args = parser.parse_args()
    try:
        switch(args.mode, args.approved_spend)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Stopped: {exc}")
