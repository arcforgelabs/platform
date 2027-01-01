"""Integrated synthetic owner, real manager state, simulated service control."""
from dataclasses import replace
import os
import unittest
from unittest.mock import patch

import host_manager as manager
import supervisor
import test_host_manager as fixtures


class Owner:
    def __init__(self, permit):
        self.permit = permit
        self.events = []
        self.state = supervisor.Evidence(permit, True, True, False)
        self.fail = None
        self.consumed = False

    def claim_dispatch(self, permit):
        if self.consumed or self.permit != permit:
            return False
        self.consumed = True
        return True

    def reservation(self, job):
        return self.permit

    def read(self, permit):
        return self.state

    def step(self, name):
        self.events.append(name)
        if self.fail == name:
            raise TimeoutError

    def withdraw(self, permit):
        self.step("withdraw")
        self.state = replace(self.state, grant=False)

    def stop_publisher(self, permit):
        self.step("stop")
        self.state = replace(self.state, publishing=False)

    def disconnect(self, permit):
        self.step("disconnect")
        self.state = replace(self.state, connected=False)

    def finish(self, permit, proof):
        assert proof == self.state
        self.step("finish")


@unittest.skipUnless(os.geteuid() == 0, "requires isolated root-owned fixtures")
class Integration(unittest.TestCase):
    def setUp(self):
        self.host = fixtures.Lifetime()
        self.addCleanup(self.host.doCleanups)
        self.host.setUp()
        self.owner = Owner(self.host.permit)
        self.job = self.host.permit.job

    def supervise(self, tick):
        def connect(permit):
            self.assertEqual(permit, self.host.permit)
            self.owner.step("connected")
        supervisor.supervise(self.owner, self.job, sleep=tick, on_connected=connect)

    def test_duplicate_cannot_start_or_terminate_original(self):
        def tick(_):
            if self.owner.state.connected:
                self.owner.state = replace(self.owner.state, connected=False)
                return
            self.owner.state = replace(self.owner.state, connected=True)
            with self.assertRaisesRegex(RuntimeError, "dispatch not acquired"):
                self.supervise(lambda _: self.fail("second listener"))
            self.assertEqual(self.owner.events, [])
            self.assertTrue(manager.same_owner(self.job))
            self.assertEqual(self.host.calls, [("start", self.host.connection)])

        self.supervise(tick)
        self.assertEqual(self.owner.events, ["connected", "withdraw", "stop", "disconnect", "finish"])

    def test_dispatch_uncertainty_does_not_claim_cleanup(self):
        with patch.object(self.owner, "claim_dispatch", side_effect=TimeoutError), self.assertRaises(TimeoutError):
            self.supervise(lambda _: self.fail("uncertain dispatch"))
        self.assertFalse(self.host.calls)
        self.assertFalse(self.owner.events)

    def test_disconnect_closes_before_release(self):
        def tick(_):
            self.owner.state = replace(self.owner.state, connected=not self.owner.state.connected)
        self.supervise(tick)
        self.assertEqual(self.owner.events, ["connected", "withdraw", "stop", "disconnect", "finish"])
        self.assertTrue(manager.observe(self.job).stopped)

    def test_no_attachment_by_deadline(self):
        with patch.object(manager, "now", side_effect=[1000,1000,1000,1150]):
            with self.assertRaisesRegex(RuntimeError, "no verified"):
                self.supervise(lambda _: self.fail("waited after expiry"))
        self.assertNotIn("connected", self.owner.events)
        self.assertTrue(manager.observe(self.job).stopped)

    def test_failed_revocation_keeps_external_reservation(self):
        self.owner.fail = "withdraw"
        with self.assertRaises(TimeoutError):
            self.supervise(lambda _: self.owner.step("withdraw"))
        self.assertEqual(self.owner.events[-3:], ["withdraw", "stop", "disconnect"])
        self.assertTrue(manager.observe(self.job).stopped)
        self.owner.fail = None
        supervisor.reconcile(self.owner, self.host.permit)
        self.assertEqual(self.owner.events[-1], "finish")
        self.assertEqual(sum(a == "start" for a, _ in self.host.calls), 1)

    def test_stale_owner_stops_only_local_job(self):
        def changed(_):
            self.owner.permit = replace(self.host.permit, decision_sha256="0"*64)
        with self.assertRaisesRegex(RuntimeError, "reservation changed"):
            self.supervise(changed)
        self.assertEqual(self.owner.events, [])
        self.assertTrue(manager.observe(self.job).stopped)

    def test_upstream_still_connected(self):
        self.host.start()
        self.owner.state = replace(self.owner.state, connected=True)
        with patch.object(self.owner, "disconnect"), self.assertRaisesRegex(RuntimeError, "external"):
            supervisor.reconcile(self.owner, self.host.permit)
        self.assertNotIn("finish", self.owner.events)

    def test_partial_local_shutdown(self):
        self.host.start()
        with patch.object(manager, "systemctl"), self.assertRaises(RuntimeError):
            supervisor.reconcile(self.owner, self.host.permit)
        self.assertTrue(manager.same_owner(self.job))
        self.assertNotIn("finish", self.owner.events)

    def test_missing_or_wrong_evidence(self):
        self.host.start()
        for bad in (None, replace(self.owner.state, connected=0),
                    replace(self.owner.state, permit=replace(self.host.permit, job=fixtures.OTHER))):
            with patch.object(self.owner, "read", return_value=bad), self.assertRaises(RuntimeError):
                supervisor.reconcile(self.owner, self.host.permit)
            self.assertNotIn("finish", self.owner.events)

    def test_attachment_followed_by_hard_limit(self):
        def tick(_):
            self.owner.state = replace(self.owner.state, connected=True)
        with patch.object(manager, "now", side_effect=[1000,1000,1000,1010,1020,1500]):
            self.supervise(tick)
        self.assertEqual(self.owner.events.count("connected"), 1)
        self.assertTrue(manager.observe(self.job).stopped)


    def test_readback_never_infers_connection_or_withdrawal(self):
        self.host.start()
        read = lambda: supervisor.host_readback(self.owner, self.owner.permit)
        self.assertEqual(read(), dict(grantActive=True, publishing=True, connected=False,
                                      sealed=False, localState="running"))
        manager.close(self.job)
        self.assertEqual(read(), dict(grantActive=True, publishing=True, connected=False,
                                      sealed=True, localState="stopped"))
        self.assertFalse(self.owner.events)
        self.owner.state = replace(self.owner.state, grant=False, publishing=False)
        self.assertFalse(read()["publishing"])

    def test_another_job_blocks_finish(self):
        self.host.start()
        manager.close(self.job)
        other = fixtures.OTHER
        intent = manager.STATE / (other + ".intent")
        intent.write_bytes(other.encode("ascii") + b" " + fixtures.BOOT + b"\n")
        intent.chmod(0o600)
        for marker in ("active", "pending"):
            with self.subTest(marker=marker):
                path = manager.STATE / marker
                def new_owner(permit):
                    if not path.exists():
                        os.link(intent, path)
                    return self.owner.state
                with patch.object(self.owner, "read", side_effect=new_owner):
                    with self.assertRaisesRegex(RuntimeError, "local state unverified"):
                        supervisor.reconcile(self.owner, self.owner.permit)
                self.assertTrue(path.exists())
                self.assertNotIn("finish", self.owner.events)
                path.unlink()

    def test_partial_service_state_is_not_evidence(self):
        self.host.start()
        self.host.active[self.host.guard] = False
        with self.assertRaises(RuntimeError):
            supervisor.host_readback(self.owner, self.owner.permit)

    def test_report_rejects_another_claim(self):
        self.host.start()
        self.owner.permit = replace(self.owner.permit, hard_stop_ns=1499)
        self.owner.state = replace(self.owner.state, permit=self.owner.permit)
        with self.assertRaisesRegex(RuntimeError, "claim changed"):
            supervisor.host_readback(self.owner, self.owner.permit)

    def test_report_rejects_changed_machine_or_observation(self):
        self.host.start()
        old = self.owner.state
        with patch.object(self.owner, "read", side_effect=[old, replace(old, connected=True)]):
            with self.assertRaisesRegex(RuntimeError, "observation changed"):
                supervisor.host_readback(self.owner, self.owner.permit)
        manager.terminal.BOOT.write_bytes(b"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
        with self.assertRaisesRegex(RuntimeError, "unverified machine"):
            supervisor.host_readback(self.owner, self.owner.permit)


if __name__ == "__main__":
    unittest.main()
