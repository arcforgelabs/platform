"""Installed one-window launcher. No CLI, credentials, operator parameters or restart."""
import ctypes
from contextlib import ExitStack
import errno
import os
from pathlib import Path
from stage_unit import accounts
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
WORKERS = (*ROLES, "linode")
BASE = Path("/usr/libexec/writerstage")
UNIT = Path("/sys/fs/cgroup/system.slice/writerstage.service")
PYTHON = "/usr/bin/python3"
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent"}


def _private():
    require(len(os.listdir("/proc/self/task")) == 1)
    require(all(os.path.samestat(os.stat("/dev/null"), os.fstat(i)) for i in range(3)))
    require(resource.getrlimit(resource.RLIMIT_CORE) == (0, 0))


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


_borrowed = None


def _birth(planner):
    planner.alive()
    row = Path(f"/proc/{planner.pid}/stat").read_bytes().rsplit(b")", 1)[1].split()
    ticks = int(row[19])
    require(ticks > 0)
    planner.alive()
    return [planner.pid, ticks]


def _open_planner(identity, launcher, resources):
    require(type(identity) is list and len(identity) == 2
            and all(type(n) is int and n > 0 for n in identity))
    pid, _ = identity
    require(pid > 1 and pid not in (os.getpid(), launcher))
    # Root retains its original child (unreaped) through the worker handshake.
    fd = os.pidfd_open(pid)
    resources.callback(os.close, fd)
    planner = Party(pid, 0, 0, fd)
    require(_birth(planner) == identity)
    return planner


def _bind_planner(ports, planner, identity, resources):
    global _borrowed
    pins = ports.pins
    require(_borrowed is None and type(pins) is Pins and pins.issuer.pid == os.getpid()
            and all(getattr(pins, role).pid != planner.pid for role in ROLES)
            and _birth(planner) == identity)

    def retire():
        global _borrowed
        _borrowed = False

    ports._resources.enter_context(resources.pop_all())
    ports._resources.callback(retire)
    _borrowed = pins, planner, identity


def resolve_planner(pins):
    """Borrow only this issuer process's original live handle until ports.close()."""
    require(type(_borrowed) is tuple)
    original, planner, identity = _borrowed
    require(pins is original and pins.issuer.pid == os.getpid()
            and _birth(planner) == identity)
    _remaining(pins.deadline_ns, pins.window.end, 1200)
    return planner


def _reporters(role, rows, launcher, resources):
    expected = {"staff", "linode", "planner"} if role == "watch" else {"staff"}
    require(role in ("watch", "broker") and type(rows) is dict and set(rows) == expected)
    peers = {}
    used = {os.getpid(), launcher}
    for name, row in rows.items():
        require(type(row) is list and len(row) == 4 and all(type(v) is int for v in row))
        pid, ticks, uid, gid = row
        require(pid > 1 and pid not in used and ticks > 0)
        require((uid > 0 and gid > 0) if name == "linode" else uid == gid == 0)
        used.add(pid)
        fd = os.pidfd_open(pid)
        resources.callback(os.close, fd)
        peer = Party(pid, uid, gid, fd)
        status = dict(line.split(":", 1) for line in Path(f"/proc/{pid}/status").read_text().splitlines())
        require(status["Uid"].split() == [str(uid)] * 4 and status["Gid"].split() == [str(gid)] * 4
                and _birth(peer) == [pid, ticks])
        peers[name] = peer
    return peers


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
        fields = {"window", "attempt", "deadline_ns", "role"}
        if role == "issuer":
            fields.add("planner")
        elif role in ("watch", "broker"):
            fields.add("reporters")
        require(set(msg) == fields and msg["role"] == role)
        window, attempt = Window(**msg["window"]), Attempt(**msg["attempt"])
        window.check(attempt)
        deadline = msg["deadline_ns"]
        require(type(deadline) is int and 0 < deadline - time.monotonic_ns() <= 1200_000_000_000)
        if role in ("watch", "broker"):
            with ExitStack() as resources:
                peers = _reporters(role, msg["reporters"], expected[0], resources)
                ports = channels.worker(role, sock, window, attempt, deadline)
                try:
                    excluded = {getattr(ports.pins, key).pid for key in ROLES}
                    for peer in peers.values():
                        require(peer.pid not in excluded)
                        peer.alive()
                    ports._resources.enter_context(resources.pop_all())
                    ports.reporters = peers
                    return ports
                except BaseException:
                    ports.close()
                    raise
        if role != "issuer":
            return channels.worker(role, sock, window, attempt, deadline)
        with ExitStack() as resources:
            planner = _open_planner(msg["planner"], expected[0], resources)
            ports = channels.worker(role, sock, window, attempt, deadline)
            try:
                _bind_planner(ports, planner, msg["planner"], resources)
                return ports
            except BaseException:
                ports.close()
                raise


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


