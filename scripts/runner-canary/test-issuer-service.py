"""Offline isolated issuer proof. Synthetic signatures, local journal and fake SQL."""
from dataclasses import asdict, replace
from importlib import import_module
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import issuer_release as issuer
import issuer_service as service
from install_service import record
from supervised_install import canonical, digest


class IssuerProtocol(unittest.TestCase):
    def test_real_decoder_pending_list(self):
        http = import_module("test-github-evidence").Reader()
        self.addCleanup(http.doCleanups)
        http.setUp()
        fixture = import_module("test-issuer-release").Issuer()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.begin("create")
        run = fixture.args[0].run
        path = f"actions/runs/{run}/pending_deployments"
        config = service.Installation("", b"", b"", None, lambda: http.token, None, None)
        order = service.Order(fixture.approval, {}, {}, b"", {})
        with patch.object(service, "INSTALLATION", config):
            get = service._repository(config, order)
            http.response.read.return_value = b"[]"
            self.assertEqual(get(path), [])
            http.response.read.return_value = b"{}"
            with self.assertRaises(RuntimeError):
                get(path)


class Boundary(unittest.TestCase):
    def setUp(self):
        self.case = import_module("test-issuer-release").Issuer()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.enterContext(patch.multiple(issuer, READ=None, GET=None))
        self.http = self.enterContext(patch.object(service.github_evidence, "_read",
            side_effect=lambda token, path: self.case.fixture.api.get(path)))
        self.keys = [Ed25519PrivateKey.generate() for _ in range(2)]

    def begin(self, operation):
        case = self.case
        case.begin(operation)
        _, installed, receipt, proof = case.args
        if operation == "remove":
            case.inputs.update(created={}, state={}, journal=case.fixture.journal, saved=b"saved",
                               plan={}, inspect_saved=lambda _: {}, expires=receipt["end"])
            case.inputs["observed"]["run"] = str(case.args[0].run - 1)
        order = service.Order(case.approval, installed, receipt, proof, case.inputs)
        self.stamp = digest(asdict(case.approval))

        def signed(lane, domain, **fields):
            def fetch(nonce):
                raw = canonical(dict(challenge=nonce, approval=self.stamp, **fields))
                return raw, self.keys[lane].sign(domain + raw)
            return fetch

        owner = signed(0, service._OWNER, original_dispatch=True, reviewed=True, staff_verified=True)
        observer = signed(1, service._OBSERVER, current=True, inspected=True, cleanup_ready=True,
                          paused=False, unresolved=False)
        self.config = service.Installation(digest(installed), *(k.public_key().public_bytes_raw() for k in self.keys),
                                           lambda: order, lambda: "synthetic.issuer", owner, observer)

    def retain(self, receipt):
        for prefix in ("reserved-", "watching-", "staged-", "retired-"):
            record(self.case.fixture.journal, prefix + receipt["run"], receipt)

    def test_one_journal_both_operations(self):
        for op in ("create", "remove"):
            self.begin(op)
            with patch.object(service, "INSTALLATION", self.config):
                self.assertEqual(service._issue(), self.case.approval.admission_sha256)
                self.assertIsNone(issuer.READ)
                self.assertIsNone(issuer.GET)
                if op == "create":
                    self.retain(self.case.args[2])
                with self.assertRaises(FileExistsError):
                    service._issue()
        self.case.create.assert_called_once()
        self.case.remove.assert_called_once()

    def test_different_retained_receipt(self):
        self.begin("create")
        with patch.object(service, "INSTALLATION", self.config):
            service._issue()
        # Even four matching receipts cannot substitute another issuer admission.
        self.retain(self.case.args[2] | dict(approval="a"*64))
        self.begin("remove")
        with patch.object(service, "INSTALLATION", self.config), self.assertRaises(RuntimeError):
            service._issue()
        self.case.remove.assert_not_called()
        self.assertFalse((self.case.private / "operation-remove").exists())

    def test_unresolved_retirement(self):
        self.begin("create")
        with patch.object(service, "INSTALLATION", self.config):
            service._issue()
        receipt = self.case.args[2]
        self.retain(receipt)
        self.begin("remove")
        for flag in ("uncertain-", "reconcile-"):
            path = self.case.fixture.journal / (flag + receipt["run"])
            path.touch()
            with patch.object(service, "INSTALLATION", self.config), self.assertRaises(RuntimeError):
                service._issue()
            path.unlink()
        self.case.remove.assert_not_called()

    def test_issuer_only_pending(self):
        self.begin("create")
        run = self.case.args[0].run
        path = f"actions/runs/{run}/pending_deployments"
        with patch.object(service, "INSTALLATION", self.config):
            get = service._repository(self.config, self.config.load())
            with self.assertRaises(RuntimeError):
                get(f"actions/runs/{run+1}/pending_deployments")
            with self.assertRaises(RuntimeError):
                service.github_evidence.reader("worker")(path)
            self.http.assert_not_called()
            self.assertEqual(get(path), self.case.fixture.api.get(path))
            self.http.assert_called_once_with("synthetic.issuer", path)

    def test_disabled_replay_and_disconnected(self):
        self.begin("create")
        stale = self.config.observer("0"*64)
        for config in (None, replace(self.config, observer=lambda nonce: stale),
                       replace(self.config, observer_key=self.config.owner_key)):
            with patch.object(service, "INSTALLATION", config), self.assertRaises(RuntimeError):
                service._issue()
            self.assertIsNone(issuer.READ)
            self.assertIsNone(issuer.GET)
        self.case.create.assert_not_called()

    def test_no_prior_confirmation(self):
        self.begin("remove")
        with patch.object(service, "INSTALLATION", self.config), self.assertRaises(FileNotFoundError):
            service._issue()
        self.case.remove.assert_not_called()

    def test_loss_after_reservation(self):
        self.begin("create")

        def observer(nonce):
            if (self.case.private / "operation-create").exists():
                raise ConnectionError()
            return self.config.observer(nonce)

        with patch.object(service, "INSTALLATION", replace(self.config, observer=observer)):
            with self.assertRaises(ConnectionError):
                service._issue()
        self.assertTrue((self.case.private / "operation-create").is_file())
        self.assertFalse((self.case.private / "confirmed-create").exists())
        self.case.create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
