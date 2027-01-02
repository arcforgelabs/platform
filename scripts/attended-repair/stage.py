"""Stage the reviewed public retrofit source. Never execute it or request a login."""

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SOURCE = "tofu/modules/team-cloud/direct/install.sh"
# Candidate byte identity from #3259. Changing the installer requires a new review.
EXPECTED = "cc67845718b3e953a376eca3bd80a8e28ef4b176c8882e231348ae2793a6ec80"


def require(ok):
    if not ok:
        raise ValueError("Source or target mismatch")


def prepare(revision):
    """Run from the trusted Platform checkout after fetching origin/main."""
    require(re.fullmatch("[a-f0-9]{40}", revision))

    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args],
                                       stderr=subprocess.DEVNULL, timeout=30)

    require(git("rev-parse", "--verify", "refs/remotes/origin/main").decode().strip() == revision)
    require(git("ls-tree", revision, "--", SOURCE).startswith(b"100644 blob "))
    require(hashlib.sha256(git("cat-file", "blob", revision + ":" + SOURCE)).hexdigest() == EXPECTED)
    helper = "scripts/attended-repair/stage.py"
    require(git("ls-tree", revision, "--", helper).startswith(b"100644 blob "))
    data = git("cat-file", "blob", revision + ":" + helper)
    require(data == Path(__file__).read_bytes())
    base = f"https://raw.githubusercontent.com/arcforgelabs/platform/{revision}/"
    return [(base + helper, hashlib.sha256(data).hexdigest()), (base + SOURCE, EXPECTED)]


def stage(folder, content):
    require(hashlib.sha256(content).hexdigest() == EXPECTED)
    path = Path(tempfile.mkdtemp(prefix="attended-", dir=folder)) / "install.sh"
    with path.open("xb") as stream:
        stream.write(content)
    path.chmod(0o400)
    require(hashlib.sha256(path.read_bytes()).hexdigest() == EXPECTED)
    return path


def receive(host, fingerprint, source):
    """Run only in an already authorized local admin session, after target admission."""
    require(os.geteuid() == 0 and re.fullmatch(r"prod-gw-[bc][0-9a-hjkmnp-tv-z]{5}-[0-9]{2}", host))
    require(os.uname().nodename == host)
    require(re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", fingerprint))
    record = subprocess.check_output(
        ["/usr/bin/ssh-keygen", "-E", "sha256", "-lf", "/etc/ssh/ssh_host_ed25519_key.pub"],
        stderr=subprocess.DEVNULL, timeout=10,
    ).decode().split()
    require(record[1] == fingerprint and record[-1] == "(ED25519)")
    return stage("/run", source.read(65537))


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "prepare":
            for url, checksum in prepare(sys.argv[2]):
                print(checksum, url)
        elif len(sys.argv) == 4 and sys.argv[1] == "receive":
            print(receive(sys.argv[2], sys.argv[3], sys.stdin.buffer))
        else:
            raise ValueError()
    except Exception:
        sys.exit("Stop. Check reviewed main, source bytes and the independent host identity.")
