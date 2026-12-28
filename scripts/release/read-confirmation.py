"""Read GitHub evidence for an expected Platform cut. Never dispatch or admit a write."""
import hashlib
import io
import json
from pathlib import Path
import re
import runpy
import sys
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[2]
RESOLVER = "scripts/release/resolve-platform-deploy.py"
WORKFLOW = ".github/workflows/platform-deploy.yml"
OWNER = runpy.run_path(str(ROOT / RESOLVER))
require, get, run = (OWNER[key] for key in ("require", "github", "run"))
REPO_ID = 1409878220


def artifact(row, identity):
    name, number = row["name"], row["id"]
    require(type(number) is int and number > 0 and row["expired"] is False
            and 0 < row["size_in_bytes"] <= 65536
            and all(row["workflow_run"][key] == value for key, value in identity.items()),
            "unexpected release artifact identity")
    raw = run("gh", "api", f"repos/{OWNER['REPO']}/actions/artifacts/{number}/zip")
    require(len(raw) == row["size_in_bytes"] and row["digest"] == "sha256:" + hashlib.sha256(raw).hexdigest(),
            "release artifact digest mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        require(archive.namelist() == [name + ".json"], "unexpected release archive contents")
        with archive.open(name + ".json") as member:
            data = member.read(16385)
    require(len(data) <= 16384, "oversized release record")
    return data


def encoded(record):
    return (json.dumps(record, indent=2) + "\n").encode()


def confirmation(number, workflow_sha, target, channel, source):
    """Arguments come from the private order, never from a downloaded artifact."""
    require(type(number) is int and number > 0 and re.fullmatch(OWNER["SHA"], workflow_sha)
            and re.fullmatch(OWNER["SHA"], source) and channel in OWNER["CHANNELS"],
            "invalid expected cut")
    path = f"actions/runs/{number}"
    record = get(path)
    identity = dict(id=number, head_branch="main", head_sha=workflow_sha,
                    repository_id=REPO_ID, head_repository_id=REPO_ID)
    require(record["id"] == number and record["repository"]["id"] == REPO_ID
            and record["head_repository"]["id"] == REPO_ID and record["path"] == WORKFLOW
            and record["event"] == "workflow_dispatch" and record["head_branch"] == "main"
            and record["head_sha"] == workflow_sha and record["run_attempt"] == 1
            and record["status"] == "completed" and record["conclusion"] == "success",
            "expected a successful first Platform Deploy attempt on main")
    run("git", "merge-base", "--is-ancestor", workflow_sha, "refs/remotes/origin/main")
    for filename in (WORKFLOW, RESOLVER):
        require(run("git", "show", f"{workflow_sha}:{filename}") == (ROOT / filename).read_bytes(),
                "release producer differs from trusted checkout")
    jobs = get(path + "/jobs?filter=all&per_page=100")
    require(jobs["total_count"] == len(jobs["jobs"]) == 2
            and {job["name"] for job in jobs["jobs"]} == {"resolve", "confirm"}
            and all(job["run_id"] == number and job["run_attempt"] == 1 and job["head_sha"] == workflow_sha
                    and job["runner_group_id"] == 0 and job["runner_group_name"] == "GitHub Actions"
                    and job["labels"] == ["ubuntu-latest"] and job["conclusion"] == "success"
                    for job in jobs["jobs"]), "missing successful hosted release jobs")
    environment, updated = OWNER["verify_environment"](get)
    require(updated < record["created_at"], "production protection changed since dispatch")
    reviewer = OWNER["reviewer_for_run"](str(number), environment, get)
    listing = get(path + "/artifacts?per_page=100")
    rows = {row["name"]: row for row in listing["artifacts"]}
    require(listing["total_count"] == len(listing["artifacts"]) == 2
            and set(rows) == {"platform-release-cut", "platform-release-confirmation"},
            "ambiguous release artifacts")
    raw = artifact(rows["platform-release-cut"], identity)
    cut = json.loads(raw)
    require(isinstance(cut, dict) and cut.get("source_sha") == source, "unexpected release source")
    expected = OWNER["resolve"](target, channel, source if channel == "dev" else "", prepared=cut, get=get)
    require(encoded(expected) == raw, "release cut mismatch")
    receipt = dict(expected, reviewer=reviewer, run_id=number, workflow_sha=workflow_sha)
    require(artifact(rows["platform-release-confirmation"], identity) == encoded(receipt),
            "release confirmation mismatch")
    require(OWNER["verify_environment"](get) == (environment, updated)
            and get(path) == record, "release run changed during verification")
    return receipt


if __name__ == "__main__":
    try:
        run_id, workflow, destination, choice, commit = sys.argv[1:]
        verified = confirmation(int(run_id), workflow, destination, choice, commit)
        print(hashlib.sha256(json.dumps(verified, sort_keys=True, separators=(",", ":")).encode()).hexdigest())
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.TimeoutExpired, zipfile.BadZipFile):
        sys.exit("Release confirmation unavailable or inconsistent.")
