#!/usr/bin/env python3
"""Prepare an exact Console release cut. The deployment itself has a separate owner."""

from base64 import b64decode
import hashlib
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode


REPO = "arcforgelabs/platform"
ENVIRONMENT = "production-release"
TEAM_ID = 17535378
CONSOLE = "console-production"
CHANNELS = {"dev", "beta", "stable"}
BUNDLE = "tofu/console/bundle"
PUBLISHER = ".github/workflows/platform-release.yml"
CI_WORKFLOW = ".github/workflows/ci.yml"
PUBLICATION_RECORD = "platform-release.json"
ATTESTATION_LABEL = "<!-- platform-release-attestation:"
TAG = re.compile(r"v([0-9]{4})[.]([1-9][0-9]?)[.]([1-9][0-9]*)(?:-beta[.]([1-9][0-9]*))?")
SHA = r"[0-9a-f]{40}"
TRAIN_BRANCH = re.compile(r"release/[0-9]{4}[.][1-9][0-9]?[.][1-9][0-9]*")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args):
    result = subprocess.run(args, check=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90)
    require(result.returncode == 0, f"{args[0]} request failed: {args[1]}")
    return result.stdout


def github(path, *, pages=False):
    pagination = ["--paginate", "--slurp"] if pages else []
    return json.loads(run("gh", "api", *pagination, f"repos/{REPO}/{path}"))


def latest_release(releases, channel):
    require(channel in {"beta", "stable"}, "unsupported release channel")
    candidates = {}
    for release in releases:
        tag = release.get("tag_name", "")
        match = TAG.fullmatch(tag)
        if not match or release.get("draft") is not False or not release.get("published_at"):
            continue
        year, month, number, beta = match.groups()
        if int(month) > 12 or (beta is not None and channel == "stable"):
            continue
        require(release.get("prerelease") is (beta is not None), f"release metadata disagrees with {tag}")
        key = (int(year), int(month), int(number), beta is None, int(beta or "0"))
        require(key not in candidates, f"duplicate platform release {tag}")
        candidates[key] = release
    require(candidates, f"no published release for {channel}")
    return candidates[max(candidates)]


def published_beta(train, get=github):
    require(re.fullmatch(r"[0-9]{4}[.][1-9][0-9]?[.][1-9][0-9]*", train), "invalid release train")
    prefix = f"v{train}-beta."
    releases = (item for page in get("releases?per_page=100", pages=True) for item in page
                if item.get("tag_name", "").startswith(prefix))
    sha, _ = verify_release(latest_release(releases, "beta"), get)
    return sha


def legacy_publication(release, tag, sha, branch, get):
    # Releases made before publication attestations can use their retained run logs.
    published = release["published_at"]
    # GitHub allows a run to be retried for 30 days after the original dispatch.
    oldest_dispatch = (datetime.fromisoformat(published) - timedelta(days=31)).date().isoformat()
    query = urlencode({"branch": "main", "event": "workflow_dispatch",
                       "created": f"{oldest_dispatch}..{published[:10]}", "per_page": 100})
    pages = get(f"actions/workflows/platform-release.yml/runs?{query}", pages=True)
    candidates = [candidate for page in pages for candidate in page["workflow_runs"]
                  if candidate.get("path") == PUBLISHER and candidate["created_at"] <= published
                  and candidate.get("head_repository", {}).get("full_name") == REPO
                  and not candidate.get("display_title", "").endswith(" (dry run)")]
    marker = f"Release {tag} at {sha} on {branch}"
    exact_step = re.compile(r"^release\t[^\t]+\t\d{4}-\d{2}-\d{2}T\S+ " + re.escape(marker) + r"$", re.M)
    matching = []
    for candidate in candidates:
        run_id, attempts = candidate.get("id"), candidate.get("run_attempt")
        require(type(run_id) is int and run_id > 0 and type(attempts) is int and attempts > 0,
                "invalid Platform Release run")
        for number in range(1, attempts + 1):
            attempt = get(f"actions/runs/{run_id}/attempts/{number}") if attempts > 1 else candidate
            if (attempt.get("conclusion") == "success"
                    and attempt["run_started_at"] <= published <= attempt["updated_at"]):
                logs = run("gh", "run", "view", str(run_id), "--repo", REPO, "--attempt", str(number), "--log")
                if exact_step.search(logs.decode().replace("\r\n", "\n")):
                    matching.append(run_id)
    require(len(matching) == 1, "no unique successful Platform Release attempt identifies the cut")
    return matching[0]


