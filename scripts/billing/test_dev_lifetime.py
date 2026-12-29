"""Private local wallet and synthetic provider boundary."""
import unittest
from unittest.mock import Mock
from uuid import uuid4

import test_dev_credit_host as fixtures
from dev_lifetime import Lifetime
from router_runtime import Held


class TestLifetime(unittest.TestCase):
    def setUp(self):
        host = fixtures.Host("test_host_and_combined_rounding")
        self.addCleanup(host.doCleanups)
        host.setUp()
        self.host = host
        self.p = host.order
        self.ops = Mock()
        self.now = fixtures.funding.NOW
        self.ops.now_ms.side_effect = lambda: self.now
        self.instance = str(uuid4())
        self.ops.owned_instance.return_value = self.instance
        for k in ("authoritative_time", "timer_verified", "fresh_plan_verified",
                  "absence_verified", "billing_stopped"):
            getattr(self.ops, k).return_value = True
        self.life = self.restart()
        host.a.arm.side_effect = self.life.arm
        host.a.armed.side_effect = self.life.armed
        host.a.launch_once.side_effect = self.life.launch_once
        self.h = host.host()
        self.h.offer()

    def restart(self):
        return Lifetime(self.host.w, self.p, self.ops)

    def test_timer_required(self):
        self.ops.timer_verified.return_value = False
        self.assertRaises(Held, self.h.poll)
        self.ops.apply_once.assert_not_called()
        self.assertFalse(self.life.sweep())

    def test_expiry_after_uncertain_create(self):
        self.ops.apply_once.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.h.poll)
        self.assertIsNone(self.h.poll())
        self.assertRaises(Held, self.life.launch_once, *self.host.a.launch_once.call_args.args)
        self.ops.apply_once.assert_called_once()
        self.assertFalse(self.restart().sweep())
        self.now += 1800000
        self.assertTrue(self.restart().sweep())
        self.ops.destroy_once.assert_called_once_with(self.p, self.life.key, self.instance)

    def test_no_instance_after_timeout(self):
        self.ops.apply_once.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.h.poll)
        self.ops.owned_instance.side_effect = Held("no exact match")
        self.now += 1800000
        self.assertRaises(Held, self.restart().sweep)
        self.ops.destroy_once.assert_not_called()
        self.assertIsNone(self.h.poll())
        self.ops.apply_once.assert_called_once()

    def test_crash_before_delete_requires_reconciliation(self):
        self.h.poll()
        self.now += 1800000
        self.ops.destroy_once.side_effect = SystemExit
        self.assertRaises(SystemExit, self.life.sweep)
        self.ops.absence_verified.return_value = False
        self.assertRaises(Held, self.restart().sweep)
        self.assertRaises(Held, self.restart().settle, {})
        self.ops.destroy_once.assert_called_once()

    def test_wrong_instance_or_early_stop(self):
        self.assertEqual(self.h.poll(), self.instance)
        self.assertRaises(Held, self.life.remove)
        self.ops.owned_instance.return_value = str(uuid4())
        self.now += 1800000
        self.assertRaises(Held, self.restart().sweep)
        self.ops.destroy_once.assert_not_called()

    def test_lost_delete_and_independent_billing(self):
        self.h.poll()
        self.ops.early_removal_verified.return_value = True
        self.ops.destroy_once.side_effect = TimeoutError
        self.assertRaises(TimeoutError, self.life.remove)
        self.ops.absence_verified.return_value = False
        self.assertRaises(Held, self.restart().remove)
        self.assertRaises(Held, self.life.settle, {})
        self.ops.absence_verified.return_value = True
        self.assertTrue(self.restart().remove())
        self.ops.destroy_once.assert_called_once()
        self.ops.billing_stopped.return_value = False
        self.assertRaises(Held, self.life.settle, {})
        self.ops.billing_stopped.return_value = True
        receipt = dict(reservationId=self.life.key, sourceId="meter1", evidence="verified",
                       amountE8=15, micros=0)
        self.host.a.authenticate.return_value = receipt
        self.host.a.final_verified.return_value = True
        self.assertTrue(self.life.settle(receipt))
        self.assertFalse(self.restart().settle(receipt))
        self.assertEqual(self.host.w.db.execute("SELECT outstanding FROM holds").fetchone()[0], 15)
