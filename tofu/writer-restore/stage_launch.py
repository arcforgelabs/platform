"""Installed one-window launcher. No CLI, credentials, operator parameters or restart."""
import ctypes
import errno
import os
from pathlib import Path
import pwd
import resource
import select
import socket
import stat
import time

import fence_socket as wire
import stage_channels as channels
import stage_deadline as cutoff
from stage_custody import Window
from stage_ipc import Pins, Party, require
from stage_owner import Attempt

ROLES = ("owner", "watch", "broker", "issuer")
BASE = Path("/usr/libexec/writerstage")
UNIT = Path("/sys/fs/cgroup/system.slice/writerstage.service")
PYTHON = "/usr/bin/python3"
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent"}


def _private():
    require(len(os.listdir("/proc/self/task")) == 1)
    require(all(os.path.samestat(os.stat("/dev/null"), os.fstat(i)) for i in range(3)))
    require(resource.getrlimit(resource.RLIMIT_CORE) == (0, 0))


def accounts():
    result = {}
    for role in ROLES:
        entry = pwd.getpwnam("writer-stage-" + role)
        require(entry.pw_uid > 0 and entry.pw_gid > 0
                and entry.pw_shell in ("/usr/sbin/nologin", "/bin/false")
                and entry.pw_dir == "/nonexistent")
        result[role] = entry.pw_uid, entry.pw_gid
    require(len(set(u for u, _ in result.values())) == len(set(g for _, g in result.values())) == 4)
    return result


def _descriptors():
    live = set()
    for name in os.listdir("/proc/self/fd"):
        try:
            os.fstat(int(name))
        except OSError as exc:
            require(exc.errno == errno.EBADF)  # listdir's temporary directory handle
        else:
            live.add(int(name))
    return live


def _isolate(fd):
    os.dup2(fd, 3, inheritable=False)
    for extra in _descriptors() - {0, 1, 2, 3}:
        os.close(extra)
    os.chdir("/")
    os.umask(0o077)


def _service(role, ids, sock):
    _isolate(sock.fileno())
    # The supervisor alone writes cgroup.procs. No peer code before placement.
    gate = socket.socket(fileno=3)
    gate.settimeout(10)
    require(wire.receive(gate, (os.getppid(), 0, 0)) == {"place": role})
    os.setgroups([])
    uid, gid = ids
    os.setresgid(gid, gid, gid)
    os.setresuid(uid, uid, uid)
    require(os.getresuid() == (uid,)*3 and os.getresgid() == (gid,)*3 and not os.getgroups())
    require(ctypes.CDLL(None).prctl(38, 1, 0, 0, 0) == 0)  # PR_SET_NO_NEW_PRIVS
    gate.setblocking(True)
    gate.set_inheritable(True)
    os.execve(PYTHON, [PYTHON, "-I", "-B", str(BASE / role)], ENV)


def receive_window(role):
    """First instruction of each installed isolated worker after trusted imports."""
    _private()
    require(_descriptors() == {0, 1, 2, 3})
    sock = socket.socket(fileno=3)
    with sock:
        sock.set_inheritable(False)
        sock.settimeout(10)
        expected = channels.launcher(sock)
        require(role in ROLES and os.getgroups() == [])
        wire.send(sock, {"waiting": role})
        msg = wire.receive(sock, expected)
        require(set(msg) == {"window", "attempt", "deadline_ns", "role"} and msg["role"] == role)
        window, attempt = Window(**msg["window"]), Attempt(**msg["attempt"])
        window.check(attempt)
        deadline = msg["deadline_ns"]
        require(type(deadline) is int and 0 < deadline - time.monotonic_ns() <= 1200_000_000_000)
        return channels.worker(role, sock, window, attempt, deadline)


def _remaining(end, wall, cap):
    left = min(cap, (end - time.monotonic_ns()) / 1e9, wall - time.time())
    require(left > 0)
    return left


def _launch(role, ids, end, wall):
    control, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    for sock in (control, child):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
    control.settimeout(_remaining(end, wall, 10))
    pid = os.fork()
    if not pid:
        try:
            _service(role, ids, child)
        finally:
            os._exit(127)
    child.close()
    party = Party(pid, *ids, os.pidfd_open(pid))
    party.alive()
    (UNIT / "peers/cgroup.procs").write_text(str(pid))
    require(Path(f"/proc/{pid}/cgroup").read_text() == "0::/system.slice/writerstage.service/peers\n")
    control.settimeout(_remaining(end, wall, 10))
    wire.send(control, {"place": role})
    control.settimeout(_remaining(end, wall, 10))
    require(wire.receive(control, (pid, *ids)) == {"waiting": role})
    party.alive()
    return party, control


