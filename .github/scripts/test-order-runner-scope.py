#!/usr/bin/env python3
"""Offline tests for order-runner-scope.py."""
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


s = load("order_runner_scope", HERE / "order-runner-scope.py")
r = load("order_runner", REPO / "ansible/roles/gateway-runner/files/platform-order-runner")
BRANCH = "order-runner/11111111-1111-4111-8111-111111111111"


class OrderRunnerScope(unittest.TestCase):
    def test_other_branches_are_not_checked(self):
        self.assertEqual(s.problems("claude/x", [("M", "anything"), ("D", "more")]), [])

    def test_diagnostics_do_not_print_branch_or_changed_path(self):
        for branch in (BRANCH, "order-runner/private-example"):
            errors = s.problems(branch, [("M", "private-example.yaml")])
            self.assertTrue(errors)
            self.assertNotIn("private-example", " ".join(errors))

    def test_one_customer_file(self):
        self.assertEqual(s.problems(BRANCH, [("A", "customers/c7k2mq.yaml")]), [])
        self.assertEqual(s.problems(BRANCH, [("M", "customers/c7k2mq.yaml")]), [])

    def test_everything_else_fails(self):
        cases = [
            [],
            [("M", "customers/c7k2mq.yaml"), ("M", "customers/c8k2mq.yaml")],
            [("D", "customers/c7k2mq.yaml")],
            [("M", "customers/README.md")],
            [("M", "catalogue/boxes.json")],
            [("M", "customers/c7k2mq.yml")],
            [("M", "customers/sub/c7k2mq.yaml")],
            [("M", "customers/cIL0Oq.yaml")],
            [("M", ".github/workflows/ci.yml")],
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                self.assertTrue(s.problems(BRANCH, changes))

    def test_a_box_delete_changes_the_same_one_file(self):
        delete = "order-runner/removal-44444444-4444-4444-8444-444444444444"
        self.assertEqual(s.problems(delete, [("M", "customers/c7k2mq.yaml")]), [])
        self.assertTrue(s.problems(delete, [("D", "customers/c7k2mq.yaml")]))
        self.assertTrue(s.problems("order-runner/removal-x", [("M", "customers/c7k2mq.yaml")]))

    def test_a_box_resize_changes_the_same_one_file(self):
        resize = "order-runner/resize-44444444-4444-4444-8444-444444444444"
        self.assertEqual(s.problems(resize, [("M", "customers/c7k2mq.yaml")]), [])
        self.assertTrue(s.problems(resize, [("A", "customers/c7k2mq.yaml"), ("M", "x")]))
        self.assertTrue(s.problems("order-runner/grow-44444444-4444-4444-8444-444444444444", [("M", "customers/c7k2mq.yaml")]))

    def test_a_bad_runner_branch_fails(self):
        for ref in ("order-runner/x", "order-runner/", BRANCH + "x"):
            with self.subTest(ref=ref):
                self.assertTrue(s.problems(ref, [("A", "customers/c7k2mq.yaml")]))

    def test_the_runner_uses_the_same_branch_and_file_shapes(self):
        self.assertEqual(r.BRANCH_PREFIX, s.PREFIX)
        self.assertTrue(s.BRANCH.fullmatch(r.BRANCH_PREFIX + "11111111-1111-4111-8111-111111111111"))
        self.assertTrue(r.ACCOUNT_ID.fullmatch("c7k2mq") and s.CUSTOMER_FILE.fullmatch("customers/c7k2mq.yaml"))
        self.assertEqual(r.ACCOUNT_ID.pattern, s.CUSTOMER_FILE.pattern[len("customers/"):-len(r"\.yaml")])


if __name__ == "__main__":
    unittest.main()
