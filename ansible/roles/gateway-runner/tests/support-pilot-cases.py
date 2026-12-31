"""Test-only integration of the #1534 authority model and #1571 local guard."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("support_pilot_model", HERE / "support-pilot-model.py")
model = module_from_spec(spec)
spec.loader.exec_module(model)


class SupportPilotTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(prefix="support-pilot-")
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.target = ("offline-account", model.FIXTURE_BOX, "offline-instance", "offline-host-pin")
        self.attestor, self.approver, self.host = (os.urandom(32) for _ in range(3))
        self.pilot = self.open_pilot(enabled=True)
        self.revision = self.pilot.replace_enrollment(None)

    def clock(self):
        return time.clock_gettime_ns(time.CLOCK_BOOTTIME)

    def open_pilot(self, **options):
        return model.Pilot(self.root / "authority.sqlite", self.target, self.attestor,
                           self.approver, self.host, self.clock, **options)

    def grant(self, *, acknowledge=True, duration=60):
        generation = self.pilot.stage_mutation()
        deadline = self.clock() + duration * model.SECOND
        self.pilot.confirm_commit(generation, deadline)
        if acknowledge:
            self.pilot.acknowledge(self.revision, generation, deadline, self.ack(generation, deadline))
        return generation, deadline

    def ack(self, generation, deadline, *, target=None):
        return model.proof(self.host, "applied", target or self.target, self.revision, generation, deadline)

    def reserve(self, generation, deadline, *, approval="approval", audience=model.AUDIENCE,
                subject=model.SUBJECT, signed_key="ephemeral-key", pilot=None):
        fields = (self.target, self.revision, generation, approval, signed_key, deadline)
        attestation = model.proof(self.attestor, "workload", subject, audience, *fields)
        touch = model.proof(self.approver, "attended", model.SUBJECT, model.AUDIENCE, *fields)
        (pilot or self.pilot).reserve(self.revision, generation, approval, "ephemeral-key", deadline,
                                      attestation, touch)

    def test_default_off_requires_explicit_fixture_enable(self):
        generation, deadline = self.grant()
        with self.assertRaisesRegex(model.Denied, "no current applied"):
            self.reserve(generation, deadline, pilot=self.open_pilot())

    def test_host_ack_authenticates_instance_generation_and_applied_deadline(self):
        generation, deadline = self.grant(acknowledge=False)
        with self.assertRaises(model.Denied):
            self.reserve(generation, deadline)
        wrong_host = (*self.target[:2], "another-instance", self.target[3])
        with self.assertRaises(model.Denied):
            self.pilot.acknowledge(self.revision, generation, deadline, self.ack(generation, deadline, target=wrong_host))
        with self.assertRaises(model.Denied):
            self.pilot.acknowledge(self.revision, generation, deadline, b"unverified-runner-receipt")
        with self.assertRaises(model.Denied):
            self.pilot.acknowledge(self.revision, generation, deadline - 1, self.ack(generation, deadline - 1))
        self.pilot.acknowledge(self.revision, generation, deadline, self.ack(generation, deadline))
        self.reserve(generation, deadline)

    def test_workload_and_touch_are_bound_to_subject_audience_and_key(self):
        generation, deadline = self.grant()
        for changes in ({"audience": "deployment"}, {"subject": "deployment-operator"},
                        {"signed_key": "unapproved-key"}):
            with self.subTest(changes=changes), self.assertRaises(model.Denied):
                self.reserve(generation, deadline, **changes)
        self.reserve(generation, deadline)

    def test_unknown_signing_outcome_cannot_issue_again_after_restart(self):
        generation, deadline = self.grant()
        self.reserve(generation, deadline)
        restarted = self.open_pilot(enabled=True)
        with self.assertRaisesRegex(model.Denied, "already reserved"):
            self.reserve(generation, deadline, pilot=restarted)
        with self.assertRaises(model.Denied):
            restarted.admit(self.revision, generation, "approval", "ephemeral-key")

    def test_pending_write_closes_admission_and_blocks_an_overlapping_writer(self):
        generation, deadline = self.grant()
        self.reserve(generation, deadline)
        self.pilot.confirm_issuance("approval", deadline)
        pending = self.pilot.stage_mutation()
        restarted = self.open_pilot(enabled=True)
        with self.assertRaises(model.Denied):
            restarted.stage_mutation()
        with self.assertRaises(model.Denied):
            restarted.admit(self.revision, generation, "approval", "ephemeral-key")
        restarted.confirm_commit(pending, deadline)  # Same-value replacement.
        with self.assertRaises(model.Denied):
            restarted.acknowledge(self.revision, generation, deadline, self.ack(generation, deadline))
        restarted.acknowledge(self.revision, pending, deadline, self.ack(pending, deadline))
        with self.assertRaises(model.Denied):
            restarted.admit(self.revision, pending, "approval", "ephemeral-key")

    def test_concurrent_admission_has_only_one_winner_and_no_replay_after_closure(self):
        generation, deadline = self.grant()
        self.reserve(generation, deadline)
        self.pilot.confirm_issuance("approval", deadline)
        barrier = threading.Barrier(2, timeout=5)

        def admit():
            barrier.wait()
            try:
                self.pilot.admit(self.revision, generation, "approval", "ephemeral-key")
                return True
            except model.Denied:
                return False

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sorted(workers.map(lambda _: admit(), range(2))), [False, True])
        restarted = self.open_pilot(enabled=True)
        restarted.confirm_closed("approval")
        with self.assertRaises(model.Denied):
            restarted.admit(self.revision, generation, "approval", "ephemeral-key")

    def test_withdrawal_fences_delayed_initial_enrollment(self):
        generation, deadline = self.grant()
        withdrawn = self.pilot.replace_enrollment(self.revision, withdraw=True)
        restarted = self.open_pilot(enabled=True)
        with self.assertRaisesRegex(model.Denied, "not a current enrollment"):
            restarted.replace_enrollment(None)
        receipt = model.proof(self.host, "applied", self.target, withdrawn, generation, deadline)
        with self.assertRaises(model.Denied):
            restarted.acknowledge(withdrawn, generation, deadline, receipt)
        replacement = restarted.replace_enrollment(withdrawn)
        self.assertEqual(len({self.revision, withdrawn, replacement}), 3)
        receipt = model.proof(self.host, "applied", self.target, replacement, generation, deadline)
        restarted.acknowledge(replacement, generation, deadline, receipt)

    def test_ordered_withdrawal_closes_the_reused_local_guard(self):
        self.assert_scoped_withdrawal()

    def test_enrollment_withdrawal_closes_scope_without_changing_grant(self):
        self.assert_scoped_withdrawal(withdraw_enrollment=True)

    def assert_scoped_withdrawal(self, *, withdraw_enrollment=False):
        generation, deadline = self.grant()
        self.reserve(generation, deadline)
        self.pilot.confirm_issuance("approval", deadline)
        soft, hard = self.pilot.admit(self.revision, generation, "approval", "ephemeral-key")
        self.assertLessEqual(soft, hard - 3 * model.SECOND)

        unrelated_dir = self.root / "unrelated"
        unrelated_dir.mkdir()
        with self.running_guard(unrelated_dir, "1" * 32, soft, hard) as (unrelated, _), \
             self.running_guard(self.root, generation, soft, hard) as (process, snapshot):
            self.pilot.still_current(self.revision, generation, "approval")
            if withdraw_enrollment:
                self.reserve(generation, deadline, approval="unused")
                self.pilot.confirm_issuance("unused", deadline)
                withdrawn = self.pilot.replace_enrollment(self.revision, withdraw=True)
                with self.assertRaisesRegex(model.Denied, "no current applied"):
                    self.pilot.admit(self.revision, generation, "unused", "ephemeral-key")
                with self.assertRaises(model.Denied):
                    self.pilot.acknowledge(self.revision, generation, deadline,
                                           self.ack(generation, deadline))
                with self.pilot.transaction() as db:
                    self.assertEqual(db.execute("SELECT generation, deadline FROM grant_state").fetchone(),
                                     (generation, deadline))
            else:
                withdrawal = self.pilot.stage_mutation()
                self.pilot.confirm_commit(withdrawal, None)
            with self.assertRaises(model.Denied):
                self.pilot.still_current(self.revision, generation, "approval")
            self.assertIsNone(process.poll())
            # Harness handoff, not proof of production revocation transport.
            snapshot.unlink()
            _, error = process.communicate(timeout=min(5, (hard - self.clock()) / model.SECOND))
            self.assertLess(self.clock(), hard)
            self.assertIsNone(unrelated.poll(), "unrelated scope stopped")
            self.assertEqual(process.returncode, 0, error.decode())
            self.pilot.confirm_closed("approval")
            if withdraw_enrollment:
                replacement = self.pilot.replace_enrollment(withdrawn)
                receipt = model.proof(self.host, "applied", self.target,
                                      replacement, generation, deadline)
                self.pilot.acknowledge(replacement, generation, deadline, receipt)
                with self.assertRaisesRegex(model.Denied, "no unused issuance"):
                    self.pilot.admit(replacement, generation, "unused", "ephemeral-key")
                with self.assertRaisesRegex(model.Denied, "no current applied"):
                    self.pilot.still_current(self.revision, generation, "approval")

    @contextmanager
    def running_guard(self, directory, generation, soft, hard):
        # Test-owned stand-ins for host-staged credential copy and source.
        snapshot = directory / "lease"
        credentials = directory / "credentials"
        credentials.mkdir()
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        lease = f"{self.revision} {generation} {boot} {soft} {hard}\n"
        snapshot.write_text(lease)
        (credentials / "lease").write_text(lease)
        (directory / "applied").write_text(f"{self.revision} {generation}\n")
        notice = str(directory / "notify")
        guard = HERE.parents[3] / "components/support-session/arc-support-lease.py"
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
            notify.bind(notice)
            notify.settimeout(5)
            with subprocess.Popen([sys.executable, "-I", guard, directory],
                                  env={"NOTIFY_SOCKET": notice, "CREDENTIALS_DIRECTORY": str(credentials)},
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
                try:
                    self.assertEqual(notify.recv(256), f"READY=1\nSTATUS=grant generation {generation}".encode())
                    yield process, snapshot
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    unittest.main()


class SignedWorkloadPilot(model.Pilot):
    """Fixture adapter only. The broker receives public keys and signatures."""

    namespace = "arcforge-support-pilot-fixture-v1"

    def __init__(self, *args, enrollment, **kwargs):
        super().__init__(*args, **kwargs)
        self.enrollment = enrollment

    @staticmethod
    def signed_request(subject, audience, fields, operation_key):
        return model.canonical([subject, audience, *fields, operation_key]).encode("ascii")

    def verify_workload(self, attestation, fields):
        subject, audience, operation_key, caller_signature, operation_signature = attestation
        enrolled_revision, caller_key = self.enrollment
        if (subject != model.SUBJECT or audience != model.AUDIENCE
                or fields[1] != enrolled_revision):
            raise model.Denied("workload binding mismatch")
        if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/]{68}", operation_key):
            raise model.Denied("invalid operation public key")
        if operation_key == caller_key or sha256(operation_key.encode()).hexdigest() != fields[4]:
            raise model.Denied("operation key mismatch")

        request = self.signed_request(subject, audience, fields, operation_key)
        with tempfile.TemporaryDirectory(prefix="support-verify-") as root:
            allowed = Path(root) / "allowed"
            signature = Path(root) / "proof"
            for key, proof, purpose in (
                (caller_key, caller_signature, "caller"),
                (operation_key, operation_signature, "operation"),
            ):
                allowed.write_text(f"{subject} {key}\n", encoding="ascii")
                signature.write_bytes(proof)
                result = subprocess.run(
                    ["ssh-keygen", "-Y", "verify", "-f", str(allowed), "-I", subject,
                     "-n", f"{self.namespace}-{purpose}", "-s", str(signature)],
                    input=request, capture_output=True, timeout=5,
                )
                if result.returncode:
                    raise model.Denied(f"invalid {purpose} signature")


class SignedWorkloadTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(prefix="support-signed-workload-")
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.caller = self.key("caller")
        self.operation = self.key("operation")
        self.deploy = self.key("deploy")
        self.approver, self.host = os.urandom(32), os.urandom(32)
        self.target = ("fixture-account", model.FIXTURE_BOX, "fixture-instance", "fixture-pin")
        self.now = 100 * model.SECOND
        self.broker = self.open_broker(None)
        self.revision = self.broker.replace_enrollment(None)
        self.broker = self.open_broker(self.revision)
        self.generation = self.broker.stage_mutation()
        self.deadline = self.now + 10 * model.SECOND
        self.broker.confirm_commit(self.generation, self.deadline)
        applied = model.proof(self.host, "applied", self.target, self.revision,
                              self.generation, self.deadline)
        self.broker.acknowledge(self.revision, self.generation, self.deadline, applied)

    def open_broker(self, revision):
        return SignedWorkloadPilot(
            self.root / "broker.sqlite", self.target, None, self.approver,
            self.host, lambda: self.now, enabled=True,
            enrollment=(revision, self.public(self.caller)),
        )

    def key(self, name):
        path = self.root / name
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(path)],
                       check=True, timeout=5)
        return path

    @staticmethod
    def public(path):
        return " ".join(path.with_suffix(".pub").read_text(encoding="ascii").split()[:2])

    @staticmethod
    def sign(key, purpose, request):
        return subprocess.run(
            ["ssh-keygen", "-Y", "sign", "-f", str(key),
             "-n", f"{SignedWorkloadPilot.namespace}-{purpose}"],
            input=request, capture_output=True, check=True, timeout=5,
        ).stdout

    def request(self, *, caller=None, signing_key=None, audience=model.AUDIENCE,
                subject=model.SUBJECT, presented_key=None):
        key = self.public(presented_key or self.operation)
        fingerprint = sha256(key.encode()).hexdigest()
        fields = (self.target, self.revision, self.generation, "fixture-approval",
                  fingerprint, self.deadline - model.SECOND)
        message = SignedWorkloadPilot.signed_request(subject, audience, fields, key)
        proof = (subject, audience, key,
                 self.sign(caller or self.caller, "caller", message),
                 self.sign(signing_key or self.operation, "operation", message))
        touch = model.proof(self.approver, "attended", model.SUBJECT, model.AUDIENCE, *fields)
        return (*fields[1:], proof, touch)

    def test_matching_signatures_reserve_once_even_after_broker_reopen(self):
        request = self.request()
        self.broker.reserve(*request)
        with self.assertRaisesRegex(model.Denied, "already reserved"):
            self.open_broker(self.revision).reserve(*request)

    def test_wrong_caller_key_is_not_authorized(self):
        with self.assertRaisesRegex(model.Denied, "invalid caller signature"):
            self.broker.reserve(*self.request(caller=self.key("unregistered")))

    def test_wrong_subject_and_audience_are_denied(self):
        for claims in ({"subject": "other-workload"}, {"audience": "deployment"}):
            with self.subTest(claims=claims), self.assertRaisesRegex(model.Denied, "binding mismatch"):
                self.broker.reserve(*self.request(**claims))

    def test_fingerprint_binding_is_not_possession(self):
        with self.assertRaisesRegex(model.Denied, "invalid operation signature"):
            self.broker.reserve(*self.request(signing_key=self.key("wrong-operation")))

    def test_operation_key_cannot_be_the_enrollment_key(self):
        with self.assertRaisesRegex(model.Denied, "operation key mismatch"):
            self.broker.reserve(*self.request(presented_key=self.caller, signing_key=self.caller))

    def test_expired_proof_is_denied_with_grant_still_current(self):
        request = self.request()
        self.now = self.deadline - model.SECOND
        with self.assertRaisesRegex(model.Denied, "approval deadline"):
            self.broker.reserve(*request)

    def test_old_enrollment_is_denied_after_replacement_or_withdrawal(self):
        request = self.request()
        revision = self.broker.replace_enrollment(self.revision)
        with self.assertRaisesRegex(model.Denied, "no current applied"):
            self.broker.reserve(*request)
        with self.assertRaisesRegex(model.Denied, "binding mismatch"):
            self.open_broker(revision).reserve(*request)
        self.broker.replace_enrollment(revision, withdraw=True)
        with self.assertRaisesRegex(model.Denied, "no current applied"):
            self.broker.reserve(*request)

    def test_deployment_key_cannot_replace_either_identity(self):
        with self.assertRaisesRegex(model.Denied, "invalid caller signature"):
            self.broker.reserve(*self.request(caller=self.deploy, presented_key=self.deploy,
                                              signing_key=self.deploy))
