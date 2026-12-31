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
    seconds, ms, ids, seen = {}, {}, [], set()
    for job in records["jobs"]:
        name = job["name"].removeprefix("disposable / ")
        if job["conclusion"] != "success" or " (" not in name:
            continue
        dt = datetime.datetime.fromisoformat
        seconds[name] = int((dt(job["completed_at"]) - dt(job["started_at"])).total_seconds())
        if not re.fullmatch(r"checks-ui \(worker-[123]\)", name):
            continue
        ids.append(job["id"])
        log = re.sub(r"\x1b\[[0-9;]*m", "", api(f"jobs/{job['id']}/logs"))
        for engine, file, duration in re.findall(
                r"✓ +(worker(?:-pg)?) +(worker/[\w./-]+\.test\.ts) +\([^\n]*?\) +(\d+)ms", log):
            if (engine, file) in seen:
                raise ValueError("Duplicate test record")
            seen.add((engine, file))
            ms[file] = ms.get(file, 0) + int(duration)
    tests = {str(f.relative_to(ROOT / "ui")).replace("\\", "/")
             for f in (ROOT / "ui/worker").rglob("*.test.ts")}
    # A clean checkout has only private tests. Include all pinned Worker tests
    # without downloading source or trusting an earlier timing snapshot.
    tests.update(path.removeprefix("ui/") for path in
                 (ROOT / "platform-core.lock").read_text(encoding="utf-8").splitlines()[1:]
                 if path.startswith("ui/worker/") and path.endswith(".test.ts"))
    if len(ids) != 3 or not tests or tests != set(ms) or not all(
            ("worker", f) in seen for f in tests):
        raise ValueError("Missing worker measurements. Keep previous snapshot")
    return ({"run": int(run_id), "seconds": seconds},
            {"run": int(run_id), "jobs": sorted(ids), "ms": ms})


if __name__ == "__main__":
    matrix, workers = snapshot(*sys.argv[1:])
    for file, data in [(".github/scripts/matrix-times.json", matrix), ("ui/scripts/worker-times.json", workers)]:
        (ROOT / file).write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf8")
