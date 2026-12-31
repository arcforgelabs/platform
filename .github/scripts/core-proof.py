"""Require Core checks for imports. Require the public test owners before accepting private builds."""
import json
import runpy
from pathlib import Path
import re
import subprocess
import sys
import urllib.request

REPO = "arcforgelabs/platform-core"
REPO_ID = 1518809529
ACTIVE_PLUGIN_WORKFLOW = "0204ae5e945564fcd4067b9394b5428a3d93f485"
CLAWPACK_WORKFLOW = "c3e3c705b4b6fa2782adeeab30f384d3bd818c72"
# Workflow ID, file name, reviewed Git blob, hosted runner, required jobs and steps.
# Review the actual commands and the matching input rules before updating a pin.
CHECKS = {
    "behavior": (475058733, "gateway-checks", "0a75aaca403ec48914d30b6fb703834492ac5a2d",
                 "ubuntu-24.04", {"behavior"}, {"Check storage plans using synthetic disks",
                 "Check metrics settings and plugin installation decisions",
                 "Verify memory scope for archived transcripts"}),
    "openbao": (475057160, "openbao", "c2c3bb9689a3d824d35b86a36359e6e300583758",
                "ubuntu-24.04", {"OpenBao loopback tests"}, {"Check audit uploads against a synthetic endpoint",
                "Verify voter selection and service restart decisions",
                "Check transit seal operation, restart and migration"}),
    "desktop": (475052633, "openclaw-linux-desktop", "2e98049e7f6b9679cbf75710c37351fe19e03c09",
                "ubuntu-22.04", {"build (linux-native)"}, {
                    "Install upstream Linux build and test dependencies",
                    "Build and exercise the Linux installer",
                    "Verify the package and source receipt"}),
    "console": (475057759, "console", "ddb74c69460594e786fddabbb5b61f22b55d9eaf",
                "ubuntu-latest", {f"checks-ui ({part})" for part in
                                  ("worker-1", "worker-2", "worker-3", "build", "browser")}
                | {"checks-ui-sign-in (desktop)", "checks-ui-sign-in (phone)"},
                {"Run pnpm install --frozen-lockfile"}),
    "gateway": (475055812, "gateway-setup", "c766b2864472fd511e8ad259f70e1ac6c7093476",
                "ubuntu-24.04", {f"Gateway setup ({part})" for part in
                                 ("profiles", "settings", "plugins", "release")},
                {"Install pinned Ansible core"}),
    "connector": (475057757, "connector-package", "7ff19506e73ea8fafa350b535cb4f07cdba826d6",
                  "ubuntu-24.04", {"package"}, {
                      "Test the vendor package in a disposable Ubuntu container"}),
    "shelf": (475053173, "tool-shelf", "639d7ab3540c3e5a43164b2093287546b701d2f9",
              "ubuntu-24.04", {f"Tool shelf (tool-shelf-{i})" for i in range(1, 4)}, {
                  "Install pinned Ansible core",
                  "Exercise local installs and atomic updates in temporary directories"}),
    "plugins": (475055810, "extensions", "023d93390b5b6205443bee9583e8d865409077b0",
                "ubuntu-latest", {f"Test and build ({group})" for group in (
                    "review and Fergus", "accounts and support", "desktop and tools")}
                | {"Autofill with a local test vault"}, set()),
}


def read_public(path):
    # Only public identifiers leave the runner. Never send the private job token.
    request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}",
                                     headers={"User-Agent": "core-check"})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def local_tree(*repo, ref="HEAD"):
    result = {}
    for record in subprocess.check_output(["git", *repo, "ls-tree", "-rtz", ref]).split(b"\0")[:-1]:
        info, name = record.decode().split("\t", 1)
        mode, _, sha = info.split()
        result[name] = (mode, sha)
    return result


def required_steps(job):
    if job.startswith("Test and build ("):
        return {"Install locked dependencies, test and build"}
    if job == "Autofill with a local test vault":
        return {"Check both approval choices with a disposable account"}
    if job.startswith("checks-ui (worker-"):
        return {"Run both Worker database projects"}
    if job.startswith("checks-ui-sign-in"):
        return {"Run pnpm --filter @arcforgelabs/accounts-theme build:jar",
                "Start pinned Keycloak with the theme, the test realm and a mail catcher",
                "Run pnpm test:browser:install", 'Run pnpm test:sign-in --project="$PROJECT"'}
    return {
        "Gateway setup (profiles)": {"Validate template output and simulated user changes"},
        "Gateway setup (settings)": {"Apply settings to synthetic saved configurations"},
        "Gateway setup (plugins)": {"Exercise plugin lifecycle against a simulated CLI"},
        "Gateway setup (release)": {"Check rendered configurations with stock OpenClaw and pinned plugins"},
        "checks-ui (browser)": {"Run pnpm test:browser:install", "Run pnpm test:ui", "Run pnpm test:demo-state"},
        "checks-ui (build)": {"Run pnpm lint", "Run pnpm build", "Run pnpm build:worker"},
    }.get(job, set())


