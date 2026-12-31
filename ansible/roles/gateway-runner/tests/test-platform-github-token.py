#!/usr/bin/env python3
"""Offline tests for platform-github-token repos() (#1306 step 7a). No credentials."""
import importlib.machinery
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

FILES = Path(__file__).resolve().parent.parent / "files"
loader = importlib.machinery.SourceFileLoader("platform_github_token", str(FILES / "platform-github-token"))
tool = importlib.util.module_from_spec(importlib.util.spec_from_loader("platform_github_token", loader))
loader.exec_module(tool)
CODE = "arcforgelabs/platform"


class Repos(unittest.TestCase):
    def test_an_old_runner_json_names_the_code_repo_for_all_three(self):
        self.assertEqual(tool.repos({"repo": CODE, "secrets_dir": "/x"}),
                         {"code": CODE, "tracker": CODE, "data": CODE})

    def test_the_tracker_repo_is_a_setting(self):
        got = tool.repos({"repo": CODE, "tracker_repo": "arcforgelabs/platform-private", "data_repo": CODE})
        self.assertEqual(got["tracker"], "arcforgelabs/platform-private")

    def test_the_role_template_writes_both_settings(self):
        template = (FILES.parent / "templates" / "runner.json.j2").read_text()
        defaults = (FILES.parent / "defaults" / "main.yml").read_text()
        for key, var in (("tracker_repo", "platform_tracker_repo"), ("data_repo", "platform_data_repo")):
            self.assertIn(f'"{key}": {var}', template)
            self.assertIn(f'{var}: "{{{{ platform_runner_repo }}}}"', defaults)

    def test_a_bad_name_or_another_owner_is_refused(self):
        for extra in ({"tracker_repo": "arcforgelabs"}, {"tracker_repo": "arcforgelabs/.."},
                      {"tracker_repo": "someone-else/platform"}, {"tracker_repo": 7},
                      {"tracker_repo": "arcforgelabs/platform\n"}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                tool.repos({"repo": CODE, **extra})

    def test_a_data_repo_apart_from_the_code_waits_for_step_9(self):
        with self.assertRaisesRegex(ValueError, "step 9"):
            tool.repos({"repo": CODE, "data_repo": "arcforgelabs/platform-private"})

    def test_split_data_requires_same_owner_and_explicit_reader_support(self):
        config = {"repo": CODE, "data_repo": "arcforgelabs/example-data"}
        self.assertEqual(tool.repos(config, split_data=True)["data"], config["data_repo"])
        with self.assertRaises(ValueError):
            tool.repos(dict(config, data_repo="another/example-data"), split_data=True)

    def test_repos_reads_runner_json_by_default(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump({"repo": CODE}, f)
            f.flush()
            real, tool.CONFIG = tool.CONFIG, f.name
            try:
                self.assertEqual(tool.repos()["data"], CODE)
            finally:
                tool.CONFIG = real


if __name__ == "__main__":
    unittest.main()
