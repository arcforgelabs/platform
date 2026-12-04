#!/usr/bin/env python3
"""Offline proof of platform-tofu-source; no credentials, sudo or provider.

The source child accepts only a live registered installed owner and a verified
snapshot. Candidate authority cannot fetch code or read a provider credential.
Actual socket/copy/custody/floor flows live in test-platform-job-context and
installation success/old-owner upgrade live in test-approved-source.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import types
import unittest
from unittest.mock import patch

import yaml

ROLE = Path(__file__).resolve().parent.parent
FILES = ROLE / "files"
LOADER = importlib.machinery.SourceFileLoader
SHA = "a" * 40
FLOOR = "f" * 40
REPO = "arcforgelabs/platform"


def load(name, path):
    loader = LOADER(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


source = load("tofu_source", FILES / "platform-tofu-source")


class TofuSourceTests(unittest.TestCase):
    def test_candidate_authority_cannot_fetch_or_read_credentials(self):
        for kind in ("attended", "unknown"):
            rs = types.SimpleNamespace(Refused=ValueError)
            with tempfile.TemporaryDirectory() as folder:
                config = Path(folder, "runner.json")
                config.write_text(json.dumps({"repo": REPO}))
                rs.CONFIG = str(config)
                rs.LIBEXEC = "/not-installed"
                requested = []
                def load(name, path):
                    requested.append(name)
                    if name != "platform_job_context": raise AssertionError("credential/source requested")
                    return types.SimpleNamespace(authorize=lambda **kw: {"authority": {"kind": kind}})
                rs.load = load
                with patch.object(source, "load_role_self", return_value=rs), patch.object(source.os, "geteuid", return_value=0), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(source.main([SHA, folder + "/new"]), 1)
                self.assertEqual(requested, ["platform_job_context"])
                self.assertFalse(Path(folder, "new").exists())

    def test_the_helper_is_on_the_shelf_root_only_and_has_no_sudo_rule(self):
        defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        rows = [t for t in defaults["platform_shelf_tools"] if t["dest"] == "platform-tofu-source"]
        self.assertEqual(rows, [{"src": "ansible/roles/gateway-runner/files/platform-tofu-source",
                                 "dir": "libexec", "dest": "platform-tofu-source", "mode": "0700"}])
        self.assertTrue(os.access(FILES / "platform-tofu-source", os.X_OK))
        for template in (ROLE / "templates").glob("*sudoers*"):
            self.assertNotIn("platform-tofu-source", template.read_text(), template.name)
        # It runs its own shelf's platform-role-self, never a fixed /usr/local path from a shelf.
        shelf = "/opt/platform-tools/releases/" + "c" * 40
        self.assertEqual(source.tools_root(shelf + "/libexec/platform-runner/platform-tofu-source"), shelf)

    def test_platform_tofu_fetches_before_it_reads_a_credential(self):
        """apply and destroy-target: shape check, locks, source, and only then load_env."""
        text = (FILES / "platform-tofu").read_text()
        for name in ("apply", "destroy_target"):
            start = text.index(f"\n{name}() {{")
            body = text[start:text.index("\n}\n", start)]
            order = [body.index(step) for step in ('main_commit "$sha"', "root_only", 'lock "$name"',
                                                   'main_source "$sha" "$stack"', 'load_env apply "$name"', 'cd "$stack"')]
            self.assertEqual(order, sorted(order), name)
        # The other modes keep their form: no commit argument, no fetch.
        for name in ("plan", "raw", "output", "list_outputs", "new_state_key"):
            start = text.index(f"\n{name}() {{")
            self.assertNotIn("main_source", text[start:text.index("\n}\n", start)], name)


if __name__ == "__main__":
    unittest.main()
