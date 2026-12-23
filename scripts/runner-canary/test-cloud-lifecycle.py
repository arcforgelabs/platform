"""Disposable supervised exchange. No sockets, live jobs, real signers or credentials."""
from contextlib import nullcontext
from dataclasses import asdict
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch
import time
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import cloud_listener as mod
from install_service import record
from supervised_install import canonical, digest


class Lifecycle(unittest.TestCase):
    def setUp(self):
        f = self.fixture = import_module("test-cloud-assignment").Bridge()
        self.addCleanup(f.doCleanups)
        sequence = import_module("test-release-snapshot").Sequence
        original = sequence.setUp
        def setup(instance):
            original(instance)
            instance.installed["proof"] = "8"*64
        with patch.object(sequence, "setUp", setup):
            f.setUp()
        self.job = f.local.dispatch
        self.bound = object.__new__(mod.BoundService)
        self.bound.local = f.local
        self.bound.current_attempt = f.local.current_attempt
        self.row = dict(run=str(self.job.run), source=self.job.source, operation="create",
                        start=int(time.time())-1, end=int(time.time())+298, approval="8"*64)
        record(f.local.journal, "reserved-" + self.row["run"], self.row)
        subjects = {lane: str(1000000000 + i) for i, lane in enumerate(mod._SEQUENCE)}
        inventory = mod.cloud_jobs.inventory("12345", subjects)
        trust = mod.cloud_jobs.identity()._replace(inventory=inventory)
        pins = f.local.pins
        self.enterContext(patch.object(mod.cloud_jobs, "APPROVED_INVENTORY", inventory, create=True))
        self.enterContext(patch.object(mod.cloud_jobs, "IDENTITY", trust))
        self.enterContext(patch.object(import_module("cloud_https"), "REGISTRY", digest([inventory, pins])))
        self.enterContext(patch.object(mod.cloud_readers.cloud_responder, "REGISTRY", digest([inventory, pins])))
        self.enterContext(patch.object(mod.cloud_assignment.cloud_invoke, "REGISTRY",
                                      digest([inventory, pins, f.local.jobs, trust.delegation])))
        self.common = dict(network=trust.network, delegation=trust.delegation,
            dispatch=digest(asdict(self.job)), receipt=digest(self.row), key=dict(f.key))
        ctx = mod.ssl.SSLContext(mod.ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = mod.ssl.TLSVersion.TLSv1_3
        ctx.num_tickets = 0
        self.owner = SimpleNamespace(authority=f.local, dispatcher=f.local, exchange=None, invocation="7"*32,
            address="100.64.0.1", context=ctx, subjects=subjects, project_number="12345",
            owner_ready=Mock(), github_ready=Mock(), current=lambda pin: pin == digest(self.common),
            requester_socket=Mock(), prepare=self.prepare, stopped=Mock(return_value=True))
        self.enterContext(patch.object(mod, "INSTALLATION", self.owner))
        self.enterContext(patch.object(mod, "serve", return_value=nullcontext(self.receive)))
        self.original_launch = mod.cloud_assignment.launch
        self.launch = self.enterContext(patch.object(mod.cloud_assignment, "launch"))
        self.order = []
        self.enterContext(patch.object(mod.Exchange,"finalize",side_effect=self.finalize))

    @property
    def hub(self):
        return self.owner.exchange

    def prepare(self, lane, receipt, claims, row, *, requester_digest=None):
        task = self.fixture.task(lane, "create")
        order = dict(self.common, lane=lane, voter=1, payload=requester_digest or "7"*64, identity=task["template"]["serviceAccount"],
                     execution=task["name"].split("/")[-1])
        services = SimpleNamespace(current=lambda pin: pin == digest(order), order=order,
            owner_reader=Mock(), github_reader=Mock(), proof=mod.cloud_readers.proof)
        i = mod._SEQUENCE.index(lane)
        return services, Mock(), "100.64.1." + str(i+1), "testdevice" + str(i)

    def receive(self, until):
        self.assertGreater(until, time.monotonic())
        lane = list(self.hub._workers)[-1]
        if self.hub._workers[lane].phase == "pending":
            lane = "cleanup"
        stream = self.hub._workers[lane]
        if lane == "cleanup" and stream.phase == "challenge":
            stream.phase, self.hub._cleanup.index = "reserved", 3
            return
        result = digest(self.row) if lane != "inspector" else digest([self.row, self.fixture.local.installed["proof"]])
        stream.phase, stream.pending = "pending", dict(result=result)

    def finalize(self, lane):
        self.order.append(lane)
        stream = self.hub._workers[lane]
        stream.phase = "retired"
        return stream.pending["result"]

    def run_context(self):
        return mod.lifecycle(self.bound, self.fixture.key, self.job, self.row, Mock())

    def test_order_and_retirement(self):
        # The fixture's launch uses the same accepted-receipt and dispatch checks.
        self.prepare_accepted()
        self.enterContext(patch.object(mod._Run, "_projection", return_value={"fixture": True}))
        with self.run_context() as session:
            for lane in mod._SEQUENCE:
                claims = mod.claim(lane, self.row, int(time.time()))
                session.exchange(self.fixture.key, lane, claims, self.row)
            record(self.hub._directory, "staged-" + self.row["run"], self.row)
            session.await_retirement(self.fixture.key, self.job, digest(self.row))
        self.assertEqual(self.order, ["inspector", "requester", "verifier", "publisher", "cleanup"])
        self.assertTrue(session.held)

    def prepare_accepted(self):
        f = self.fixture
        accepted = {}
        for lane in mod._SEQUENCE:
            with patch.object(mod.cloud_assignment, "launch", self.original_launch):
                accepted[lane] = f.launch(lane)
        f.get.side_effect = lambda host, path, token: f.task(path.rsplit("-", 2)[-2], "create")
        self.launch.side_effect = accepted.__getitem__
        for module in (mod.cloud_readers.cloud_proof, mod.cloud_readers.cloud_responder):
            self.enterContext(patch.multiple(module, OWNER_KEY=b"1"*32, GITHUB_KEY=b"2"*32))
        self.enterContext(patch.multiple(mod.cloud_readers.cloud_relay, OWNER_KEY=b"1"*32, REPO_KEY=b"2"*32))
        self.enterContext(patch.multiple(mod.cloud_readers.cloud_release, READ=None, GET=None))


    def test_changed_owner_before_launch(self):
        self.owner.dispatcher = object()
        with self.assertRaises(RuntimeError), self.run_context():
            self.fail("wrong dispatch principal")
        self.launch.assert_not_called()

    def test_lost_lease(self):
        with self.assertRaises(RuntimeError), self.run_context() as session:
            self.bound.current_attempt = lambda key: False
            session.exchange(self.fixture.key, "cleanup", {}, self.row)
        self.launch.assert_not_called()

    def test_preflight_rechecks_host_and_deadline(self):
        self.prepare_accepted()
        owner, bound = self.owner, self.bound
        self.enterContext(patch.object(mod, "_ready"))
        self.enterContext(patch.object(mod, "_issuer_peer", return_value=(101, 102, 103)))
        inventory = {}
        for lane in mod._SEQUENCE:
            inventory[lane] = dict(name=mod.cloud_jobs.PARENT + "/jobs/writer-" + lane,
                uid=self.fixture.local.jobs[lane], etag="etag", generation="1", observedGeneration="1",
                terminalCondition=dict(state="CONDITION_SUCCEEDED"),
                template=mod.cloud_jobs.requests(self.fixture.local.pins)[lane][1]["template"])
        self.fixture.get.side_effect = lambda host, path, token: inventory[path.split("writer-")[-1]]
        owner.deadline = Mock()
        bound._host = SimpleNamespace(address=owner.address)
        bound.pin, bound.scope = mod.cloud_jobs.identity().delegation, self.fixture.key["scope"]
        self.enterContext(patch.object(mod.dispatch_transport, "PROOF_HOST", bound._host))
        self.enterContext(patch.object(mod, "account", return_value=mod.os.geteuid()))
        self.enterContext(patch.object(mod, "_interface"))
        self.enterContext(patch.object(mod, "_certificate"))
        listener = MagicMock()
        listener.__enter__.return_value = listener
        listener.getsockname.return_value = (owner.address, 9443)
        listener.getsockopt.return_value = False
        self.enterContext(patch.object(mod.socket, "socket", return_value=listener))
        with patch.object(mod, "_deadline", side_effect=[900, 900, 901]):
            with mod.preflight(bound, self.fixture.key, "create") as check:
                self.assertEqual(check(), (listener, 900))
                with self.assertRaises(RuntimeError):
                    check()
        listener.bind.assert_called_once_with((owner.address, 9443))
        listener.listen.assert_not_called()
        inventory["inspector"]["uid"] = "changed"
        with self.assertRaises(RuntimeError), mod.preflight(bound, self.fixture.key, "create"):
            self.fail("job identity drift")
        self.assertEqual(listener.bind.call_count, 1)
        bound._host.address = "100.64.1.45"
        with self.assertRaises(RuntimeError), mod.preflight(bound, self.fixture.key, "create"):
            self.fail("wrong host")
        self.launch.assert_not_called()

    def test_reader_signatures(self):
        def credential(kind):
            signer = Ed25519PrivateKey.generate()
            def sign(nonce):
                data = canonical(dict(binding="a"*64, nonce=nonce, kind=kind, operation="create",
                                      reader_ready=True, credentials_checked=True))
                return data, signer.sign(b"writer-2059/cloud-ready-" + kind.encode() + bytes(1) + data)
            return signer.public_key().public_bytes_raw(), sign
        owner, self.owner.owner_ready = credential("owner")
        github, self.owner.github_ready = credential("github")
        with patch.multiple(mod.cloud_readers.cloud_proof, OWNER_KEY=owner, GITHUB_KEY=github):
            mod._ready(self.owner, "a"*64, "create")
            with self.assertRaises(RuntimeError):
                mod._ready(self.owner, "a"*64, "remove")

    def test_signed_deadline(self):
        private = Ed25519PrivateKey.generate()
        subject = dict(pid=123, uid=456, unit="writer-dispatch.service", cgroup="example", start_ticks=10)
        trust = SimpleNamespace(observer=private.public_key().public_bytes_raw())
        self.enterContext(patch.object(mod, "_identity", return_value=subject))
        self.enterContext(patch.object(mod.cloud_jobs, "identity", return_value=trust))
        start = int(time.monotonic() * 1000000) - 1
        def deadline(phase, nonce):
            data = canonical(dict(subject, invocation="7"*32, binding="a"*64, phase="preflight", nonce=nonce, active_us=start,
                runtime_us=900000000, service_type="exec", restart="no", kill_mode="control-group",
                send_sigkill=True, stop_us=5000000, extension_allowed=False))
            return data, private.sign(b"writer-2059/cloud-deadline\0" + data)
        self.owner.deadline = deadline
        self.assertGreater(mod._deadline(self.owner, "preflight", "a"*64), time.monotonic())
        with self.assertRaises(RuntimeError):
            mod._deadline(self.owner, "exchange", "a"*64)
        self.owner.invocation = "5"*32
        with self.assertRaises(RuntimeError):
            mod._deadline(self.owner, "preflight", "a"*64)


if __name__ == "__main__":
    unittest.main()
