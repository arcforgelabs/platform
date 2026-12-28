import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import attended
import workspace_owner as owner


class Admission(unittest.TestCase):
    def setUp(self):
        self.source = "a"*40
        now = int(time.time())
        self.order = dict(action="withdraw", source=self.source, issue=2847, node=2,
                          group_record="1"*64, review="2"*64, installation="3"*64,
                          cluster="4"*64, identity="5"*64, start=now-3, end=now+90)
        self.approval = owner.digest(self.order)

    def check(self, action="withdraw", inputs=None):
        attended.check(self.order, inputs, self.source, self.approval, action)

    def test_exact_action_and_order(self):
        self.check()
        with self.assertRaises(ValueError):
            self.check("install")
        with self.assertRaises(ValueError):
            self.check(inputs={})
        self.order["node"] = 1
        with self.assertRaises(ValueError):
            self.check()

    def test_unexpected_field(self):
        self.order["url"] = "ignored"
        self.approval = owner.digest(self.order)
        with self.assertRaises(ValueError):
            self.check()

    def test_reserve_before_login_once(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(owner, "STATE", Path(tmp)/"mount"):
            order = {"action": "install"}
            with patch.object(attended.os, "fstat", wraps=os.fstat) as info:
                real = info._mock_wraps
                def root_stat(fd):
                    data = list(real(fd))
                    data[4] = 0
                    return os.stat_result(data)
                info.side_effect = root_stat
                attended.reserve(order)
                with self.assertRaises(FileExistsError):
                    attended.reserve(order)
            self.assertEqual(list(owner.STATE.iterdir()), [])
