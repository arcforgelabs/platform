"""Synthetic service boundary only. No manager, credentials or real process probes."""
from contextlib import ExitStack, nullcontext
import importlib
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import stage_service as s


class ServiceTest(unittest.TestCase):
    def test_withdrawal_without_temporary_package(self):
        with patch.dict(sys.modules, {"stage_listener": None, "stage_launch": None,
                                     "stage_staff_channel": None, "stage_worker": None}):
            # Reload a separate copy without changing the active fixture.
            del sys.modules["stage_service"]
            adapter = importlib.import_module("stage_service")
            with patch.object(adapter, "_root", return_value=self.local), patch.object(
                    adapter, "_locked", return_value=nullcontext(19)), patch.object(
                    adapter, "_claim"), patch.object(adapter, "_mask") as mask:
                self.assertIs(adapter.withdraw(), True)
            mask.assert_called_once_with(self.local)
            self.assertEqual([call.args[0][len(adapter._ARGS):] for call in self.run.call_args_list],
                             [("stop", "writerstage.service"), ("daemon-reload",)])

    def test_account_lookup_without_temporary_package(self):
        with patch.dict(sys.modules, {"stage_launch": None}), patch.object(
                s.unit, "accounts", return_value={}) as lookup:
            with self.assertRaisesRegex(RuntimeError, "refused"):
                s._identities(None, {}, self.local)
        lookup.assert_called_once_with()

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.run = stack.enter_context(patch.object(subprocess, "run"))
        self.local = Mock()
        self.local.window.end = int(s.time.time()) + 1199
        self.local.window.check.return_value = "a"*64
        self.local.current.return_value = True
        stack.enter_context(patch.object(s, "_root", return_value=self.local))
        stack.enter_context(patch.object(s, "_locked", return_value=nullcontext(19)))
        self.claim = stack.enter_context(patch.object(s, "_claim"))
        self.mask = stack.enter_context(patch.object(s, "_mask"))

    def test_late_start_denied(self):
        self.local.window.end = int(s.time.time()) + 1169
        with patch("stage_start.record", return_value=b"fixture"), patch.object(
                s.unit, "admit", return_value=True), patch.object(s.os, "listdir", return_value=[]):
            with self.assertRaises(RuntimeError), s._start(self.local, None):
                self.fail()
        self.run.assert_not_called()

    def test_lost_start_reply_stays_claimed(self):
        self.enterContext(patch("stage_start.record", return_value=b"fixture"))
        self.run.side_effect = subprocess.TimeoutExpired("fixture", 8)
        with patch("stage_listener.bound", return_value=nullcontext(self.local.connect_once)), patch.object(s.unit, "admit", return_value=True), patch.object(
                s.os, "listdir", side_effect=[[], ["start"]]):
            for error in (subprocess.TimeoutExpired, RuntimeError):
                with self.assertRaises(error), s.start_once():
                    self.fail()
        self.claim.assert_called_once()
        self.assertEqual(self.run.call_count, 1)
        self.local.connect_once.assert_not_called()

    def test_deadline_and_identity(self):
        issued = s.time.monotonic_ns()
        row = dict(pin="a"*64, end=self.local.window.end, deadline_ns=issued+10**9)
        armed = dict(row, launcher=12, watchdog=13, planner=19, broker=14, owner=15, issuer=16, watch=17, linode=18)
        for delta in ({}, {"planner": 13}, {"linode": 14}, {"broker": 12}, {"end": 1235}, {"deadline_ns": issued},
                      {"pin": "b"*64}, {"extra": 1}):
            with patch.object(s, "_record", side_effect=[s._line(dict(armed, **delta)), s._line(row)]):
                if delta:
                    with self.assertRaises(RuntimeError):
                        s._proof(self.local, row["pin"], issued)
                else:
                    self.assertEqual(s._proof(self.local, row["pin"], issued)[0], armed)

    def test_watchdog_loss_blocks_transfer(self):
        channel = Mock()
        channel.ready.return_value = True
        row = dict(pin="a"*64, deadline_ns=s.time.monotonic_ns()+10**9)
        gate = s._Handoff(self.local, channel, row, [19])
        with patch.object(s.unit, "_absent"), patch.object(s.select, "select",
                side_effect=[([], [], []), ([19], [], [])]):
            self.assertTrue(gate.ready())
            with self.assertRaises(RuntimeError):
                gate.consume_once("fixture")
        channel.consume_once.assert_not_called()

    def test_stop_failure_still_masks(self):
        self.run.side_effect = [subprocess.TimeoutExpired("fixture", 10), None]
        with self.assertRaises(subprocess.TimeoutExpired):
            s.withdraw()
        self.mask.assert_called_once_with(self.local)
        self.assertEqual([v.args[0][len(s._ARGS):] for v in self.run.call_args_list],
                         [("stop", "writerstage.service"), ("daemon-reload",)])

    def test_removal_requires_separate_denial(self):
        digest = "b"*64
        with patch.object(s, "_record", side_effect=[b"held\n", b'{"pin":"x"}',
                s._line(dict(pin="x", hold=digest))]), patch.object(s.unit, "_absent"), patch.object(
                s.unit, "removed", return_value=False) as removed:
            with self.assertRaises(RuntimeError):
                s.verified(digest)
            removed.assert_called_once_with(self.local.worker_uids, self.local.worker_gids, digest)


if __name__ == "__main__":
    unittest.main()