def attested_publication(tag, sha, branch, encoded, get):
    require(len(encoded) <= 1024, "publication record is too large")
    payload = b64decode(encoded, validate=True)
    with TemporaryDirectory() as directory:
        path = Path(directory) / PUBLICATION_RECORD
        path.write_bytes(payload)
        run("gh", "attestation", "verify", str(path), "--repo", REPO,
            "--signer-workflow", f"{REPO}/{PUBLISHER}", "--source-ref", "refs/heads/main",
            "--deny-self-hosted-runners")
    record = json.loads(payload)
    require(record.get("tag") == tag and record.get("source_sha") == sha and record.get("branch") == branch,
            "attested publication record disagrees with the release cut")
    run_id, attempt = record.get("run_id"), record.get("attempt")
    require(type(run_id) is int and run_id > 0 and type(attempt) is int and attempt > 0,
            "attested record lacks a publication attempt")
    workflow = get(f"actions/runs/{run_id}/attempts/{attempt}")
    require(workflow.get("path") == PUBLISHER and workflow.get("head_branch") == "main"
            and workflow.get("event") == "workflow_dispatch" and workflow.get("status") == "completed"
            and workflow.get("conclusion") == "success"
            and workflow.get("head_repository", {}).get("full_name") == REPO,
            "attested Platform Release attempt is not successful")
    return run_id


def verify_ci(sha, branch, get):
    query = urlencode({"head_sha": sha, "per_page": 100})
    pages = get(f"actions/workflows/ci.yml/runs?{query}", pages=True)
    runs = [item for page in pages for item in page["workflow_runs"]
            if item.get("path") == CI_WORKFLOW and item.get("head_sha") == sha
            and item.get("event") in {"push", "workflow_dispatch"}
            and item.get("head_repository", {}).get("full_name") == REPO]
    eligible = [item for item in runs if item.get("head_branch") == branch]
    if not eligible and branch != "main":
        # A stable fix creates a fresh train ref at the SHA already checked on
        # the old train. Creating that ref with the Actions token starts no CI.
        eligible = [item for item in runs if TRAIN_BRANCH.fullmatch(item.get("head_branch") or "")]
    require(eligible and all(type(item.get("run_number")) is int for item in eligible),
            "no Platform CI run for the exact source")
    latest = max(eligible, key=lambda item: item["run_number"])
    run_id = latest.get("id")
    require(type(run_id) is int and run_id > 0 and latest.get("status") == "completed",
            "latest Platform CI run is incomplete")
    # A rerun of unrelated jobs can leave the required gate in an older attempt.
    pages = get(f"actions/runs/{run_id}/jobs?filter=all&per_page=100", pages=True)
    gates = [job for page in pages for job in page["jobs"] if job.get("name") == "platform/ci-gate"]
    require(gates and all(job.get("head_sha") == sha and type(job.get("run_attempt")) is int
                          and type(job.get("id")) is int for job in gates),
            "GitHub Actions platform/ci-gate lacks exact-source evidence")
    gate = max(gates, key=lambda job: (job["run_attempt"], job["id"]))
    require(gate.get("status") == "completed" and gate.get("conclusion") == "success",
            "GitHub Actions platform/ci-gate did not pass")


def verify_source(sha, branch, get):
    require(re.fullmatch(SHA, sha) and (branch == "main" or TRAIN_BRANCH.fullmatch(branch)),
            "invalid release source or branch")
    run("git", "merge-base", "--is-ancestor", sha, f"refs/remotes/origin/{branch}")
    ci_branch = "main"
    if get(f"compare/{sha}...main?per_page=1").get("status") not in {"identical", "ahead"}:
        require(branch != "main", "release source no longer belongs to main")
        ci_branch = branch
        script = Path(__file__).resolve().parents[2] / "ansible/roles/gateway-runner/files/platform-role-self"
        owner = runpy.run_path(str(script))

        def read(method, endpoint, _token):
            prefix = f"/repos/{REPO}/"
            require(method == "GET" and endpoint.startswith(prefix), "invalid release-source query")
            return get(endpoint.removeprefix(prefix))

        try:
            owner["reviewed_train_picks"](read, REPO, "", branch)
        except owner["Refused"] as error:
            raise ValueError(str(error)) from None
    verify_ci(sha, ci_branch, get)


