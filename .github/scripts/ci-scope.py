"""Select CI lanes from the changed paths (the upstream ci.yml preflight job).

SCOPES is a JSON map of lane -> path globs. A pull request or a push to main
turns a lane on when a changed path matches one of its globs. A push compares
the new main commit with the commit before it (github.event.before), as the
upstream ci.yml does. A manual run, a change to CI itself, or a push whose
previous commit is missing or unknown (a new branch, a force push) turns every
lane on. Prints one `lane=true|false` line per
lane for $GITHUB_OUTPUT.

Unchanged-input reuse (the upstream adaptive-testing pattern, unchanged inputs
only, no prediction): each lane in REUSE_LANES gets a fingerprint of the blobs
its globs match, plus the CI files. The lane job saves an empty cache entry
named for that fingerprint when it passes. On a pull request, a lane whose
entry already exists is turned off. An entry on main always counts. An entry
on the pull request's own ref counts only when the pull request branch is in
this repository: a pull request run can save an entry with any name under its
own ref, so for a pull request from a fork such an entry proves nothing. A
pull request from a fork reuses main entries only. A push to main reuses
main entries and the entries of the one pull request that GitHub names as
the source of the pushed commit (its merge commit is that commit), only when
that pull request's branch is in this repository: the merge then reruns no
lane whose inputs already passed on the pull request. A manual run never
reuses. Any error reading the cache list or the pull request runs the lane.
Repository variable PLATFORM_CI_REUSE=off turns reuse off. Prints
`fingerprints=<json>` and `reused=<lanes>` too.

A draft pull request (DRAFT=true) runs the light lanes only. Each selected
lane in REUSE_LANES (the heavy lanes, each on its own runner) is turned off
and printed in `deferred=<lanes>`. Marking the pull request ready for review
starts a new run that selects them. platform/ci-gate fails while a lane is
deferred, so a draft's run never passes for a commit whose heavy lanes did
not run.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

KEY_PREFIX = "ci-lane-pass-v1"

# Cache entries on this ref always count as proof. A pull request run saves
# under refs/pull/<n>/merge and can never save here.
TRUSTED_REF = "refs/heads/main"

CI_FILES = {".github/workflows/ci.yml", ".github/scripts/ci-scope.py", ".github/scripts/test-ci-scope.py"}


def regex(glob):
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif glob.startswith("**", i):
            out, i = out + ".*", i + 2
        elif glob[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif glob[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(glob[i]), i + 1
    # re.S: a newline in a file name must not hide the file from "**".
    return re.compile(out + r"\Z", re.S)


def changed(event, base, head):
    """The changed paths, or None when every lane must run."""
    if event == "pull_request":
        return subprocess.run(
            ["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...{head}"],
            check=True, capture_output=True, text=True).stdout.split("\0")[:-1]
    if event != "push" or not base or not head or set(base) == {"0"}:
        return None
    # A force push can leave the old main commit unknown: then run every lane.
    known = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], capture_output=True)
    if known.returncode:
        return None
    return subprocess.run(
        ["git", "diff", "--name-only", "--no-renames", "-z", f"{base}...{head}"],
        check=True, capture_output=True, text=True).stdout.split("\0")[:-1]


def tracked():
    """(mode and blob, path) for every tracked file in the checkout."""
    out = subprocess.run(["git", "ls-files", "-s", "-z"], check=True, capture_output=True, text=True).stdout
    rows = []
    for row in out.split("\0"):
        if row:
            meta, path = row.split("\t", 1)
            rows.append((" ".join(meta.split()[:2]), path))
    return rows


def fingerprint(globs, files):
    """One hash for a lane's inputs: the blobs its globs match, and the CI files."""
    pats = [regex(g) for g in globs]
    h = hashlib.sha256(KEY_PREFIX.encode())
    for blob, path in sorted(files, key=lambda r: r[1]):
        if path in CI_FILES or any(p.match(path) for p in pats):
            h.update(f"{blob} {path}\n".encode())
    return h.hexdigest()[:40]


def cache_refs(repo, token, key):
    """The refs that hold a cache entry with exactly this key."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/caches?per_page=100&key={key}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    return {c["ref"] for c in data.get("actions_caches", []) if c.get("key") == key}


def merged_pr_ref(repo, token, sha):
    """refs/pull/<n>/merge of the same-repository pull request merged as sha, else ""."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/commits/{sha}/pulls",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            pulls = json.load(r)
    except Exception as e:  # never reuse on doubt
        print(f"pull request lookup failed, no pull request entries: {e}", file=sys.stderr)
        return ""
    found = [p for p in pulls if isinstance(p, dict) and p.get("merge_commit_sha") == sha
             and p.get("merged_at") and ((p.get("head") or {}).get("repo") or {}).get("full_name") == repo
             and (p.get("base") or {}).get("ref") == "main" and isinstance(p.get("number"), int)]
    return f"refs/pull/{found[0]['number']}/merge" if len(found) == 1 else ""


def reusable(lane, fp, refs_for, allowed):
    try:
        return bool(refs_for(f"{KEY_PREFIX}-{lane}-{fp}") & allowed)
    except Exception as e:  # never skip on doubt
        print(f"reuse lookup failed for {lane}, running it: {e}", file=sys.stderr)
        return False


def main():
    scopes = json.loads(os.environ["SCOPES"])
    event = os.environ.get("EVENT")
    diff = changed(event, os.environ.get("BASE", ""), os.environ.get("HEAD", ""))
    every = diff is None or bool(CI_FILES & set(diff))
    reuse_lanes = [x for x in os.environ.get("REUSE_LANES", "").split(",") if x]
    files = tracked() if reuse_lanes else []
    prints = {lane: fingerprint(scopes[lane], files) for lane in reuse_lanes}
    reuse_on = event in ("pull_request", "push") and os.environ.get("REUSE", "") != "off" and os.environ.get("GH_TOKEN")
    repo = os.environ.get("REPO", "")
    if event == "push":
        # The merged pull request's own entries, found by the pushed commit.
        pr_ref = merged_pr_ref(repo, os.environ["GH_TOKEN"], os.environ.get("HEAD", "")) if reuse_on and repo else ""
        allowed = {TRUSTED_REF} | ({pr_ref} - {""})
    else:
        # The pull request's own ref counts only for a branch in this repository.
        same_repo = bool(repo) and os.environ.get("HEAD_REPO", "") == repo
        allowed = {TRUSTED_REF} | ({os.environ.get("PR_REF", "")} - {""} if same_repo else set())
    refs_for = lambda key: cache_refs(os.environ["REPO"], os.environ["GH_TOKEN"], key)
    draft = event == "pull_request" and os.environ.get("DRAFT", "") == "true"
    reused, deferred = [], []
    for lane, globs in scopes.items():
        pats = [regex(g) for g in globs]
        on = every or any(p.match(f) for f in diff for p in pats)
        if on and reuse_on and lane in prints and reusable(lane, prints[lane], refs_for, allowed):
            on = False
            reused.append(lane)
        if on and draft and lane in reuse_lanes:
            on = False
            deferred.append(lane)
        print(f"{lane.replace('-', '_')}={'true' if on else 'false'}")
    print("fingerprints=" + json.dumps(prints, separators=(",", ":")))
    print("reused=" + ",".join(reused))
    print("deferred=" + ",".join(deferred))


if __name__ == "__main__":
    main()