def _watch(pins, controls):
    read, write = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    pid = os.fork()
    if not pid:
        try:
            os.close(read)
            for sock in controls.values():
                sock.close()
            require(_descriptors() == {0, 1, 2, write} | {getattr(pins, role).pidfd for role in ROLES})
            os._exit(0 if cutoff.supervise(pins, ready_fd=write) is True else 1)
        finally:
            os._exit(127)
    os.close(write)
    fd = os.pidfd_open(pid)
    try:
        wait = _remaining(pins.deadline_ns, pins.window.end, 8)
        require(select.select([read, fd], [], [], wait)[0] == [read])
        import json
        data = os.read(read, 1024)
        record = json.loads(data)
        end = record["deadline_ns"]
        require(type(end) is int and time.monotonic_ns() < end <= pins.deadline_ns
                and data == wire.encode(dict(pin=pins.window.check(pins.attempt),
                                            deadline_ns=end, end=pins.window.end)) + b"\n")
        return pid, fd, end
    finally:
        os.close(read)


def _publish(pins, pid, fd):
    """Publish only after the private arm pipe and independent hold agree."""
    directory = os.open(cutoff._HOLD, cutoff._DIRECTORY)
    try:
        info = os.fstat(directory)
        require(info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700
                and os.listdir(directory) == ["hold"])
        row = dict(pin=pins.window.check(pins.attempt), deadline_ns=pins.deadline_ns,
                   end=pins.window.end)
        hold = os.open("hold", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            info = os.fstat(hold)
            require(stat.S_ISREG(info.st_mode) and not info.st_uid and info.st_nlink == 1
                    and stat.S_IMODE(info.st_mode) == 0o600
                    and os.read(hold, 1024) == wire.encode(row) + b"\n")
        finally:
            os.close(hold)
        row.update(launcher=os.getpid(), watchdog=pid, broker=pins.broker.pid)
        cutoff._store(directory, ".arming", wire.encode(row) + b"\n")
        pins.broker.alive()
        require(not select.select([fd], [], [], 0)[0]
                and time.monotonic_ns() < pins.deadline_ns and time.time() < pins.window.end)
        # Only this supervisor can create the staging file. Never expose
        # an intermediate two-link inode to the strict receipt reader.
        require(set(os.listdir(directory)) == {"hold", ".arming"})
        os.rename(".arming", "armed", src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        os.close(directory)


def _observe(pid, fd, end, wall):
    # Peer failure must not take the independent watcher down mid-cleanup.
    while True:
        left = min((end-time.monotonic_ns()) / 1e9, wall-time.time())
        if left <= 0:
            return False
        if select.select([fd], [], [], min(left, 1))[0]:
            return os.waitpid(pid, 0) == (pid, 0) and time.time() < wall and time.monotonic_ns() < end


def supervise(window, attempt, hashes):
    """First operation in a private service. Only local shutdown is reported.

    Caller must exit immediately on any failure so KillMode=control-group
    enforces supervisor loss. No in-process credentials or inherited leases.
    """
    _private()
    require(_descriptors() == {0, 1, 2}
            and os.getresuid() == os.getresgid() == (0, 0, 0) and not os.getgroups()
            and type(window) is Window and type(attempt) is Attempt
            and 1170 <= window.end-window.start <= 1200 and window.check(attempt)
            and Path("/proc/self/cgroup").read_text() == "0::/system.slice/writerstage.service\n")
    from hashlib import sha256
    require(type(hashes) is dict and set(hashes) == set(ROLES))
    for path in (BASE, *BASE.parents):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and not info.st_uid and not info.st_mode & 0o022)
    for role in ROLES:
        path = BASE / role
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and not info.st_uid and not info.st_mode & 0o022
                and sha256(path.read_bytes()).hexdigest() == hashes[role])
    ids = accounts()
    require(window.uid == ids["watch"][0])
    deadline = time.monotonic_ns() + min(1200_000_000_000, window.end*10**9 - time.time_ns())
    require((UNIT / "cgroup.procs").read_text().split() == [str(os.getpid())])
    (UNIT / "supervisor").mkdir()
    (UNIT / "peers").mkdir()
    (UNIT / "supervisor/cgroup.procs").write_text(str(os.getpid()))
    parties, controls = {}, {}
    for role in ROLES:
        parties[role], controls[role] = _launch(role, ids[role], deadline, window.end)
    pins = Pins(**parties, window=window, attempt=attempt, deadline_ns=deadline)
    pid, fd, end = _watch(pins, controls)
    try:
        pins = Pins(**parties, window=window, attempt=attempt, deadline_ns=end)
        _publish(pins, pid, fd)
        for role, sock in controls.items():
            require(not select.select([fd], [], [], 0)[0] and time.monotonic_ns() < end)
            sock.setblocking(False)
            wire.send(sock, dict(role=role, window=vars(window), attempt=vars(attempt), deadline_ns=end))
        # The owner is released last. Before that no credential can be issued.
        require(channels.supervisor(controls, pins, fd) is True)
    finally:
        for sock in controls.values():
            sock.close()
    require(_observe(pid, fd, end, window.end))
    statuses = [os.waitpid(p.pid, 0) for p in parties.values()]
    return statuses == [(p.pid, 0) for p in parties.values()]
