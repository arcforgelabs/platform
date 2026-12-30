"""Pair this event's two workflows without giving either Actions write access."""
import json
import os
import sys
import time
import urllib.request

REPO = "arcforgelabs/platform"
BUILD = "Build and test offline with freshly verified inputs"
VERIFY = "Verify this package against source pins"
STAGE = "Stage verified bytes for comparison"


def get(path):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/actions/{path}",
                                 headers={"Authorization": "Bearer " + os.environ["READ_ACTIONS"]})
    with urllib.request.urlopen(req, timeout=6) as response:
        return json.load(response)


def peer(workflow):
    event = os.environ["GITHUB_EVENT_NAME"]
    head = os.environ["EVENT_HEAD"]
    data = get(f"runs?event={event}&head_sha={head}&per_page=50")
    # Never use a prior attempt, an earlier push of the same head or a fork.
    runs = [r for r in data["workflow_runs"] if r["path"] == ".github/workflows/" + workflow
            and r["head_sha"] == head and r["event"] == event and r["run_attempt"] == 1
            and r["head_repository"]["full_name"] == REPO and (workflow != "ci.yml" or r["status"] != "completed")]
    if workflow == "native-boat.yml":
        # API returns newest first. Job names bind the exact CI run, merge SHA and copy.
        return int(runs[0]["id"]) if runs else None
    if len(runs) == 1:
        return int(runs[0]["id"])


def jobs(run):
    data = get(f"runs/{run}/attempts/1/jobs?per_page=100")
    if len(data["jobs"]) != data["total_count"]:
        raise ValueError("incomplete job list")
    return data["jobs"]


def requested(run):
    current = jobs(run)
    # GitHub may spend five minutes cancelling a superseded PR before
    # preflight even appears. Only the optional dispatcher waits for it.
    if not current:
        return "pending"
    for job in current:
        # A failed preflight cannot start a native build. Do not wait out
        # the dispatcher deadline when cancellation wins the race.
        if job["name"] == "preflight" and job["conclusion"] in ("failure", "cancelled", "skipped"):
            return False
        if job["name"] == "native-build (a)" and job["status"] in ("queued", "in_progress", "waiting"):
            return True
        if job["name"].startswith("native-build") and job["conclusion"] == "skipped":
            return False


def result(job):
    if job["labels"] != ["boat-large"]:
        raise ValueError("wrong Boat job label")
    if job["status"] != "completed":
        return job["status"]
    steps = {step["name"]: step["conclusion"] for step in job.get("steps", [])}
    if any(steps.get(step) == "failure" for step in ["Check exact source", BUILD, VERIFY]):
        raise SystemExit("Boat native check failed, inspect the worker log")
    if job["conclusion"] != "success":
        return "fallback"
    if not all(steps.get(step) == "success" for step in ["Check exact source", BUILD, VERIFY, STAGE]):
        raise ValueError("missing successful Boat proof")
    return "verified"


def route(request):
    if os.environ.get("RUNNER_NAME", "").startswith("platform-gce-main-"):
        return
    if (os.environ["GITHUB_RUN_ATTEMPT"] != "1" or os.environ["GITHUB_REPOSITORY"] != REPO
            or os.environ["GITHUB_EVENT_NAME"] not in ("push", "pull_request")
            or os.environ["HEAD_REPO"] != REPO or os.environ.get("DISABLED") == "off"):
        return
    run = None
    deadline = time.monotonic() + (75 if request else 45)
    pending = False
    started = False
    while time.monotonic() < deadline:
        try:
            run = run or peer("ci.yml" if request else "native-boat.yml")
        except OSError:
            time.sleep(3)
            continue
        if run and request:
            try:
                needed = requested(run)
            except OSError:
                time.sleep(3)
                continue
            if needed == "pending":
                if not pending:
                    deadline = time.monotonic() + 375
                    pending = True
                time.sleep(6)
                continue
            if needed is not None:
                return run if needed else None
        elif run:
            name = f"boat {os.environ['GITHUB_RUN_ID']} {os.environ['GITHUB_SHA']} {os.environ['COPY']}"
            try:
                workers = jobs(run)
                matches = [job for job in workers if job["name"] == name]
            except OSError:
                time.sleep(3)
                continue
            if not matches and not started:
                if any(j["name"].startswith("boat ") and j["conclusion"] == "skipped" for j in workers):
                    return
                run = None
            if len(matches) == 1:
                state = result(matches[0])
                if state == "verified":
                    return run
                if state == "fallback":
                    return
                if state == "in_progress" and not started:
                    started = True
                    deadline = time.monotonic() + 300
                    print(f"Boat worker running in {run}", flush=True)
        time.sleep(5 if started else 3)


if __name__ == "__main__":
    try:
        chosen = route(sys.argv[1] == "request")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Boat unavailable ({type(error).__name__})")
        chosen = None
    print(f"Peer run: {chosen or 'none, use GitHub'}")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print("peer=" + (str(chosen) if chosen else ""), file=output)
