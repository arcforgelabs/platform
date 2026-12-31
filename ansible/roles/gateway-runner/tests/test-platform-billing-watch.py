#!/usr/bin/env python3
"""Offline tests for platform-billing-watch. No credentials.

Gate: an unpaid subscription locks its box once; a paid one opens it again;
a box locked seven days is reported as removal due and never removed; a
subscription that is neither paid nor unpaid (paused too), an empty Stripe
list and a staff account box change nothing; the router follows the marker,
and a failed switch keeps the lock and is tried again next pass; a busy box
waits for the next pass; a file a person wrote is not billed; the lock file
holds a time only.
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
ORDER_S = "5a6b7c8d-9e0f-4a1b-8c2d-3e4f5a6b7c8d"
A, B = "c9x4ab", "c7k2mq"
BOXES = [(A, A, ORDER_A), (B, B, ORDER_B)]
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
        self.busy = set()

    def tearDown(self):
        self.dir.cleanup()

    def box_lock(self, box):
        if box in self.busy:
            raise BlockingIOError("deploy running")
        return os.open(self.locks, os.O_RDONLY)

    def router(self, box, on):
        self.switched.append((box, on))
        return "switched"

    def run_pass(self, subs, now, router=None, boxes=BOXES):
        actions = w.decide(boxes, subs, self.locks, now)
        skipped = w.act(actions, self.box_lock, self.locks, now)
        failed = w.follow_router(router or self.router, self.locks)
        return actions, skipped, failed

    def test_unpaid_locks_once_and_paid_opens_again(self):
        unpaid = {ORDER_A: ("past_due", "sub_1"), ORDER_B: ("active", "sub_2")}
        self.assertEqual(self.run_pass(unpaid, 1000)[0], [("lock", A)])
        self.assertEqual(json.loads(Path(self.locks, A).read_text()), {"since": 1000})
        self.assertEqual(os.stat(Path(self.locks, A)).st_mode & 0o777, 0o600)
        self.assertEqual(self.run_pass(unpaid, 2000)[0], [], "a second pass changes nothing")
        self.assertEqual(w.locked_since(A, self.locks), 1000)
        paid = {ORDER_A: ("active", "sub_1"), ORDER_B: ("active", "sub_2")}
        self.assertEqual(self.run_pass(paid, 3000)[0], [("open", A)])
        self.assertFalse(Path(self.locks, A).exists())
        self.assertEqual(self.switched, [(A, False), (A, True)], "one switch per change, none on a quiet pass")
        self.assertEqual(w.flagged(self.locks), [])

    def test_seven_days_is_removal_due_and_nothing_is_removed(self):
        unpaid = {ORDER_A: ("unpaid", "sub_1"), ORDER_B: ("canceled", "sub_2")}
        self.run_pass(unpaid, 0)
        self.switched.clear()
        self.assertEqual(self.run_pass(unpaid, 7 * DAY - 1)[0], [])
        actions = self.run_pass(unpaid, 7 * DAY)[0]
        self.assertEqual(actions, [("removal-due", A), ("removal-due", B)])
        self.assertEqual(self.switched, [])
        self.assertTrue(Path(self.locks, A).exists())

    def test_other_states_or_no_subscription_change_nothing(self):
        for status in ("incomplete", "paused"):
            actions = self.run_pass({ORDER_A: (status, "sub_1")}, 0)[0]
            self.assertEqual(actions, [("report", A), ("report", B)])
        self.assertEqual(os.listdir(self.locks), [])
        self.assertEqual(self.switched, [])

    def test_an_empty_stripe_list_locks_nothing(self):
        self.assertEqual(self.run_pass({}, 0)[0], [("report", A), ("report", B)])
        self.assertEqual(os.listdir(self.locks), [])

    def test_staff_account_boxes_are_report_only(self):
        boxes = [(w.STAFF_ACCOUNT, w.STAFF_ACCOUNT, ORDER_S), *BOXES]
        actions = self.run_pass({ORDER_S: ("canceled", "sub_9"), ORDER_A: ("active", "sub_1")}, 0, boxes=boxes)[0]
        self.assertEqual(actions, [("staff", w.STAFF_ACCOUNT), ("report", B)])
        self.assertEqual(os.listdir(self.locks), [])
        self.assertEqual(self.switched, [])

    def test_a_failed_router_switch_is_tried_again_next_pass(self):
        def broken(box, on):
            raise OSError("router down")
        unpaid = {ORDER_A: ("past_due", "sub_1"), ORDER_B: ("active", "sub_2")}
        actions, _, failed = self.run_pass(unpaid, 0, broken)
        self.assertEqual((actions, failed), ([("lock", A)], 1))
        self.assertTrue(Path(self.locks, A).exists(), "the lock holds without the router")
        self.assertEqual(w.flagged(self.locks), [A])
        actions, _, failed = self.run_pass(unpaid, 300)
        self.assertEqual((actions, failed, self.switched), ([], 0, [(A, False)]))
        self.assertEqual(w.flagged(self.locks), [])
        # Paid while the router is down: the box opens, and the policy follows later.
        paid = {ORDER_A: ("active", "sub_1"), ORDER_B: ("active", "sub_2")}
        self.assertEqual(self.run_pass(paid, 600, broken)[2], 1)
        self.run_pass(paid, 900)
        self.assertEqual(self.switched, [(A, False), (A, True)])

    def test_a_flag_of_a_box_gone_from_the_files_is_cleared(self):
        w.flag_router(A, self.locks)
        self.assertEqual(w.follow_router(self.router, self.locks, {B}), 0)
        self.assertEqual((w.flagged(self.locks), self.switched), ([], []))

    def test_a_busy_box_waits_for_the_next_pass(self):
        unpaid = {ORDER_A: ("past_due", "sub_1"), ORDER_B: ("active", "sub_2")}
        self.busy.add(A)
        actions, skipped, _ = self.run_pass(unpaid, 0)
        self.assertEqual((actions, skipped), ([("lock", A)], 1))
        self.assertEqual((os.listdir(self.locks), self.switched), ([], []))
        self.busy.clear()
        self.assertEqual(self.run_pass(unpaid, 300)[:2], ([("lock", A)], 0))
        self.assertEqual(self.switched, [(A, False)])

    def test_a_bad_lock_file_stays_locked(self):
        Path(self.locks, A).write_text("not json")
        self.assertEqual(w.locked_since(A, self.locks), 0.0)
        actions = self.run_pass({ORDER_A: ("past_due", "sub_1"), ORDER_B: ("active", "sub_2")}, 7 * DAY)[0]
        self.assertEqual(actions, [("removal-due", A)])
        with self.assertRaises(ValueError):
            w.locked_since("../etc", self.locks)


class RunnerBoxes(unittest.TestCase):
    def test_verified_private_input_preserves_the_edit_boundary(self):
        import runpy
        from unittest.mock import patch
        forms = runpy.run_path(str(FILES.parents[3] / runner.FORMS))
        text = runner.emit(A, {A: {"agent_name": "Example", "order": ORDER_A}})
        edited = text.replace("    agent_name:", "    box_status: true\n    agent_name:")
        with patch.object(runner, "private_forms", return_value=forms):
            self.assertRaises(runner.Refused, runner.parse, edited, A)
            self.assertEqual(w.private_boxes([(A, edited)], runner), [(A, A, ORDER_A)])
            self.assertEqual(w.private_boxes([(A, edited.split("\n", 1)[1])], runner), [])
            self.assertRaises(ValueError, w.private_boxes, [(B, edited)], runner)
            self.assertRaises(ValueError, w.private_boxes, [(A, edited + "unknown: true\n")], runner)

    def test_only_runner_written_files_are_billed(self):
        text = runner.emit("c2t2pv", {"c2t2pv": {"agent_name": "Arc", "order": ORDER_A}})
        files = [("c2t2pv", text), (B, "login: arcforge\nstaff: [a@b.c]\n")]
        self.assertEqual(w.runner_boxes(files, runner.parse), [("c2t2pv", "c2t2pv", ORDER_A)])


class Role(unittest.TestCase):
    def test_off_by_default_on_for_the_gateway_by_the_marker(self):
        defaults = (FILES.parent / "defaults" / "main.yml").read_text()
        self.assertIn("platform_billing_watch_enabled: false", defaults)
        self.assertIn("dest: platform-billing-watch", defaults)
        inventory = (FILES.parents[3] / "ansible" / "inventory" / "hosts.yml").read_text()
        self.assertIn("platform_billing_watch_enabled: false", inventory, "off until its own journal (Samuel, 23 Nov 2026)")
        tasks = (FILES.parent / "tasks" / "billing-watch.yml").read_text()
        self.assertIn("dest: /etc/arcforge/platform/billing-watch.enabled", tasks)
        self.assertIn('enabled: "{{ platform_billing_watch_enabled }}"', tasks)
        self.assertEqual(w.ENABLED, "/etc/arcforge/platform/billing-watch.enabled")
        self.assertIn("include_tasks: billing-watch.yml", (FILES.parent / "tasks" / "main.yml").read_text())
        self.assertIn("when: not (ansible_check_mode and platform_billing_watch_units is changed)", tasks)

    def test_staff_account_matches_the_gateway_job(self):
        pcg = load("platform_customer_gateway", FILES / "platform-customer-gateway")
        self.assertEqual(w.STAFF_ACCOUNT, pcg.STAFF_ACCOUNT)


if __name__ == "__main__":
    # Keep passing fixture output out of public logs. Show diagnostics on failure.
    unittest.main(buffer=True)
