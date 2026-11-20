"""Test-only integration of the #1534 authority model and #1571 local guard."""

from concurrent.futures import ThreadPoolExecutor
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
            self.pilot.acknowledge(generation, deadline, self.ack(generation, deadline))
        return generation, deadline

    def ack(self, generation, deadline, *, target=None):
        return model.proof(self.host, "applied", target or self.target, generation, deadline)

    def reserve(self, generation, deadline, *, approval="approval", audience=model.AUDIENCE,
                subject=model.SUBJECT, signed_key="ephemeral-key", pilot=None):
        fields = (self.target, generation, approval, signed_key, deadline)
        attestation = model.proof(self.attestor, "workload", subject, audience, *fields)
        touch = model.proof(self.approver, "attended", model.SUBJECT, model.AUDIENCE, *fields)
        (pilot or self.pilot).reserve(generation, approval, "ephemeral-key", deadline,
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
            self.pilot.acknowledge(generation, deadline, self.ack(generation, deadline, target=wrong_host))
        with self.assertRaises(model.Denied):
            self.pilot.acknowledge(generation, deadline, b"unverified-runner-receipt")
        with self.assertRaises(model.Denied):
            self.pilot.acknowledge(generation, deadline - 1, self.ack(generation, deadline - 1))
        self.pilot.acknowledge(generation, deadline, self.ack(generation, deadline))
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
            restarted.admit(generation, "approval", "ephemeral-key")

    def test_pending_write_closes_admission_and_blocks_an_overlapping_writer(self):
        generation, deadline = self.grant()
        self.reserve(generation, deadline)
        self.pilot.confirm_issuance("approval", deadline)
        pending = self.pilot.stage_mutation()
        restarted = self.open_pilot(enabled=True)
        with self.assertRaises(model.Denied):
            restarted.stage_mutation()
        with self.assertRaises(model.Denied):
            restarted.admit(generation, "approval", "ephemeral-key")
        restarted.confirm_commit(pending, deadline)  # Same-value replacement.
        with self.assertRaises(model.Denied):
            restarted.acknowledge(generation, deadline, self.ack(generation, deadline))
        restarted.acknowledge(pending, deadline, self.ack(pending, deadline))
        with self.assertRaises(model.Denied):
            restarted.admit(pending, "approval", "ephemeral-key")

    def test_concurrent_admission_has_only_one_winner_and_no_replay_after_closure(self):
        generation, deadline = self.grant()
        self.reserve(generation, deadline)
        self.pilot.confirm_issuance("approval", deadline)
        barrier = threading.Barrier(2, timeout=5)

        def admit():
            barrier.wait()
            try:
                self.pilot.admit(generation, "approval", "ephemeral-key")
                return True
            except model.Denied:
                return False

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertEqual(sorted(workers.map(lambda _: admit(), range(2))), [False, True])
        restarted = self.open_pilot(enabled=True)
        restarted.confirm_closed("approval")
        with self.assertRaises(model.Denied):
            restarted.admit(generation, "approval", "ephemeral-key")

    def test_ordered_withdrawal_closes_the_reused_local_guard(self):
        generation, deadline = self.grant()
        self.reserve(generation, deadline)
        self.pilot.confirm_issuance("approval", deadline)
        soft, hard = self.pilot.admit(generation, "approval", "ephemeral-key")
        self.assertLessEqual(soft, hard - 3 * model.SECOND)

        # Test-owned stand-ins for host-staged credential copy and source.
        snapshot = self.root / "source"
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        lease = f"{generation} {boot} {soft} {hard}\n"
        snapshot.write_text(lease)
        (self.root / "lease").write_text(lease)
        notice = str(self.root / "notify")
        guard = HERE / "fixtures" / "support-pilot" / "arc-support-lease.py"
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notify:
            notify.bind(notice)
            notify.settimeout(5)
            with subprocess.Popen([sys.executable, "-I", guard, snapshot],
                                  env={"NOTIFY_SOCKET": notice, "CREDENTIALS_DIRECTORY": str(self.root)},
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
                try:
                    self.assertEqual(notify.recv(256), f"READY=1\nSTATUS=grant generation {generation}".encode())
                    self.pilot.still_current(generation, "approval")
                    withdrawal = self.pilot.stage_mutation()
                    self.pilot.confirm_commit(withdrawal, None)
                    with self.assertRaises(model.Denied):
                        self.pilot.still_current(generation, "approval")
                    self.assertIsNone(process.poll())
                    # Harness handoff, not proof of production revocation transport.
                    snapshot.unlink()
                    _, error = process.communicate(timeout=5)
                    self.assertEqual(process.returncode, 0, error.decode())
                    self.pilot.confirm_closed("approval")
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    unittest.main()
