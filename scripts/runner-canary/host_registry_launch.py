"""One-shot supervisor of the two local registration peers. No CLI or service entry."""
from contextlib import ExitStack
import socket
import stat
import ctypes
import os
from pathlib import Path
import pwd
import re
import resource
import select
import signal
import time

import host_registration
import host_registry as registry
import host_registry_pair as pair

_need = registry._need


def _isolated(user, keep, parent):
    # Children inherit only public data from a dedicated single-thread launcher.
    for raw in os.listdir("/proc/self/fd"):
        fd = int(raw)
        if fd > 2 and fd not in keep:
            try:
                os.close(fd)
            except OSError:
                _need(not Path("/proc/self/fd", raw).is_symlink())
    with open("/dev/null", "r+b", buffering=0) as null:
        for fd in range(3):
            os.dup2(null.fileno(), fd, inheritable=False)
    os.chdir("/")
    os.umask(0o077)
    os.environ.clear()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.setgroups([])
    os.setresgid(user.pw_gid, user.pw_gid, user.pw_gid)
    os.setresuid(user.pw_uid, user.pw_uid, user.pw_uid)
    libc = ctypes.CDLL(None)
    _need(libc.prctl(38, 1, 0, 0, 0) == 0 and libc.prctl(1, signal.SIGKILL, 0, 0, 0) == 0)
    _need(os.getppid() == parent and not os.getgroups()
          and os.getresuid() == (user.pw_uid,)*3 and os.getresgid() == (user.pw_gid,)*3)


def _peer(read):
    with socket.socket(fileno=read) as link:
        raw, handles, flags, _ = socket.recv_fds(link, 8, 1)
    _need(not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC) and len(raw) == 8 and len(handles) == 1)
    pid = int.from_bytes(raw, "big")
    os.set_inheritable(handles[0], False)
    peer = pair.Peer(pid, handles[0])
    peer.check()
    return peer


def _child(index, user, read, ready, result, parent, pins, endpoint):
    try:
        _isolated(user, {read, ready, result}, parent)
        peer = _peer(read)
        if index == 0:
            digest = pair.supervise(peer, pins, enroll=True, ready=lambda: os.write(ready, b"1") == 1)
        else:
            _need(os.read(ready, 1) == b"1")
            digest = pair.register(peer, pins, endpoint)
        _need(re.fullmatch("[0-9a-f]{64}", digest) and os.write(result, digest.encode()) == 64)
        os._exit(0)
    finally:
        os._exit(1)


def _join(children, deadline):
    remaining = dict(children)
    while remaining:
        timeout = deadline - time.clock_gettime(time.CLOCK_BOOTTIME)
        _need(timeout > 0)
        done, _, _ = select.select(list(remaining.values()), [], [], min(timeout, 0.5))
        for pid, fd in list(remaining.items()):
            if fd in done:
                result = os.waitpid(pid, 0)
                del remaining[pid]
                del children[pid]
                _need(result == (pid, 0))
    _need(time.clock_gettime(time.CLOCK_BOOTTIME) < deadline)


def _stop(children):
    for pid, fd in children.items():
        try:
            if fd is None:
                os.kill(pid, signal.SIGKILL)
            else:
                signal.pidfd_send_signal(fd, signal.SIGKILL)
        except ProcessLookupError:
            pass
    for pid in children:
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass


_STATE = Path("/var/lib/writer-enrollment")


def _claim(name, body):
    for path in (_STATE, *_STATE.parents):
        info = path.lstat()
        _need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)
    _need(stat.S_IMODE(_STATE.stat().st_mode) == 0o700)
    parent = os.open(_STATE, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600, dir_fd=parent)
        try:
            _need(os.write(fd, body) == len(body))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(parent)
    finally:
        os.close(parent)


def enroll_once(pins, endpoint):
    """Fresh secret-free process only. External supervisor enforces independent cutoff."""
    _need(type(pins) is registry.Pins and type(endpoint) is host_registration.Endpoint
          and registry.INSTALLATION is None and host_registration.INSTALLATION is None
          and os.getresuid() == os.getresgid() == (0,)*3
          and len(os.listdir("/proc/self/task")) == 1
          and signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL)
    users = [pwd.getpwnam(name) for name in ("writer-supervisor", "writer-dispatch")]
    _need(len({u.pw_uid for u in users}) == len({u.pw_gid for u in users}) == 2
          and all(min(u.pw_uid, u.pw_gid) > 0 for u in users))
    parent = os.getpid()
    deadline = time.clock_gettime(time.CLOCK_BOOTTIME) + 80
    _need(not os.listdir(_STATE))
    _claim("reserved", registry._canonical(registry._fixed(pins)))
    with ExitStack() as stack:
        def pipe():
            fds = os.pipe2(os.O_CLOEXEC)
            for fd in fds:
                stack.callback(os.close, fd)
                _need(fd > 2)
            return fds

        peers = [socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET) for _ in range(2)]
        for link in peers:
            for channel in link:
                stack.enter_context(channel)
                _need(channel.fileno() > 2)
        results = [pipe(), pipe()]
        ready = pipe()
        children = {}
        try:
            for i in range(2):
                pid = os.fork()
                if pid == 0:
                    _child(i, users[i], peers[i][0].fileno(), ready[1-i], results[i][1], parent, pins, endpoint)
                children[pid] = None
                fd = os.pidfd_open(pid)
                children[pid] = fd
                stack.callback(os.close, fd)
            for i, pid in enumerate(reversed(children)):
                _need(socket.send_fds(peers[i][1], [pid.to_bytes(8, "big")], [children[pid]]) == 8)
            _join(children, deadline)
            receipts = []
            for read, _ in results:
                os.set_blocking(read, False)
                receipts.append(os.read(read, 65))
        finally:
            _stop(children)
    _need(time.clock_gettime(time.CLOCK_BOOTTIME) < deadline and receipts[0] == receipts[1]
          and re.fullmatch(b"[0-9a-f]{64}", receipts[0]))
    _claim("closed", receipts[0])
    return closed(pins, receipts[0].decode("ascii"))


def closed(pins, digest):
    """Require the independently confirmed peer digest before any later bootstrap."""
    _need(os.getresuid() == os.getresgid() == (0,)*3 and type(pins) is registry.Pins
          and re.fullmatch("[0-9a-f]{64}", digest))
    for path in (_STATE, *_STATE.parents):
        info = path.lstat()
        _need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)
    _need(stat.S_IMODE(_STATE.stat().st_mode) == 0o700)
    fd = os.open(_STATE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _need(set(os.listdir(fd)) == {"reserved", "closed"}
              and registry._read(fd, "reserved") == registry._canonical(registry._fixed(pins))
              and registry._read(fd, "closed") == digest.encode("ascii"))
    finally:
        os.close(fd)
    return digest
