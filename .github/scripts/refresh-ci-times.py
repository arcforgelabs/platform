"""Refresh advisory durations locally from one successful original Platform CI run."""
import datetime
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def api(path):
    return subprocess.check_output(["gh", "api", "--allow-escape-sequences",
                                    "repos/arcforgelabs/platform/actions/" + path], encoding="utf8")


def snapshot(run_id, sha):
    if not run_id.isdecimal() or not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Expected run ID and exact reviewed SHA")
    run = json.loads(api("runs/" + run_id))
    if not (run["repository"]["id"] == 1409878220 and run["head_repository"]["id"] == 1409878220
            and run["path"] == ".github/workflows/ci.yml" and run["head_sha"] == sha
            and run["run_attempt"] == 1 and run["conclusion"] == "success"
            and (run["event"] == "pull_request" or (run["event"] == "push" and run["head_branch"] == "main"))):
        raise ValueError("Expected successful original Platform CI")
    records = json.loads(api(f"runs/{run_id}/attempts/1/jobs?per_page=100"))
    if records["total_count"] != len(records["jobs"]):
        raise ValueError("Incomplete job inventory")
    seconds = {}
    for job in records["jobs"]:
        name = job["name"].removeprefix("disposable / ")
        if job["conclusion"] != "success" or " (" not in name:
            continue
        dt = datetime.datetime.fromisoformat
        seconds[name] = int((dt(job["completed_at"]) - dt(job["started_at"])).total_seconds())
    if not seconds:
        raise ValueError("No matrix jobs. Keep the previous snapshot")
    return {"run": int(run_id), "seconds": seconds}


if __name__ == "__main__":
    data = snapshot(*sys.argv[1:])
    (ROOT / ".github/scripts/matrix-times.json").write_text(
        json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf8")
