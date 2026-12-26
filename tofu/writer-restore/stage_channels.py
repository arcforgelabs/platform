"""Single-use local staging channels. No provider, persistence or service entry point."""
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import pwd
import re
import select
import socket
import time

from fence_socket import channel, encode, peer, receive, send
from stage_ipc import Party, Pins, Window
from stage_ledger import require
from stage_provider import _quiet

ROLES = ("owner", "watch", "broker", "issuer")
ROUTES = {
    "owner_broker": ("owner", "broker"),
    "owner_ledger": ("owner", "watch"),
    "owner_observer": ("owner", "watch"),
    "watch_broker": ("watch", "broker"),
    "broker_ledger": ("broker", "watch"),
    "broker_issuer": ("broker", "issuer"),
    "issuer_ledger": ("issuer", "watch"),
    "watch_expiry": ("watch", "owner"),
    "issuer_cutoff": ("issuer", "watch"),
    "owner_cutoff": ("owner", "watch"),
    "watch_probes": ("watch", "issuer"),
    "watch_readback": ("watch", "broker"),
    "watch_parent": ("watch", "issuer"),
}


def _check(sock):
    require(type(sock) is socket.socket and not sock.get_inheritable()
            and sock.family == socket.AF_UNIX and sock.type == socket.SOCK_SEQPACKET
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1)


def launcher(control):
    """Validate the inherited control before receiving the launcher's first packet."""
    _quiet()
    _check(control)
    who = peer(control)
    require(control.fileno() == 3 and who == (os.getppid(), 0, 0) and who[0] > 1)
    return who


def _limit(sock, window, end):
    left = min((end - time.monotonic_ns()) / 1e9, window.end - time.time())
    require(left > 0)
    sock.settimeout(left)


def _binding(window, attempt, deadline_ns):
    require(type(window) is Window and 1170 <= window.end - window.start <= 1200
            and type(deadline_ns) is int and 0 < deadline_ns - time.monotonic_ns() <= 1200_000_000_000)
    return dict(pin=window.check(attempt), end=deadline_ns)


def _ids(party):
    return party.pid, party.uid, party.gid


def _live(pins):
    parties = [getattr(pins, role) for role in ROLES]
    require(len({p.pid for p in parties}) == len({p.uid for p in parties}) == 4
            and pins.watch.uid == pins.window.uid)
    for p in parties:
        require(type(p) is Party and p.pid > 1 and all(type(v) is int and v > 0 for v in vars(p).values()))
        p.alive()


def _watchdog(fd, pins):
    require(type(fd) is int and fd > 2 and not os.get_inheritable(fd)
            and os.readlink(f"/proc/self/fd/{fd}") == "anon_inode:[pidfd]")
    match = re.search(r"^Pid:\s*(\d+)$", Path(f"/proc/self/fdinfo/{fd}").read_text(), re.M)
    require(match and int(match[1]) > 1 and int(match[1]) != os.getpid()
            and all(int(match[1]) != getattr(pins, role).pid for role in ROLES)
            and not select.select([fd], [], [], 0)[0])


def _ready(sock, pins, end, watchdog_fd, writing):
    sock.setblocking(False)
    left = min((end - time.monotonic_ns()) / 1e9, pins.window.end - time.time())
    require(left > 0)
    readers = [watchdog_fd] if writing else [watchdog_fd, sock]
    readable, writable, _ = select.select(readers, [sock] if writing else [], [], left)
    require(watchdog_fd not in readable and sock in (writable if writing else readable)
            and time.monotonic_ns() < end and time.time() < pins.window.end)
    _watchdog(watchdog_fd, pins)


