"""Select CI lanes from the changed paths (the upstream ci.yml preflight job).

SCOPES is a JSON map of lane -> path globs. A pull request or a push to main
turns a lane on when a changed path matches one of its globs. A push compares
the new main commit with the commit before it (github.event.before), as the
upstream ci.yml does. A manual run, a change to this script or its test, or a
push whose previous commit is missing or unknown (a new branch, a force push)
turns every lane on. Prints one `lane=true|false` line per lane for
$GITHUB_OUTPUT.

A change to .github/workflows/ci.yml turns on only the lanes it can affect: a
lane whose path list changed, and each lane that a changed job reads
(`needs.preflight.outputs.<lane>`). A change outside the lane jobs (the
triggers, permissions, env, concurrency, preflight, the gate, the failure
report), a job that is removed, a changed job that names no lane, or a
workflow file that does not read as expected turns every lane on: a missing
record means more lanes, never fewer.

Unchanged-input reuse (the upstream adaptive-testing pattern, unchanged inputs
only, no prediction): each lane in REUSE_LANES gets a fingerprint of the blobs
its globs match, this script and its test, and the parts of ci.yml that can
change the lane: the part above `jobs:`, the shared jobs, its own path list
and each job that reads it (the whole ci.yml when it does not read as
expected). The lane job saves an empty cache entry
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

WORKFLOW = ".github/workflows/ci.yml"
SCRIPT_FILES = {".github/scripts/ci-scope.py", ".github/scripts/test-ci-scope.py"}
CI_FILES = {WORKFLOW} | SCRIPT_FILES
# Jobs that select, gate or report on every lane: a change to one runs every lane.
SHARED_JOBS = ("preflight", "ci-gate", "pr-failure-report")
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):[ \t]*$", re.M)
LANE_OUTPUT = re.compile(r"needs\.preflight\.outputs\.([A-Za-z0-9_]+)")
OUTPUT_LINE = re.compile(r"^      ([A-Za-z0-9_]+): \$\{\{ steps\.scope\.outputs\.\1 \}\}\n", re.M)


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


def fingerprint(globs, files, part=None):
    """One hash for a lane's inputs: the blobs its globs match and the CI files.

    part is the lane's own part of ci.yml (lane_parts). Without it the hash
    holds the whole ci.yml blob."""
    pats = [regex(g) for g in globs]
    ci = CI_FILES if part is None else SCRIPT_FILES
    h = hashlib.sha256(KEY_PREFIX.encode())
    for blob, path in sorted(files, key=lambda r: r[1]):
        if path in ci or any(p.match(path) for p in pats):
            h.update(f"{blob} {path}\n".encode())
    if part is not None:
        h.update(b"\0ci.yml part\0" + part.encode())
    return h.hexdigest()[:40]


def split_workflow(text):
    """(part above jobs:, {job: its text}, lane path lists, lanes with an output line) of ci.yml, or None.

    The preflight text holds a marker in place of SCOPES and drops each lane's
    output line, so a path list or output line change counts once, for its own
    lane. None when the text does not read as
    expected: then the caller runs every lane."""
    if not text:
        return None
    head, sep, body = text.partition("\njobs:\n")
    marks = list(JOB.finditer(body))
    if not sep or not marks or marks[0].start() != 0:
        return None
    jobs = {}
    for i, m in enumerate(marks):
        if m.group(1) in jobs:
            return None
        jobs[m.group(1)] = body[m.start():marks[i + 1].start() if i + 1 < len(marks) else len(body)]
    pre = jobs.get("preflight", "")
    start = pre.find("SCOPES: '")
    stop = pre.find("}'\n", start)
    if start < 0 or stop < 0 or pre.find("SCOPES: '", start + 1) >= 0:
        return None
    # A single-quoted YAML value folds each line break and its indent to one space.
    raw = pre[start + len("SCOPES: '"):stop + 1]
    try:
        scopes = json.loads(" ".join(line.strip() for line in raw.split("\n")).replace("''", "'"))
    except ValueError:
        return None
    if not isinstance(scopes, dict) or not all(isinstance(v, list) for v in scopes.values()):
        return None
    pre = pre[:start] + "SCOPES: <lane path lists>" + pre[stop + 2:]
    # Each lane's own output line counts for that lane only, like its path list.
    names = {lane.replace("-", "_"): lane for lane in scopes}
    outputs = {names[m.group(1)] for m in OUTPUT_LINE.finditer(pre) if m.group(1) in names}
    jobs["preflight"] = OUTPUT_LINE.sub(lambda m: "" if m.group(1) in names else m.group(0), pre)
    return head, jobs, scopes, outputs


def job_lanes(text, lanes):
    """The lanes that a job reads through needs.preflight.outputs.<lane>."""
    names = {lane.replace("-", "_"): lane for lane in lanes}
    return {names[m] for m in LANE_OUTPUT.findall(text) if m in names}


def workflow_lanes(old, new):
    """The lanes that a ci.yml change from old to new can affect, or None for every lane."""
    a, b = split_workflow(old), split_workflow(new)
    if a is None or b is None or a[0] != b[0]:
        return None
    (_, old_jobs, old_scopes, old_out), (_, new_jobs, new_scopes, new_out) = a, b
    on = {lane for lane, globs in new_scopes.items() if old_scopes.get(lane) != globs}
    on |= (old_out ^ new_out) & set(new_scopes)
    for name in set(old_jobs) | set(new_jobs):
        if old_jobs.get(name) == new_jobs.get(name):
            continue
        if name in SHARED_JOBS or name not in new_jobs:
            return None
        lanes = job_lanes(new_jobs[name], new_scopes) | (job_lanes(old_jobs.get(name, ""), old_scopes) & set(new_scopes))
        if not lanes:
            return None
        on |= lanes
    return on


def lane_parts(text, lanes):
    """{lane: the part of ci.yml its fingerprint holds}, or None when ci.yml does not read."""
    w = split_workflow(text)
    if w is None:
        return None
    head, jobs, scopes, _ = w
    shared = head + "".join(jobs.get(j, "") for j in SHARED_JOBS)
    return {lane: shared + json.dumps(scopes.get(lane)) + "".join(
        jobs[j] for j in sorted(jobs) if j not in SHARED_JOBS and lane in job_lanes(jobs[j], scopes))
        for lane in lanes}


def show(rev, path):
    """The text of path at rev, or None."""
    out = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else None


def read(path):
    """The text of a checkout file, or None."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def merge_base(base, head):
    out = subprocess.run(["git", "merge-base", base, head], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else ""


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
    base, head = os.environ.get("BASE", ""), os.environ.get("HEAD", "")
    diff = changed(event, base, head)
    every = diff is None or bool(SCRIPT_FILES & set(diff))
    workflow_on = set()
    if not every and WORKFLOW in diff:
        found = merge_base(base, head)
        lanes = workflow_lanes(show(found, WORKFLOW), show(head, WORKFLOW)) if found else None
        every = lanes is None
        workflow_on = lanes or set()
    reuse_lanes = [x for x in os.environ.get("REUSE_LANES", "").split(",") if x]
    files = tracked() if reuse_lanes else []
    parts = lane_parts(read(WORKFLOW), reuse_lanes) if reuse_lanes else None
    prints = {lane: fingerprint(scopes[lane], files, parts[lane] if parts else None) for lane in reuse_lanes}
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
        on = every or lane in workflow_on or any(p.match(f) for f in diff for p in pats)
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
