"""One pass over ClawHub submissions. Run outside Actions with a private state directory."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.parse
import urllib.request

from pack import PLUGINS, REPO, require, version
from confirm import confirm

ROOT = f"repos/{REPO}"
WEB = f"https://github.com/{REPO}/actions/runs/"
WORKFLOW = "clawhub.yml"


monitor = None


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True, timeout=60)


def api(path, body=None):
    if monitor:
        return monitor.api(path, body)
    args = []
    for name, value in (body or {}).items():
        if isinstance(value, bool):
            args.extend(["-F", name + "=" + json.dumps(value)])
        else:
            args.extend(["-f", name + "=" + value])
    return json.loads(gh("api", ROOT + "/" + path, *args))


def submission(run):
    rid = run["id"]
    require(type(rid) is int and run["event"] == "workflow_dispatch" and run["head_branch"] == "main"
            and run["path"] == ".github/workflows/" + WORKFLOW and run["run_attempt"] >= 1
            and run["status"] == "completed" and re.fullmatch("[a-f0-9]{40}", run["head_sha"]), "Unexpected run")
    jobs = api(f"actions/runs/{rid}/attempts/1/jobs")["jobs"]
    for job in jobs:
        match = re.fullmatch(r"Approve ([a-z-]+) ([0-9.]+) · ([a-f0-9]{64})", job["name"])
        if not match or not any(s["name"] == "Submit this ClawPack once" and s["conclusion"] == "success"
                                for s in job.get("steps", [])):
            continue
        plugin, number, digest = match.groups()
        version(number)
        name = "@arcforgelabs/" + PLUGINS[plugin][0]
        if monitor:
            log = monitor.job_log(job["id"])
            prefix = "^"
        else:
            log = gh("run", "view", str(rid), "--attempt", "1", "--repo", REPO, "--job", str(job["id"]), "--log")
            prefix = r"\tSubmit this ClawPack once\t"
        attempts = re.findall(prefix + r'\S+ + "attemptId": "([a-zA-Z0-9_-]+)"', log, re.MULTILINE)
        require(len(attempts) == 1, "Missing unique ClawHub attempt")
        commit = run["head_sha"]
        url = WEB + str(rid) + "/job/" + str(job["id"])
        for deploy in api(f"deployments?environment=clawhub-release&sha={commit}&per_page=100"):
            statuses = api(f"deployments/{deploy['id']}/statuses")
            if any(s["log_url"] == url for s in statuses):
                return dict(plugin=plugin, version=number, sha=digest, commit=commit, run=str(rid), name=name,
                            attempt=attempts[0], deployment=deploy["id"], job=url, state="new")
        raise ValueError("Missing matching deployment")
    return {"state": "not-submitted"}


def result(record):
    url = "https://clawhub.ai/api/v1/packages/" + urllib.parse.quote(record["name"], safe="")
    url += "/versions/" + record["version"] + "/publication"
    with urllib.request.urlopen(url, timeout=15) as response:
        require(response.geturl() == url, "Registry redirect")
        data = json.load(response)
    require(data["name"] == record["name"] and data["version"] == record["version"], "Wrong release")
    if data["state"] == "published":
        confirm(record["plugin"], record["version"], record["sha"], record["commit"], record["run"], timeout=1)
        return "success"
    require(data.get("attemptId") == record["attempt"], "Unconfirmed submission")
    if data["state"] == "failed":
        return "failure"
    require(data["state"] == "pending", "Unknown state")
    return "pending"


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def failure_issue(record, path, records):
    marker = "ClawHub run " + record["run"]
    title = f"{record['name']} {record['version']} failed publication ({marker})"
    found = monitor.issues(marker) if monitor else json.loads(gh("issue", "list", "--repo", REPO, "--state", "all", "--search",
                          f'"{marker}" in:title', "--json", "title,url"))
    for issue in found:
        if issue["title"] == title:
            return issue["url"]
    require(not record.get("opening"), "Check uncertain issue creation before retry")
    record["opening"] = True
    save(path, records)
    body = path.parent / ("issue-" + record["run"] + ".md")
    body.write_text(f"ClawHub reported a failed publication for {record['name']} {record['version']}.\n\n"
                    f"[Review the submission]({record['job']}) and check the publisher dashboard before retrying.\n"
                    f"Attempt `{record['attempt']}` · SHA-256 `{record['sha']}`\n")
    if monitor:
        return api("issues", {"title": title, "body": body.read_text()})["html_url"]
    return subprocess.check_output(["octopool", "gh", "issue", "create", "--repo", REPO, "--title", title,
                                    "--body-file", str(body)], env={**os.environ, "OCTOPOOL_NO_FALLBACK": "1"},
                                   timeout=60, text=True).strip().splitlines()[-1]


def set_status(record, state):
    message = {"pending": "Waiting for ClawHub checks", "success": "Published and verified on ClawHub",
               "failure": "ClawHub publication failed"}[state]
    description = f"{record['plugin']} {record['version']} · {message}"
    if monitor:
        description += " (gateway)"
    endpoint = f"deployments/{record['deployment']}/statuses"
    current = api(endpoint)[0]
    require(current["log_url"] == record["job"], "Deployment changed")
    if current["state"] == state and current["description"] == description:
        record["state"] = state
        return
    api(endpoint, dict(state=state, description=description, log_url=record["job"], auto_inactive=False))
    status = api(endpoint)[0]
    require(status["state"] == state and status["description"] == description, "Status not confirmed")
    record["state"] = state


def update(record, path, records):
    if record["state"] == "new":
        # A fresh host rechecks a verified deployment without rolling it back to pending.
        if monitor and record["run"] == "53051048568":
            require(result(record) == "success", "Xero cutover proof failed")
            set_status(record, "success")
            save(path, records)
            return
        set_status(record, "pending")
        save(path, records)
    if record["state"] != "failure":
        set_status(record, result(record))
        save(path, records)
    if record["state"] == "failure" and not record.get("issue"):
        record["issue"] = failure_issue(record, path, records)
        save(path, records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--first-run", type=int, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    args.directory.mkdir(exist_ok=True, parents=True)
    lock = (args.directory / "lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    path = args.directory / "records.json"
    records = json.loads(path.read_text()) if path.exists() else {}
    failures = []
    try:
        runs = api(f"actions/workflows/{WORKFLOW}/runs?event=workflow_dispatch&branch=main&per_page=100")
        for run in runs["workflow_runs"]:
            key = str(run["id"])
            if run["id"] < args.first_run or key in records or run["status"] != "completed":
                continue
            try:
                records[key] = submission(run)
                save(path, records)
            except Exception as exc:
                failures.append((key, type(exc).__name__))
    except Exception as exc:
        failures.append(("discovery", type(exc).__name__))
    for key, record in records.items():
        if record["state"] in ("new", "pending") or (record["state"] == "failure" and not record.get("issue")):
            try:
                update(record, path, records)
                save(path, records)
            except Exception as exc:
                failures.append((key, type(exc).__name__))
    if failures:
        raise SystemExit(f"Check publication records: {failures}")


if __name__ == "__main__":
    main()