def verify_release(release, get=github):
    tag = release["tag_name"]
    parsed = TAG.fullmatch(tag)
    require(parsed and release.get("draft") is False and release.get("published_at")
            and release.get("prerelease") is (parsed.group(4) is not None), "release is not published")
    train = tag.removeprefix("v").split("-beta.", 1)[0]
    branch = f"release/{train}"
    ref = get(f"git/ref/tags/{tag}")["object"]
    require(ref.get("type") == "tag" and re.fullmatch(SHA, ref.get("sha", "")), "release needs an annotated tag")
    annotated = get(f"git/tags/{ref['sha']}")
    commit = annotated.get("object", {})
    sha = commit.get("sha", "")
    require(annotated.get("tag") == tag and commit.get("type") == "commit" and re.fullmatch(SHA, sha),
            "annotated release tag identity disagrees")
    require(release.get("author", {}).get("login") == "github-actions[bot]"
            and release.get("body", "").startswith(f"Platform {tag} at {sha} (branch {branch})."),
            "release record disagrees with the Platform Release publisher contract")
    body = release["body"]
    if ATTESTATION_LABEL in body:
        encoded = re.findall(r"^" + re.escape(ATTESTATION_LABEL) + r" ([A-Za-z0-9+/=]+) -->$", body, re.M)
        require(len(encoded) == 1, "invalid attested publication marker")
        run_id = attested_publication(tag, sha, branch, encoded[0], get)
    else:
        run_id = legacy_publication(release, tag, sha, branch, get)
    require(run("git", "rev-parse", f"refs/tags/{tag}").decode().strip() == ref["sha"],
            "fetched release tag differs from GitHub")
    verify_source(sha, branch, get)
    return sha, run_id


def bundle_digest(sha):
    run("git", "cat-file", "-e", f"{sha}:{BUNDLE}/dist/index.html")
    run("git", "cat-file", "-e", f"{sha}:{BUNDLE}/dist-worker/index.js")
    contents = run("git", "-c", "tar.umask=0000", "archive", "--format=tar", sha, BUNDLE)
    return hashlib.sha256(contents).hexdigest()


def configured_channel(target, config=None):
    require(target == CONSOLE, "unknown deployment destination")
    config = config or Path(__file__).with_name("deploy-targets.json")
    channel = json.loads(config.read_text(encoding="utf-8"))[target]
    require(channel in CHANNELS, "unsupported release channel")
    return channel


def resolve(target, choice, dev_commit, *, prepared=None, get=github):
    default = configured_channel(target)
    channel = default if choice == "configured" else choice
    require(channel in CHANNELS, "unsupported release channel")
    require(channel == "dev" or not dev_commit, "a commit can be selected only for dev")
    if prepared is not None:
        require(prepared.get("target") == target and prepared.get("channel") == channel,
                "prepared cut does not match the requested target and channel")

    tag = publisher = None
    if channel == "dev":
        sha = dev_commit or os.environ["GITHUB_SHA"]
        verify_source(sha, "main", get)
    else:
        if prepared is None:
            releases = (item for page in get("releases?per_page=100", pages=True) for item in page)
            release = latest_release(releases, channel)
        else:
            tag = prepared.get("tag")
            require(isinstance(tag, str) and TAG.fullmatch(tag), "prepared release requires a valid tag")
            release = latest_release([get(f"releases/tags/{tag}")], channel)
            require(release["tag_name"] == tag, "the release no longer matches the selected tag")
        tag = release["tag_name"]
        sha, publisher = verify_release(release, get)
    return {
        "target": target, "channel": channel, "tag": tag, "source_sha": sha,
        "bundle_sha256": bundle_digest(sha), "publication_run": publisher,
    }


def verify_environment(get=github):
    path = f"environments/{ENVIRONMENT}"
    environment = get(path)
    require(environment.get("name") == ENVIRONMENT and environment.get("can_admins_bypass") is False,
            "production release environment is missing or allows administrator bypass")
    require(environment.get("deployment_branch_policy") ==
            {"protected_branches": False, "custom_branch_policies": True}, "production needs its exact main branch rule")
    rules = environment.get("protection_rules", [])
    reviewers = [rule for rule in rules if rule.get("type") == "required_reviewers"]
    require(len(reviewers) == 1 and len(rules) == 2
            and any(rule.get("type") == "branch_policy" for rule in rules), "unexpected production protection rules")
    entries = reviewers[0].get("reviewers", [])
    require(len(entries) == 1 and entries[0].get("type") == "Team"
            and entries[0].get("reviewer", {}).get("id") == TEAM_ID,
            "production-deployers must be the sole required reviewer")
    branches = get(path + "/deployment-branch-policies?per_page=100")
    require(branches.get("total_count") == 1 and len(branches.get("branch_policies", [])) == 1
            and branches["branch_policies"][0].get("type") == "branch"
            and branches["branch_policies"][0].get("name") == "main", "production environment admits main only")
    updated = environment.get("updated_at", "")
    require(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", updated),
            "production environment changed or lacks a revision time")
    return environment["id"], updated


