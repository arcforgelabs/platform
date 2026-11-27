#!/usr/bin/env python3
"""Offline proof of platform-tofu-source; no credentials, sudo or provider.

Gate: platform-tofu apply and destroy-target run only a commit that is on
main, in a new root-only folder (#1306 step 1b; the idea and the first tests
are from PR #484). Regressions: a branch name or short commit is accepted, a
commit that is not on main is fetched, a folder is reused, the wrong repo or
a wrong tar reaches OpenTofu, or a GitHub response is printed. Only the
installed-path and GitHub boundaries are substituted: the real
platform-role-self checks the commit and unpacks the tar.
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


def archive(top=None, member="tofu/console/main.tf", link=None):
    top = top or REPO.replace("/", "-") + "-" + SHA
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        info = tarfile.TarInfo(top)
        info.type = tarfile.DIRTYPE
        tar.addfile(info)
        info = tarfile.TarInfo(top + "/" + member)
        if link:
            info.type, info.linkname = tarfile.SYMTYPE, link
            tar.addfile(info)
        else:
            body = b"# selected main fixture\n"
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    stream.seek(0)
    return stream


class TofuSourceTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.base = Path(self.work.name)
        self.dest = self.base / "source"
        self.config = self.base / "runner.json"
        self.config.write_text(json.dumps({"repo": REPO}))
        self.status = "ahead"
        self.floor_status = "ahead"
        self.source = lambda: archive()
        self.api = []
        self.fetches = []
        self.permissions = []
        owner = self

        # The real platform-role-self (on_main, unpack), with GitHub replaced.
        rs = load("platform_role_self", FILES / "platform-role-self")
        rs.CONFIG = str(self.config)

        def github(method, path, token):
            owner.api.append((method, path))
            if path.startswith(f"/repos/{REPO}/compare/{FLOOR}..."):
                return {"status": owner.floor_status}
            return {"status": owner.status}

        def installation_token(permissions):
            owner.permissions.append(permissions)
            return "synthetic-source-token"

        def tarball(repo, token, sha):
            owner.fetches.append((repo, sha))
            return owner.source()

        rs.load = lambda name, path: (types.SimpleNamespace(github=github, installation_token=installation_token)
                                      if name == "platform_github_token" else types.SimpleNamespace(tarball=tarball))
        self.rs = rs
        for p in (patch.object(source, "load_role_self", return_value=rs),
                  patch.object(source.os, "geteuid", return_value=0)):
            p.start()
            self.addCleanup(p.stop)

    def run_main(self, argv):
        output = io.StringIO()
        with contextlib.redirect_stderr(output):
            code = source.main(argv)
        return code, output.getvalue()

    def test_a_commit_on_main_lands_in_a_new_private_folder(self):
        # "identical" is main's newest commit; "ahead" is an older commit on main. Both run.
        for status in ("identical", "ahead"):
            with self.subTest(status=status):
                self.status = status
                dest = self.base / status
                code, said = self.run_main([SHA, str(dest)])
                self.assertEqual(code, 0, said)
                self.assertEqual((dest / "tofu/console/main.tf").read_bytes(), b"# selected main fixture\n")
                self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
                self.assertIn(SHA, said)
        self.assertEqual(self.api, [("GET", f"/repos/{REPO}/compare/{SHA}...main?per_page=1")] * 2)
        self.assertEqual(self.fetches, [(REPO, SHA)] * 2)
        self.assertEqual(self.permissions, [{"contents": "read"}] * 2)

    def test_a_folder_that_exists_is_never_reused(self):
        self.dest.mkdir()
        (self.dest / "planted.tf").write_text("# hostile")
        code, _ = self.run_main([SHA, str(self.dest)])
        self.assertEqual(code, 1)
        self.assertEqual(self.fetches, [])
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["planted.tf"])

    def test_bad_arguments_stop_before_any_request(self):
        bad = [[], [SHA], ["main", str(self.dest)], ["HEAD", str(self.dest)], ["codex/branch", str(self.dest)],
               [SHA[:7], str(self.dest)], [SHA[:-1], str(self.dest)], ["A" * 40, str(self.dest)],
               [SHA + "\n", str(self.dest)], [SHA + ";id", str(self.dest)], [SHA, "relative/source"],
               [SHA, str(self.dest), "extra"], [SHA, str(self.dest), FLOOR[:7]],
               [SHA, str(self.dest), FLOOR, "extra"]]
        for argv in bad:
            with self.subTest(argv=argv), self.assertRaises(SystemExit):
                source.main(argv)
        with patch.object(source.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
            source.main([SHA, str(self.dest)])
        self.assertEqual((self.api, self.fetches, self.permissions), ([], [], []))
        self.assertFalse(self.dest.exists())

    def test_a_commit_that_is_not_on_main_is_never_fetched(self):
        for status in ("behind", "diverged", None):
            with self.subTest(status=status):
                self.status = status
                code, said = self.run_main([SHA, str(self.dest)])
                self.assertEqual(code, 1)
                self.assertIn("on neither main nor a release branch", said)
        self.assertEqual(self.fetches, [])
        self.assertFalse(self.dest.exists())

    def test_a_noexec_mount_stops_before_the_token(self):
        # A provider is a program in the tree; on a noexec mount it cannot start.
        flags = os.statvfs(self.base).f_flag | os.ST_NOEXEC
        with patch.object(source.os, "statvfs", return_value=types.SimpleNamespace(f_flag=flags)):
            code, said = self.run_main([SHA, str(self.dest)])
        self.assertEqual(code, 1)
        self.assertIn("noexec", said)
        self.assertEqual((self.api, self.fetches, self.permissions), ([], [], []))
        self.assertFalse(self.dest.exists())

    def test_a_commit_behind_the_floor_is_never_fetched(self):
        # The floor is the last commit applied to the state (#1312): the commit must be ahead of it.
        for status in ("behind", "identical", "diverged", None):
            with self.subTest(status=status):
                self.floor_status = status
                code, said = self.run_main([SHA, str(self.dest), FLOOR])
                self.assertEqual(code, 1)
                self.assertIn("not ahead of", said)
                self.assertIn(f"PLATFORM_TOFU_OLDER_COMMIT={SHA}", said)
        self.assertIn(("GET", f"/repos/{REPO}/compare/{FLOOR}...{SHA}?per_page=1"), self.api)
        self.assertEqual(self.fetches, [])
        self.assertFalse(self.dest.exists())

    def test_a_commit_ahead_of_the_floor_or_the_floor_itself_runs(self):
        code, said = self.run_main([SHA, str(self.base / "ahead"), FLOOR])
        self.assertEqual(code, 0, said)
        code, said = self.run_main([SHA, str(self.base / "same"), SHA])
        self.assertEqual(code, 0, said)
        # The floor itself needs no second compare.
        self.assertEqual([p for _, p in self.api if "/compare/" + FLOOR in p or "/compare/" + SHA + "..." + SHA in p],
                         [f"/repos/{REPO}/compare/{FLOOR}...{SHA}?per_page=1"])
        self.assertEqual(len(self.fetches), 2)

    def test_another_repository_stops_before_the_token(self):
        self.config.write_text(json.dumps({"repo": "other/platform"}))
        code, _ = self.run_main([SHA, str(self.dest)])
        self.assertEqual(code, 1)
        self.assertEqual((self.api, self.fetches, self.permissions), ([], [], []))
        self.assertFalse(self.dest.exists())

    def test_a_wrong_tar_never_leaves_source_outside_the_folder(self):
        for n, make in enumerate((lambda: archive(top="arcforgelabs-platform-" + "b" * 40),
                                  lambda: archive(member="../../escape"),
                                  lambda: archive(member="outside", link="/etc/shadow"))):
            with self.subTest(n=n):
                self.source = make
                dest = self.base / f"wrong-{n}"
                code, _ = self.run_main([SHA, str(dest)])
                self.assertEqual(code, 1)
                self.assertFalse((dest / "tofu").exists())
                self.assertFalse((dest / "outside").is_symlink())
        self.assertFalse((self.base / "escape").exists())
        self.assertFalse((self.base.parent / "escape").exists())

    def test_a_transport_error_prints_only_its_type(self):
        def unavailable():
            raise OSError("synthetic-secret-url-must-not-escape")
        self.source = unavailable
        code, said = self.run_main([SHA, str(self.dest)])
        self.assertEqual(code, 1)
        self.assertNotIn("synthetic-secret", said)
        self.assertIn("OSError", said)
        self.assertEqual(len(self.fetches), 1)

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
