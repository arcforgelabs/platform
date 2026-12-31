"""Select CI lanes from the changed paths (the upstream ci.yml preflight job).

SCOPES is a JSON map of lane -> path globs. A pull request or a push to main
turns a lane on when a changed path matches one of its globs. A push compares
the new main commit with the newest main commit whose CI push run passed (the
last green commit), so a failed or cancelled run leaves no commit untested.
When that commit is the pushed commit itself (a re-run), the push compares
with the commit before it (github.event.before), as the upstream ci.yml does.
A manual run, a change to this script or its test, a failed lookup of the
last green commit, or a last green commit that is not an ancestor of the
pushed commit or is more than MAX_GREEN_GAP commits behind it turns every
lane on. Prints one `lane=true|false` line per lane for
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
main entries and the entries of each pull request that GitHub names as the
source of a main commit since the last green commit (its merge commit is that
commit; the newest MAX_PR_LOOKUPS commits only), only when that pull
request's branch is in this repository: the merge then reruns no lane whose
inputs already passed on a pull request. A manual run never
reuses. Any error reading the cache list or the pull request runs the lane.
Repository variable PLATFORM_CI_REUSE=off turns reuse off. Prints
`fingerprints=<json>` and `reused=<lanes>` too.

Native proof uses authenticated Actions job records rather than shared build
caches. A push may reuse a matching complete build on a merged PR since the
last green main commit. A retry can reuse its previous attempt. The package
stays attached to the original build. Release and manual runs build afresh.

Prints `selected_jobs=<json list>`: each ci.yml job that reads a selected
lane. platform/ci-gate fails when one of them was skipped or is not in its
needs, and when the list is null (ci.yml does not read).
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

KEY_PREFIX = "ci-lane-pass-v1"

# Cache entries on this ref always count as proof. A pull request run saves
# under refs/pull/<n>/merge and can never save here.
TRUSTED_REF = "refs/heads/main"
MAX_GREEN_GAP = 50  # more main commits since the last green one: run every lane
MAX_PR_LOOKUPS = 10  # main commits whose merged pull request entries a push may reuse
SHA = re.compile(r"[0-9a-f]{40}\Z")

WORKFLOW = ".github/workflows/ci.yml"
SCRIPT_FILES = {".github/scripts/ci-scope.py", ".github/scripts/test-ci-scope.py"}
CI_FILES = {WORKFLOW} | SCRIPT_FILES
# Jobs that select, gate or report on every lane: a change to one runs every lane.
SHARED_JOBS = ("preflight", "ci-gate", "pr-failure-report")
JOB = re.compile(r"^  ([A-Za-z0-9_-]+):[ \t]*$", re.M)
LANE_OUTPUT = re.compile(r"needs\.preflight\.outputs\.([A-Za-z0-9_]+)")
# A YAML anchor, alias or merge key: one job's text could then change another job.
ANCHOR = re.compile(r"(?:^|[\s:\[,{-])[&*][A-Za-z_][\w-]*(?=[\s,\]}]|$)|<<:", re.M)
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
    if not sep or not marks or marks[0].start() != 0 or ANCHOR.search(text):
        return None
    # A key after the jobs (at column 0) would read as part of the last job.
    if any(line and not line[0].isspace() for line in body.split("\n")):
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


def lane_jobs(text, lanes):
    """{job: the lanes it reads} for each job outside SHARED_JOBS, or None when ci.yml does not read."""
    head, sep, body = (text or "").partition("\njobs:\n")
    marks = list(JOB.finditer(body))
    if not sep or not marks:
        return None
    return {m.group(1): job_lanes(body[m.start():marks[i + 1].start() if i + 1 < len(marks) else len(body)], lanes)
            for i, m in enumerate(marks) if m.group(1) not in SHARED_JOBS}


def selected_jobs(text, lanes, on):
    """The jobs that read a selected lane (they must run, not skip), or None when ci.yml does not read."""
    jobs = lane_jobs(text, lanes)
    return None if jobs is None else sorted(j for j, read_ in jobs.items() if read_ & on)


def unreuse(jobs, reused, on):
    """The reused lanes that must run after all: a job that reads one also reads a lane that runs.

    Such a job runs anyway (its other lane is on) and gates on its own lane
    too, so its old pass would be skipped while the gate needs the job."""
    back, changed = set(), True
    while changed:
        changed = False
        for lane in set(reused) - back:
            if any(lane in read_ and read_ & (on | back) for read_ in (jobs or {}).values()):
                back.add(lane)
                changed = True
    return back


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


def last_green(repo, token):
    """The head commit of the newest passed CI push run on main, or "" on doubt."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/workflows/ci.yml/runs"
        "?branch=main&event=push&status=success&per_page=1",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            runs = json.load(r).get("workflow_runs") or []
        run = runs[0]
        if (run.get("event") == "push" and run.get("head_branch") == "main"
                and run.get("conclusion") == "success" and SHA.match(run.get("head_sha") or "")):
            return run["head_sha"]
        print("last green lookup gave an unexpected run, every lane runs", file=sys.stderr)
    except Exception as e:  # run every lane on doubt
        print(f"last green lookup failed, every lane runs: {e}", file=sys.stderr)
    return ""


def git_ok(*args):
    return subprocess.run(["git", *args], capture_output=True).returncode == 0


def push_base(green, before, head):
    """The commit a push compares with, or None when every lane must run."""
    if not green or not head:
        return None
    if green == head:
        return before
    if not git_ok("cat-file", "-e", f"{green}^{{commit}}") or not git_ok("merge-base", "--is-ancestor", green, head):
        return None
    gap = subprocess.run(["git", "rev-list", "--count", f"{green}..{head}"], capture_output=True, text=True)
    if gap.returncode or int(gap.stdout.strip() or 0) > MAX_GREEN_GAP:
        return None
    return green


def main_commits(base, head):
    """The newest MAX_PR_LOOKUPS first-parent main commits in base..head."""
    out = subprocess.run(["git", "rev-list", "--first-parent", f"--max-count={MAX_PR_LOOKUPS}", f"{base}..{head}"],
                         capture_output=True, text=True)
    return out.stdout.split() if out.returncode == 0 else [head]


