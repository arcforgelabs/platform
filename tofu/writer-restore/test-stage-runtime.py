"""Isolated Linux fixture. Synthetic provider, inventory, operator and evidence."""
from contextlib import contextmanager
from importlib import import_module
import mmap
import os
from pathlib import Path
import resource
import select
import signal
import socket
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import fence_socket as wire
import stage_channels as channels
import stage_runtime as runtime
import stage_sessions
import stage_denial
import stage_parent
from stage_readback import Readback
from stage_vault import Vault
from stage_runtime import ipc, provider, stage_launch
from stage_ledger import require

fixture = import_module("test-stage-provider")


@unittest.skipUnless(os.getuid() == 0, "requires disposable Linux uid fixture")
class Runtime(unittest.TestCase):
    observe = fixture.Provider.observe
    serve = fixture.Provider.serve

    def request(self, api, method, path, body=None):
        result = fixture.Provider.request(self, api, method, path, body)
        if method == "POST":
            self.flags[0] += 1
        if method == "DELETE":
            self.flags[1] += 1
        return result

    def report(self, binding, phase, nonce):
        fields = dict(binding=binding, phase=phase, nonce=nonce, principal=self.principal,
                      end=self.local.window.end)
        if phase == "armed":
            return dict(fields, exclusive=True, external_cutoff=True, no_reissue=True)
        if phase == "created":
            return dict(fields, parent=self.parent, request_verified=True, exclusive=True)
        if phase == "drained":
            return dict(fields, drained=True, no_reissue=True)
        require(phase == "denied" and self.flags[1] == 1)
        return dict(fields, parent=self.parent, drained=True,
                    control_succeeded=True, no_reissue=True)

    def probe(self, session, nonce):
        if not self.flags[1]:
            self.flags[7] += 1
            return 404, "NoSuchKey"
        self.flags[4] += 1
        if self.mode == "denial" and self.flags[4] == 1:
            return 404, "NoSuchKey"
        return 403, "AccessDenied"

    def operator(self, attempt):
        sock = wire.channel()
        sock.settimeout(4)
        sock.connect(self.address)
        return sock

    def issue(self, attempt, current, credentials):
        while not self.flags[2]:
            time.sleep(0.005)
        if self.mode == "loss":
            return False
        require(current(attempt))
        with credentials(attempt) as grant:
            require(grant.attempt == attempt)
        self.flags[3] = 1
        return True

    def child(self, role, sock):
        signal.alarm(14)
        with open("/dev/null", "r+b") as sink:
            for n in range(3):
                os.dup2(sink.fileno(), n)
        stage_launch._isolate(sock.detach())
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        uid = self.ids[role]
        os.setgroups([])
        os.setgid(uid)
        os.setuid(uid)
        provider.INSTALLATION = None
        replies = iter([dict(accessKeyId=k*32, secretAccessKey=s*64, sessionToken=t*40)
                        for k, s, t in [("j", "k", "l"), ("m", "n", "o")]])
        def post(*args):
            if self.mode == "disconnect":
                self.flags[5] = 1
                while not self.flags[6]:
                    time.sleep(0.005)
            return next(replies)
        stage_sessions._post = post
        stage_denial._get = self.probe
        if role == "issuer":
            def prepare(path, parent, value, end):
                require(path == self.local.attempt.path and parent == self.parent and end == self.local.window.end)
                self.flags[8] += 1
                return str(self.flags[8]), {"x-writer-probe": str(self.flags[8])}, end - 2

            def get(method, path, headers, body):
                self.flags[9] += 1
                require(method == "GET" and path == self.local.attempt.path+"?"+str(self.flags[9])
                        and headers == {"x-writer-probe": str(self.flags[9])} and body is None)
                if self.flags[9] == 1:
                    require(self.flags[1] == 0 and self.flags[2] == 0)
                    return 404, None, None, b"<Error><Code>NoSuchKey</Code></Error>"
                require(self.flags[9] == 2 and self.flags[1] == 1)

                if self.mode == "parent":
                    return 403, None, None, b"<Error><Code>AccessDenied</Code></Error>"
                return 403, None, None, b"<Error><Code>InvalidAccessKeyId</Code></Error>"
            stage_parent._prepare = prepare
            stage_parent.delivery._request = get
        if self.mode == "disconnect" and role == "issuer":
            original = Vault.drain

            def drain(port, binding):
                result = original(port, binding)
                if not result:
                    self.flags[6] = 1
                return result
            Vault.drain = drain

        @contextmanager
        def install(assigned, pins, *, reporters=None):
            if role in ("watch", "broker"):
                require(set(reporters) == ({"staff", "linode", "planner"} if role == "watch" else {"staff"}))
                for name, peer in reporters.items():
                    require(peer.pid == self.report_pids[name])
                    peer.alive()
            else:
                require(reporters is None)
            require(assigned == role and type(pins) is ipc.Pins and getattr(pins, role).pid == os.getpid())
            window, attempt = pins.window, pins.attempt
            if role == "watch":
                with self.directory("reservation") as first, self.directory("cutoff") as second:
                    yield SimpleNamespace(reservation_dir=first, cutoff_dir=second,
                                          evidence=SimpleNamespace(read=self.report),
                                          bind_file=lambda monitor, cutoff: None, operator=self.operator)
                    # The real worker holds these directories and ports open
                    # through the supervisor questions. The broker must exit
                    # first, after retirement, without relying on ports.close().
                    require(select.select([pins.broker.pidfd], [], [], 3)[0])
            elif role == "broker":
                readback = Readback(window, attempt, self.local.mint, self.local.api)
                yield SimpleNamespace(mint=self.local.mint, api=self.local.api, readback=readback)
            elif role == "issuer":
                yield SimpleNamespace(serve_issuer=self.issue)
            else:
                yield None
        runtime.INSTALLATION = install
        os._exit(0 if runtime.run(role) else 1)

    @contextmanager
    def directory(self, name):
        fd = os.open(self.base/name, os.O_RDONLY | os.O_DIRECTORY)
        try:
            yield fd
        finally:
            os.close(fd)

    def group(self, mode):
        self.mode = mode
        quiet = provider._quiet
        fixture.Provider.setUp(self)
        provider._quiet = quiet
        self.flags = self.enterContext(mmap.mmap(-1, 16))
        self.ids = dict(zip(channels.ROLES, range(61001, 61005)))
        # The isolated broker cannot traverse the maintainer's checkout.
        # Give it only the same pinned source that Readback hashes in service.
        package = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        source = package / "mint-token"
        source.write_bytes(Path(self.local.mint.__file__).read_bytes())
        os.chown(package, 0, self.ids["broker"])
        os.chown(source, 0, self.ids["broker"])
        source.chmod(0o440)
        package.chmod(0o710)
        self.local.mint.__file__ = str(source)
        window, attempt = self.local.window, self.local.attempt
        object.__setattr__(window, "uid", self.ids["watch"])
        pin = window.check(attempt)
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(dir="/tmp")))
        for path in (self.base, self.base/"reservation", self.base/"cutoff"):
            path.mkdir(exist_ok=True, mode=0o700)
            os.chown(path, window.uid, window.uid)
        self.address = b"\0" + os.urandom(32)
        listener = self.enterContext(wire.channel())
        listener.bind(self.address)
        listener.listen(1)
        listener.settimeout(6)
        deadline = time.monotonic_ns() + 1190_000_000_000
        controls, parties = {}, {}
        planner = self.enterContext(subprocess.Popen(["/bin/sleep", "15"]))
        self.addCleanup(planner.terminate)
        peer = ipc.Party(planner.pid, 0, 0, os.pidfd_open(planner.pid))
        self.addCleanup(os.close, peer.pidfd)
        watchdog = self.enterContext(subprocess.Popen(["/bin/sleep", "15"]))
        self.addCleanup(watchdog.terminate)
        staff = self.enterContext(subprocess.Popen(["/bin/sleep", "15"]))
        self.addCleanup(staff.terminate)
        linode = self.enterContext(subprocess.Popen(["/bin/sleep", "15"], user=61005, group=61005, extra_groups=[]))
        self.addCleanup(linode.terminate)
        self.report_pids = dict(planner=planner.pid, staff=staff.pid, linode=linode.pid)
        rows = {}
        for key, pid in self.report_pids.items():
            fd = os.pidfd_open(pid)
            self.addCleanup(os.close, fd)
            uid = 61005 if key == "linode" else 0
            rows[key] = [*stage_launch._birth(ipc.Party(pid, uid, uid, fd)), uid, uid]
        guard = os.pidfd_open(watchdog.pid)
        self.addCleanup(os.close, guard)
        for role, uid in self.ids.items():
            parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            for sock in parent, child:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            pid = os.fork()
            if not pid:
                try:
                    self.child(role, child)
                finally:
                    os._exit(127)
            child.close()
            controls[role] = self.enterContext(parent)
            parties[role] = ipc.Party(pid, uid, uid, os.pidfd_open(pid))
            self.addCleanup(os.close, parties[role].pidfd)
            self.addCleanup(self.reap, pid)
            parent.settimeout(4)
            self.assertEqual(wire.receive(parent, (pid, uid, uid)), {"waiting": role})
        pins = ipc.Pins(**parties, window=window, attempt=attempt, deadline_ns=deadline)
        for role, sock in controls.items():
            packet = dict(window=vars(window), attempt=vars(attempt), role=role, deadline_ns=deadline)
            if role == "issuer":
                packet["planner"] = stage_launch._birth(peer)
            if role == "watch":
                packet["reporters"] = rows
            if role == "broker":
                packet["reporters"] = dict(staff=rows["staff"])
            wire.send(sock, packet)
        users = {"writer-stage-"+r: SimpleNamespace(pw_uid=u, pw_gid=u) for r, u in self.ids.items()}
        with patch.object(channels.pwd, "getpwnam", side_effect=users.__getitem__):
            self.assertTrue(channels.supervisor(controls, pins, guard))
        conn, _ = listener.accept()
        with conn:
            conn.settimeout(5)
            who = (pins.watch.pid, window.uid, window.uid)
            self.assertEqual(wire.peer(conn), who)
            wire.send(conn, dict(attempt=vars(attempt), pin=pin))
            self.assertEqual(wire.receive(conn, who), dict(armed=pin))
            if mode == "loss":
                os.kill(pins.owner.pid, signal.SIGKILL)
            self.flags[2] = 1
            if mode == "disconnect":
                # Disconnect during POST. Return its response only once the
                # actual vault has refused drain because issuance is busy.
                until = time.monotonic() + 4
                while not self.flags[5]:
                    self.assertLess(time.monotonic(), until)
                    time.sleep(0.005)
                conn.close()
            elif mode != "loss":
                until = time.monotonic() + 4
                while not self.flags[3]:
                    self.assertLess(time.monotonic(), until)
                    time.sleep(0.005)
                wire.send(conn, dict(close=pin))
                if mode == "normal":
                    self.assertEqual(wire.receive(conn, who), dict(closed=pin))
                else:
                    self.assertEqual(conn.recv(256), b"")
        statuses = {}
        for role, party in parties.items():
            self.assertTrue(select.select([party.pidfd], [], [], 8)[0], role)
            statuses[role] = os.waitstatus_to_exitcode(os.waitpid(party.pid, 0)[1])
        self.assertEqual(list(self.flags[:2]), [1, 1])
        if mode == "disconnect":
            self.assertEqual(list(self.flags[5:7]), [1, 1])
            self.assertFalse(self.flags[3])
            self.assertFalse((self.base/"cutoff"/"issued-1").exists())
        self.assertEqual(list(self.flags[8:10]), [2, 2])
        self.assertEqual((self.base/"reservation"/"closed").exists(), mode != "parent")
        if mode in ("normal", "denial"):
            self.assertEqual((self.flags[7], self.flags[4]), (2, 2))
        if mode == "normal":
            self.assertEqual(set(statuses.values()), {0}, statuses)
            self.assertTrue((self.base/"cutoff"/"retired").exists())
        else:
            self.assertNotEqual(statuses["owner"], 0)
            self.assertNotEqual(statuses["watch"], 0)
            self.assertFalse((self.base/"cutoff"/"retired").exists())

    @staticmethod
    def reap(pid):
        try:
            if not os.waitpid(pid, os.WNOHANG)[0]:
                os.kill(pid, signal.SIGKILL)
                os.waitpid(pid, 0)
        except ChildProcessError:
            pass

    def test_positive(self):
        self.group("normal")

    def test_parent_denial_missing(self):
        self.group("parent")

    def test_missing_denial(self):
        self.group("denial")

    def test_owner_loss(self):
        self.group("loss")

    def test_operator_disconnect_during_issuance(self):
        self.group("disconnect")


if __name__ == "__main__":
    unittest.main()