def receive_linode():
    """One private launch pipe. No credential or original worker socket."""
    _private()
    require(_descriptors() == {0, 1, 2, 3} and not os.getgroups())
    with socket.socket(fileno=3) as sock:
        sock.set_inheritable(False)
        sock.settimeout(10)
        expected = channels.launcher(sock)
        wire.send(sock, {"waiting": "linode"})
        msg = wire.receive(sock, expected)
        require(set(msg) == {"window", "attempt", "deadline_ns", "watch"})
        window, attempt = Window(**msg["window"]), Attempt(**msg["attempt"])
        end = msg["deadline_ns"]
        pin = window.check(attempt)
        require(type(end) is int and 0 < end-time.monotonic_ns() <= 1200_000_000_000)
        watch_pid, uid, gid = msg["watch"]
        require(type(msg["watch"]) is list and all(type(x) is int and x > 0 for x in msg["watch"])
                and watch_pid > 1 and uid == window.uid and uid != os.getuid() and gid != os.getgid())
        watch = Party(watch_pid, uid, gid, os.pidfd_open(watch_pid))
        watch.alive()
        sock.settimeout(_remaining(end, window.end, 10))
        wire.send(sock, {"bound": pin})
        release = wire.receive(sock, expected)
        require(set(release) == {"release", "planner"} and release["release"] == pin
                and type(release["planner"]) is int and release["planner"] > 1
                and release["planner"] not in (os.getpid(), watch.pid, expected[0]))
        planner = Party(release["planner"], 0, 0, os.pidfd_open(release["planner"]))
        planner.alive()
        watch.alive()
        require(window.check(attempt) == pin and time.monotonic_ns() < end)
        return window, attempt, end, watch, planner


def _fifth(pins, ids, pid, fd, binding):
    import stage_planner_child as child
    end, wall = pins.deadline_ns, pins.window.end
    require(not select.select([fd], [], [], 0)[0])
    party, control = _launch("linode", ids["linode"], end, wall)
    with control:
        control.settimeout(_remaining(end, wall, 5))
        w = pins.watch
        wire.send(control, dict(window=vars(pins.window), attempt=vars(pins.attempt),
                                deadline_ns=end, watch=[w.pid, w.uid, w.gid]))
        pin = pins.window.check(pins.attempt)
        require(wire.receive(control, (party.pid, party.uid, party.gid)) == {"bound": pin})
        # All five are waiting. Verify the exact watched subtree before release.
        group = os.open(UNIT / "peers", cutoff._DIRECTORY)
        try:
            require(cutoff._peers(pins, group, linode=party) == pin)
        finally:
            os.close(group)
        planner = child.start(pins, party, pid, fd, binding)
        _publish(pins, pid, fd, party, planner)
        require(not select.select([fd], [], [], 0)[0])
        control.settimeout(_remaining(end, wall, 5))
        planner.alive()
        wire.send(control, {"release": pin, "planner": planner.pid})
    return party, planner


def _publish(pins, pid, fd, linode, planner):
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
        parties = {role: getattr(pins, role) for role in ROLES}
        parties["linode"] = linode
        row.update(launcher=os.getpid(), watchdog=pid, planner=planner.pid, **{k: p.pid for k, p in parties.items()})
        cutoff._store(directory, ".arming", wire.encode(row) + b"\n")
        planner.alive()
        for party in parties.values():
            party.alive()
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


def supervise(window, attempt, hashes, binding):
    """First operation in a private service. Only local shutdown is reported.

    Caller must exit immediately on any failure so KillMode=control-group
    enforces supervisor loss. No in-process credentials or inherited leases.
    """
    _private()
    require(binding is not None and _descriptors() == {0, 1, 2}
            and os.getresuid() == os.getresgid() == (0, 0, 0) and not os.getgroups()
            and type(window) is Window and type(attempt) is Attempt
            and 1170 <= window.end-window.start <= 1200 and window.check(attempt)
            and Path("/proc/self/cgroup").read_text() == "0::/system.slice/writerstage.service\n")
    from hashlib import sha256
    require(type(hashes) is dict and set(hashes) == set(WORKERS))
    for path in (BASE, *BASE.parents):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and not info.st_uid and not info.st_mode & 0o022)
    for role in WORKERS:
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
        linode, planner = _fifth(pins, ids, pid, fd, binding)
        excluded = {os.getpid(), pid, planner.pid, linode.pid, *(p.pid for p in parties.values())}
        import stage_report_identity
        staff = stage_report_identity.identity(pins, excluded)
        for role, sock in controls.items():
            require(not select.select([fd], [], [], 0)[0] and time.monotonic_ns() < end)
            sock.setblocking(False)
            msg = dict(role=role, window=vars(window), attempt=vars(attempt), deadline_ns=end)
            if role == "issuer":
                msg["planner"] = _birth(planner)
            elif role == "broker":
                msg["reporters"] = dict(staff=staff)
            elif role == "watch":
                msg["reporters"] = dict(staff=staff, planner=[*_birth(planner), 0, 0],
                                        linode=[*_birth(linode), linode.uid, linode.gid])
            wire.send(sock, msg)
        # The owner is released last. Before that no credential can be issued.
        require(channels.supervisor(controls, pins, fd) is True)
        planner.alive()
    finally:
        for sock in controls.values():
            sock.close()
    require(_observe(pid, fd, end, window.end))
    import stage_planner_child as child
    require(child.finish(planner))
    all_workers = (*parties.values(), linode)
    statuses = [os.waitpid(p.pid, 0) for p in all_workers]
    return statuses == [(p.pid, 0) for p in all_workers]
