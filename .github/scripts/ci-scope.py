"""Select CI lanes from the changed paths (the upstream ci.yml preflight job).

SCOPES is a JSON map of lane -> path globs. A pull request turns a lane on when
a changed path matches one of its globs. A push to main, a manual run, or a
change to CI itself turns every lane on. Prints one `lane=true|false` line per
lane for $GITHUB_OUTPUT.
"""
import json
import os
import re
import subprocess

CI_FILES = {".github/workflows/ci.yml", ".github/scripts/ci-scope.py"}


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


def main():
    scopes = json.loads(os.environ["SCOPES"])
    if os.environ.get("EVENT") == "pull_request":
        diff = subprocess.run(
            ["git", "diff", "--name-only", f"{os.environ['BASE']}...{os.environ['HEAD']}"],
            check=True, capture_output=True, text=True).stdout.split()
    else:
        diff = None
    every = diff is None or bool(CI_FILES & set(diff))
    for lane, globs in scopes.items():
        pats = [regex(g) for g in globs]
        on = every or any(p.match(f) for f in diff for p in pats)
        print(f"{lane.replace('-', '_')}={'true' if on else 'false'}")


if __name__ == "__main__":
    main()
