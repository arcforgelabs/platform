"""Import reviewed Platform Core files without changing private build paths."""

import argparse
import os
import re
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

LOCK = Path("platform-core.lock")
CORE = "https://github.com/arcforgelabs/platform-core.git"
ROOTS = ("ui/", "extensions/", "components/openclaw-linux-desktop/")


def git(*args, **kwargs):
    return subprocess.check_output(["git", *args], **kwargs)


def sha(value):
    if not re.fullmatch("[0-9a-f]{40}", value):
        raise SystemExit("Use a full commit SHA")
    return value


def read_lock():
    pin, *paths = LOCK.read_text(encoding="utf-8").splitlines()
    if not paths or paths != sorted(set(paths)):
        raise SystemExit("Expected a nonempty sorted list of unique Core paths")
    for path in paths:
        if (not path.startswith(ROOTS) or "\\" in path or ":" in path
                or any(p.lower() in ("", ".", "..", ".git") for p in path.split("/"))):
            raise SystemExit(f"Invalid Core path: {path}")
    return sha(pin), paths


def entries(raw):
    result = {}
    for line in raw.split(b"\0")[:-1]:
        meta, path = line.split(b"\t", 1)
        mode, middle, last = meta.split()
        # ls-tree reports mode/type/object, ls-files reports mode/object/stage.
        result[os.fsdecode(path)] = (mode, last if middle == b"blob" else middle)
    return result


def compare(paths, source):
    index = entries(git("ls-files", "-sz"))
    bad = [p for p in paths if p not in source or source[p][0] not in (b"100644", b"100755")
           or source[p] != index.get(p)]
    if bad:
        raise SystemExit("Core mismatch. See CONTRIBUTING.md before editing:\n" + "\n".join(bad))


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check")
    check.add_argument("--base", type=sha)
    check.add_argument("--ci", action="store_true", help="require public workflow results")
    commands.add_parser("update").add_argument("commit", type=sha)
    args = parser.parse_args()
    pin, paths = read_lock()
    if args.command == "check" and args.base:
        added = git("diff", "--cached", "--no-renames", "--name-only", "--diff-filter=A",
                    "-z", args.base, "--", *ROOTS)
        private = sorted(set(map(os.fsdecode, added.split(b"\0")[:-1])) - set(paths))
        if private:
            print(f"::warning::{len(private)} new files default to private. "
                  "Review ownership per CONTRIBUTING.md.", file=sys.stderr)
            for path in private:
                print(f"  {path!r}", file=sys.stderr)
        # Once verified, an unchanged lock can use the accepted base tree offline.
        old = git("ls-tree", args.base, "--", str(LOCK))
        if not args.ci and old and git("show", f"{args.base}:{LOCK}") == LOCK.read_bytes():
            compare(paths, entries(git("ls-tree", "-rz", args.base)))
            return
    if args.command == "update":
        if git("status", "--porcelain", "--untracked-files=no"):
            raise SystemExit("Start with a clean tracked working tree and index")
        pin = args.commit

    with tempfile.TemporaryDirectory() as tmp:
        upstream = ("-C", tmp)
        git(*upstream, "init", "-q", "--bare")
        git(*upstream, "fetch", "-q", "--no-tags", CORE, "refs/heads/main")
        git(*upstream, "merge-base", "--is-ancestor", pin, "FETCH_HEAD")
        source = entries(git(*upstream, "ls-tree", "-rz", pin))
        if args.command == "update":
            index = entries(git("ls-files", "-sz"))
            for p in paths:
                if (p not in index or p not in source or index[p][0] != source[p][0]
                        or source[p][0] not in (b"100644", b"100755")):
                    raise SystemExit(f"Review missing path or mode change manually: {p}")
            # Only restore tracked, literal paths. Never check out the public repo.
            # Persist new Git objects before the temporary fetch disappears.
            git("fetch", "-q", "--no-tags", "--no-write-fetch-head", tmp, pin)
            git("--literal-pathspecs", "restore", "--source", pin, "--staged", "--worktree",
                "--pathspec-from-file=-", "--pathspec-file-nul",
                input=b"\0".join(map(os.fsencode, paths)))
            LOCK.write_text("\n".join([pin, *paths, ""]), encoding="utf-8")
            git("add", "--", str(LOCK))
        compare(paths, source)
        if args.command == "check" and args.ci:
            checker = runpy.run_path(".github/scripts/core-proof.py")
            private = {name: (mode.decode(), blob.decode()) for name, (mode, blob)
                       in entries(git("ls-files", "-sz")).items()}
            plugins = checker["import_proof"](upstream, pin, paths, private)
            print(" ".join(plugins))
            return
    print(f"Verified {len(paths)} tracked files against platform-core {pin}")


if __name__ == "__main__":
    run()
