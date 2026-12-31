"""Import reviewed Platform Core files without changing private build paths."""

import argparse
import os
import re
import runpy
import stat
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


# Consumers that need files before Core assembly or read a private Git revision.
TRACKED = {
    "ui/public/icon-192.png",  # Windows Host packager
    "ui/e2e/realm-arcforge.json",  # release archive
    "ui/worker/pg/backup.ts",  # offline gateway contract
    "ui/worker/billing/credit-sandbox.sql",  # console ledger checks
    "ui/theme/package.json",  # frozen workspace installs and portable kits
    "extensions/deputy/.gitignore",  # keep node_modules and dist out after cleanup
    "extensions/connector/.gitignore",  # exclude local build outputs after cleanup
}


def group(path):
    if path in TRACKED:
        return None
    if path.startswith(("ui/src/", "ui/public/", "ui/vendor/", "ui/worker/", "ui/e2e/",
                        "ui/theme/", "ui/support-broker/", "ui/scripts/")):
        return "ui"
    if path in ("ui/.prettierrc", "ui/.prettierignore", "ui/index.html", "ui/gateway-placement.ts", "ui/components.json",
                "ui/eslint.config.js", "ui/knip.config.ts", "ui/vite.config.ts") or (
            path.startswith("ui/tsconfig") and path.endswith(".json")):
        return "ui"
    if path.startswith(("extensions/flow/", "extensions/coordinator/",
                        "extensions/connector/", "extensions/chatwoot/", "extensions/deputy/")):
        return "plugins"
    # Ansible packs Bitwarden from the checkout. Only the development tools
    # and tests can be assembled separately.
    if path in ("extensions/bitwarden/src/bitwarden.test.ts", "extensions/bitwarden/vitest.config.ts",
                "extensions/bitwarden/scripts/augment-manifest.mjs"):
        return "plugins"
    if path.startswith("components/openclaw-linux-desktop/"):
        return "desktop"
    return None


def selected_for(name, path):
    # Narrow exports preserve the portable lab's input list.
    if name == "lab":
        return (path.startswith(("ui/src/", "ui/public/", "ui/worker/", "ui/vendor/"))
                or path in ("ui/index.html", "ui/vite.config.ts", "ui/gateway-placement.ts")
                or (path.startswith("ui/tsconfig") and path.endswith(".json")))
    if name == "chatwoot":
        return path.startswith("extensions/chatwoot/")
    # The Connector test reads the Console mascots. The Console agent lab
    # test imports signedInventory. Either group must work on its own.
    if name in ("ui", "plugins") and path in (
            "ui/src/components/mascots.json", "extensions/connector/src/signed-inventory.ts"):
        return True
    return name in ("all", group(path))


def check_direct(paths, index, source=None):
    for path in paths:
        if path in index or any(parent.as_posix() in index for parent in Path(path).parents):
            raise SystemExit(f"Core path shadowed in private Git: {path}")
        if source is not None and source.get(path, (None,))[0] != b"100644":
            raise SystemExit(f"Missing or unexpected mode in Core: {path}")


