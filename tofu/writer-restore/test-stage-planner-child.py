"""Local fork, exact readiness and exit checks. Never starts a service."""
import os
import select
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import stage_planner_child as child


class TestPlanner(unittest.TestCase):
    def setUp(self):
        self.me = os.getpid()
        self.fd = os.pidfd_open(self.me)
        self.addCleanup(os.close, self.fd)
        self.p = SimpleNamespace(window=SimpleNamespace(check=lambda _: "b"*64,
            end=time.time()+5), attempt=None, deadline_ns=time.monotonic_ns()+5*10**9)

    def test_child_claims_once(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)

        def ready(pins, linode, launcher, watchdog, binding, pipe):
            os.write(pipe, child._receipt(pins, os.getpid()))
            if select.select([r], [], [], 3)[0] and os.read(r, 1) == b"x":
                return
            raise RuntimeError()

        with patch.object(child, "_child", ready):
            planner = child.start(self.p, None, self.me, self.fd, object())
            planner.alive()
            self.assertNotEqual(planner.pid, self.me)
            os.write(w, b"x")
            self.assertEqual(select.select([planner.pidfd], [], [], 4)[0], [planner.pidfd])
            self.assertTrue(child.finish(planner))

    def test_mismatched_receipt(self):
        planner = child.Party(self.me, 0, 0, self.fd)
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        os.write(w, child._receipt(self.p, self.me+1))
        with self.assertRaises(RuntimeError):
            child._ready(self.p, planner, planner, r)

    def test_missing_binding(self):
        with patch.object(os, "fork") as fork, self.assertRaises(RuntimeError):
            child.start(self.p, None, self.me, self.fd, None)
        fork.assert_not_called()


if __name__ == "__main__":
    unittest.main()