def verified(kind, get, expected=None, tree=None):
    workflow_id, name, blob, runner, required, steps = CHECKS[kind]
    path = f".github/workflows/{name}.yml"
    query = "branch=main&event=push&per_page=1"
    if expected:
        query += f"&head_sha={expected}"
    runs = get(f"actions/workflows/{workflow_id}/runs?{query}")
    run = runs["workflow_runs"][0]
    sha, run_id = run["head_sha"], run["id"]
    if not (run["repository"]["id"] == run["head_repository"]["id"] == REPO_ID
            and run["repository"]["full_name"] == run["head_repository"]["full_name"] == REPO
            and run["repository"]["private"] is False and run["head_branch"] == "main"
            and run["workflow_id"] == workflow_id and run["path"] == path
            and run["event"] == "push" and (expected is None or sha == expected)
            and type(run["run_attempt"]) is int and run["run_attempt"] >= 1
            and run["status"] == "completed" and run["conclusion"] == "success"
            and re.fullmatch("[a-f0-9]{40}", sha) and type(run_id) is int):
        return None
    if tree is None:
        snapshot = get(f"git/trees/{sha}?recursive=1")
        if snapshot["truncated"] is not False:
            return None
        tree = {entry["path"]: (entry["mode"], entry["sha"]) for entry in snapshot["tree"]}
    packs = kind == "plugins" and tree.get(path) == ("100644", CLAWPACK_WORKFLOW)
    if kind == "plugins" and tree.get(path) == ("100644", ACTIVE_PLUGIN_WORKFLOW):
        packs = True
        required = (required - {"Test and build (review and Fergus)"}) | {"Test and build (Fergus and Xero)"}
    if not packs and tree.get(path) != ("100644", blob):
        return None
    attempt = run["run_attempt"]
    jobs = get(f"actions/runs/{run_id}/attempts/{attempt}/jobs")
    passed = set()
    for job in jobs["jobs"]:
        done = {s["name"] for s in job["steps"] if s["conclusion"] == "success"}
        if packs and job["name"].startswith("Test and build (") and "Verify public ClawPacks without publishing" not in done:
            continue
        if (job["run_id"] == run_id and job["head_sha"] == sha and job["run_attempt"] == attempt
                and job["name"] in required and job["conclusion"] == "success"
                and job["runner_group_name"] == "GitHub Actions" and job["labels"] == [runner]
                and (steps | required_steps(job["name"])) <= done):
            passed.add(job["name"])
    if passed == required:
        return run_id, tree, passed
    return None


# These are the complete push filters in the reviewed workflows, including
# the two files each project reads from its sibling. The workflow is an input.
INPUTS = {
    "behavior": ("components/gateway-checks", "components/gateway-setup/ansible/roles/openclaw-gateway",
                 "components/gateway-setup/scripts/install-ansible", "components/gateway-setup/versions.yaml"),
    "openbao": ("components/openbao-tests",),
    "connector": ("components/connector-package",),
    "gateway": ("components/gateway-setup",),
    "shelf": ("components/tool-shelf",),
    "desktop": ("components/openclaw-linux-desktop",),
    "plugins": ("extensions", "ui/src/components/mascots.json"),
    "console": ("ui", "extensions/connector/src/signed-inventory.ts"),
}


def matcher(kind):
    name = kind.removesuffix("s") + "_match.py"
    return runpy.run_path(str(Path(__file__).with_name(name)))


# These packages now build and test in Platform. Core results cannot cover them.
PLATFORM_PACKAGES = tuple(f"extensions/{name}/" for name in (
    "fergus", "hubspot", "local-browser", "maintenance", "model-instructions", "xero",
))


def check_test_ownership(owned, private, public):
    for path in owned:
        if path.startswith(PLATFORM_PACKAGES):
            raise SystemExit(f"Platform package cannot be imported from Core: {path}")
    # Other plugin suites must match their pinned modes and blobs exactly.
    # This includes Node's bare test.mjs and the Bitwarden browser harness.
    for path, entry in public.items():
        if path.startswith(PLATFORM_PACKAGES) or entry[0] == "040000":
            continue
        test = re.search(r"[.](?:test|spec)[.](?:[cm]?[jt]sx?)$", path)
        if path.startswith("extensions/") and (
                test or path.endswith(("/test.mjs", "/vitest.config.ts")) or path.startswith("extensions/bitwarden/e2e/")):
            if private.get(path) != entry:
                raise SystemExit(f"Missing or changed Core plugin test input: {path}")
        elif path.startswith("ui/") and test and path in private:
            raise SystemExit(f"Remove duplicate Core test from Platform: {path}")


def import_proof(upstream, pin, owned, private, get=read_public):
    """Called only after checking pin ancestry and comparing the whole import."""
    public = local_tree(*upstream, ref=pin)
    if not matcher("desktop")["matches"](private, public):
        raise SystemExit("Desktop inputs differ from Core. Review the desktop import.")
    check_test_ownership(owned, private, public)
    for kind, inputs in INPUTS.items():
        workflow = f".github/workflows/{CHECKS[kind][1]}.yml"
        # A docs-only push need not rerun every workflow. Require the check
        # for the last first-parent change to any input, never today's tip.
        commit = subprocess.check_output(
            ["git", *upstream, "log", "-1", "--first-parent", "--format=%H", pin,
             "--", workflow, *inputs], text=True).strip()
        if not re.fullmatch("[a-f0-9]{40}", commit):
            raise SystemExit(f"No Core source found for {kind}")
        try:
            result = verified(kind, get, commit, public)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            print(f"Could not confirm Core {kind} ({type(exc).__name__})", file=sys.stderr)
            result = None
        if not result:
            raise SystemExit(f"Core {kind} must pass at {commit}. Check the workflow in "
                             f"https://github.com/{REPO}/actions/workflows/{CHECKS[kind][1]}.yml "
                             "and retry after a complete green run.")
        run_id, _, groups = result
        print(f"Core {kind} {commit}: https://github.com/{REPO}/actions/runs/{run_id}", file=sys.stderr)
        if kind == "plugins" and not matcher("vault")["matches"](private, public, groups):
            raise SystemExit("Review the private vault install against the tested Core inputs.")
    return []
