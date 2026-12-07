#!/usr/bin/python3 -I
"""Export one existing MAIN public host pin; never learn a key from the network."""
import base64
import os
import stat
import subprocess
import sys

HOST = "prod-forge-openbao"
ALIASES = (HOST, HOST + ".tail652898.ts.net", "100.120.55.81")
LIMIT = 1024 * 1024


def read_store():
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in ("root", ".ssh"):
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
            st = os.fstat(fd)
            if st.st_uid != 0 or st.st_mode & 0o022:
                raise ValueError("unsafe public-pin directory")
        keyfd = os.open("known_hosts", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            st = os.fstat(keyfd)
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022
                    or st.st_nlink != 1 or st.st_size > LIMIT):
                raise ValueError("unsafe public-pin file")
            with os.fdopen(keyfd, "rb", closefd=False) as stream:
                data = stream.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise ValueError("public-pin file too large")
            return data
        finally:
            os.close(keyfd)
    finally:
        os.close(fd)


def main():
    if os.geteuid() != 0 or len(sys.argv) != 1:
        raise ValueError("fixed root invocation required")
    data = read_store()
    keys = set()
    for host in ALIASES:
        result = subprocess.run(
            ["/usr/bin/ssh-keygen", "-F", host, "-f", "/dev/stdin"],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={"PATH": "/usr/bin:/bin", "LANG": "C"}, timeout=2, check=False)
        if result.returncode not in (0, 1):
            raise ValueError("public-pin lookup failed")
        for line in result.stdout.splitlines():
            if not line or line.startswith(b"#"):
                continue
            fields = line.split()
            if fields[0].startswith(b"@"):
                raise ValueError("marked host entry needs reconciliation")
            if len(fields) < 3:
                raise ValueError("invalid public-pin entry")
            if fields[1] != b"ssh-ed25519":
                continue
            key = base64.b64decode(fields[2], validate=True)
            if len(key) != 51 or key[:19] != b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20":
                raise ValueError("invalid Ed25519 public pin")
            keys.add(base64.b64encode(key).decode("ascii"))
    if len(keys) != 1:
        raise ValueError("missing or conflicting MAIN public pin")
    print(HOST + " ssh-ed25519 " + keys.pop())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.exit("main-host-key: refused; reconcile MAIN public-pin custody")
