"""Host-local registration pair. Only a separately supervised invocation may use it."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import pwd
import select
import stat
from threading import Lock
from types import SimpleNamespace

import fence_socket as wire
import host_registry as registry
import host_registry_authority as authority
from host_registry import _need

_DIRECTORY = Path("/run/writer-registration")
_SOCKET = _DIRECTORY / "registry.sock"
_SUPERVISOR = Path("/var/lib/writer-supervisor/registry")
_DISPATCH = Path("/var/lib/writer-dispatch/registry")
_ONCE = Lock()


@dataclass(frozen=True)
class Peer:
    """The independent launcher supplies an already open handle, never a numeric PID alone."""
    pid: int
    pidfd: int

    def check(self):
        _need(type(self.pid) is int and self.pid > 1 and self.pid != os.getpid()
              and type(self.pidfd) is int and self.pidfd > 2
              and not os.get_inheritable(self.pidfd)
              and os.readlink(f"/proc/self/fd/{self.pidfd}") == "anon_inode:[pidfd]"
              and f"Pid:\t{self.pid}" in Path(f"/proc/self/fdinfo/{self.pidfd}").read_text().splitlines()
              and not select.select([self.pidfd], [], [], 0)[0])


def _parent(server, other):
    _need(type(other) is Peer and registry.INSTALLATION is None and _ONCE.acquire(blocking=False))
    other.check()
    supervisor = pwd.getpwnam("writer-supervisor")
    dispatcher = pwd.getpwnam("writer-dispatch")
    me = supervisor if server else dispatcher
    _need(os.getresuid() == (me.pw_uid,)*3 and os.getresgid() == (me.pw_gid,)*3
          and min(supervisor.pw_uid, dispatcher.pw_uid, supervisor.pw_gid, dispatcher.pw_gid) > 0
          and supervisor.pw_uid != dispatcher.pw_uid and supervisor.pw_gid != dispatcher.pw_gid)
    _trusted_parents()
    info = _DIRECTORY.lstat()
    _need(stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o2710
          and info.st_uid == supervisor.pw_uid and info.st_gid == dispatcher.pw_gid)


def _attached(sock, server, other):
    _need(authority._identity(sock, server)[0] == other.pid)
    other.check()


@contextmanager
def _listener():
    with wire.channel() as listener:
        listener.bind(str(_SOCKET))
        info = _SOCKET.lstat()
        try:
            _need(stat.S_ISSOCK(info.st_mode) and info.st_uid == os.geteuid()
                  and info.st_gid == pwd.getpwnam("writer-dispatch").pw_gid
                  and info.st_nlink == 1)
            _SOCKET.chmod(0o660)
            listener.listen(1)
            yield listener
        finally:
            _need(os.path.samestat(_SOCKET.lstat(), info))
            _SOCKET.unlink()


def supervise(dispatcher, pins, *, enroll, ready):
    """Supervisor only. Signal the launcher once, then close the listener before any input."""
    _need(type(enroll) is bool and type(pins) is registry.Pins)
    _parent(True, dispatcher)
    with _listener() as listener:
        _need(ready() is True)
        listener.settimeout(3)
        sock, _ = listener.accept()
    with sock:
        _attached(sock, True, dispatcher)
        authority.serve(sock, _SUPERVISOR, pins, enroll=enroll)
    # An acknowledged abort also returns normally from serve. It isn't a success.
    with registry._directory(SimpleNamespace(directory=_SUPERVISOR)) as fd:
        digest = registry._read(fd, "closed").decode("ascii")
        authority._verified_closed(fd, pins, digest)
    return digest


@contextmanager
def _client(supervisor, pins):
    _parent(False, supervisor)
    with wire.channel() as sock:
        sock.settimeout(3)
        sock.connect(str(_SOCKET))
        _attached(sock, False, supervisor)
        client = authority.Client(sock, _DISPATCH, pins)
        registry.INSTALLATION = client
        try:
            _need(registry.validate() is pins)
            yield
            _need(registry.INSTALLATION is client and registry.validate() is pins)
        finally:
            registry.INSTALLATION = None


def register(supervisor, pins, endpoint):
    """Dedicated dispatcher child. Exit after returning the signed record digest."""
    import host_registration
    _need(type(endpoint) is host_registration.Endpoint and host_registration.INSTALLATION is None)
    with _client(supervisor, pins):
        host_registration.INSTALLATION = endpoint
        try:
            result = host_registration.serve()
            _need(host_registration.INSTALLATION is endpoint)
        finally:
            host_registration.INSTALLATION = None
    return result


def bind(supervisor, pins, installed, project_number, subjects):
    """Fresh dispatcher bootstrap only. Exit on any failure, including connection teardown."""
    import host_google
    import host_registration
    _need(host_registration.INSTALLATION is None)
    with _client(supervisor, pins):
        result = host_google.bind_once(installed, project_number, subjects)
    return result


def _trusted_parents():
    for parent in _DIRECTORY.parents:
        info = parent.lstat()
        _need(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)
