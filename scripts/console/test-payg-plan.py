"""Linux-only integration with a real sealed file and temporary dispatch authority."""
from contextlib import nullcontext
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "release"), str(HERE.parent / "runner-canary")]
import payg_plan
import payg_switch as s

fixture = runpy.run_path(str(HERE.parent / "release/test-console-executor.py"))
fixtures = runpy.run_path(str(HERE / "test-payg-switch.py"))


class Trial(unittest.TestCase):
    def setUp(self):
        self.host = h = fixture["Executor"]()
        self.addCleanup(h.doCleanups)
        h.setUp()
        self.enterContext(patch.object(payg_plan, "manifest", return_value={}))
        self.sample = t = fixtures["Switch"]()
        t.setup_plan()
        h.sample.plan = t.plan
        h.owner.variable_names = {"TF_VAR_" + k.lower() for k in s.PRIVATE}
        h.env.update({"TF_VAR_" + k.lower(): "fixture-" + k for k in s.PRIVATE})
        s.install_journal(h.authority)
        lease = self.enterContext(h.authority.exclusive("b"*64, s.reservation(s.digest(t.scope), "connect"),
                                                       target=s.TARGET))
        journal = s.SwitchJournal(h.authority, lease,
            lambda op, r, a: (r, "d"*64, int(s.time.time()), int(s.time.time())+60),
            lambda op, r, a, state: (r, state, "e"*64))
        adapter = payg_plan.TrialPlan(h.owner, t.scope, "connect", b"fixture", journal)
        t.owner.saved_plan = adapter.saved_plan
        t.owner.consume_staff_approval_once = journal.consume_staff_approval_once
        t.owner.verify_dispatch = journal.verify_dispatch
        t.owner.close_verified = journal.close_verified
        self.lease = lease

    def test_sealed(self):
        self.assertEqual(s.execute(self.sample.owner, "connect"), "connected")
        self.assertEqual(self.host.events.count("apply"), 1)
        self.assertRaises(s.Held, s.execute, self.sample.owner, "connect")
        self.assertEqual(self.host.events.count("apply"), 1)

    def test_collision(self):
        self.host.env["TF_VAR_target2_pair"] = "null"
        self.assertRaises(s.Held, s.execute, self.sample.owner, "connect")
        self.assertNotIn("plan", self.host.events)

    def test_lease_lost_during_credential_delivery(self):
        def credentials(kind):
            if kind == "apply":
                self.lease.open = False
            return nullcontext(self.host.env)
        self.host.owner.credentials.side_effect = credentials
        self.assertRaises(s.Held, s.execute, self.sample.owner, "connect")
        self.assertIn("show", self.host.events)
        self.assertNotIn("apply", self.host.events)


if __name__ == "__main__":
    unittest.main()
