"""Disposable local fork test. No account creation, service, network or provider."""
from contextlib import ExitStack
import os
import select
import signal
import socket
import subprocess
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import stage_channels as sc
from stage_custody import owner
import stage_ipc as ipc


def child(role, controls, gate, ready, window, attempt, deadline, identities):
    signal.alarm(10)
    os.close(gate[1])
    os.close(ready[0])
    for label, (left, right) in controls.items():
        left.close()
        if label != role:
            right.close()
    control = controls[role][1]
    os.dup2(control.fileno(), 3, inheritable=False)
    control.close()
    with open("/dev/null", "wb") as sink:
        os.dup2(sink.fileno(), 2)
    uid = identities["writer-stage-" + role].pw_uid
    os.setgroups([])
    os.setgid(uid)
    os.setuid(uid)
    ports = sc.worker(role, socket.socket(fileno=3), window, attempt, deadline)
    try:
        routes = dict(owner_broker=ipc._OWNER_BROKER, owner_ledger=ipc._OWNER_LEDGER,
                      owner_observer=ipc._OBSERVER, watch_broker=ipc._WATCH_BROKER,
                      broker_ledger=ipc._BROKER_LEDGER, broker_issuer=ipc._SEAL,
                      issuer_ledger=ipc._ISSUER_LEDGER, watch_expiry=ipc._EXPIRY,
                      issuer_cutoff=ipc._ISSUER_CUTOFF, owner_cutoff=ipc._OWNER_CUTOFF,
                      watch_probes=ipc._WATCH_PROBES, watch_readback=ipc._WATCH_READBACK,
                      watch_parent=ipc._WATCH_PARENT)
        assert set(ports.sockets) == {name for name, route in routes.items() if role in route[:2]}
        for name, sock in ports.sockets.items():
            route = routes[name]
            ipc._Wire(sock, ports.pins, route, role == route[1])
            sc.send(sock, {"ready": name})
        for name, sock in ports.sockets.items():
            assert sc.receive(sock, sc.peer(sock)) == {"ready": name}
        os.write(ready[1], b"+")
        assert os.read(gate[0], 1) == b""
    finally:
        ports.close()


@unittest.skipUnless(os.getuid() == 0, "needs isolated Linux fixture with setuid")
class Setup(unittest.TestCase):
    def test_readback_shape(self):
        client, server, kind, methods = ipc._WATCH_READBACK
        self.assertEqual((client, server, kind), ("watch", "broker", ipc.Readback))
        (method, shape), = methods
        self.assertIs(method, ipc.Readback.matches)
        for phase, parent in (("before", None), ("active", "a"*32), ("removed", "b"*32)):
            ipc._check(shape, ["c"*64, phase, parent], "d"*64, 0)
        for phase, parent in (("before", "a"*32), ("removed", None), ("active", "invalid"),
                              ("GET", None), ("active", None)):
            with self.assertRaises(RuntimeError):
                ipc._check(shape, ["c"*64, phase, parent], "d"*64, 0)
        with self.assertRaises(RuntimeError):
            ipc._result(method, {"unexpected": True})

    def run_group(self, swap=False, loss=None):
        now = int(time.time())
        window = ipc.Window("a"*40, "b"*64, 61002, now-1, now+1199)
        d = owner.delivery
        attempt = owner.Attempt(window.source, window.digest, d.HOST, d.PREFIX+window.digest+".json", "c"*64)
        deadline = time.monotonic_ns() + 8_000_000_000
        identities = {"writer-stage-" + role: SimpleNamespace(pw_uid=i, pw_gid=i)
                      for i, role in enumerate(sc.ROLES, 61001)}
        with ExitStack() as resources:
            controls = {}
            for role in sc.ROLES:
                pair = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
                for sock in pair:
                    resources.enter_context(sock)
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
                controls[role] = pair
            gate = os.pipe()
            ready = os.pipe()
            parties = {}
            for role in sc.ROLES:
                pid = os.fork()
                if pid == 0:
                    try:
                        child(role, controls, gate, ready, window, attempt, deadline, identities)
                    except BaseException:
                        os._exit(1)
                    os._exit(0)
                uid = identities["writer-stage-" + role].pw_uid
                fd = os.pidfd_open(pid)
                resources.callback(os.close, fd)
                parties[role] = ipc.Party(pid, uid, uid, fd)
            os.close(gate[0])
            os.close(ready[1])
            for _, right in controls.values():
                right.close()
            parents = {key: pair[0] for key, pair in controls.items()}
            pins = ipc.Pins(**parties, window=window, attempt=attempt, deadline_ns=deadline)
            if swap:
                parents["owner"], parents["issuer"] = parents["issuer"], parents["owner"]
            watchdog = resources.enter_context(subprocess.Popen(["/bin/sleep", "12"]))
            resources.callback(watchdog.terminate)
            guard = os.pidfd_open(watchdog.pid)
            resources.callback(os.close, guard)
            released = []
            original_send = sc.send

            def stop_guard():
                watchdog.terminate()
                watchdog.wait(timeout=2)

            def observe(sock, row):
                self.assertFalse(sock.getblocking())
                original_send(sock, row)
                if row["phase"] == "verified":
                    released.append(row["role"])
                    if loss == "before_owner" and row["role"] == "issuer":
                        stop_guard()

            try:
                with patch.object(sc.pwd, "getpwnam", side_effect=identities.__getitem__), patch.object(sc, "send", observe):
                    if swap:
                        with self.assertRaises(PermissionError):
                            sc.supervisor(parents, pins, guard)
                    elif loss:
                        if loss == "startup":
                            stop_guard()
                        with self.assertRaises(RuntimeError):
                            sc.supervisor(parents, pins, guard)
                        self.assertEqual(released, [] if loss == "startup" else ["watch", "broker", "issuer"])
                    else:
                        self.assertIs(sc.supervisor(parents, pins, guard), True)
                        self.assertEqual(released, ["watch", "broker", "issuer", "owner"])
                        for _ in parties:
                            self.assertTrue(select.select([ready[0]], [], [], 5)[0])
                            self.assertEqual(os.read(ready[0], 1), b"+")
            finally:
                os.close(ready[0])
                os.close(gate[1])
                statuses = [os.waitstatus_to_exitcode(os.waitpid(p.pid, 0)[1]) for p in parties.values()]
            if loss == "before_owner":
                # Issuer has no direct owner dependency and may already be done.
                self.assertEqual(statuses[:3], [1, 1, 1])
                self.assertIn(statuses[3], (0, 1))
            else:
                self.assertEqual(statuses, [int(swap or loss is not None)]*4)

    def test_dead_watchdog(self):
        self.run_group(loss="startup")

    def test_watchdog_lost_before_owner(self):
        self.run_group(loss="before_owner")

    def test_real_routes(self):
        self.run_group(False)

    def test_swapped_workers(self):
        self.run_group(True)


if __name__ == "__main__":
    unittest.main()
