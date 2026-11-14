"""Select CI lanes from the changed paths (the upstream ci.yml preflight job).

SCOPES is a JSON map of lane -> path globs. A pull request or a push to main
turns a lane on when a changed path matches one of its globs. A push compares
the new main commit with the commit before it (github.event.before), as the
upstream ci.yml does. A manual run, a change to CI itself, or a push whose
previous commit is missing or unknown (a new branch, a force push) turns every
lane on. Prints one `lane=true|false` line per
lane for $GITHUB_OUTPUT.
"""
import json
import os
import re
import subprocess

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
    return re.compile(out + r"\Z")


def changed(event, base, head):
    """The changed paths, or None when every lane must run."""
    if event == "pull_request":
        return subprocess.run(
            ["git", "diff", "--name-only", f"{base}...{head}"],
            check=True, capture_output=True, text=True).stdout.split()
    if event != "push" or not base or not head or set(base) == {"0"}:
        return None
    # A force push can leave the old main commit unknown: then run every lane.
    known = subprocess.run(["git", "cat-file", "-e", f"{base}^{{commit}}"], capture_output=True)
    if known.returncode:
        return None
    return subprocess.run(
        ["git", "diff", "--name-only", f"{base}...{head}"],
        check=True, capture_output=True, text=True).stdout.split()


def main():
    scopes = json.loads(os.environ["SCOPES"])
    diff = changed(os.environ.get("EVENT"), os.environ.get("BASE", ""), os.environ.get("HEAD", ""))
    every = diff is None or bool(CI_FILES & set(diff))
    for lane, globs in scopes.items():
        pats = [regex(g) for g in globs]
        on = every or any(p.match(f) for f in diff for p in pats)
        print(f"{lane.replace('-', '_')}={'true' if on else 'false'}")


if __name__ == "__main__":
    main()