def materialize(pin, paths, dest, clean):
    """Read literal blobs from the pinned commit, never a checkout of public main."""
    # The preview service can read a source snapshot without owning its Git directory.
    root = dest.resolve(strict=True)
    index = entries(git("ls-files", "-sz")) if root == Path.cwd() else {}
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "arcforge/platform-core.git"
    repo = ("--no-replace-objects", "-C", str(cache))
    if not cache.exists():
        git("init", "--bare", "-q", str(cache))
    ref = "refs/pins/" + pin
    if not git(*repo, "for-each-ref", "--format=%(objectname)", ref).strip():
        git(*repo, "fetch", "-q", "--no-tags", CORE, f"{pin}:{ref}")
    source = entries(git(*repo, "ls-tree", "-rz", pin))
    check_direct(paths, index, source)
    data = git(*repo, "cat-file", "--batch", input=b"".join(source[p][1] + b"\n" for p in paths))
    offset = 0
    actions = []
    for path in paths:
        end = data.index(b"\n", offset)
        oid, kind, size = data[offset:end].split()
        if kind != b"blob" or oid != source[path][1]:
            raise SystemExit(f"Expected a regular Core blob: {path}")
        offset = end + 1 + int(size)
        content = data[end + 1:offset]
        offset += 1
        file = root / path
        if any(parent.is_symlink() for parent in file.parents if parent != root):
            raise SystemExit(f"Refusing symlink in Core path: {path}")
        if file.is_symlink() or (file.exists() and (
                not file.is_file() or file.stat().st_mode & stat.S_IXUSR or file.read_bytes() != content)):
            raise SystemExit(f"Refusing to replace local changes: {path}")
        if file.exists() == clean:
            actions.append((file, content))
    for file, content in actions:
        if clean:
            file.unlink()
        else:
            file.parent.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as output:
                output.write(content)
    print(f"{'Removed' if clean else 'Verified'} {len(actions) if clean else len(paths)} Core files at {pin}",
          file=sys.stderr)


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
    for name in ("materialize", "clean"):
        cmd = commands.add_parser(name)
        cmd.add_argument("group", choices=("ui", "desktop", "plugins", "lab", "chatwoot", "all"))
        if name == "materialize":
            cmd.add_argument("--dest", type=Path, default=Path.cwd())
    args = parser.parse_args()
    pin, paths = read_lock()
    # During the transition, restored files remain subject to exact Core
    # comparison. Only missing sources may be created or cleaned.
    remaining = Path("platform-core.remaining")
    original = [p for p in paths if group(p)]
    direct = remaining.read_text().splitlines() if remaining.exists() else original
    if direct != sorted(set(direct)) or not set(direct).issubset(original):
        raise SystemExit("Unexpected path in platform-core.remaining")
    tracked = sorted(set(paths) - set(direct))
    if args.command in ("materialize", "clean"):
        selected = [p for p in direct if selected_for(args.group, p)]
        if not selected:
            if any(selected_for(args.group, p) for p in original):
                return
            raise SystemExit("No pinned inputs for this group")
        materialize(pin, selected, getattr(args, "dest", Path.cwd()), args.command == "clean")
        return
    check_direct(direct, entries(git("ls-files", "-sz")))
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
        prior = git("ls-tree", args.base, "--", str(remaining))
        same_layout = (not prior and not remaining.exists()) or (
            prior and remaining.exists() and git("show", f"{args.base}:{remaining}") == remaining.read_bytes())
        if not args.ci and old and same_layout and git("show", f"{args.base}:{LOCK}") == LOCK.read_bytes():
            compare(tracked, entries(git("ls-tree", "-rz", args.base)))
            return
    if args.command == "update":
        if git("status", "--porcelain", "--untracked-files=no"):
            raise SystemExit("Start with a clean tracked working tree and index")
        if any(Path(p).exists() or Path(p).is_symlink() for p in direct):
            raise SystemExit("Run scripts/platform-core.py clean all before changing the pin")
        pin = args.commit

    with tempfile.TemporaryDirectory() as tmp:
        upstream = ("-C", tmp)
        git(*upstream, "init", "-q", "--bare")
        git(*upstream, "fetch", "-q", "--no-tags", CORE, "refs/heads/main")
        git(*upstream, "merge-base", "--is-ancestor", pin, "FETCH_HEAD")
        source = entries(git(*upstream, "ls-tree", "-rz", pin))
        check_direct(direct, entries(git("ls-files", "-sz")), source)
        if args.command == "update":
            index = entries(git("ls-files", "-sz"))
            for p in tracked:
                if (p not in index or p not in source or index[p][0] != source[p][0]
                        or source[p][0] not in (b"100644", b"100755")):
                    raise SystemExit(f"Review missing path or mode change manually: {p}")
            # Only restore tracked, literal paths. Never check out the public repo.
            # Persist new Git objects before the temporary fetch disappears.
            git("fetch", "-q", "--no-tags", "--no-write-fetch-head", tmp, pin)
            if tracked:
                git("--literal-pathspecs", "restore", "--source", pin, "--staged", "--worktree",
                    "--pathspec-from-file=-", "--pathspec-file-nul",
                    input=b"\0".join(map(os.fsencode, tracked)))
            LOCK.write_text("\n".join([pin, *paths, ""]), encoding="utf-8")
            git("add", "--", str(LOCK))
        compare(tracked, source)
        if args.command == "check" and args.ci:
            checker = runpy.run_path(".github/scripts/core-proof.py")
            private = {name: (mode.decode(), blob.decode()) for name, (mode, blob)
                       in entries(git("ls-files", "-sz")).items()}
            # Match the complete build inputs, including files read directly from Core.
            private.update({p: ("100644", source[p][1].decode()) for p in direct})
            plugins = checker["import_proof"](upstream, pin, paths, private)
            print(" ".join(plugins))
            return
    print(f"Verified {len(paths)} locked files against platform-core {pin}")


if __name__ == "__main__":
    run()
