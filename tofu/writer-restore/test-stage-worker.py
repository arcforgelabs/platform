"""Offline worker bindings. Never invoke a real Staff or provider endpoint."""
from contextlib import contextmanager, nullcontext
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import stage_worker as worker
from stage_worker import provider, runtime, staff


class Wiring(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(runtime, "INSTALLATION", None))
        self.enterContext(patch.object(staff, "INSTALLATION", None))
        self.enterContext(patch.multiple(provider, PRINCIPAL=None, GROUP=None, INSTALLATION=None))
        self.enterContext(patch.object(worker, "_identity", return_value="d"*64))
        self.enterContext(patch.object(worker.witness, "_connected"))
        self.pins = Mock()
        self.current = Mock(return_value=True)

    def install(self, role, local):
        opening = Mock(return_value=nullcontext(local))
        worker.bind(role, worker.Installation(role, self.current, opening))
        self.opening = opening
        return runtime.INSTALLATION

    def test_wrong_role_consumes_attempt(self):
        with self.assertRaises(RuntimeError):
            worker.bind("owner", None)
        install = self.install("owner", worker.Owner("a"*32))
        for role in ("watch", "owner"):
            with self.assertRaises(RuntimeError), install(role, self.pins):
                self.fail("unexpected admission")
        self.opening.assert_not_called()

    def test_lost_before_open(self):
        install = self.install("issuer", worker.Issuer(Mock()))
        self.current.return_value = 1
        with self.assertRaises(RuntimeError), install("issuer", self.pins):
            self.fail("not current")
        self.opening.assert_not_called()

    def test_owner_rejects_other_binding(self):
        install = self.install("owner", worker.Issuer(Mock()))
        with self.assertRaises(RuntimeError), install("owner", self.pins):
            self.fail("wrong binding")

    @contextmanager
    def reports(self, pins):
        self.reporter = object.__new__(worker.witness.Reporter)
        self.reporter.watch = pins.watch
        self.reporter.pin = pins.window.check(pins.attempt)
        self.reporter.sock = Mock()
        self.reporter.lost = False
        try:
            yield self.reporter
        finally:
            self.reports_closed = True

    def test_broker_aborted_lease(self):
        party = worker.Party(381, 0, 0, 11)
        self.enterContext(patch.object(worker.state, "INSTALLATION", None))
        local = worker.Broker("a"*32, "b"*32, Mock(), Mock(), Mock(), Mock(), Mock(),
                              Mock(), Mock(), self.reports)
        install = self.install("broker", local)

        @contextmanager
        def account(pins):
            with staff.INSTALLATION.staff_channel(pins):
                yield object()

        @contextmanager
        def lease(*args):
            try:
                yield (object(), object())
            finally:
                self.assertIs(worker.state.INSTALLATION.reporter, self.reporter)
                self.assertFalse(getattr(self, "reports_closed", False))

        local.serve_state.side_effect = InterruptedError()
        with patch.object(worker.Party, "alive"), patch.object(worker.handoff, "connect",
                return_value=nullcontext(object())), patch.object(staff, "account", account), patch.object(
                worker.state, "lease", lease), self.assertRaises(InterruptedError), install("broker", self.pins, reporters=dict(staff=party)):
            self.fail("aborted lease")
        self.assertTrue(self.reports_closed)
        self.assertIsNone(worker.state.INSTALLATION)

    def test_broker_exact_once(self):
        party = worker.Party(381, 0, 0, 11)
        self.enterContext(patch.object(worker.state, "INSTALLATION", None))
        pair = (object(), object())
        lease = self.enterContext(patch.object(worker.state, "lease", return_value=nullcontext(pair)))
        serve = Mock(return_value=nullcontext())
        local = worker.Broker("a"*32, "b"*32, Mock(), Mock(), Mock(), Mock(), Mock(),
                              Mock(), serve, self.reports)
        install = self.install("broker", local)
        client = object()
        channel = Mock(return_value=nullcontext(object()))

        @contextmanager
        def account(pins):
            self.assertIs(pins, self.pins)
            connect = staff.INSTALLATION.staff_channel
            with connect(pins):
                with self.assertRaises(RuntimeError), connect(pins):
                    self.fail("second connection")
                yield client

        with patch.object(worker.Party, "alive"), patch.object(worker.handoff, "connect", channel), \
                patch.object(staff, "account", account), patch.object(worker, "Readback") as readback, \
                install("broker", self.pins, reporters=dict(staff=party)) as result:
            installed = worker.state.INSTALLATION
            self.assertIs(type(installed), worker.witness.StateGate)
            self.assertIs(installed.gate, local.state_gate)
            self.assertIs(installed.reporter, self.reporter)
            self.assertIs(result.api, client)
            self.assertIs(result.mint, local.mint)
            self.assertEqual(set(vars(result)), {"api", "mint", "readback"})
            readback.assert_called_once_with(self.pins.window, self.pins.attempt, local.mint, client)
        self.assertIsNone(worker.state.INSTALLATION)
        self.assertTrue(self.reports_closed)
        lease.assert_called_once_with(self.pins, local.mint, client)
        serve.assert_called_once_with(self.pins, pair)
        channel.assert_called_once_with(self.pins, party)
        self.opening.assert_called_once_with(self.pins)

    def test_watch_results_only(self):
        evidence = Mock()
        collect = self.enterContext(patch.object(worker.reports, "collect", return_value=nullcontext(evidence)))
        c = self.enterContext(tempfile.TemporaryDirectory())
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            fds = []
            try:
                for path in (a, b, c):
                    fds.append(os.open(path, os.O_RDONLY | os.O_DIRECTORY))
                first = fds[0]
                local = worker.Watcher("a"*32, "b"*32, first, fds[1], Mock(), Mock(), fds[2])
                install = self.install("watch", local)
                peers = dict(staff=Mock(), linode=Mock(), planner=Mock())
                with install("watch", self.pins, reporters=peers) as result:
                    collect.assert_called_once_with(self.pins, fds[2], **peers)
                    self.assertIs(result.bind_file, evidence.bind_file)
                    self.assertFalse(hasattr(result, "inventory"))
                    self.assertEqual(vars(result.evidence), {"read": local.read})
                with self.assertRaises(RuntimeError):
                    worker._watcher(worker.Watcher("a"*32, "b"*32, first, first, Mock(), Mock(), fds[2]))
            finally:
                for fd in fds:
                    os.close(fd)


if __name__ == "__main__":
    unittest.main()