def reusable(lane, fp, refs_for, allowed):
    try:
        return bool(refs_for(f"{KEY_PREFIX}-{lane}-{fp}") & allowed)
    except Exception as e:  # never skip on doubt
        print(f"reuse lookup failed for {lane}, running it: {e}", file=sys.stderr)
        return False


# A role matrix result is not a receipt for every possible part. Use Actions'
# per-attempt job records, never a cache key writable by a PR. Compare
# the tested checkout's scoped Git blobs and modes, including CI and tests.
NATIVE = "checks-c0test-native"
ROLE_LANES = {"checks-roles", "roles-tool-shelf", "roles-openbao"}


def role_api(path):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['REPO']}/{path}",
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=8) as response:
        return json.load(response)


def prior_main_run(sha, get):
    """Only the unique CI push for this main commit, never a PR or manual run."""
    repo = os.environ["REPO"]
    if (not SHA.fullmatch(sha) or os.environ.get("EVENT") != "push"
            or os.environ.get("REF") != TRUSTED_REF or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"):
        return None
    data = get(f"actions/workflows/ci.yml/runs?branch=main&event=push&head_sha={sha}&per_page=100")
    runs = data["workflow_runs"]
    if data["total_count"] != 1 or len(runs) != 1:
        return None
    run = runs[0]
    if (run["event"] == "push" and run["path"] == WORKFLOW and run["head_sha"] == sha
            and run["head_branch"] == "main" and run["repository"]["full_name"] == repo
            and run["head_repository"]["full_name"] == repo and int(run["id"]) > 0
            and int(run["run_attempt"]) > 0):
        return run
    return None


def draft_gate_only(run, repo, head, get):
    # A draft gets a separate red gate on the same head before ready_for_review.
    # GitHub can mark that run cancelled even when the gate failed.
    # Never ignore a retry, a partial list, or a run that actually selected work.
    if (run["event"] != "pull_request" or run["path"] != WORKFLOW or run["head_sha"] != head
            or run["repository"]["full_name"] != repo or run["head_repository"]["full_name"] != repo
            or run["run_attempt"] != 1 or run["status"] != "completed"
            or run["conclusion"] not in ("failure", "cancelled")):
        return False
    rid = int(run["id"])
    data = get(f"actions/runs/{rid}/attempts/1/jobs?per_page=100")
    jobs = data["jobs"]
    return (len(jobs) == data["total_count"]
            and [j["name"] for j in jobs if j["conclusion"] != "skipped"] == ["platform/ci-gate"]
            and sum(j["name"] == "preflight" for j in jobs) == 1
            and all(j["run_id"] == rid and j["run_attempt"] == 1 and j["head_sha"] == head
                    and j["status"] == "completed" and j["conclusion"] ==
                    ("failure" if j["name"] == "platform/ci-gate" else "skipped") for j in jobs))


def source_jobs(get, *, merge_sha=None):
    repo = os.environ["REPO"]
    head = merge_sha or os.environ["HEAD"]
    event = os.environ["EVENT"]
    run_id, attempt = int(os.environ["GITHUB_RUN_ID"]), int(os.environ["GITHUB_RUN_ATTEMPT"])
    ref = os.environ.get("PR_REF", "")
    if event == "pull_request":
        if os.environ.get("HEAD_REPO") != repo or not re.fullmatch(r"refs/pull/[1-9][0-9]*/merge", ref):
            return {}, "foreign-pr"
    elif event != "push" or os.environ.get("REF") != TRUSTED_REF:
        return {}, "unsupported-ref"
    if attempt > 1:
        # A full retry may reuse the previous attempt's successful siblings,
        # even if another job failed. Never read a different run or a future attempt.
        run = get(f"actions/runs/{run_id}/attempts/{attempt - 1}")
        if run["id"] != run_id or run["run_attempt"] != attempt - 1:
            return {}, "wrong-attempt"
        if event == "push" and run["head_branch"] != "main":
            return {}, "wrong-branch"
    elif event == "push":
        pulls = get(f"commits/{head}/pulls")
        merged = [p for p in pulls if p["merge_commit_sha"] == head and p["merged_at"]
                  and p["base"]["ref"] == "main" and p["base"]["repo"]["full_name"] == repo
                  and p["head"]["repo"]["full_name"] == repo]
        if len(pulls) >= 30 or len(merged) != 1:
            return {}, "no-unique-merge"
        pr = merged[0]
        head = pr["head"]["sha"]
        ref = f"refs/pull/{int(pr['number'])}/merge"
        if not SHA.fullmatch(head):
            return {}, "invalid-head"
        event = "pull_request"
        runs = get(f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={head}&per_page=100")
        candidates = runs["workflow_runs"]
        if runs["total_count"] != len(candidates) or len(candidates) not in (1, 2):
            return {}, "no-unique-run"
        if len(candidates) == 2:
            candidates = [r for r in candidates if not draft_gate_only(r, repo, head, get)]
        if len(candidates) != 1:
            return {}, "no-unique-run"
        run = candidates[0]
        if run["conclusion"] != "success":
            return {}, "pr-not-green"
    else:
        return {}, "first-pr-attempt"

    if (run["event"] != event or run["path"] != WORKFLOW or run["head_sha"] != head
            or run["repository"]["full_name"] != repo or run["head_repository"]["full_name"] != repo
            or run["status"] != "completed" or run["conclusion"] not in ("success", "failure")):
        return {}, "wrong-source"
    if event == "pull_request":
        # GitHub can clear run.pull_requests after merge. Require a unique
        # reverse association through the commit in that case, never a label alone.
        links = run["pull_requests"]
        if links == [] and os.environ["EVENT"] == "push":
            reverse = get(f"commits/{head}/pulls")
            # A stacked child can contain the parent's head. Keep every row
            # claiming the same PR or merge. Reject a full API page (30).
            links = [p for p in reverse if p["number"] == pr["number"]
                     or p["merge_commit_sha"] == pr["merge_commit_sha"]]
            if (len(reverse) >= 30 or len(links) != 1 or links[0]["number"] != pr["number"]
                    or links[0]["merge_commit_sha"] != pr["merge_commit_sha"] or not links[0]["merged_at"]
                    or links[0]["base"]["repo"]["full_name"] != repo
                    or links[0]["head"]["repo"]["full_name"] != repo):
                return {}, "unlinked-merge"
        if (len(links) != 1 or ref != f"refs/pull/{links[0]['number']}/merge"
                or links[0]["head"]["sha"] != head or links[0]["base"]["ref"] != "main"):
            return {}, "wrong-pr"
    rid, number = int(run["id"]), int(run["run_attempt"])
    data = get(f"actions/runs/{rid}/attempts/{number}/jobs?per_page=100")
    jobs = data["jobs"]
    if len(jobs) != data["total_count"]:
        return {}, "incomplete-jobs"
    return (run, jobs, ref), "ok"


def job_passes(parts, keys, runner, get, *, merge_sha=None, overlap=None):
    source, reason = source_jobs(get, merge_sha=merge_sha)
    if not source:
        return {}, reason
    run, jobs, ref = source
    head, rid, number = run["head_sha"], int(run["id"]), int(run["run_attempt"])
    # A selector edit in an earlier merge makes main request whole-tree
    # receipts. The tip PR may have normal scoped receipts for the exact
    # same tree. Only accept the parts its gate and its own jobs both prove.
    scoped = {}
    if overlap and merge_sha is None and os.environ["EVENT"] == "push" and os.environ["GITHUB_RUN_ATTEMPT"] == "1":
        scopes, files = overlap
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
        coverage = verified_coverage(source, tree, scopes)
        if coverage and not coverage[0]:
            codes = coverage[1]
            candidates = role_keys(scopes, files)
            for lane, group in ROLE_GROUPS.items():
                if codes.get(lane) == "p":
                    scoped.update({part: candidates[part] for part in group})
            if "tool-shelf-1" in scoped:
                scoped["tool-shelf-smoke"] = scoped["tool-shelf-1"]
    passed = {}
    for part in parts:
        name = NATIVE if part == NATIVE else f"checks-roles ({part})"
        matches = [j for j in jobs if j["name"] == name]
        if len(matches) != 1:
            continue
        job = matches[0]
        receipt = f"Role inputs v1 {ref or TRUSTED_REF} {keys[part]} {part}"
        if part == NATIVE:
            receipt = f"Native inputs v1 {ref or TRUSTED_REF} {keys[part]}"
            if not native_steps(jobs, job, receipt):
                continue
        receipts = {receipt}
        if part in scoped:
            receipts.add(f"Role inputs v1 {ref} {scoped[part]} {part}")
        if (job["run_id"] == rid and job["run_attempt"] == number and job["head_sha"] == head
                and job["status"] == "completed" and job["conclusion"] == "success"
                and job["labels"] == [runner] and [step["conclusion"] for step in job["steps"]
                                                   if step["name"] in receipts] == ["success"]):
            passed[part] = f"{rid}/{number}/{int(job['id'])}"
    return passed, "missing-or-mismatched-job"


def native_success(job, steps):
    return all([s["conclusion"] for s in job["steps"] if s["name"] == step] == ["success"]
               for step in steps)


def native_builds(jobs, expected, receipt):
    for label in ("a", "b"):
        matches = [j for j in jobs if j["name"] == f"native-build ({label})"]
        if len(matches) != 1:
            return False
        build = matches[0]
        if any(build[k] != v for k, v in expected.items()):
            return False
        if not native_success(build, (
            receipt, "Test CI owner at its source boundaries", "Test binary-safe package verification",
            "Build and test offline with freshly verified inputs", "Verify this package against source pins",
            "Stage verified bytes for comparison",
        )):
            return False
    return True


def native_steps(jobs, final, receipt):
    expected = {k: final[k] for k in ("run_id", "run_attempt", "head_sha", "labels", "status", "conclusion")}
    return native_builds(jobs, expected, receipt) and native_comparison(final, receipt)


def native_comparison(final, receipt):
    return native_success(final, (
        receipt, "Download both verified builds from this run", "Compare every file and the complete packages",
        "Verify reproduced package against source pins", "Retain the verified native package and proof",
    ))


def prior_native_pass(key, sha, get):
    """The preceding push can finish native before its unrelated jobs finish."""
    run = prior_main_run(sha, get)
    if not run:
        return None
    rid, attempt = int(run["id"]), int(run["run_attempt"])
    if rid <= 0 or rid >= int(os.environ["GITHUB_RUN_ID"]) or attempt <= 0:
        return None
    expected = dict(run_id=rid, run_attempt=attempt, head_sha=sha, labels=["ubuntu-latest"],
                    runner_group_name="GitHub Actions", status="completed", conclusion="success")
    receipt = f"Native inputs v1 {TRUSTED_REF} {key}"
    for check in range(2):
        if not run or run["id"] != rid or run["run_attempt"] != attempt or (
                run["status"], run["conclusion"]) not in (("in_progress", None), ("completed", "success")):
            return None
        page = get(f"actions/runs/{rid}/attempts/{attempt}/jobs?per_page=100")
        jobs = page["jobs"]
        if len(jobs) != page["total_count"] or not native_builds(jobs, expected, receipt):
            return None
        finals = [job for job in jobs if job["name"] == NATIVE]
        if len(finals) != 1:
            return None
        final = finals[0]
        if all(final[k] == v for k, v in expected.items()) and native_comparison(final, receipt):
            return f"{rid}/{attempt}/{int(final['id'])}"
        # One short grace period only after both identical builds are verified.
        if check or run["status"] != "in_progress" or final["status"] not in ("queued", "in_progress"):
            return None
        time.sleep(15)
        run = prior_main_run(sha, get)


def native_pass(key, commits):
    """Use a merged PR, the previous attempt or the overlapping parent push."""
    try:
        retry = int(os.environ["GITHUB_RUN_ATTEMPT"]) > 1
        for sha in ([None] if retry else commits):
            passed, _ = job_passes([NATIVE], {NATIVE: key}, "ubuntu-latest", role_api, merge_sha=sha)
            if NATIVE in passed:
                return passed[NATIVE]
        if (os.environ["GITHUB_RUN_ATTEMPT"] == "1" and os.environ.get("EVENT") == "push"
                and os.environ.get("REF") == TRUSTED_REF
                and len(commits) > 1 and commits[0] == os.environ.get("HEAD") and commits[1] != commits[0]):
            return prior_native_pass(key, commits[1], role_api)
    except Exception as exc:
        print(f"native proof lookup failed, rebuilding: {type(exc).__name__}", file=sys.stderr)
    return None


SHELF_PARTS = ("tool-shelf-1", "tool-shelf-2", "tool-shelf-3")
BAO_PARTS = ("openbao-server", "openbao-agent", "openbao-runner")
BASE_PARTS = ("gateway", "reset", "plans", "guards", "deployment", "snapshots", "contracts")


ROLE_GROUPS = {"checks-roles": BASE_PARTS, "roles-tool-shelf": SHELF_PARTS, "roles-openbao": BAO_PARTS}


def role_keys(scopes, files, *, whole_tree=False):
    # Always include the full workflow and selector. The source list is the
    # existing independently selected scope for each component, not the PR diff.
    lanes = {part: lane for lane, group in ROLE_GROUPS.items() for part in group}
    if whole_tree:
        return dict.fromkeys(lanes, fingerprint(["**"], files))
    # The OpenBao jobs share setup and fixtures with base. Their
    # scheduling filter alone is not an exhaustive dependency list.
    return {part: fingerprint(scopes[lane] + (scopes["checks-roles"] if lane == "roles-openbao" else []),
                              files) for part, lane in lanes.items()}


# Narrow only audited inputs. New/shared paths retain the whole base suite.
# Keep receipt keys broad: scheduling rules are not a proof of identical inputs.
ROLE_INPUTS = {
    "scripts/runner-canary/": {"openbao-runner"},
    "scripts/billing/": {"plans", "deployment"},  # order setup and customer gateway
    "scripts/clawrouter/": {"plans"},
    "scripts/console/": {"gateway", "plans"},
    "scripts/plugin-release/": {"guards"},
    "scripts/github-alignment/": {"contracts"},
    "scripts/pr-lib/": {"contracts"},
    "scripts/testbox/": {"contracts"},
    "scripts/island/": {"contracts"},
    "scripts/support-lab/": set(),  # checked by checks-extensions
}
# These gateway changes still need the shelf and cross-cutting gateway tests.
# Keep shared tasks, templates, defaults and new files on the full matrix.
GATEWAY_INPUTS = {
    "ansible/roles/gateway-runner/" + path for path in (
        "files/platform-role-direct", "tests/test-role-self.py",
        "files/platform-tofu", "tests/test-platform-tofu-source.py",
        "files/platform-ordinary-provider", "tests/test-native-operator-policy.py",
        "files/platform-order-setup", "tests/test-platform-order-setup.py",
        "files/platform-order-runner", "tests/test-platform-order-runner.py",
        "files/platform-stack-setup", "tests/test-platform-stack-setup.py",
        "files/platform-console", "tests/test-platform-console.py",
    )
}


# Only isolated edits of these existing test owners qualify. Mixed diffs,
# unknown paths and changes to shared fixtures keep their normal scope.
SNAPSHOT_TESTS = {"scripts/openbao/test-raft-check.py", "ansible/roles/openbao/tests/test-r2-audit.py"}
WORKSPACE_FILES = {"scripts/openbao/workspace/" + name for name in (
    "README.md", "workspace_owner.py", "test_workspace_owner.py",
    "audit2847.py", "private2847.py", "test_withdraw2847.py", "withdraw2847.py",
)}


def affected_roles(diff, scopes):
    if diff is None:
        return set(BASE_PARTS)
    patterns = [regex(g) for lane in ROLE_LANES for g in scopes[lane]]
    needed = set(BASE_PARTS) if WORKFLOW in diff else set()
    for path in diff:
        if not any(p.match(path) for p in patterns):
            continue
        if path in GATEWAY_INPUTS:
            needed.update(("gateway", "reset", "plans", "guards", "deployment"))
        else:
            folder = "/".join(path.split("/")[:2]) + "/" if path.count("/") >= 2 else ""
            needed.update(ROLE_INPUTS.get(folder, BASE_PARTS))
    return needed


UI_PARTS = ("worker-1", "worker-2", "worker-3", "browser", "build")
CUSTOMER_PARTS = ("setup", "profiles", "config", "settings", "internal", "sandbox", "beta", "octopool")
CUSTOMER_TESTS = {
    "setup": ("recommended-setup.sh", "memory-scope.py"),
    "profiles": ("merge-secrets.py", "team-profile.py", "meeting-capture.py", "desktop.py",
                 "google-ipv4.py", "deploy-lane.py", "hubspot.py", "bitwarden.py", "restore-test.py"),
    "config": ("config-candidate.py", "team-layout.py", "staff-role-provisioning.py"),
    "settings": ("box-settings.py", "plugin-drift.py"),
    "internal": ("internal-profile.py", "audit-repair.py", "box-profile.py", "default-model.py", "first-setup.py"),
    "sandbox": ("sandbox-choice.py", "box-stats.py", "memory-scope.py", "short-jobs.py",
                "audit-repair.py", "users-only.py"),
    "beta": ("beta-config.sh",),
    "octopool": ("octopool-check.sh",),
}


GATEWAY_ROLE = "ansible/roles/openclaw-gateway/"
AGENT_TEST = GATEWAY_ROLE + "tests/agent-maintenance.test.mjs"


def narrow_customer_checks(selected, diff):
    """Only split reviewed leaves. Source edits, new inputs and moves keep both jobs."""
    if not diff:
        return
    docs = {GATEWAY_ROLE + name for name in ("README.md", "managed-plugins.md")}
    # The team-profile test imports the restore fixture, so it needs both jobs.
    setup = {GATEWAY_ROLE + "tests/test-" + name for tests in CUSTOMER_TESTS.values()
             for name in tests if name != "restore-test.py"}
    if set(diff) <= docs | setup | {AGENT_TEST}:
        selected.discard("checks-customers-tofu-test")
    if set(diff) <= docs | {GATEWAY_ROLE + "tests/test-isolation-test.py"}:
        selected.discard("checks-customers-recommended-setup")


def matrix_parts(lane, globs, diff, all_parts):
    """Only audited leaf inputs may narrow a matrix. Include both sides of moves."""
    if not diff or WORKFLOW in diff:
        return all_parts
    patterns = [regex(g) for g in globs]
    needed = set()
    for path in diff:
        if not any(p.match(path) for p in patterns):
            continue
        if lane == "checks-ui" and (
                (path.startswith("ui/src/styles/") and path.endswith(".css")) or
                (path.startswith(("ui/src/features/", "ui/src/components/")) and path.endswith(".tsx"))):
            # The worker imports shared JSON assets. Never narrow those or shared .ts files.
            needed.update(("browser", "build"))
        elif lane == "checks-customers-recommended-setup":
            # Only deploy-lane, team-profile and team-layout consume the
            # infrastructure sources. This does not filter the OpenTofu jobs.
            if path.startswith(("tofu/customers/", "tofu/modules/", "tofu/bootstrap/",
                                "tofu/maintenance-gateway/", "scripts/customers/")):
                needed.update(("profiles", "config"))
                continue
            if path == AGENT_TEST:
                needed.add("settings")
                continue
            parts = {part for part, tests in CUSTOMER_TESTS.items() for test in tests
                     if path == "ansible/roles/openclaw-gateway/tests/test-" + test}
            if not parts:
                return all_parts
            needed.update(parts)
        else:
            return all_parts
    return tuple(p for p in all_parts if p in needed) or all_parts


def core_allowed(event, repo, base):
    """PRs changing the proof rules must still run the original private checks."""
    # Older pinned reusable workflows call this selector but cannot run
    # tool-shelf-smoke. Require the caller to support this matrix shape.
    if repo != "arcforgelabs/platform" or os.environ.get("CORE_PROOF_VERSION") != "1":
        return False
    if event == "push":
        return os.environ.get("REF") == TRUSTED_REF
    if event != "pull_request" or os.environ.get("HEAD_REPO") != repo or not SHA.fullmatch(base):
        return False
    try:
        return subprocess.run(["git", "diff", "--quiet", base, "HEAD", "--", WORKFLOW,
                               *SCRIPT_FILES, ".github/scripts/core-proof.py",
                               ".github/scripts/*_match.py"], timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def fixture_proven(kind):
    """A failed or unavailable public proof keeps all private shards."""
    try:
        result = subprocess.run(["python3", "-BI", ".github/scripts/core-proof.py", kind],
                                stdout=sys.stderr, timeout=20,
                                env={k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN")})
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def role_matrix(selected, reuse, keys, needed=None, commits=(), shelf_parts=SHELF_PARTS, *, overlap=None):
    parts = [p for p in BASE_PARTS if needed is None or p in needed]
    if "roles-tool-shelf" in selected:
        parts.extend(shelf_parts)
    if "roles-openbao" in selected:
        parts.extend(BAO_PARTS)
    elif needed and "openbao-runner" in needed:
        parts.append("openbao-runner")
    runner = os.environ.get("ROLE_RUNNER")
    passed, reason = {}, "disabled-or-runner"
    if reuse and runner in ("ubuntu-latest", "blacksmith-2vcpu-ubuntu-2604", "boat"):
        try:
            passed, reason = job_passes(parts, keys, runner, role_api, overlap=overlap)
            # A busy main can contain multiple merges since its last green push.
            # Bound the extra API work. Never cross runs on a retry or PR.
            if os.environ["EVENT"] == "push" and os.environ["GITHUB_RUN_ATTEMPT"] == "1":
                for sha in [s for s in commits if s != os.environ["HEAD"]][:2]:
                    missing = [p for p in parts if p not in passed]
                    if not missing:
                        break
                    prior, _ = job_passes(missing, keys, runner, role_api, merge_sha=sha)
                    passed.update(prior)
        except Exception:
            passed, reason = {}, "lookup-failed"
    for part in parts:
        print(f"checks-roles {part}: " + ("passed " + passed[part] if part in passed else "run " + reason),
              file=sys.stderr)
    return [part for part in parts if part not in passed]


def superseded(ref, head, get):
    """Only a confirmed replacement can stop preflight. API uncertainty runs CI."""
    match = re.fullmatch(r"refs/pull/([0-9]+)/merge", ref)
    if not match or not SHA.fullmatch(head):
        return False
    try:
        current = get("pulls/" + match[1])["head"]["sha"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return isinstance(current, str) and bool(SHA.fullmatch(current)) and current != head


def longest_first(lane, parts):
    """Advisory order only. Unknown jobs go first and ties keep declaration order."""
    try:
        seconds = json.loads(read(".github/scripts/matrix-times.json"))["seconds"]
        return sorted(parts, key=lambda part: -int(seconds.get(f"{lane} ({part})", 86400)))
    except (AttributeError, KeyError, TypeError, ValueError, OSError, OverflowError):
        return parts


def worker_changes(diff, base, head):
    # Narrow only existing modules modified in place. Moves, additions, shared
    # setup and non-worker changes require both complete database projects.
    if not diff or len(diff) > 32 or not all(
        re.fullmatch(r"ui/worker/(?!pg/)[a-zA-Z0-9_/-]+(?:[.][a-zA-Z0-9_-]+)*[.]ts", f)
        and not f.endswith(".d.ts") for f in diff
    ):
        return []
    modified = subprocess.run(
        ["git", "diff", "--diff-filter=M", "--no-renames", "--name-only", "-z", f"{base}...{head}"],
        capture_output=True, text=True)
    if modified.returncode or set(modified.stdout.split("\0")[:-1]) != set(diff):
        return []
    return [f[3:] for f in diff]


# Pin private commands too. A new step needs private coverage until reviewed.
REVIEWED_JOBS = {
    "checks-bitwarden-e2e": "558a46930a7c1707f6be3a7d197a4a37d802abd017e25e85de8e09dd9fe848c4",
    "checks-ui": "3a15149bd60d59f14adaa59008d96367a09c3f2e473b4e06928e5ab6c0a7b9d6",
    "checks-ui-sign-in": "6c7e5ca5152c5794209cd3572a44c6c761b0f25034463550a7b5c9e67ba4263e",
    "checks-customers-recommended-setup": "d82706b4f3165f4313238069bdaa55052d08ebebb7123406a3f3a5cf792c9337",
}


def core_parts(text, selected, console):
    workflow = split_workflow(text)
    if not workflow:
        return set()
    jobs = workflow[1]
    reviewed = {lane for lane, pin in REVIEWED_JOBS.items()
                if lane in selected and hashlib.sha256(jobs.get(lane, "").encode()).hexdigest() == pin}
    covered = set()
    if "checks-bitwarden-e2e" in reviewed and "vault-e2e" in console:
        covered.add("vault")
    if "checks-ui" in reviewed and "console-browser" in console:
        covered.add("browser")
    if "checks-ui-sign-in" in reviewed and "console-signin" in console:
        covered.add("signin")
    if "checks-customers-recommended-setup" in reviewed and fixture_proven("gateway"):
        covered.add("gateway")
    return covered


# Only these jobs run the same tests on a PR and a normal main push.
# Keep security, deployment, native builds and role proofs on their own paths.
PR_JOBS = {"check-additional", "checks-services", "checks-edge", "checks-identity",
           "checks-customer-stacks", "checks-estate", "checks-extensions",
           "checks-ui", "checks-ui-sign-in", "checks-customers-recommended-setup",
           "checks-security-monitoring"}
UI = "checks-ui"
CUSTOMER = "checks-customers-recommended-setup"
MATRICES = {UI: UI_PARTS, CUSTOMER: CUSTOMER_PARTS, "checks-ui-sign-in": ("desktop", "phone"),
            "checks-security-monitoring": ("events", "infrastructure")}
REDUCED = {UI: ("browser", "browser"), CUSTOMER: ("gateway", "settings")}


def tested_lanes(scopes, selected, partial, reduced):
    # The Git tree fixes both the names and their order. A narrowed matrix
    # proves nothing about its missing workers. Only a complete remainder
    # may be combined with fresh evidence from Core.
    return "".join("-" if lane not in selected or lane in partial else
                   "c" if lane in reduced else "p" for lane in sorted(scopes))


def verified_coverage(source, tree, scopes):
    run, jobs, _ = source
    # Box and network exceptions can expire even on identical source.
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    if not isinstance(run.get("run_started_at"), str) or not run["run_started_at"].startswith(today + "T"):
        return None

    def passed(name):
        matches = [j for j in jobs if j["name"] == name]
        if len(matches) != 1:
            return None
        j = matches[0]
        if (j["run_id"] == run["id"] and j["run_attempt"] == run["run_attempt"]
                and j["head_sha"] == run["head_sha"] and j["status"] == "completed"
                and j["conclusion"] == "success"):
            return j
        return None

    # Never mix a reusable workflow's workers with the outer gate.
    prefixes = [p for p in ("", "disposable / ") if passed(p + "preflight")]
    if len(prefixes) != 1 or not SHA.fullmatch(tree):
        return None
    prefix = prefixes[0]
    gate = passed(prefix + "platform/ci-gate")
    if not gate:
        return None
    steps = gate["steps"]
    records = [s for s in steps if s["name"].startswith("PR coverage v1 ")]
    if (len(records) != 1 or records[0]["conclusion"] != "success"
            or [s["conclusion"] for s in steps if s["name"] == "Every selected lane passed"] != ["success"]):
        return None
    match = re.fullmatch(rf"PR coverage v1 {tree} ([pc-]{{{len(scopes)}}})", records[0]["name"])
    if not match:
        return None
    codes = dict(zip(sorted(scopes), match[1]))
    return prefix, codes, passed


def verified_lanes(source, tree, scopes, jobs_by_lane, covered):
    coverage = verified_coverage(source, tree, scopes)
    if not coverage:
        return set()
    prefix, codes, passed = coverage
    result = set()
    for job, lanes in jobs_by_lane.items():
        if job not in PR_JOBS:
            continue
        if job not in MATRICES:
            if passed(prefix + job):
                result.update(l for l in lanes if codes[l] == "p")
            continue
        parts = MATRICES[job]
        if codes[job] == "c" and job in REDUCED:
            proof, omitted = REDUCED[job]
            if proof not in covered:
                continue
            parts = [p for p in parts if p != omitted]
        elif codes[job] != "p":
            continue
        if all(passed(f"{prefix}{job} ({p})") for p in parts):
            result.add(job)
    return result


def merged_lanes(scopes, text, covered):
    try:
        source, reason = source_jobs(role_api)
        if not source:
            print(f"PR coverage unavailable: {reason}", file=sys.stderr)
            return set()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
        proven = verified_lanes(source, tree, scopes, lane_jobs(text, scopes) or {}, covered)
        print(f"Matching PR checks from {source[0]['id']}: {', '.join(sorted(proven))}", file=sys.stderr)
        return proven
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        print(f"PR coverage unavailable: {type(exc).__name__}", file=sys.stderr)
        return set()


# Each step in these jobs has its own lane condition. Recheck after any edit.
INDEPENDENT = {
    "check-additional": "9280d5fbe21a47c483c9a0a5bf579416fde00c9cedb2bfd1de0723a80007c735",
    "checks-services": "2300c64d546d093fc370bde1fb1038aed0467db7a04b835886379ddbac080433",
    "checks-edge": "791c1a57946231929aa7d70e0700259cb8ae0cc2f55362574eac65f3f3f443bb",
}


def independent_steps(text, jobs, proven):
    parsed = split_workflow(text)
    if not parsed or not jobs or not proven:
        return set()
    reviewed = {job for job, digest in INDEPENDENT.items()
                if hashlib.sha256(parsed[1].get(job, "").encode()).hexdigest() == digest}
    return {lane for lane in proven if any(lane in jobs[j] for j in reviewed if j in jobs)
            and sum(lane in reads for reads in jobs.values()) == 1}


def late_green_lanes(shas, scopes, jobs, selected):
    """A parent can go green while we check Core and the PR. Never wait for it."""
    if len(shas) < 2 or shas[0] != os.environ.get("HEAD"):
        return set()
    try:
        parent = prior_main_run(shas[1], role_api)
        if not parent or parent["status"] != "completed" or parent["conclusion"] != "success":
            return set()
        diff = changed("push", shas[1], shas[0])
        if diff is None or (SCRIPT_FILES | {WORKFLOW}).intersection(diff):
            return set()
        eligible = {lane for job in PR_JOBS for lane in (jobs or {}).get(job, ())}
        safe = {lane for lane in selected & eligible
                if not any(regex(g).match(f) for g in scopes[lane] for f in diff)}
        print(f"Late green parent {parent['id']}: {', '.join(sorted(safe))}", file=sys.stderr)
        return safe
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, subprocess.SubprocessError):
        return set()


def main(console=()):
    scopes = json.loads(os.environ["SCOPES"])
    event = os.environ.get("EVENT")
    base, head = os.environ.get("BASE", ""), os.environ.get("HEAD", "")
    repo, token = os.environ.get("REPO", ""), os.environ.get("GH_TOKEN", "")
    # Never pass a gate on an untested commit. Concurrency handles later pushes.
    if event == "pull_request" and token and superseded(os.environ.get("PR_REF", ""), head, role_api):
        sys.exit("PR head superseded before lane selection")
    # A push to a release branch (release/YYYY.M.N) is the one check of a
    # deploy run's picks, as upstream validates a release branch head: it runs
    # every lane and reuses nothing.
    release_push = event == "push" and os.environ.get("REF", "").startswith("refs/heads/release/")
    if event == "push" and not release_push:
        before = base if base and set(base) != {"0"} else ""
        base = push_base(last_green(repo, token) if repo and token else "", before, head) or ""
    if release_push:
        base = ""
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
    reuse_on = (event in ("pull_request", "push") and os.environ.get("REUSE", "") != "off" and os.environ.get("GH_TOKEN")
                and not release_push)
    core = bool(reuse_on and core_allowed(event, repo, base))
    print("core_reuse=" + str(core).lower())
    if event == "push":
        # The entries of the pull requests merged since the last green commit.
        shas = main_commits(base, head) if base else [head]
        pr_refs = {merged_pr_ref(repo, token, sha) for sha in shas} if reuse_on and repo else set()
        allowed = {TRUSTED_REF} | (pr_refs - {""})
    else:
        # The pull request's own ref counts only for a branch in this repository.
        same_repo = bool(repo) and os.environ.get("HEAD_REPO", "") == repo
        allowed = {TRUSTED_REF} | ({os.environ.get("PR_REF", "")} - {""} if same_repo else set())
    refs_for = lambda key: cache_refs(os.environ["REPO"], os.environ["GH_TOKEN"], key)
    reused, selected = [], set()
    for lane, globs in scopes.items():
        pats = [regex(g) for g in globs]
        if not (every or lane in workflow_on or any(p.match(f) for f in diff for p in pats)):
            continue
        if reuse_on and lane in prints and reusable(lane, prints[lane], refs_for, allowed):
            reused.append(lane)
        else:
            selected.add(lane)
    if not every:
        narrow_customer_checks(selected, diff)
    text = read(WORKFLOW)
    covered = core_parts(text, selected, console) if core else set()
    if covered:
        print("Verified Core coverage: " + ", ".join(sorted(covered)), file=sys.stderr)
    if "vault" in covered:
        selected.remove("checks-bitwarden-e2e")
        reused.append("checks-bitwarden-e2e")
    if "signin" in covered:
        selected.remove("checks-ui-sign-in")
        reused.append("checks-ui-sign-in")
    # A complete private remainder has its own key. Only look it up after
    # checking Core again. Never restore it as proof of a full private run.
    split_keys = set()
    for part, lane in (("browser", "checks-ui"), ("gateway", "checks-customers-recommended-setup")):
        if part not in covered or lane not in prints:
            continue
        fp = hashlib.sha256(f"core-{part}-{prints[lane]}".encode()).hexdigest()[:40]
        prints[lane] = fp
        split_keys.add(lane)
        if reusable(lane, fp, refs_for, allowed):
            selected.remove(lane)
            reused.append(lane)
    jobs = lane_jobs(text, scopes)
    proven = set()
    if core and event == "push" and os.environ.get("GITHUB_RUN_ATTEMPT") == "1":
        proven = merged_lanes(scopes, text, covered) & selected
        proven |= late_green_lanes(shas, scopes, jobs, selected - proven)
        selected -= proven
        reused.extend(sorted(proven))
    independent = independent_steps(text, jobs, proven)
    back = unreuse(jobs, set(reused) - independent, selected)
    selected |= back
    reused = [lane for lane in reused if lane not in back]
    if ROLE_LANES <= scopes.keys():
        # Selector edits select every lane. Require the entire checkout to match
        # before accepting authenticated sibling records in this case.
        selector_edit = diff is not None and bool(SCRIPT_FILES.intersection(diff))
        role_files = files or tracked()
        keys = role_keys(scopes, role_files, whole_tree=selector_edit)
        overlap = (scopes, role_files) if core and selector_edit and event == "push" and len(shas) > 1 else None
        allow = reuse_on and (not every or selector_edit)
        needed = affected_roles(None if every else diff, scopes)
        # Keep broad receipt keys. A Workspace edit still needs snapshots
        # (including the repository-wide leadership check) and live role proofs.
        if not every and diff:
            if set(diff) <= SNAPSHOT_TESTS:
                selected -= {"roles-openbao", "roles-tool-shelf"}
                selected.add("checks-roles")
                needed = {"snapshots"}
            elif set(diff) <= WORKSPACE_FILES:
                selected.discard("roles-tool-shelf")
        shelf_parts = SHELF_PARTS
        if not every and WORKFLOW not in diff and "roles-tool-shelf" in selected:
            shelf = [regex(g) for g in scopes["roles-tool-shelf"]]
            touched = {f for f in diff if any(p.match(f) for p in shelf)}
            # The two installation suites generate their own synthetic tools.
            # ShelfList reads the real files. Give it a separate receipt so it
            # cannot certify any of the three full shards on a later push.
            if touched and all(f in GATEWAY_INPUTS for f in touched):
                if all("/tests/" in f for f in touched):
                    selected.remove("roles-tool-shelf")
                else:
                    shelf_parts = ("tool-shelf-list",)
                    keys["tool-shelf-list"] = keys["tool-shelf-1"]
        # Never let a smoke receipt qualify as a full shard on a later push.
        if core and "roles-tool-shelf" in selected and shelf_parts == SHELF_PARTS and fixture_proven("shelf"):
            shelf_parts = ("tool-shelf-smoke",)
            keys["tool-shelf-smoke"] = keys["tool-shelf-1"]
        pending = role_matrix(selected, allow, keys, needed, shas if event == "push" else (),
                              shelf_parts, overlap=overlap) if selected & ROLE_LANES else []
        if pending:
            selected.add("checks-roles")
        else:
            selected -= ROLE_LANES
        print("role_keys=" + json.dumps(keys, separators=(",", ":")))
        print("role_parts=" + json.dumps(longest_first("checks-roles", pending), separators=(",", ":")))
    if NATIVE in selected:
        # Include the full workflow, selector, tests, package pins and native sources.
        key = fingerprint(scopes[NATIVE], files or tracked())
        print("native_key=" + key)
        proof = native_pass(key, shas if event == "push" else []) if reuse_on else None
        if proof:
            print(f"{NATIVE} verified run/attempt/job {proof} for {key}", file=sys.stderr)
            selected.remove(NATIVE)
            reused.append(NATIVE)
    for output, lane, parts in (("signin", "checks-ui-sign-in", ["desktop", "phone"]),
                                ("monitoring", "checks-security-monitoring", ["events", "infrastructure"])):
        print(output + "_parts=" + json.dumps(longest_first(lane, parts), separators=(",", ":")))
    inputs = worker_changes(None if every else diff, base, head)
    print("worker_inputs=" + json.dumps(inputs, separators=(",", ":")))
    partial, reduced = set(), set()
    for key, lane, full in (("ui", "checks-ui", UI_PARTS),
                            ("customer", "checks-customers-recommended-setup", CUSTOMER_PARTS)):
        subset = matrix_parts(lane, scopes.get(lane, []), None if every else diff, full)
        complete = subset == full and not (key == "ui" and inputs)
        if key == "ui" and "browser" in covered:
            subset = tuple(p for p in subset if p != "browser")
        if key == "customer":
            # The internal job also runs agent maintenance in this mode.
            gateway = "gateway" in covered and "internal" in subset
            print("core_gateway=" + str(gateway).lower())
            if gateway:
                subset = tuple(p for p in subset if p != "settings")
        if not complete:
            partial.add(lane)
        elif subset != full:
            reduced.add(lane)
        print(key + "_parts=" + json.dumps(longest_first(lane, subset), separators=(",", ":")))
        print(key + "_full=" + str(complete and (subset == full or lane in split_keys)).lower())
    if event == "pull_request" and repo == "arcforgelabs/platform" and os.environ.get("HEAD_REPO") == repo:
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
        print("tested_tree=" + tree)
        print("tested_lanes=" + tested_lanes(scopes, selected, partial, reduced))
    for lane in scopes:
        print(f"{lane.replace('-', '_')}={'true' if lane in selected else 'false'}")
    # platform/ci-gate fails when one of these jobs is skipped: a broken
    # needs: or if: on a lane job must not pass as "skipped".
    print("selected_jobs=" + json.dumps(selected_jobs(text, scopes, selected), separators=(",", ":")))
    print("fingerprints=" + json.dumps(prints, separators=(",", ":")))
    print("reused=" + ",".join(reused))


def core_preflight():
    """Require live Core results for imports, shared builds and every deployable push."""
    is_pr = os.environ.get("EVENT") == "pull_request"
    base = os.environ["BASE"] if is_pr else None
    env = {k: v for k, v in os.environ.items() if k not in ("GH_TOKEN", "GITHUB_TOKEN", "GITHUB_OUTPUT")}
    command = [sys.executable, "-BI", "scripts/platform-core.py", "check"]
    if base:
        command += ["--base", base]
    # Only unaffected PRs can use the previously accepted lock offline.
    # Check drift even then. A missing base, manual run or release always goes live.
    inputs = ["platform-core.lock", "scripts/platform-core.py", "scripts/test-platform-core.py",
              ".gitattributes", "components/.gitattributes", "extensions", "ui",
              "components/openclaw-linux-desktop", ".github", "scripts/public-guard",
              "scripts/support-lab"]
    live = not base or not git_ok("diff", "--quiet", base, "HEAD", "--", *inputs)
    if live:
        command.append("--ci")
    result = subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True, env=env, timeout=120)
    proofs = result.stdout.split() if live else []
    console = {"console-browser", "console-signin", "vault-e2e"}.intersection(proofs)
    plugins = [name for name in proofs if name not in console]
    if any(not re.fullmatch("[a-z][a-z-]*", name) for name in plugins):
        sys.exit("Unexpected Core check output")
    if base and not git_ok("diff", "--quiet", base, "HEAD", "--", "scripts/platform-core.py",
                           "scripts/test-platform-core.py"):
        subprocess.run([sys.executable, "-BI", "scripts/test-platform-core.py"],
                       check=True, stdout=sys.stderr, env=env, timeout=60)
    # Operators can force additional private tests but cannot waive Core proof.
    print("core_plugins=" + (" ".join(plugins) if os.environ.get("REUSE") != "off" else ""))
    return console


if __name__ == "__main__":
    main(core_preflight())
