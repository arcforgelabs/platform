#!/usr/bin/env python3
"""platform-org-actions-pin writes only the one ClawHub pin (#1644). No network or token."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import copy
import io
from pathlib import Path
import re
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "files" / "platform-org-actions-pin"
loader = SourceFileLoader("pin", str(SCRIPT))
pin = module_from_spec(spec_from_loader("pin", loader))
loader.exec_module(pin)
WORKFLOW = SCRIPT.parents[4] / ".github/workflows/plugin-clawhub-release.yml"
BASE = {"enabled_repositories": "all", "allowed_actions": "selected", "selected_actions_url": "x", "sha_pinning_required": False}
SELECTED = {"github_owned_allowed": True, "verified_allowed": True, "patterns_allowed": ["a/*", "b/c", "d/e@v1"]}


class GitHub:
    """The two organization endpoints, as GitHub answers them."""

    def __init__(self, base=BASE, selected=SELECTED, put_status=204, mangle=None):
        self.base, self.selected = copy.deepcopy(base), copy.deepcopy(selected)
        self.put_status, self.mangle, self.writes = put_status, mangle, []

    def __call__(self, token, method, url, body=None):
        assert token == "github_pat_" + "x" * 30
        if method == "GET" and url == pin.API:
            return 200, copy.deepcopy(self.base)
        if method == "GET" and url == pin.API + "/selected-actions":
            return 200, copy.deepcopy(self.selected)
        assert (method, url) == ("PUT", pin.API + "/selected-actions"), (method, url)
        self.writes.append(copy.deepcopy(body))
        if self.put_status == 204:
            self.selected = copy.deepcopy(body)
            if self.mangle:
                self.mangle(self)
        return self.put_status, None


class OrgActionsPin(unittest.TestCase):
    def run_with(self, github):
        original = pin.call
        pin.call = github
        out = io.StringIO()
        try:
            pin.run("github_pat_" + "x" * 30, out)
        finally:
            pin.call = original
        return out.getvalue()

    def test_pin_matches_the_release_workflow(self):
        self.assertIn(pin.PIN, WORKFLOW.read_text())

    def test_adds_only_the_pin_and_keeps_every_other_setting(self):
        github = GitHub()
        out = self.run_with(github)
        self.assertEqual(github.writes, [{**SELECTED, "patterns_allowed": [*SELECTED["patterns_allowed"], pin.PIN]}])
        self.assertIn("after: 4 patterns, pin present: True; base policy unchanged", out)
        self.assertNotRegex(out, r"a/\*|github_pat_")

    def test_second_run_writes_nothing(self):
        github = GitHub(selected={**SELECTED, "patterns_allowed": [*SELECTED["patterns_allowed"], pin.PIN]})
        self.assertIn("nothing written", self.run_with(github))
        self.assertEqual(github.writes, [])

    def test_refuses_before_writing(self):
        cases = {
            "not selected": GitHub(base={**BASE, "allowed_actions": "all"}),
            "unknown field": GitHub(selected={**SELECTED, "new_field": True}),
            "duplicate": GitHub(selected={**SELECTED, "patterns_allowed": ["a/*", "a/*"]}),
            "not a list": GitHub(selected={**SELECTED, "patterns_allowed": None}),
        }
        for name, github in cases.items():
            with self.subTest(name), self.assertRaises(pin.Refused):
                self.run_with(github)
            self.assertEqual(github.writes, [])

    def test_reports_a_bad_readback(self):
        def drop(github):
            github.selected["patterns_allowed"].remove("a/*")

        def base(github):
            github.base["sha_pinning_required"] = True

        for mangle in (drop, base):
            with self.subTest(mangle.__name__), self.assertRaisesRegex(pin.Refused, "check it before anything else"):
                self.run_with(GitHub(mangle=mangle))
        with self.assertRaisesRegex(pin.Refused, "read both endpoints before any retry"):
            self.run_with(GitHub(put_status=200))

    def test_token_shape(self):
        self.assertTrue(pin.TOKEN.fullmatch("github_pat_" + "A1_" * 20))
        for bad in ("ghp_" + "x" * 36, "github_pat_short", "github_pat_" + "x" * 30 + " extra"):
            self.assertFalse(pin.TOKEN.fullmatch(bad), bad)


if __name__ == "__main__":
    unittest.main()