def supervisor(controls, pins, watchdog_fd):
    """Own and consume four control sockets. Caller retains all supervisor pidfds."""
    with ExitStack() as stack:
        for sock in controls.values():
            stack.enter_context(sock)
        require(os.getresuid() == os.getresgid() == (0, 0, 0)
                and type(pins) is Pins and set(controls) == set(ROLES))
        binding = _binding(pins.window, pins.attempt, pins.deadline_ns)
        end = min(pins.deadline_ns, time.monotonic_ns() + 30_000_000_000)
        _watchdog(watchdog_fd, pins)
        _live(pins)
        identities = {}
        for role, sock in controls.items():
            _check(sock)
            require(peer(sock) == (os.getpid(), 0, 0))
            user = pwd.getpwnam("writer-stage-" + role)
            who = _ids(getattr(pins, role))
            require(who[1:] == (user.pw_uid, user.pw_gid))
            identities[role] = who
        setup = dict(binding, identities=identities, salt=os.urandom(32).hex())
        for phase in ("identity", "listening", "connected", "verified"):
            for role, sock in controls.items():
                _ready(sock, pins, end, watchdog_fd, False)
                row = receive(sock, identities[role])
                require(encode(row) == encode(dict(binding, role=role, phase=phase)))
            _live(pins)
            # Release the only initiating worker after every other verified send.
            for role in ("watch", "broker", "issuer", "owner"):
                sock = controls[role]
                row = dict(setup if phase == "identity" else binding, role=role, phase=phase)
                if phase == "verified":
                    _live(pins)
                _ready(sock, pins, end, watchdog_fd, True)
                send(sock, row)
        _watchdog(watchdog_fd, pins)
    return True


@dataclass
class Channels:
    pins: Pins
    sockets: dict
    _resources: ExitStack
    reporters: dict | None = None

    def close(self):
        self._resources.close()


def worker(role, control, window, attempt, deadline_ns):
    """Consume private fd 3. Return only this worker's endpoints and local pins."""
    with control, ExitStack() as resources, ExitStack() as listeners:
        root = launcher(control)
        require(role in ROLES and not os.getgroups())
        binding = _binding(window, attempt, deadline_ns)
        end = min(deadline_ns, time.monotonic_ns() + 30_000_000_000)

        def barrier(phase):
            row = dict(binding, role=role, phase=phase)
            _limit(control, window, end)
            send(control, row)
            _limit(control, window, end)
            reply = receive(control, root)
            details = {}
            if phase == "identity":
                details = {k: reply.pop(k) for k in ("identities", "salt")}
            require(encode(reply) == encode(row) and launcher(control) == root)
            return details

        setup = barrier("identity")
        ids = setup["identities"]
        require(set(ids) == set(ROLES) and re.fullmatch("[0-9a-f]{64}", setup["salt"]))
        parties = {}
        for key, (pid, uid, gid) in ids.items():
            fd = os.pidfd_open(pid)
            resources.callback(os.close, fd)
            parties[key] = Party(pid, uid, gid, fd)
        pins = Pins(**parties, window=window, attempt=attempt, deadline_ns=deadline_ns)
        _live(pins)
        me = parties[role]
        require(me.pid == os.getpid() and os.getresuid() == (me.uid,)*3 and os.getresgid() == (me.gid,)*3)

        # Abstract addresses vanish with the listeners. The name is not a credential.
        addresses = {key: b"\0" + bytes.fromhex(setup["salt"]) + key.encode() for key in ROUTES}
        inputs, sockets = {}, {}
        for key, (_, server) in ROUTES.items():
            if server == role:
                sock = listeners.enter_context(channel())
                sock.bind(addresses[key])
                sock.listen(1)
                inputs[key] = sock
        barrier("listening")
        for key, (client, server) in ROUTES.items():
            if client == role:
                sock = resources.enter_context(channel())
                _limit(sock, window, end)
                sock.connect(addresses[key])
                require(peer(sock) == _ids(parties[server]))
                sockets[key] = sock
        barrier("connected")
        for key, listener in inputs.items():
            _limit(listener, window, end)
            sock, _ = listener.accept()
            resources.enter_context(sock)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            require(peer(sock) == _ids(parties[ROUTES[key][0]]))
            sockets[key] = sock
        listeners.close()
        # Authenticate both packet directions and reject swapped same-identity routes.
        for key, sock in sockets.items():
            _check(sock)
            _limit(sock, window, end)
            send(sock, dict(binding, route=key, role=role))
        for key, sock in sockets.items():
            client, server = ROUTES[key]
            other = server if client == role else client
            _limit(sock, window, end)
            row = receive(sock, _ids(parties[other]))
            require(encode(row) == encode(dict(binding, route=key, role=other)))
        _live(pins)
        barrier("verified")
        _live(pins)
        return Channels(pins, sockets, resources.pop_all())
