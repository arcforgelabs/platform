"""Synthetic signed GETs only. Run with requirements-stage installed."""
import time
import unittest
from unittest.mock import patch

import stage_parent as p
from stage_owner import Attempt


def reply(status, code):
    return status, None, None, f"<Error><Code>{code}</Code></Error>".encode()


class TestParent(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        window = p.Window("a"*40, "b"*64, 1111, now-1, now+1199)
        self.attempt = Attempt(window.source, window.digest, p.delivery.HOST,
                               p.delivery.PREFIX + window.digest + ".json", "c"*64)
        self.probe = p.ParentProbe(window, self.attempt, "d"*32, "e"*40)
        self.request = self.enterContext(patch.object(p.delivery, "_request"))
        self.before = reply(404, "NoSuchKey")
        self.after = reply(403, "InvalidAccessKeyId")

    def test_two_distinct_gets(self):
        self.request.side_effect = [self.before, self.after]
        self.assertTrue(self.probe.before())
        self.assertTrue(self.probe.denied())
        self.assertFalse(self.probe.denied())
        one, two = self.request.call_args_list
        for call in (one, two):
            method, path, headers, body = call.args
            self.assertEqual((method, path.split("?")[0], body), ("GET", self.attempt.path, None))
            self.assertTrue("x-writer-probe" in headers)
        self.assertTrue(one.args[1] != two.args[1])

    def test_lost_reply(self):
        self.request.side_effect = [self.before, TimeoutError()]
        self.assertTrue(self.probe.before())
        self.assertFalse(self.probe.denied())
        self.assertFalse(self.probe.denied())
        self.assertEqual(self.request.call_count, 2)

    def test_insufficient_error(self):
        self.request.side_effect = [self.before, reply(403, "AccessDenied")]
        self.assertTrue(self.probe.before())
        self.assertFalse(self.probe.denied())

    def test_stale_header(self):
        self.request.return_value = self.before
        self.assertTrue(self.probe.before())
        self.probe._mono -= 850
        self.assertFalse(self.probe.denied())
        self.assertEqual(self.request.call_count, 1)

    def test_bad_order(self):
        self.assertFalse(self.probe.denied())
        self.assertFalse(self.probe.before())
        self.request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