def reviewer_for_run(run_id, environment_id, get=github):
    require(run_id.isdecimal(), "invalid GitHub run ID")
    history = get(f"actions/runs/{run_id}/approvals")
    matching = [review for review in history
                if any(env.get("id") == environment_id and env.get("name") == ENVIRONMENT
                       for env in review.get("environments", []))]
    require(len(matching) == 1 and matching[0].get("state") == "approved",
            "the production approval record is missing, rejected or ambiguous")
    login = matching[0].get("user", {}).get("login", "")
    require(re.fullmatch(r"[a-zA-Z0-9-]+", login), "production approval has no valid reviewer")
    return login


def write_summary(record):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("### Platform release cut\n\n")
        for key, value in record.items():
            if value is not None:
                summary.write(f"- {key}: `{value}`\n")


def verify_legal_pages():
    """All console versions link to the same website, including older release candidates.
    Use the reviewed policy from the workflow checkout for both steps of this run.
    """
    release = json.loads((Path(__file__).resolve().parents[2] / "ui/legal-release.json").read_bytes())
    routes = ("terms", "privacy", "legal/use", "legal/dpa", "legal/subprocessors", "legal/choices")
    documents = release.get("documents")
    require(release.get("schema") == 1 and isinstance(documents, dict) and set(documents) == set(routes),
            "invalid Console legal release")
    for route in routes:
        response = run("curl", "--fail", "--silent", "--max-time", "15", "--write-out", "%{http_code}",
                       f"https://arcforge.au/{route}")
        require(response.endswith(b"200"), f"cannot read /{route}")
        bodies = re.findall(rb'<main id="main">\n(.*?)</main>', response[:-3], flags=re.S)
        require(len(bodies) == 1, f"unexpected page layout at /{route}")
        body = bodies[0]
        if route == "legal/choices":
            # The website owns the privacy switch script after the exported text.
            text, start, script = body.rpartition(b"<script>")
            if start and script.count(b"</script>") == 1 and script.rstrip().endswith(b"</script>"):
                body = text
        digest = hashlib.sha256(body.rstrip() + b"\n").hexdigest()
        require(digest == documents[route], f"published /{route} differs from the Console legal release")


def main():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF") == "refs/heads/main",
            "run from arcforgelabs/platform main only")
    if sys.argv[1:2] and sys.argv[1] in {"prepare", "preflight", "confirm"}:
        require(os.environ.get("GITHUB_RUN_ATTEMPT") == "1",
                "prepare a new exact cut instead of re-running a confirmation")
    match sys.argv[1:]:
        case ["check-cut", sha, branch]:
            verify_source(sha, branch, github)
        case ["published-beta", train]:
            print(published_beta(train))
        case ["prepare", target, choice, dev_commit]:
            record = resolve(target, choice, dev_commit)
            verify_legal_pages()
            output = Path(os.environ["RUNNER_TEMP"]) / "platform-release-cut.json"
            output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            write_summary(record)
        case ["preflight"]:
            environment_id, updated = verify_environment()
            require(type(environment_id) is int and environment_id > 0, "invalid production environment identity")
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                output.write(f"environment_id={environment_id}\n")
                output.write(f"updated_at={updated}\n")
        case ["confirm", path, target, choice, dev_commit]:
            record = json.loads(Path(path).read_text(encoding="utf-8"))
            require(isinstance(record, dict), "invalid prepared cut")
            require(resolve(target, choice, dev_commit, prepared=record) == record,
                    "the prepared cut or bundle changed")
            environment_id = int(os.environ["PRODUCTION_ENVIRONMENT_ID"])
            require(os.environ["PREPARED_ENVIRONMENT_ID"] == str(environment_id)
                    and os.environ["PREPARED_ENVIRONMENT_UPDATED"] == os.environ["PRODUCTION_ENVIRONMENT_UPDATED"],
                    "production environment changed during approval")
            receipt = dict(record, reviewer=reviewer_for_run(os.environ["GITHUB_RUN_ID"], environment_id),
                           run_id=int(os.environ["GITHUB_RUN_ID"]), workflow_sha=os.environ["GITHUB_SHA"])
            verify_legal_pages()
            output = Path(os.environ["RUNNER_TEMP"]) / "platform-release-confirmation.json"
            output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            write_summary(receipt)
        case _:
            raise ValueError("expected check-cut SHA BRANCH, published-beta TRAIN, preflight, "
                             "prepare TARGET CHANNEL DEV_COMMIT or confirm PATH TARGET CHANNEL DEV_COMMIT")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
