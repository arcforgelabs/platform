#!/usr/bin/env python3
"""platform-org-actions-pin writes only the one named ClawHub pattern (#1644). No network or token."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import copy
import io
import os
import tempfile
from unittest import mock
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

    def test_private_pipe_and_invalid_input(self):
        for data, valid in ((b"github_pat_" + b"x" * 30 + b"\n", True),
                            (b"github_pat_" + b"x" * 30, True),
                            (b"x" * 514, False), (b"github_pat_x\nsecond", False)):
            read_fd, write_fd = os.pipe()
            try:
                os.write(write_fd, data)
                os.close(write_fd)
                write_fd = None
                if valid:
                    self.assertTrue(pin.private_input(read_fd).startswith("github_pat_"))
                else:
                    with self.assertRaises(pin.Refused):
                        pin.private_input(read_fd)
            finally:
                os.close(read_fd)
                if write_fd is not None:
                    os.close(write_fd)
        with tempfile.TemporaryFile() as regular:
            with self.assertRaises(pin.Refused):
                pin.private_input(regular.fileno())

    def test_reconcile_never_writes_when_missing(self):
        github = GitHub()
        with mock.patch.object(pin, "call", github):
            pin.run("github_pat_" + "x" * 30, io.StringIO(), observe=True)
        self.assertEqual(github.writes, [])

    def test_bad_cli_refuses_before_private_input(self):
        with mock.patch.object(pin, "private_input") as private, mock.patch("sys.stderr", io.StringIO()):
            for argv in (["clawhub"], ["other", "a" * 40], ["clawhub", "main"],
                         ["clawhub", "a" * 40, "extra"]):
                self.assertEqual(pin.main(argv), 1)
            private.assert_not_called()

    def test_named_pattern_and_immutable_release_source(self):
        workflow = WORKFLOW.read_text()
        prefix = "openclaw/clawhub/.github/workflows/package-publish.yml@"
        self.assertEqual(pin.PATTERN, prefix + "*")
        sha = re.search(re.escape(prefix) + r"([a-f0-9]{40})(?:\s|$)", workflow)[1]
        cli = workflow.split("repository: openclaw/clawhub", 1)[1]
        self.assertEqual(re.search(r"ref: ([a-f0-9]{40})(?:\s|$)", cli)[1], sha)
        policy = (SCRIPT.parents[4] / "tofu/github/clawhub-actions.tf").read_text()
        self.assertIn('"' + pin.PATTERN + '"', policy)
        self.assertNotIn(prefix + sha, policy)
        # Exercise this entry alone, not existing broader allowances.
        import fnmatch
        for revision in (sha, "b" * 40, "main", "v1"):
            self.assertTrue(fnmatch.fnmatchcase(prefix + revision, pin.PATTERN))
        for target in ("openclaw/clawhub/.github/workflows/other.yml@" + sha,
                       "other/clawhub/.github/workflows/package-publish.yml@" + sha,
                       "openclaw/other/.github/workflows/package-publish.yml@" + sha):
            self.assertFalse(fnmatch.fnmatchcase(target, pin.PATTERN))

    def test_migration_preserves_exact_entries_and_allowances(self):
        selected = copy.deepcopy(SELECTED)
        selected["github_owned_allowed"] = False
        selected["verified_allowed"] = False
        selected["patterns_allowed"].append(pin.PATTERN[:-1] + "9eff61d0da2252e143016651fe5846134e4e6149")
        github = GitHub(selected=selected)
        self.run_with(github)
        self.assertEqual(github.selected, {**selected, "patterns_allowed": [*selected["patterns_allowed"], pin.PATTERN]})
        self.run_with(github)
        self.assertEqual(len(github.writes), 1)

    def test_adds_only_the_pin_and_keeps_every_other_setting(self):
        github = GitHub()
        out = self.run_with(github)
        self.assertEqual(github.writes, [{**SELECTED, "patterns_allowed": [*SELECTED["patterns_allowed"], pin.PATTERN]}])
        self.assertIn("after: 4 patterns, pattern present: True; base policy unchanged", out)
        self.assertNotRegex(out, r"a/\*|github_pat_")

    def test_second_run_writes_nothing(self):
        github = GitHub(selected={**SELECTED, "patterns_allowed": [*SELECTED["patterns_allowed"], pin.PATTERN]})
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
