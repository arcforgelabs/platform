"""Reuse a reviewed platform-core check. A miss means run it privately."""
import runpy
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.request

REPO = "arcforgelabs/platform-core"
REPO_ID = 1518809529
# Workflow ID, file name, reviewed Git blob, hosted runner, required jobs and steps.
# Review the actual commands and the matching input rules before updating a pin.
CHECKS = {
    "desktop": (475052633, "openclaw-linux-desktop", "2e98049e7f6b9679cbf75710c37351fe19e03c09",
                "ubuntu-22.04", {"build (linux-native)"}, {
                    "Install upstream Linux build and test dependencies",
                    "Build and exercise the Linux installer",
                    "Verify the package and source receipt"}),
    "connector": (475057757, "connector-package", "7ff19506e73ea8fafa350b535cb4f07cdba826d6",
                  "ubuntu-24.04", {"package"}, {
                      "Test the vendor package in a disposable Ubuntu container"}),
    "shelf": (475053173, "tool-shelf", "639d7ab3540c3e5a43164b2093287546b701d2f9",
              "ubuntu-24.04", {f"Tool shelf (tool-shelf-{i})" for i in range(1, 4)}, {
                  "Install pinned Ansible core",
                  "Exercise local installs and atomic updates in temporary directories"}),
    "plugins": (475055810, "extensions", "3d3f81374fc17b93497e5bceb1c93b9d7bcac174",
                "ubuntu-latest", {f"Test and build ({group})" for group in (
                    "review and field work", "accounts and support", "desktop and tools")},
                {"Install locked dependencies, test and build"}),
}


def read_public(path):
    # Only public identifiers leave the runner. Never send the private job token.
    request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}",
                                     headers={"User-Agent": "core-check"})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def local_tree():
    result = {}
    for record in subprocess.check_output(["git", "ls-tree", "-rtz", "HEAD"]).split(b"\0")[:-1]:
        info, name = record.decode().split("\t", 1)
        mode, _, sha = info.split()
        result[name] = (mode, sha)
    return result


def verified(kind, get):
    workflow_id, name, blob, runner, required, steps = CHECKS[kind]
    path = f".github/workflows/{name}.yml"
    runs = get(f"actions/workflows/{workflow_id}/runs?branch=main&event=push&per_page=1")
    run = runs["workflow_runs"][0]
    sha, run_id = run["head_sha"], run["id"]
    if not (run["repository"]["id"] == run["head_repository"]["id"] == REPO_ID
            and run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO
            and run["repository"]["private"] is False and run["head_branch"] == "main"
            and run["workflow_id"] == workflow_id and run["path"] == path
            and run["event"] == "push" and run["run_attempt"] == 1
            and run["status"] == "completed" and run["conclusion"] == "success"
            and re.fullmatch("[a-f0-9]{40}", sha) and type(run_id) is int):
        return None
    snapshot = get(f"git/trees/{sha}?recursive=1")
    if snapshot["truncated"] is not False:
        return None
    tree = {entry["path"]: (entry["mode"], entry["sha"]) for entry in snapshot["tree"]}
    if tree.get(path) != ("100644", blob):
        return None
    jobs = get(f"actions/runs/{run_id}/attempts/1/jobs")
    passed = set()
    for job in jobs["jobs"]:
        if (job["run_id"] == run_id and job["head_sha"] == sha and job["run_attempt"] == 1
                and job["name"] in required and job["conclusion"] == "success"
                and job["runner_group_name"] == "GitHub Actions" and job["labels"] == [runner]
                and steps <= {s["name"] for s in job["steps"] if s["conclusion"] == "success"}):
            passed.add(job["name"])
    if passed == required:
        return run_id, tree, passed
    return None


def check(kind, get=read_public, local=local_tree):
    try:
        result = verified(kind, get)
        if not result:
            return False
        run_id, public, groups = result
        private = local()
        # Load only the relevant sibling under python -I, without adding a search path.
        name = kind.rstrip("s") + "_match"
        matcher = runpy.run_path(str(Path(__file__).with_name(name + ".py")))
        if kind == "plugins":
            matches = sorted(p for group in groups for p in matcher["matches"](private, public, group))
        elif kind == "connector":
            matches = matcher["connector_matches"](private, public)
        else:
            matches = matcher["matches"](private, public)
        if matches:
            print(f"Matched https://github.com/{REPO}/actions/runs/{run_id}", file=sys.stderr)
            if kind == "plugins":
                print(" ".join(matches))
            return True
    except Exception as error:
        print(f"Public check unavailable ({type(error).__name__})", file=sys.stderr)
    return False


if __name__ == "__main__":
    sys.exit(0 if check(sys.argv[1]) else 1)
