"""Restore only six upstream skill directories on the inactive runtime copy."""
from pathlib import Path


PROJECT_PIN = "5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21"
PROJECT_DIGEST = "37c7e31297dc86ab5fb705eef35bbc7b4972d360c4b50bab1046b768d3205d69"
PROJECT_SKILLS = ("test-audit", "pr-simplify", "autoreview", "technical-documentation",
                  "proof-video", "agent-transcript")


def _project_dir(path):
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("invalid project directory")
    return path


def _project_digest(folder):
    import hashlib
    import stat

    digest = hashlib.sha256()
    for path in sorted(_project_dir(folder).rglob("*")):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            if path.name == ".git" or not any(path.iterdir()):
                raise ValueError("unexpected dependency directory")
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("unexpected dependency")
        digest.update(path.relative_to(folder).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def prepare(dest: Path):
    """Network step in a new private directory, before the project copy exists."""
    import subprocess
    import tempfile

    if any(_project_dir(dest).iterdir()):
        raise ValueError("dependency staging occupied")
    with tempfile.TemporaryDirectory(dir=dest) as scratch:
        env = {"HOME": scratch, "PATH": "/usr/bin:/bin", "GIT_ALLOW_PROTOCOL": "https",
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
               "GIT_TERMINAL_PROMPT": "0", "GIT_ATTR_NOSYSTEM": "1"}

        def git(*args):
            return subprocess.check_output(
                ["/usr/bin/git", "-c", "core.hooksPath=/dev/null", "-c",
                 "http.followRedirects=false", *args],
                cwd=scratch, env=env, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=300)

        git("init", "--quiet", "--template=")
        git("remote", "add", "origin", "https://github.com/openclaw/openclaw.git")
        git("fetch", "--depth=1", "--no-tags", "--no-recurse-submodules", "--filter=blob:none",
            "origin", PROJECT_PIN)
        if git("rev-parse", "FETCH_HEAD^{commit}").strip() != PROJECT_PIN.encode():
            raise ValueError("wrong project dependency revision")
        paths = [".agents/skills/" + name for name in PROJECT_SKILLS]
        entries = git("ls-tree", "-r", "-z", PROJECT_PIN, "--", *paths).rstrip(b"\0").split(b"\0")
        if len(entries) != 22 or any(not e.startswith((b"100644 blob ", b"100755 blob ")) for e in entries):
            raise ValueError("unexpected dependency tree")
        git("restore", "--source=" + PROJECT_PIN, "--worktree", "--", *paths)
        if _project_digest(Path(scratch)/".agents") != PROJECT_DIGEST:
            raise ValueError("unexpected project dependencies")
        (Path(scratch)/".agents").rename(dest/".agents")


def repair(state: Path, dest: Path):
    """Offline placement. No commands or restored Git metadata are consulted."""
    import os

    projects = _project_dir(_project_dir(state)/"projects")
    flow, = [_project_dir(child/"flow") for child in projects.iterdir()
             if not child.is_symlink() and child.is_dir() and os.path.lexists(child/"flow")]
    vendor = _project_dir(flow/"vendor/openclaw")
    links = _project_dir(flow/".agents/skills")
    if any(vendor.iterdir()) or _project_digest(_project_dir(dest)/".agents") != PROJECT_DIGEST:
        raise ValueError("unexpected dependency state")
    for name in PROJECT_SKILLS:
        if os.readlink(links/name) != "../../vendor/openclaw/.agents/skills/" + name:
            raise ValueError("unexpected project link")
    (dest/".agents").rename(vendor/".agents")
    for name in PROJECT_SKILLS:
        path = links/name/"SKILL.md"
        if path.resolve(strict=True) != vendor/".agents/skills"/name/"SKILL.md" or not path.is_file():
            raise ValueError("unresolved project skill")
    return len(PROJECT_SKILLS)
