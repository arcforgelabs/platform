#!/usr/bin/env python3
"""Offline tests for platform-billing-watch (platform#819). No credentials.

Gate: an unpaid subscription locks its box once; a paid one opens it again;
a box locked three days is reported as removal due and never removed; a
subscription that is neither paid nor unpaid changes nothing; the router
switch follows the lock, and its failure keeps the lock; a file a person
wrote is not billed; the lock file holds a time only.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

FILES = Path(__file__).resolve().parent.parent / "files"


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


w = load("platform_billing_watch", FILES / "platform-billing-watch")
runner = load("platform_order_runner", FILES / "platform-order-runner")

ORDER_A = "0b5c2a7e-1d2f-4c3b-9a8e-112233445566"
ORDER_B = "9f8e7d6c-5b4a-4c3b-8a1e-665544332211"
BOXES = [("c235hc", "c235hc", ORDER_A), ("c7k2mq", "c7k2mq", ORDER_B)]
DAY = 86400


def sub(sid, order, status):
    return {"id": sid, "status": status, "metadata": {"order_id": order}}


class Subscriptions(unittest.TestCase):
    def test_pages_and_order_ids(self):
        pages = [
            {"data": [sub("sub_00000001", ORDER_A, "active"), {"id": "sub_00000002", "status": "active", "metadata": {}}], "has_more": True},
            {"data": [sub("sub_00000003", ORDER_B, "past_due")], "has_more": False},
        ]
        asked = []

        def get(path):
            asked.append(path)
            return pages[len(asked) - 1]
        self.assertEqual(w.subscriptions(get), {ORDER_A: ("active", "sub_00000001"), ORDER_B: ("past_due", "sub_00000003")})
        self.assertEqual(asked[1], "/v1/subscriptions?status=all&limit=100&starting_after=sub_00000002")

    def test_two_subscriptions_for_one_order_are_left_out(self):
        page = {"data": [sub("sub_00000001", ORDER_A, "past_due"), sub("sub_00000002", ORDER_A, "active")], "has_more": False}
        self.assertEqual(w.subscriptions(lambda path: page), {})

    def test_a_bad_answer_stops_the_pass(self):
        for page in ({}, {"data": "x"}, {"data": [{"id": "bad", "metadata": {"order_id": ORDER_A}}]}):
            with self.assertRaises(ValueError):
                w.subscriptions(lambda path, page=page: page)


class Pass(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.locks = self.dir.name
        self.switched = []

    def tearDown(self):
        self.dir.cleanup()

    def run_pass(self, subs, now, router=None):
        actions = w.decide(BOXES, subs, self.locks, now)
        failed = w.act(actions, router or (lambda box, on: self.switched.append((box, on))), self.locks, now)
        return actions, failed

    def test_unpaid_locks_once_and_paid_opens_again(self):
        unpaid = {ORDER_A: ("past_due", "sub_1"), ORDER_B: ("active", "sub_2")}
        self.assertEqual(self.run_pass(unpaid, 1000)[0], [("lock", "c235hc")])
        self.assertEqual(json.loads(Path(self.locks, "c235hc").read_text()), {"since": 1000})
        self.assertEqual(os.stat(Path(self.locks, "c235hc")).st_mode & 0o777, 0o600)
        self.assertEqual(self.run_pass(unpaid, 2000)[0], [], "a second pass changes nothing")
        self.assertEqual(w.locked_since("c235hc", self.locks), 1000)
        paid = {ORDER_A: ("active", "sub_1"), ORDER_B: ("active", "sub_2")}
        self.assertEqual(self.run_pass(paid, 3000)[0], [("open", "c235hc")])
        self.assertFalse(Path(self.locks, "c235hc").exists())
        self.assertEqual(self.switched, [("c235hc", False), ("c235hc", True)])

    def test_three_days_is_removal_due_and_nothing_is_removed(self):
        unpaid = {ORDER_A: ("unpaid", "sub_1"), ORDER_B: ("canceled", "sub_2")}
        self.run_pass(unpaid, 0)
        self.switched.clear()
        self.assertEqual(self.run_pass(unpaid, 3 * DAY - 1)[0], [])
        actions, _ = self.run_pass(unpaid, 3 * DAY)
        self.assertEqual(actions, [("removal-due", "c235hc"), ("removal-due", "c7k2mq")])
        self.assertEqual(self.switched, [])
        self.assertTrue(Path(self.locks, "c235hc").exists())

    def test_other_states_or_no_subscription_change_nothing(self):
        subs = {ORDER_A: ("incomplete", "sub_1")}
        actions, _ = self.run_pass(subs, 0)
        self.assertEqual(actions, [("report", "c235hc"), ("report", "c7k2mq")])
        self.assertEqual(os.listdir(self.locks), [])
        self.assertEqual(self.switched, [])

    def test_a_router_failure_keeps_the_lock(self):
        def broken(box, on):
            raise OSError("router down")
        actions, failed = self.run_pass({ORDER_A: ("past_due", "sub_1"), ORDER_B: ("active", "sub_2")}, 0, broken)
        self.assertEqual((actions, failed), ([("lock", "c235hc")], 1))
        self.assertTrue(Path(self.locks, "c235hc").exists())

    def test_a_bad_lock_file_stays_locked(self):
        Path(self.locks, "c235hc").write_text("not json")
        self.assertEqual(w.locked_since("c235hc", self.locks), 0.0)
        actions, _ = self.run_pass({ORDER_A: ("past_due", "sub_1"), ORDER_B: ("active", "sub_2")}, 3 * DAY)
        self.assertEqual(actions, [("removal-due", "c235hc")])
        with self.assertRaises(ValueError):
            w.locked_since("../etc", self.locks)


class RunnerBoxes(unittest.TestCase):
    def test_only_runner_written_files_are_billed(self):
        text = runner.emit("c235hc", {"c235hc": {"agent_name": "Arc", "order": ORDER_A}})
        files = [("c235hc", text), ("c7k2mq", "login: arcforge\nstaff: [a@b.c]\n")]
        self.assertEqual(w.runner_boxes(files, runner.parse), [("c235hc", "c235hc", ORDER_A)])


class Role(unittest.TestCase):
    def test_off_by_default_and_on_only_by_the_marker(self):
        defaults = (FILES.parent / "defaults" / "main.yml").read_text()
        self.assertIn("platform_billing_watch_enabled: false", defaults)
        self.assertIn("dest: platform-billing-watch", defaults)
        inventory = (FILES.parents[3] / "ansible" / "inventory" / "hosts.yml").read_text()
        self.assertNotIn("platform_billing_watch_enabled", inventory, "go-live turns it on in its own pull request")
        tasks = (FILES.parent / "tasks" / "billing-watch.yml").read_text()
        self.assertIn("dest: /etc/arcforge/platform/billing-watch.enabled", tasks)
        self.assertIn('enabled: "{{ platform_billing_watch_enabled }}"', tasks)
        self.assertEqual(w.ENABLED, "/etc/arcforge/platform/billing-watch.enabled")
        self.assertIn("include_tasks: billing-watch.yml", (FILES.parent / "tasks" / "main.yml").read_text())


if __name__ == "__main__":
    unittest.main()
