"""Run both synthetic drivers on an already prepared, single-user lab."""
import os
import http.client
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SOCKET = Path("/run/platform-lab-agent/draft.sock")
CLIENT = Path("/run/arc-support-lab/client.json")
MODE = Path("/run/arc-support-lab/inference-mode")
STAFF = "/var/lib/arc-support-lab/staff.json"


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def eligible(env):
    if not any(k.startswith("GITHUB_") or k == "CI" for k in env):
        return True
    return (
        env.get("GITHUB_ACTIONS") == "true"
        and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and env.get("GITHUB_REPOSITORY") == "arcforgelabs/platform"
        and env.get("GITHUB_REF") == "refs/heads/main"
        and env.get("GITHUB_REF_PROTECTED") == "true"
        and env.get("RUNNER_ENVIRONMENT") == "self-hosted"
        and bool(re.fullmatch("[0-9a-f]{40}", env.get("GITHUB_SHA", "")))
    )


def private_file(info, uid):
    return stat.S_ISREG(info.st_mode) and info.st_uid == uid and not info.st_mode & 0o077


def run(label, command, proof, staff=False):
    print("Running " + label, flush=True)
    try:
        result = subprocess.run(
            command, cwd=ROOT, env={"PATH": "/usr/bin:/bin"},
            stdin=sys.stdin if staff else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=1200,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise SystemExit(label + " could not complete") from None
    # The Node driver also supports a shorter run without the gateway.
    require(result.returncode == 0 and proof in result.stdout.splitlines(),
            label + " failed or skipped required checks")


def checks(node):
    run("private drafting and isolation",
        [str(node), "ui/e2e/fixtures/support-lab-check.mjs", "--real"],
        b"Verified follow-up recall and separate user, account and ticket drafts.")
    run("two-person handover and isolation",
        ["/usr/bin/python3", "-I", "scripts/support-lab/multiplayer.py"],
        b"Verified separate ticket, member and account drafts.", staff=True)


def require_api_relay():
    connection = http.client.HTTPConnection("127.0.0.1", 32904, timeout=3)
    try:
        connection.request("GET", "/healthz")
        response = connection.getresponse()
        require(response.status == 200 and
                response.read(64) == b"support-lab-api:gpt-6.2-sol:low\n",
                "Expected the isolated GPT-6.2 Sol relay")
    finally:
        connection.close()


def require_mode(api):
    try:
        info = MODE.lstat()
    except FileNotFoundError:
        raise SystemExit("Run the lab preview to prepare its inference mode") from None
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
            "Invalid Support Lab inference mode file")
    require(MODE.read_text() == ("api\n" if api else "local\n"),
            "Use --run for local inference or --run-api for the prepared API lab")
    if api:
        require_api_relay()


def verify_revision(sha):
    git = ["/usr/bin/git"]
    # The Boat host owns the read-only checkout. The sanitized subprocess
    # has no HOME and cannot read a lab user's global Git configuration.
    if ROOT == Path("/opt/support-lab"):
        info = ROOT.stat()
        require(info.st_uid == 0 and not info.st_mode & 0o022, "Invalid Boat checkout ownership")
        git.extend(["-c", f"safe.directory={ROOT}"])
    head = subprocess.run(
        [*git, "rev-parse", "HEAD"], cwd=ROOT,
        env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10,
    )
    require(head.returncode == 0 and head.stdout.strip() == sha.encode(),
            "Checkout does not match the dispatched revision")


def main():
    require(sys.argv[1:] in (["--run"], ["--run-api"]),
            "Opt in with --run or --run-api on a prepared synthetic lab")
    require(eligible(os.environ), "This CI context is not eligible for Support Lab")
    require(sys.platform == "linux" and platform.machine() == "x86_64" and os.geteuid() != 0,
            "Run as the unprivileged Linux x86-64 lab user")
    require(sys.flags.isolated and not sys.flags.optimize, "Use python3 -I with assertions enabled")
    import fcntl
    import pwd
    if "GITHUB_SHA" in os.environ:
        verify_revision(os.environ["GITHUB_SHA"])
    home = Path(pwd.getpwuid(os.geteuid()).pw_dir)
    node = home / ".cache/arc-console/x64/node-26.13.1/bin/node"
    require(os.access(node, os.X_OK) and SOCKET.is_socket() and os.access(SOCKET, os.W_OK),
            "Pinned Node and the Support Lab gateway are required")
    require(private_file(CLIENT.lstat(), os.geteuid()), "Invalid synthetic client profile")
    profile = os.fstat(0)
    require(private_file(profile, 0) and os.readlink("/proc/self/fd/0") == STAFF,
            "Expected the root-owned synthetic staff file on stdin")
    require_mode(sys.argv[1:] == ["--run-api"])
    # Keep this open for both drivers. They share one lab and one model.
    with CLIENT.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        checks(node)
    print("Support Lab synthetic checks passed")


if __name__ == "__main__":
    try:
        main()
    except OSError:
        raise SystemExit("Support Lab is unavailable or busy") from None
