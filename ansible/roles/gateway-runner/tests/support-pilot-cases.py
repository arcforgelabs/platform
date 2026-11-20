"""Test-only integration of the #1534 authority model and #1571 local guard."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
import os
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
        self.target = ("offline-account", "c235hc", "offline-instance", "offline-host-pin")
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
