#!/usr/bin/env python3
"""Offline tests for platform-island: python3 -I ansible/roles/gateway-runner/tests/test-platform-island.py"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


ptb = load("platform_island", os.path.join(FILES, "platform-island"))
SHA = "b" * 40


class PlatformIslandTests(unittest.TestCase):
    def test_argv_takes_only_a_mode_a_record_and_a_commit(self):
        with mock.patch.object(ptb.os, "geteuid", return_value=0):
            for argv in ([], ["probe", "main"], ["probe", "Big", "main"], ["probe", "island-run", "dev"],
                         ["plan", "main", "--dry-run"], ["probe", "island-run", SHA, "extra"],
                         ["run", "island-run", "main"], ["sweep", "island-run", "main; rm"], ["plan", "island-run", "main"]):
                with self.assertRaises(SystemExit, msg=argv), contextlib.redirect_stderr(io.StringIO()):
                    ptb.main(argv)

    def test_root_only(self):
        with mock.patch.object(ptb.os, "geteuid", return_value=1000), \
                mock.patch.object(ptb.subprocess, "run") as run:
            with self.assertRaises(SystemExit):
                ptb.main(["plan", "main"])
        run.assert_not_called()

    def test_refused_off_main(self):
        rs, work = self.fake(on_main=False)
        with self.patched(rs, work), mock.patch.object(ptb.subprocess, "run") as run, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ptb.main(["probe", "island-run", SHA]), 1)
        run.assert_not_called()

    def test_runs_the_fixed_step_from_main_with_its_record(self):
        for argv, want in ((["plan", "main"], ["plan"]),
                           (["probe", "901", SHA], ["probe", "--deploy", "901"]),
                           (["sweep", "island-run", "main"], ["sweep", "--deploy", "island-run"])):
            rs, work = self.fake()
            seen = {}

            def run(cmd, **kw):
                seen.update(cmd=cmd, cwd=kw["cwd"], env=kw["env"])
                return types.SimpleNamespace(returncode=0)

            with self.patched(rs, work), mock.patch.object(ptb.subprocess, "run", side_effect=run), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ptb.main(argv), 0)
            dest = os.path.join(work, SHA)
            self.assertEqual(seen["cmd"], ["/usr/bin/python3", "-I", os.path.join(dest, "scripts", "island", "island"), *want])
            self.assertEqual(seen["cwd"], dest)
            with open(os.path.join(dest, "COMMIT")) as f:
                self.assertEqual(f.read().strip(), SHA)
            self.assertEqual(set(seen["env"]), {"PATH", "HOME", "LANG"}, "a key reached the step's argv or env")
            self.assertIn(("island", False), rs.locks)
            self.assertIn(("gateway-role", True), rs.locks)

    def test_show_prints_one_runs_result_only(self):
        results = tempfile.mkdtemp()
        os.makedirs(os.path.join(results, "20261127T050000Z"))
        with open(os.path.join(results, "20261127T050000Z", "result.json"), "w") as f:
            f.write('{"status": "pass"}')
        out = io.StringIO()
        with mock.patch.object(ptb, "RESULTS", results), mock.patch.object(ptb.os, "geteuid", return_value=0), \
                mock.patch.object(ptb.subprocess, "run") as sub, contextlib.redirect_stdout(out):
            self.assertEqual(ptb.main(["show", "20261127T050000Z"]), 0)
        sub.assert_not_called()
        self.assertIn('{"status": "pass"}', out.getvalue())
        with mock.patch.object(ptb.os, "geteuid", return_value=0), self.assertRaises(SystemExit), \
                contextlib.redirect_stderr(io.StringIO()):
            ptb.main(["show", "../../etc"])

    # Helpers

    def fake(self, on_main=True):
        work = tempfile.mkdtemp()
        config = os.path.join(work, "runner.json")
        with open(config, "w") as f:
            json.dump({"repo": "arcforgelabs/platform"}, f)

        class Refused(Exception):
            pass

        def resolve(github, repo, token, ref):
            if not on_main:
                raise Refused("not on main")
            return SHA

        tools = types.SimpleNamespace(
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            # This dispatch fixture replaces hardware, never the child channel.
            require_owner_go=lambda tool, args: None,
            load=lambda name, path: tools, resolve=resolve,
            unpack=lambda stream, dest, tops: os.makedirs(os.path.join(dest, "scripts", "island"), exist_ok=True),
            ROLE_LOCK="gateway-role", locks=[],
        )
        rs.operation_requires_go = lambda *a: False
        rs.installed_source = lambda: types.SimpleNamespace(
            checkout=lambda sha, dest: rs.unpack(None, dest, ("fixture-" + sha,)))
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        return rs, work

    @contextlib.contextmanager
    def patched(self, rs, work):
        with mock.patch.object(ptb, "load_role_self", return_value=rs), \
                mock.patch.object(ptb, "WORK", work), \
                mock.patch.object(ptb.os, "geteuid", return_value=0):
            yield


if __name__ == "__main__":
    unittest.main()
