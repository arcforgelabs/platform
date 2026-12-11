#!/usr/bin/env python3
"""Prepare an exact Console release cut. The deployment itself has a separate owner."""

import hashlib
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlencode


REPO = "arcforgelabs/platform"
ENVIRONMENT = "production-release"
TEAM_ID = 17535378
CONSOLE = "console-production"
BUNDLE = "tofu/console/bundle"
TAG = re.compile(r"v([0-9]{4})[.]([1-9][0-9]?)[.]([1-9][0-9]*)(?:-beta[.]([1-9][0-9]*))?")
SHA = r"[0-9a-f]{40}"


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
    # Check the publisher's trusted workflow as well as the editable release description.
    published = release["published_at"]
    day_before = (datetime.fromisoformat(published) - timedelta(days=1)).date().isoformat()
    query = urlencode({"branch": "main", "event": "workflow_dispatch", "status": "success",
                       "created": f"{day_before}..{published[:10]}", "per_page": 100})
    pages = get(f"actions/workflows/platform-release.yml/runs?{query}", pages=True)
    publishers = [candidate for page in pages for candidate in page["workflow_runs"]
                  if candidate["run_started_at"] <= published <= candidate["updated_at"]
                  and candidate.get("path") == ".github/workflows/platform-release.yml"
                  and not candidate.get("display_title", "").endswith(" (dry run)")]
    require(len(publishers) == 1, "no unique successful Platform Release run for the publication")
    run_id = publishers[0]["id"]
    require(type(run_id) is int and run_id > 0, "invalid Platform Release run")
    logs = run("gh", "run", "view", str(run_id), "--repo", REPO, "--log").decode()
    marker = f"Release {tag} at {sha} on {branch}"
    exact_step = re.compile(r"^release\t[^\t]+\t\d{4}-\d{2}-\d{2}T\S+ " + re.escape(marker) + r"$", re.M)
    require(exact_step.search(logs.replace("\r\n", "\n")) is not None,
            "the Platform Release run does not identify the cut")
    state = get(f"commits/{sha}/check-runs?check_name=platform%2Fci-gate")
    require(any(check.get("conclusion") == "success" and check.get("head_sha") == sha
                and check.get("app", {}).get("slug") == "github-actions"
                for check in state.get("check_runs", [])), "no successful GitHub Actions platform/ci-gate")
    require(run("git", "rev-parse", f"refs/tags/{tag}").decode().strip() == ref["sha"],
            "fetched release tag differs from GitHub")
    run("git", "merge-base", "--is-ancestor", sha, f"refs/remotes/origin/{branch}")
    return sha, run_id


def bundle_digest(sha):
    run("git", "cat-file", "-e", f"{sha}:{BUNDLE}/dist/index.html")
    run("git", "cat-file", "-e", f"{sha}:{BUNDLE}/dist-worker/index.js")
    contents = run("git", "-c", "tar.umask=0000", "archive", "--format=tar", sha, BUNDLE)
    return hashlib.sha256(contents).hexdigest()


def configured_channel(target):
    require(target == CONSOLE, "unknown deployment destination")
    config = Path(__file__).with_name("deploy-targets.json")
    return json.loads(config.read_text(encoding="utf-8"))[target]


def resolve(target, *, get=github):
    channel = configured_channel(target)
    release = latest_release((item for page in get("releases?per_page=100", pages=True) for item in page), channel)
    sha, publisher = verify_release(release, get)
    return {
        "target": target, "channel": channel, "tag": release["tag_name"], "source_sha": sha,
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
            summary.write(f"- {key}: `{value}`\n")


def main():
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF") == "refs/heads/main",
            "run from arcforgelabs/platform main only")
    require(os.environ.get("GITHUB_RUN_ATTEMPT") == "1", "prepare a new exact cut instead of re-running a confirmation")
    match sys.argv[1:]:
        case ["prepare", target]:
            record = resolve(target)
            output = Path(os.environ["RUNNER_TEMP"]) / "platform-release-cut.json"
            output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            write_summary(record)
        case ["preflight"]:
            environment_id, updated = verify_environment()
            require(type(environment_id) is int and environment_id > 0, "invalid production environment identity")
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                output.write(f"environment_id={environment_id}\n")
                output.write(f"updated_at={updated}\n")
        case ["confirm", path]:
            record = json.loads(Path(path).read_text(encoding="utf-8"))
            require(set(record) == {"target", "channel", "tag", "source_sha", "bundle_sha256", "publication_run"},
                    "unknown fields in the prepared release cut")
            require(configured_channel(record["target"]) == record["channel"] and TAG.fullmatch(record["tag"]),
                    "release record does not match the destination configuration")
            release = github(f"releases/tags/{record['tag']}")
            require(latest_release([release], record["channel"])["tag_name"] == record["tag"],
                    "the release no longer matches the selected channel")
            sha, publisher = verify_release(release)
            require(sha == record["source_sha"] and publisher == record["publication_run"]
                    and bundle_digest(sha) == record["bundle_sha256"],
                    "the selected source or bundle changed")
            environment_id = int(os.environ["PRODUCTION_ENVIRONMENT_ID"])
            require(os.environ["PREPARED_ENVIRONMENT_ID"] == str(environment_id)
                    and os.environ["PREPARED_ENVIRONMENT_UPDATED"] == os.environ["PRODUCTION_ENVIRONMENT_UPDATED"],
                    "production environment changed during approval")
            receipt = dict(record, reviewer=reviewer_for_run(os.environ["GITHUB_RUN_ID"], environment_id),
                           run_id=int(os.environ["GITHUB_RUN_ID"]), workflow_sha=os.environ["GITHUB_SHA"])
            output = Path(os.environ["RUNNER_TEMP"]) / "platform-release-confirmation.json"
            output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            write_summary(receipt)
        case _:
            raise ValueError("expected prepare TARGET, preflight, or confirm PATH")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
