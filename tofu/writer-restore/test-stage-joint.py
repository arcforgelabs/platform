"""Only synthetic wrapped replies, no external operations."""
from contextlib import ExitStack
from unittest.mock import Mock, patch, call
import unittest

import stage_joint as job


class Joint(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(ExitStack())
        self.a, self.b, self.root = Mock(), Mock(), Mock()
        for item in (self.a, self.b, self.root):
            item.reservation = "e"*64
            item.admitted.return_value = item.current.return_value = True
            item.pending.return_value = item.claim_login.return_value = True
        for name in ("staff_denied","pickup_current","logins_retired","close_admission_once","record_retirement"):
            getattr(self.root, name).return_value = True
        stack.enter_context(patch.object(job, "INSTALLATION", self.root))
        stack.enter_context(patch.object(job.cloud, "INSTALLATION", self.b))
        stack.enter_context(patch.object(job.parent, "INSTALLATION", self.a))
        stack.enter_context(patch.object(job.os, "getresuid", return_value=(0,)*3))
        stack.enter_context(patch.object(job.os, "getresgid", return_value=(0,)*3))
        stack.enter_context(patch.dict(job.os.environ, {}, clear=True))
        self.mint = stack.enter_context(patch.object(job.cloud, "_mint", return_value=object()))
        self.first = stack.enter_context(patch.object(job.parent, "_wrapped", return_value="one"))
        self.second = stack.enter_context(patch.object(job.cloud, "_wrapped", return_value="two"))
        self.deliver = stack.enter_context(patch.object(job, "_deliver"))
        self.drop = stack.enter_context(patch.object(job.cloud, "_drop"))

    def test_separate_approvals_one_start(self):
        self.assertTrue(job.approve())
        self.first.assert_called_once_with(self.a, self.a.reservation, self.mint.return_value)
        self.second.assert_called_once_with(self.mint.return_value, self.b)
        self.deliver.assert_called_once()
        wrapped, reservation, first, second = self.deliver.call_args.args
        self.assertIs(wrapped._root, self.root)
        self.assertIs(job.INSTALLATION, self.root)
        self.assertEqual((reservation, first, second), (self.root.reservation, "one", "two"))
        self.drop.assert_not_called()

    def test_admission_not_closed(self):
        self.root.staff_denied.return_value = False
        self.assertFalse(job.approve())
        self.first.assert_not_called()

    def test_retirement_unproven(self):
        self.root.logins_retired.return_value = False
        self.drop.side_effect = [False,True]
        self.assertFalse(job.approve())
        self.deliver.assert_not_called()
        self.assertEqual(self.root.record_retirement.call_args_list, [
            call(self.root.reservation, "linode", False),
            call(self.root.reservation, "cloudflare", True)])

    def test_same_answer_refused(self):
        self.second.return_value = "one"
        self.drop.return_value = True
        self.assertFalse(job.approve())
        self.deliver.assert_not_called()
        self.drop.assert_called_once_with(self.mint.return_value, "one")
        self.root.record_retirement.assert_called_with(self.root.reservation,"cloudflare",False)

    def test_disconnect_attempts_both_withdrawals(self):
        self.deliver.side_effect = ConnectionError()
        self.drop.side_effect = [TimeoutError(), True]
        self.assertFalse(job.approve())
        self.assertEqual(self.drop.call_args_list,
                         [call(self.mint.return_value, x) for x in ("one", "two")])
        self.deliver.assert_called_once()

    def test_watchdog_lost_waiting_for_vendor(self):
        vendor = Mock()
        vendor.ready.return_value = True
        self.root.window.check.return_value = "pin"
        guarded = job.service._Handoff(self.root, vendor,
                    dict(pin="pin", deadline_ns=job.service.time.monotonic_ns()+10**9), [31, 32])
        with patch.object(job.service.unit, "_absent"), patch.object(
                job.service, "_alive", side_effect=[None, RuntimeError()]):
            with self.assertRaises(RuntimeError):
                job._send(guarded, "one", lambda: True)
        vendor.consume_once.assert_not_called()
        self.assertEqual(guarded.phase, -1)

    def test_expired_preparation(self):
        self.root.pending.return_value = False
        self.assertFalse(job.approve())
        self.deliver.assert_not_called()
        self.assertEqual(self.drop.call_count, 2)


if __name__ == "__main__":
    unittest.main()
