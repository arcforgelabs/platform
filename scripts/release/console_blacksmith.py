"""Off-runner, read-only qualification. A completed fixture never admits a writer."""
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import console_compute as c

INSTALLATION = {"installation_name": "arcforgelabs", "installation_model_id": 451246}
FLOW = ".github/workflows/runner-canary-compute.yml"
STEP = "Exercise the Console fallback without private inputs"
NAME = "Qualify blacksmith"
require = c.require


def vendor(*args):
    output = subprocess.run(["blacksmith", *args, "--org", "arcforgelabs", "--format", "json"],
                            capture_output=True, check=True, timeout=15)
    return json.loads(output.stdout, parse_float=Decimal)


def cost_cents(catalog):
    sku, = [item for item in catalog["skus"] if item["label"] == c.BLACKSMITH]
    require(sku["arch"] == "amd64" and sku["os"] == "ubuntu-26.04" and sku["vcpus"] == 2)
    price = c.amount(sku["cost_per_minute_usd"])
    require(price > 0)
    return int((100 * c.MINUTES * price).to_integral_value(rounding=ROUND_CEILING))


def check_group(job):
    require(job["runner_group_id"] == c.BLACKSMITH_GROUP_ID and
            job["runner_group_name"] == c.BLACKSMITH_GROUP and job["labels"] == [c.BLACKSMITH]
            and type(job["runner_id"]) is int and job["runner_id"] > 0
            and re.fullmatch(c.BLACKSMITH + "-[a-z0-9]{16}", job["runner_name"]))


def machine(stats, job_id):
    require(stats["installation"] == INSTALLATION and stats["job_id"] == str(job_id)
            and type(stats["vm_id"]) is str and bool(stats["vm_id"].strip()))
    return hashlib.sha256(stats["vm_id"].encode()).hexdigest()


def live_machine(ticket, job, get=c.read, provider=vendor):
    """Owner-only signal before access and at spend. Missing live telemetry holds.

    Caller separately authenticates the job and checks policy, isolation, ticket,
    immutable machine binding and revocation. Never accept worker-supplied stats.
    """
    require(ticket.provider == "blacksmith" and ticket.slot == c.BLACKSMITH)
    job_id = job["id"]
    require(type(job_id) is int and job_id > 0)
    check_group(job)
    digest = machine(provider("jobs", "stats", str(job_id), "--timeseries=false"), job_id)
    current = get(f"repos/{c.REPO}/actions/jobs/{job_id}")
    check_group(current)
    require(current["status"] == "in_progress" and current["run_attempt"] == 1
            and current["head_sha"] == ticket.source and current["name"] == "execute"
            and all(current[k] == job[k] for k in ("id", "run_id", "head_sha", "name", "status",
                                                  "run_attempt", "runner_name", "runner_id")))
    return digest


def qualify(run_id, source, get=c.read, provider=vendor):
    require(re.fullmatch("[1-9][0-9]*", run_id) and re.fullmatch("[0-9a-f]{40}", source))
    path = f"repos/{c.REPO}/actions/runs/{run_id}"
    run = get(path)
    require(run["id"] == int(run_id) and run["repository"]["id"] == 1409878220
            and run["path"] == FLOW and run["head_sha"] == source and run["run_attempt"] == 1
            and run["head_branch"] == "main" and run["event"] == "workflow_dispatch"
            and run["status"] == "completed" and run["conclusion"] == "success")
    jobs = get(path + "/attempts/1/jobs")
    require(jobs["total_count"] == len(jobs["jobs"]) == 1)
    job, = jobs["jobs"]
    check_group(job)
    require(job["name"] == NAME and job["run_id"] == int(run_id) and job["run_attempt"] == 1
            and job["head_sha"] == source and job["conclusion"] == "success"
            and [s["conclusion"] for s in job["steps"] if s["name"] == STEP] == ["success"])
    job_id = str(job["id"])
    require(re.fullmatch("[1-9][0-9]*", job_id))
    report = provider("jobs", "list", "--repo", c.REPO, "--job-name", NAME,
                      "--runner-label", c.BLACKSMITH, "--limit", "200")
    require(report["installation"] == INSTALLATION)
    row, = [r for r in report["jobs"] if r["job_id"] == job_id]
    require(row["run_id"] == run_id and row["repository_name"] == c.REPO
            and row["workflow_name"] == "Runner canary compute" and row["job_name"] == NAME
            and row["runner_label"] == c.BLACKSMITH and row["conclusion"] == "success")
    machine(provider("jobs", "stats", job_id, "--timeseries=false"), job_id)
    return dict(source=source, run=run_id, job=job_id, compute=c.BLACKSMITH,
                estimate_cents=cost_cents(provider("runners", "catalog")))


if __name__ == "__main__":
    try:
        print(json.dumps(qualify(*sys.argv[1:])))
    except Exception:
        sys.exit("Qualification incomplete. No deployment authorized.")
