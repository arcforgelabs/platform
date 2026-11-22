#!/usr/bin/env python3
"""Offline tests for platform-testbox: python3 -I ansible/roles/gateway-runner/tests/test-platform-testbox.py"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pathlib
import runpy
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


ptb = load("platform_testbox", os.path.join(FILES, "platform-testbox"))
SHA = "b" * 40
CONSOLE = pathlib.Path(__file__).resolve().parents[4] / "scripts/crabbox/boat-console"


class BoatConsoleTests(unittest.TestCase):
    def test_failed_test_reconciles_same_lease_and_refuses_a_second_create(self):
        live = runpy.run_path(str(CONSOLE))["live"]
        calls = []
        homes = []
        stop_results = iter([1, 0])

        def call(args, env, **kwargs):
            calls.append(args)
            self.assertEqual(env["BOX_ORG"], "team_test")
            self.assertNotIn("synthetic-value", args)
            home = pathlib.Path(env["CRABBOX_ASCII_BOX_HOME"])
            self.assertTrue(home.is_dir())
            self.assertNotEqual(home, pathlib.Path(env["HOME"]))
            homes.append(home)
            (home / "synthetic-config").write_text("test credential")
            return types.SimpleNamespace(returncode={"warmup": 0, "run": 29}.get(args[1], 0)
                                         if args[1] != "stop" else next(stop_results))

        with tempfile.TemporaryDirectory() as work, mock.patch.dict(live.__globals__, {
            "STATE": pathlib.Path(work) / "state", "RUNTIME": work,
            "offline_plan": lambda: None, "read_key": lambda: "synthetic-value",
            "organisation": lambda token: "team_test", "call": call,
        }), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "release unconfirmed"):
                live("run", SHA, "12")
            with self.assertRaisesRegex(ValueError, "permits one attempt"):
                live("run", SHA, "13")
            with self.assertRaisesRegex(ValueError, "original commit"):
                live("stop", "a" * 40, "12")
            self.assertEqual(live("stop", SHA, "12"), 0)
            self.assertEqual(live("stop", SHA, "12"), 0)
            self.assertTrue((pathlib.Path(work) / "state/pilot/released").is_file())
            with self.assertRaisesRegex(ValueError, "permits one attempt"):
                live("run", SHA, "13")
            self.assertFalse(any(home.exists() for home in homes))
        self.assertEqual([args[1] for args in calls], ["warmup", "run", "stop", "stop"])
        lease = calls[0][calls[0].index("--lease-id") + 1]
        self.assertEqual(calls[1][calls[1].index("--id") + 1], lease)
        self.assertEqual([calls[2][-1], calls[3][-1]], [lease, lease])

    def test_overlapping_preflight_cannot_admit_two_deploy_records(self):
        live = runpy.run_path(str(CONSOLE))["live"]
        calls = []

        def organisation(_token):
            # Another launcher completes while the first is still in preflight.
            with mock.patch.dict(live.__globals__, {"organisation": lambda _: "team_test"}):
                self.assertEqual(live("run", SHA, "13"), 0)
            return "team_test"

        def call(args, env, **kwargs):
            calls.append(args[1])
            return types.SimpleNamespace(returncode=0)

        with tempfile.TemporaryDirectory() as work, mock.patch.dict(live.__globals__, {
            "STATE": pathlib.Path(work) / "state", "RUNTIME": work,
            "offline_plan": lambda: None, "read_key": lambda: "synthetic-value",
            "organisation": organisation, "call": call,
        }), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "permits one attempt"):
                live("run", SHA, "12")
            with self.assertRaisesRegex(ValueError, "original commit and Deploy record"):
                live("stop", SHA, "12")
        self.assertEqual(calls, ["warmup", "run", "stop"])


class PlatformTestboxTests(unittest.TestCase):
    def test_argv_takes_only_a_mode_a_record_a_commit_and_plan_ids(self):
        with mock.patch.object(ptb.os, "geteuid", return_value=0):
            for argv in ([], ["sweep", "main"], ["sweep", "0", "main"], ["sweep", "12", "dev"],
                         ["plan", "main", "--dry-run"], ["plan", "main", "../x"], ["sweep", "12", SHA, "hetzner-cx22"],
                         ["run", "main"], ["sweep", "12", "main", "vultr-vhp-4c; rm"],
                         ["boat-run", "12", "main"], ["boat-run", "12", SHA, "--keep"],
                         ["boat-stop", "0", SHA], ["boat-plan", "main"]):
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
            self.assertEqual(ptb.main(["sweep", "12", SHA]), 1)
        run.assert_not_called()

    def test_runs_the_fixed_sweep_from_main_with_its_record(self):
        for argv, want in ((["plan", "main"], ["sweep", "--dry-run"]),
                           (["sweep", "901", SHA, "linode-g6-standard-4"],
                            ["sweep", "--deploy", "901", "--only", "linode-g6-standard-4"])):
            rs, work = self.fake()
            seen = {}

            def run(cmd, **kw):
                seen.update(cmd=cmd, cwd=kw["cwd"], env=kw["env"])
                return types.SimpleNamespace(returncode=0)

            with self.patched(rs, work), mock.patch.object(ptb.subprocess, "run", side_effect=run), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ptb.main(argv), 0)
            dest = os.path.join(work, SHA)
            self.assertEqual(seen["cmd"], ["/usr/bin/python3", "-I", os.path.join(dest, "scripts", "testbox", "testbox"), *want])
            self.assertEqual(seen["cwd"], dest)
            with open(os.path.join(dest, "COMMIT")) as f:
                self.assertEqual(f.read().strip(), SHA)
            self.assertEqual(set(seen["env"]), {"PATH", "HOME", "LANG", "ANSIBLE_NOCOLOR"}, "a key reached the sweep's argv or env")
            self.assertIn(("testbox", False), rs.locks)
            self.assertIn(("gateway-role", True), rs.locks)

    def test_boat_routes_only_to_the_reviewed_console_command(self):
        for mode, args in (("plan", []), ("run", ["12"]), ("stop", ["12"])):
            rs, work = self.fake()
            with self.patched(rs, work), mock.patch.object(ptb.subprocess, "run") as run, \
                    contextlib.redirect_stderr(io.StringIO()):
                run.return_value.returncode = 0
                self.assertEqual(ptb.main([f"boat-{mode}", *args, SHA]), 0)
            cmd = run.call_args.args[0]
            self.assertEqual(cmd[2:], [os.path.join(work, SHA, "scripts/crabbox/boat-console"), mode, SHA, *args])
            self.assertNotIn("ASCII_BOX_API_KEY", run.call_args.kwargs["env"])

    def test_show_prints_one_runs_manifests_and_machine_lists_only(self):
        results = tempfile.mkdtemp()
        run = os.path.join(results, "20261105T125803Z")
        os.makedirs(os.path.join(run, "suite"))
        for name, body in (("linode-g6-standard-4.json", '{"status": "pass"}'),
                           ("linode-g6-standard-4.after.txt", "no machines"),
                           ("linode-g6-standard-4.crabbox.yaml", "provider: linode")):
            with open(os.path.join(run, name), "w") as f:
                f.write(body)
        out = io.StringIO()
        with mock.patch.object(ptb, "RESULTS", results), mock.patch.object(ptb.os, "geteuid", return_value=0), \
                mock.patch.object(ptb.subprocess, "run") as sub, contextlib.redirect_stdout(out):
            self.assertEqual(ptb.main(["show", "20261105T125803Z"]), 0)
        sub.assert_not_called()
        self.assertIn('{"status": "pass"}', out.getvalue())
        self.assertIn("no machines", out.getvalue())
        self.assertNotIn("provider: linode", out.getvalue())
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
            load=lambda name, path: tools, resolve=resolve,
            unpack=lambda stream, dest, tops: os.makedirs(os.path.join(dest, "scripts", "testbox"), exist_ok=True),
            ROLE_LOCK="gateway-role", locks=[],
        )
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
