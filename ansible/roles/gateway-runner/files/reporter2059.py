"""Transient sender lifecycle only. No access to the recovery or observer ledgers."""
import hashlib
import json
import os
import re
import select
import signal
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

NODES = tuple("prod-forge-openbao" + suffix for suffix in ("", "-2", "-3", "-4", "-5"))
UNIT = "arcforge-2059-sender.service"
GROUP = "/system.slice/" + UNIT
TARGET = "/usr/libexec/writer2059-observe"
LEDGER = "/var/lib/writer2059-observe-receipts"
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C", "SYSTEMD_COLORS": "0"}
PROPS = (
    "User=nobody", "Group=nogroup", "Slice=system.slice", "Restart=no",
    "RuntimeMaxSec=8s", "TimeoutStartSec=4s", "TimeoutStopSec=2s",
    "KillMode=control-group", "SendSIGKILL=yes", "LimitCORE=0", "UMask=0077",
    "NoNewPrivileges=yes", "CapabilityBoundingSet=", "PrivateNetwork=yes",
    "PrivateDevices=yes", "ProtectSystem=strict", "ProtectHome=yes",
    "RestrictNamespaces=yes", "RestrictSUIDSGID=yes", "ProtectKernelTunables=yes",
    "ProtectControlGroups=yes", "SystemCallFilter=~@network-io", "TasksMax=1",
    "MemoryMax=48M", "InaccessiblePaths=-/etc/openbao -/var/lib/openbao -/var/log/openbao",
)
WORKER = r'''import os,sys
if (not sys.flags.isolated or not sys.flags.no_site or not sys.flags.dont_write_bytecode
    or os.getresuid()!=(65534,)*3 or os.getresgid()!=(65534,)*3
    or set(os.getgroups())-{65534} or len(sys.argv)!=2):
    raise SystemExit(1)
print(os.environ["INVOCATION_ID"],os.getpid(),sys.argv[1],flush=True)
if os.read(0,8)!=b"close\n":
    raise SystemExit(2)
'''
PROGRAM = hashlib.sha256(WORKER.encode("ascii")).hexdigest()


def require(ok):
    if not ok:
        raise ValueError("sender lifecycle held")


