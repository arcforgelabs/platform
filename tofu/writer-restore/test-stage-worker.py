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

    def test_broker_exact_once(self):
        party = worker.Party(381, 0, 0, 11)
        self.enterContext(patch.object(worker.state, "INSTALLATION", None))
        pair = (object(), object())
        lease = self.enterContext(patch.object(worker.state, "lease", return_value=nullcontext(pair)))
        serve = Mock(return_value=nullcontext())
        local = worker.Broker("a"*32, "b"*32, Mock(), party, Mock(), Mock(), Mock(), Mock(),
                              Mock(), serve)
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
                install("broker", self.pins) as result:
            self.assertIs(result.api, client)
            self.assertIs(result.mint, local.mint)
            self.assertEqual(set(vars(result)), {"api", "mint", "readback"})
            readback.assert_called_once_with(self.pins.window, self.pins.attempt, local.mint, client)
        lease.assert_called_once_with(self.pins, local.mint, client)
        serve.assert_called_once_with(self.pins, pair)
        channel.assert_called_once_with(self.pins, party)
        self.opening.assert_called_once_with(self.pins)

    def test_watch_results_only(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            fds = []
            try:
                for path in (a, b):
                    fds.append(os.open(path, os.O_RDONLY | os.O_DIRECTORY))
                first = fds[0]
                local = worker.Watcher("a"*32, "b"*32, first, fds[1], Mock(), Mock())
                install = self.install("watch", local)
                with install("watch", self.pins) as result:
                    self.assertFalse(hasattr(result, "inventory"))
                    self.assertEqual(vars(result.evidence), {"read": local.read})
                with self.assertRaises(RuntimeError):
                    worker._watcher(worker.Watcher("a"*32, "b"*32, first, first, Mock(), Mock()))
            finally:
                for fd in fds:
                    os.close(fd)


if __name__ == "__main__":
    unittest.main()
