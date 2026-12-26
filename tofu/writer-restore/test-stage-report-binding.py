"""Local checks with synthetic identities. No account or provider access."""
from contextlib import contextmanager, nullcontext
from types import SimpleNamespace
import unittest
import os
import tempfile
from threading import Lock
from stage_ledger import Cutoff
from unittest.mock import Mock, patch
import stage_planner_ports as p


class Binding(unittest.TestCase):
    def setUp(self):
        self.closed = False
        self.raw = Mock()
        self.client = Mock(finished=True, state="spent")
        self.pins = Mock()
        self.report = object.__new__(p.witness.Reporter)
        self.report.watch = self.pins.watch
        self.report.sock = Mock()
        self.report.lost = False
        self.report.pin = self.pins.window.check(self.pins.attempt)
        self.enterContext(patch.object(p.witness, "_connected"))
        self.report.tell = Mock(return_value=False)
        self.enterContext(patch.object(p, "_check"))
        self.enterContext(patch.object(p, "Client", return_value=self.client))

    @contextmanager
    def reports(self, pins):
        self.assertIs(pins, self.pins)
        try:
            yield self.report
        finally:
            self.closed = True

    def start(self, **change):
        roles = dict(pricing=Mock(), approval=Mock(), retirement=Mock(), execution=Mock(), custody=Mock())
        roles.update(change)
        pricing, approval = roles.pop("pricing"), roles.pop("approval")
        ports = p.Ports(link_pins=Mock(), endpoint=Mock(), fence=self.raw, issuer=None, **roles)
        session = p.bind("a"*64, lambda *args: nullcontext(ports), pricing=pricing,
                         approval=approval, reports=self.reports)
        self.assertIs(session.pricing, pricing)
        self.assertIs(session.approval, approval)
        return session.execution(self.pins, Mock(), None)

    def test_report_loss(self):
        self.raw.absent.return_value = True
        with self.start() as bound:
            self.assertIs(bound.issuer, self.client)
            self.assertIs(bound.fence.fence, self.raw)
            self.assertIs(bound.fence.absent(SimpleNamespace(digest="d"*64)), True)
            self.report.tell.assert_called_once_with("file", "absent", "d"*64)
        self.assertTrue(self.closed)
        self.client._close.assert_called_once()

    def test_aliases_and_missing_roles(self):
        for key in ("pricing", "approval", "retirement", "execution", "custody"):
            for value in (self.raw, None):
                self.closed = False
                self.client.reset_mock()
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError), self.start(**{key:value}):
                    self.fail("unsafe binding")
                self.assertTrue(self.closed)
                self.client._close.assert_called_once()

    def test_issuer_alias(self):
        self.raw = self.client
        with self.assertRaises(RuntimeError), self.start():
            self.fail("issuer shared")
        self.assertTrue(self.closed)
        self.client._close.assert_called_once()

    def test_wrong_watcher(self):
        self.report.watch = Mock()
        with self.assertRaises(RuntimeError), self.start():
            self.fail("wrong watcher")
        self.assertTrue(self.closed)
        self.client._close.assert_called_once()

    def test_stale_or_lost(self):
        for name, value in (("pin", "0"*64), ("lost", True)):
            with patch.object(self.report, name, value), self.assertRaises(RuntimeError), self.start():
                self.fail("reporter unavailable")

    def test_incomplete_fence(self):
        for name in ("reserve", "exclusive", "boot_verified", "absent"):
            for value in (None, False):
                with self.subTest(name=name), patch.object(self.raw, name, value), self.assertRaises(RuntimeError), self.start():
                    self.fail("invalid raw fence")

    def test_gate_contract_before_provider_access(self):
        import stage_state_lease as state
        methods = ("current", "arm_once", "claim_post", "received", "owned",
                   "claim_delivery", "drained", "claim_delete", "denied")
        with patch.object(state.provider, "_request") as request:
            for method in methods:
                for missing in (True, False):
                    gate = Mock(spec=methods)
                    if missing:
                        delattr(gate, method)
                    else:
                        setattr(gate, method, 1)
                    with self.subTest(method=method, missing=missing), self.assertRaises(RuntimeError):
                        p.witness.StateGate(gate, self.report, Mock(), Mock())
                    request.assert_not_called()

    def test_nested_wrappers(self):
        gate = p.witness.StateGate(Mock(), self.report, Mock(), Mock())
        with self.assertRaises(RuntimeError):
            p.witness.StateGate(gate, self.report, Mock(), Mock())
        with self.start() as ports:
            nested = ports.fence
        self.raw = nested
        with self.assertRaises(RuntimeError), self.start():
            self.fail("wrapped twice")

    def test_swallowed_failure_is_fatal(self):
        @contextmanager
        def swallow(pins):
            try:
                yield self.report
            except InterruptedError:
                pass
        with self.assertRaises(RuntimeError), p.witness.reporting(swallow, self.pins):
            raise InterruptedError("retirement failed")

    def test_cutoff_evidence_must_match(self):
        witness = object.__new__(p.witness.Witness)
        ledger = Mock(lock=Lock(), records={"closed": b"1", "deleted": b"1"})
        witness.monitor = SimpleNamespace(ledger=ledger, confirmed=(ledger.binding, ledger.parent))
        cutoff = witness.cutoff = object.__new__(Cutoff)
        cutoff.parent = ledger.parent = "e"*32
        witness.monitor.confirmed = (ledger.binding, ledger.parent)
        cutoff.pin = witness.pin = "a"*64
        cutoff.lock = Lock()
        cutoff.closed = cutoff.certified = True
        for fault in ("truncate", "remove", "extra"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as folder:
                cutoff.directory = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
                try:
                    cutoff.records = {}
                    for event in ("intent", "armed", "begin-0", "issued-1", "begin-2",
                                  "issued-3", "closing", "cutoff", "retired"):
                        cutoff._record(event)
                    self.assertTrue(all(witness._ledgers()[0].values()))
                    if fault == "truncate":
                        os.truncate(os.path.join(folder, "retired"), 0)
                    elif fault == "remove":
                        os.unlink("cutoff", dir_fd=cutoff.directory)
                    else:
                        os.close(os.open("extra", os.O_CREAT | os.O_WRONLY, 0o600, dir_fd=cutoff.directory))
                    with self.assertRaises(RuntimeError):
                        witness._ledgers()
                finally:
                    os.close(cutoff.directory)

    def test_abort(self):
        with self.assertRaises(InterruptedError), self.start():
            raise InterruptedError()
        self.assertTrue(self.closed)
        self.client._close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