def line(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode("ascii")


def record(raw):
    require(type(raw) is bytes and 0 < len(raw) <= 4096)
    obj = json.loads(raw)
    require(type(obj) is dict and line(obj) == raw)
    return obj


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def hexstr(s, n):
    return type(s) is str and len(s) == n and s != "0"*n and re.fullmatch("[0-9a-f]+", s)


def identity(doc):
    require(type(doc) is dict)
    require(set(doc) == set("issue node attempt challenge source program start_ns end_ns".split()))
    require(type(doc["issue"]) is int and doc["issue"] == 2059)
    require(doc["node"] in NODES and doc["node"] == socket.gethostname())
    require(doc["program"] == PROGRAM and hexstr(doc["source"], 40))
    require(hexstr(doc["attempt"], 64) and hexstr(doc["challenge"], 64))
    require(doc["attempt"] != doc["challenge"])
    a, b = doc["start_ns"], doc["end_ns"]
    require(type(a) is type(b) is int and 0 < a < b <= a + 60_000_000_000)
    require(b < 2**63)
    return doc


def remaining(end):
    left = end - time.monotonic()
    require(left > 0)
    return left


def ctl(end, *args):
    proc = subprocess.run(["/usr/bin/systemctl", "--system", "--no-pager", *args],
        env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=min(2, remaining(end)), check=True)
    remaining(end)
    return proc.stdout.decode("ascii")


def missing(path):
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    return False


def path_type(path):
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return "absent"
    for test, label in ((stat.S_ISDIR, "directory"), (stat.S_ISLNK, "symlink"),
                        (stat.S_ISREG, "regular")):
        if test(mode):
            return label
    return "other"


def host_state(end):
    rows = ctl(end, "show", "--all", "--property=ActiveState,InvocationID",
               "openbao.service").splitlines()
    info = dict(r.split("=", 1) for r in rows)
    require(len(rows) == 2 and set(info) == {"ActiveState", "InvocationID"})
    state, invocation = info["ActiveState"], info["InvocationID"]
    require(re.fullmatch("[a-z-]{1,32}", state))
    require(not invocation or hexstr(invocation, 32))
    return dict(target=path_type(TARGET), ledger=path_type(LEDGER), active_state=state,
                invocation_sha256=digest(invocation.encode("ascii")) if invocation else None)


def absent(end):
    require(Path("/sys/fs/cgroup/cgroup.controllers").is_file())
    require(not ctl(end, "list-units", "--all", "--plain", "--no-legend", UNIT).strip())
    names = [row.split()[0] for row in ctl(end, "list-unit-files", "--full",
             "--no-legend").splitlines() if row.strip()]
    require(names and UNIT not in names)
    require(missing("/run/systemd/transient/"+UNIT) and missing("/sys/fs/cgroup"+GROUP))


def boot():
    return digest(Path("/proc/sys/kernel/random/boot_id").read_bytes())


def handshake(pipe, end):
    data = b""
    while b"\n" not in data:
        require(len(data) < 256 and select.select([pipe], [], [], remaining(end))[0])
        chunk = os.read(pipe.fileno(), 256-len(data))
        require(chunk)
        data += chunk
    return data


def launch_once(doc):
    identity(doc)
    require(os.geteuid() == 0 and doc["start_ns"] <= time.time_ns() < doc["end_ns"])
    end = time.monotonic() + 16
    absent(end)
    before = host_state(end)
    require(before["active_state"] == "active" and before["invocation_sha256"])
    tag = digest(line(doc))
    remaining(end)
    require(doc["start_ns"] <= time.time_ns() <= doc["end_ns"] - 16_000_000_000)
    worker = ["/usr/bin/python3", "-I", "-B", "-S", "-c", WORKER, tag]
    cmd = ["/usr/bin/systemd-run", "--system", "--pipe", "--wait", "--quiet", "--collect",
           "--service-type=exec", "--unit="+UNIT, *("--property="+p for p in PROPS),
           *worker]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=ENV, close_fds=True, bufsize=0)
    try:
        raw = handshake(proc.stdout, min(end, time.monotonic()+6))
        match = re.fullmatch(rb"([a-f0-9]{32}) ([1-9][0-9]{0,8}) ([a-f0-9]{64})\n", raw)
        require(match and match[3].decode() == tag)
        invocation, pid = match[1].decode(), int(match[2])
        require(hexstr(invocation, 32) and pid > 1)
        names = "InvocationID,MainPID,ControlGroup,Transient,ActiveState,User,Group"
        rows = ctl(end, "show", "--property="+names, UNIT).splitlines()
        require(len(rows) == 7 and dict(row.split("=", 1) for row in rows) == dict(
            InvocationID=invocation, MainPID=str(pid), ControlGroup=GROUP, Transient="yes",
            ActiveState="active", User="nobody", Group="nogroup"))
        root = Path("/proc/%d"%pid)
        require((root/"cgroup").read_text().strip() == "0::"+GROUP)
        require(os.path.samefile(root/"exe", "/usr/bin/python3"))
        require((root/"cmdline").read_bytes() == b"\0".join(os.fsencode(s) for s in worker)+b"\0")
        status = dict(r.split(":",1) for r in (root/"status").read_text().splitlines())
        require(all(status[k].split() == ["65534"]*4 for k in ("Uid","Gid")))
        require(status["NoNewPrivs"].strip() == "1" and int(status["CapEff"],16) == 0)
        ticks = int((root/"stat").read_text().rsplit(")",1)[1].split()[19])
        require(ticks > 0)
        started = line(dict(kind="sender-start-v1", node=doc["node"], launch=tag,
                            boot=boot(), invocation=invocation, pid=pid, ticks=ticks,
                            unit=UNIT, host=before, at_ns=time.time_ns()))
        require(doc["start_ns"] <= record(started)["at_ns"] < doc["end_ns"])
        tail, _ = proc.communicate(b"close\n", timeout=remaining(end))
        require(proc.returncode == 0 and tail == b"" and time.time_ns() < doc["end_ns"])
        remaining(end)
        return started
    finally:
        # On failure close the private pipe. PID 1 enforces the runtime bound
        # independently. Never stop a unit by a potentially reused name.
        proc.stdin.close()
        proc.stdout.close()
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=1)


def read_after(doc, row):
    """Independent owner takes started only from the authenticated original launch."""
    identity(doc)
    require(type(row) is dict and set(row) == set("kind node launch boot invocation pid ticks unit host at_ns".split()))
    host = row["host"]
    require(type(host) is dict and set(host) == {"target","ledger","active_state","invocation_sha256"})
    require(host["active_state"] == "active" and hexstr(host["invocation_sha256"],64))
    require(all(host[k] in ("absent","regular","directory","symlink","other") for k in ("target","ledger")))
    require(row["unit"] == UNIT and type(row["ticks"]) is int and row["ticks"] > 0)
    require(row["kind"] == "sender-start-v1" and row["node"] == doc["node"])
    require(row["launch"] == digest(line(doc)) and row["boot"] == boot())
    require(hexstr(row["invocation"], 32) and type(row["pid"]) is int and 1 < row["pid"] < 10**9)
    require(type(row["at_ns"]) is int and doc["start_ns"] <= row["at_ns"] < doc["end_ns"])
    require(time.time_ns() >= row["at_ns"] and os.geteuid() == 0)
    end = time.monotonic() + 7
    absent(end)
    require(missing("/proc/%d"%row["pid"]) and boot() == row["boot"])
    after = host_state(end)
    remaining(end)
    return line(dict(kind="sender-absent-v1", node=doc["node"], launch=digest(line(doc)),
                     started=digest(line(row)), unit=UNIT, host=after, at_ns=time.time_ns()))


def main():
    # Entry only through the pinned deployment transport. The gateway burns
    # the one approval before dispatch. No local access or authentication grant.
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.argv[0] == "-c")
    require(len(sys.argv) == 2 and sys.argv[1] in ("launch", "after"))
    require(os.geteuid() == 0 and not os.isatty(0))
    signal.alarm(24)
    request = record(sys.stdin.buffer.read(4097))
    if sys.argv[1] == "launch":
        require(set(request) == {"document"})
        reply = launch_once(request["document"])
    else:
        require(set(request) == {"document", "started"})
        reply = read_after(request["document"], request["started"])
    sys.stdout.buffer.write(reply)
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit(1) from None
