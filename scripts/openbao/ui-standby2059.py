"""Fixed payload for the main standby. MODE and PIN come from main-ui2059."""
import grp
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import tempfile
import time
from urllib.request import urlopen

CONFIG = Path("/etc/openbao/openbao.hcl")
MARK = CONFIG.parent / ".applied-raft-inputs"
UNIT = Path("/etc/systemd/system/openbao.service")
ENV = CONFIG.parent / "seal/transit.env"
ADDRESS = "https://prod-forge-openbao.tail652898.ts.net:8200"
OFF = b"ui        = false\n"
ON = b"ui        = true\n"


def require(ok):
    if not ok:
        raise ValueError("standby guard refused")


def regular(path, mode, group):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
            and info.st_gid == group and stat.S_IMODE(info.st_mode) == mode)
    return path.read_bytes()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fingerprint(config):
    rows = [sha(config) + "  " + str(CONFIG)]
    rows.extend(sha(regular(path, mode, 0)) + "  " + str(path)
                for path, mode in ((UNIT, 0o644), (ENV, 0o600)))
    return (sha("\n".join(rows).encode()) + "\n").encode()


def publish(path, data, old, group, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.fchown(tmp.fileno(), 0, group)
            os.fchmod(tmp.fileno(), mode)
            os.fsync(tmp.fileno())
            if old is None:
                os.link(tmp.name, path)
            else:
                require(regular(path, mode, group) == old)
                os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    require(regular(path, mode, group) == data)


def invocation():
    raw = subprocess.check_output(["/usr/bin/systemctl", "show", "openbao.service",
                                   "-p", "InvocationID", "-p", "ActiveState", "-p", "NeedDaemonReload"],
                                  timeout=5)
    fields = dict(line.split(b"=", 1) for line in raw.splitlines())
    require(fields[b"ActiveState"] == b"active" and fields[b"NeedDaemonReload"] == b"no"
            and re.fullmatch(rb"[0-9a-f]{32}", fields[b"InvocationID"]))
    return fields[b"InvocationID"]


def standby():
    url = ADDRESS + "/v1/sys/health?standbyok=true"
    with urlopen(url, timeout=4) as response:
        data = json.load(response)
        require(response.url == url and data["initialized"] is True and data["sealed"] is False
                and data["standby"] is True and data["version"] == "2.7.4")
        return data["cluster_id"]


def change(raw):
    require(re.findall(rb"(?m)^[ \t]*ui\s*=.*$", raw) == [OFF.rstrip()]
            and b'  node_id = "prod-forge-openbao"\n' in raw and b'seal "transit" {' in raw)
    return raw.replace(OFF, ON, 1)


def main(mode, pin):
    require(socket.gethostname().split(".")[0] == "prod-forge-openbao")
    group = grp.getgrnam("openbao").gr_gid
    original = regular(CONFIG, 0o640, group)
    stamp = fingerprint(original)
    process = invocation()
    cluster = standby()
    digest = sha(process + stamp + cluster.encode())
    if mode == "record":
        require(pin == digest and ON in original)
        publish(MARK, stamp, None, 0, 0o600)
        return digest
    new = change(original)
    require(regular(MARK, 0o600, 0) == stamp)
    if mode == "preview":
        return digest
    require(mode == "apply" and pin == digest)
    wanted = fingerprint(new)
    require(fingerprint(original) == stamp)
    MARK.unlink()
    try:
        publish(CONFIG, new, original, group, 0o640)
        require(regular(CONFIG, 0o640, group) == new and fingerprint(new) == wanted
                and invocation() == process and standby() == cluster)
    except Exception:
        if regular(CONFIG, 0o640, group) == new:
            publish(CONFIG, original, new, group, 0o640)
        if (regular(CONFIG, 0o640, group) == original and fingerprint(original) == stamp
                and invocation() == process):
            publish(MARK, stamp, None, 0, 0o600)
        raise
    # Never restart twice or claim a successful rollback after an ambiguous response.
    subprocess.run(["/usr/bin/systemctl", "restart", "openbao.service"], timeout=90, check=True)
    end = time.monotonic() + 55
    while time.monotonic() < end:
        try:
            if standby() == cluster:
                break
        except (OSError, ValueError):
            pass
        time.sleep(2)
    else:
        raise ValueError("unconfirmed restart")
    fresh = invocation()
    require(fresh != process and regular(CONFIG, 0o640, group) == new and fingerprint(new) == wanted)
    return sha(fresh + wanted + cluster.encode())


if __name__ == "__main__":
    print(main(MODE, PIN))
