#!/usr/bin/env python3
"""Offline tests for the restore gate: python3 -I ansible/roles/openclaw-gateway/tests/test-restore-test.py

A fake `openclaw` stands in for the stock CLI: `backup restore` writes an archive layout as
upstream does (<root>/manifest.json, <root>/payload/posix/<path>), and `gateway` records
what it was started with, then waits until it is stopped.
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import textwrap
import time
import unittest

real_sleep = time.sleep
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("restore_test", os.path.join(HERE, "..", "files", "restore-test.py"))
rt = importlib.util.module_from_spec(importlib.util.spec_from_loader("restore_test", loader))
loader.exec_module(rt)

FAKE = textwrap.dedent("""\
    import json, os, sys, time
    home, seen = os.environ["FAKE_HOME"], os.environ["FAKE_SEEN"]
    a = sys.argv[1:]
    def log(*x):
        with open(seen + "/calls", "a") as f: f.write(" ".join(x) + "\\n")
    if a[:2] == ["backup", "create"]:
        log(*a); sys.exit(0)
    if a[:2] == ["backup", "verify"]:
        log(*a); sys.exit(int(os.environ.get("FAKE_VERIFY_RC", "0")))
    if a[:2] == ["backup", "restore"]:
        log(*a[:7]); target = a[a.index("--target") + 1]
        # An import comes from another machine: its state folder is FAKE_SOURCE.
        source = os.environ.get("FAKE_SOURCE", home + "/.openclaw")
        root = "2026-11-04T12-00-00.000Z-openclaw-backup"
        state = os.path.join(root, "payload", "posix", source.lstrip("/"))
        os.makedirs(os.path.join(target, state, "workspace"))
        agents = json.loads(os.environ.get("FAKE_AGENTS", '{"acme": {}}'))
        cfg = {"agents": {"entries": agents, "defaults": {"workspace": source + "/workspace"}},
               "secrets": {"providers": {"main": {"path": "~/.arcforge/secrets.json"}}},
               "mcp": {"apps": {"sandboxOrigin": "https://c0test-widgets.arcforge.space", "sandboxPort": 18790}},
               "other": "~/.openclaw-other"}
        if "FAKE_SOURCE" in os.environ:
            cfg["gateway"] = {"port": 18789, "bind": "lan", "auth": {"mode": "token"}}
            cfg["plugins"] = {"entries": {"voice-call": {"config": {"apiKey": "sk-not-shown"}}}}
            cfg["channels"] = {"telegram": {"botToken": "123:not-shown"}}
            del cfg["mcp"]
        open(os.path.join(target, state, "openclaw.json"), "w").write(json.dumps(cfg))
        open(os.path.join(target, state, "secrets.json"), "w").write("{}")
        assets = [{"kind": "state", "sourcePath": source, "archivePath": state},
                  {"kind": "workspace", "sourcePath": source + "/workspace", "archivePath": state + "/workspace"}]
        if os.environ.get("FAKE_OUTSIDE"):
            assets.append({"kind": "workspace", "sourcePath": "/srv/work", "archivePath": root + "/payload/posix/srv/work"})
        json.dump({"archiveRoot": root, "assets": assets}, open(os.path.join(target, root, "manifest.json"), "w"))
        sys.exit(0)
    if a[:2] == ["gateway", "--port"]:
        cfg = json.load(open(os.environ["OPENCLAW_CONFIG_PATH"]))
        json.dump({"env": {k: v for k, v in os.environ.items() if k.startswith("OPENCLAW_")}, "config": cfg,
                   "port": a[2], "pid": os.getpid()}, open(seen + "/gateway.json", "w"))
        while True: time.sleep(1)
    if a[:2] == ["gateway", "status"]:
        sys.exit(0 if os.path.exists(seen + "/gateway.json") else 1)
    if a[:1] == ["doctor"] or a[:2] in (["gateway", "stop"], ["gateway", "start"]):
        log(*a)
        live = os.path.join(home, ".openclaw", "openclaw.json")
        if a[:1] == ["doctor"]:
            with open(seen + "/doctor-saw", "w") as f: f.write(open(live).read())
            sys.exit(int(os.environ.get("FAKE_DOCTOR_RC", "0")))
        sys.exit(0)
    sys.exit(9)
""")


class Fixture(unittest.TestCase):
    LIVE_CONFIG = {"agents": {"entries": {"acme": {}}}}

    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.seen = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.home, ".openclaw"))
        with open(os.path.join(self.home, ".openclaw", "openclaw.json"), "w") as f:
            json.dump(self.LIVE_CONFIG, f)
        fake = os.path.join(self.seen, "openclaw.py")
        with open(fake, "w") as f:
            f.write(FAKE)
        self.env = {"FAKE_HOME": self.home, "FAKE_SEEN": self.seen}
        self.patches = [mock.patch.object(rt, "HOME", self.home),
                        mock.patch.object(rt, "LIVE", os.path.join(self.home, ".openclaw")),
                        mock.patch.object(rt, "CLI", [sys.executable, fake]),
                        mock.patch.object(rt.time, "sleep", lambda s: real_sleep(0.2)),
                        mock.patch.dict(os.environ, self.env)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.home)
        shutil.rmtree(self.seen)

    def gate(self):
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            rc = rt.main(["--namespace", "prod-gw-c0test-01", "--port", "19789"])
        return rc, out[-1]

    def restore(self, point="20261117T060000Z-a1b2c3d4.tar.gz"):
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            rc = rt.main(["--namespace", "prod-gw-c0test-01", "--port", "19789", "--point", point, "--switch"])
        return rc, out[-1]

    def calls(self):
        with open(os.path.join(self.seen, "calls")) as f:
            return f.read().splitlines()

    def leftovers(self):
        return [d for d in os.listdir(self.home) if d.startswith(".openclaw-restore-")]



class RestoreGateTests(Fixture):
    def test_a_fresh_backup_restores_and_answers_as_a_quiet_throwaway_gateway_then_is_removed(self):
        rc, result = self.gate()
        self.assertEqual((rc, result["result"]), (0, "ok"), result)
        self.assertEqual((result["assets"], result["agents"]), (2, 1))
        with open(os.path.join(self.seen, "calls")) as f:
            calls = f.read().splitlines()
        self.assertEqual(calls[0], "backup create --verify --to offsite --namespace prod-gw-c0test-01")
        self.assertEqual(calls[1], "backup restore --from offsite --namespace prod-gw-c0test-01 latest")
        with open(os.path.join(self.seen, "gateway.json")) as f:
            gw = json.load(f)
        state = gw["env"]["OPENCLAW_STATE_DIR"]
        self.assertIn(".openclaw-restore-", state)
        self.assertEqual(gw["env"]["OPENCLAW_CONFIG_PATH"], state + "/openclaw.json")
        for switch in ("OPENCLAW_SKIP_CHANNELS", "OPENCLAW_SKIP_CRON", "OPENCLAW_ALLOW_MULTI_GATEWAY"):
            self.assertEqual(gw["env"][switch], "1")
        self.assertEqual(gw["port"], "19789")
        # No path of the throwaway points into the live state folder.
        self.assertEqual(gw["config"]["agents"]["defaults"]["workspace"], state + "/workspace")
        # The keys file is outside the state folder, so no backup holds it: the copy reads the live one.
        self.assertEqual(gw["config"]["secrets"]["providers"]["main"]["path"], "~/.arcforge/secrets.json")
        self.assertEqual(gw["config"]["other"], "~/.openclaw-other")
        # The throwaway never takes the live widget port.
        self.assertNotIn("sandboxPort", gw["config"]["mcp"]["apps"])
        with self.assertRaises(ProcessLookupError):
            os.kill(gw["pid"], 0)
        self.assertEqual(self.leftovers(), [], "the restored folder outlived the gate")

    def test_a_restore_with_other_agents_fails_and_still_cleans_up(self):
        os.environ["FAKE_AGENTS"] = '{"other": {}}'
        rc, result = self.gate()
        self.assertEqual((rc, result["result"]), (1, "failed"))
        self.assertIn("agents", result["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.seen, "gateway.json")), "a throwaway started anyway")
        self.assertEqual(self.leftovers(), [])

    def test_a_folder_left_by_a_killed_run_is_removed_first(self):
        stale = os.path.join(self.home, ".openclaw-restore-old")
        os.makedirs(os.path.join(stale, "payload"))
        rc, _ = self.gate()
        self.assertEqual(rc, 0)
        self.assertEqual(self.leftovers(), [])

    def test_the_folder_goes_even_when_the_gateway_exits_before_it_is_stopped(self):
        with mock.patch.object(rt.os, "killpg", side_effect=ProcessLookupError):
            rc, _ = self.gate()
        self.assertEqual(rc, 0)
        self.assertEqual(self.leftovers(), [])
        with open(os.path.join(self.seen, "gateway.json")) as f:
            os.kill(json.load(f)["pid"], 9)


class RestoreSwitchTests(Fixture):
    """platform#1052 Restore: the checked copy goes live, or the box stays as it was."""

    def live(self):
        with open(os.path.join(self.home, ".openclaw", "openclaw.json")) as f:
            return json.load(f)

    def test_a_checked_restore_goes_live_with_its_own_paths_and_the_old_folder_kept(self):
        rc, result = self.restore()
        self.assertEqual((rc, result["result"], result["switched"]), (0, "ok", "20261117T060000Z-a1b2c3d4.tar.gz"))
        calls = self.calls()
        # The safety backup first, then the named key, never latest.
        self.assertEqual(calls[0], "backup create --verify --to offsite --namespace prod-gw-c0test-01")
        self.assertEqual(calls[1], "backup restore --from offsite --namespace prod-gw-c0test-01 20261117T060000Z-a1b2c3d4.tar.gz")
        self.assertEqual(calls[2:], ["gateway stop", "doctor --fix --non-interactive", "gateway start"])
        live = self.live()
        # The live config has the live paths back, and the widget port it was built with.
        self.assertEqual(live["agents"]["defaults"]["workspace"], self.home + "/.openclaw/workspace")
        self.assertEqual(live["mcp"]["apps"]["sandboxPort"], 18790)
        before = os.path.join(self.home, ".openclaw-before-restore", "openclaw.json")
        with open(before) as f:
            self.assertEqual(json.load(f), {"agents": {"entries": {"acme": {}}}})
        self.assertEqual(self.leftovers(), [])

    def test_a_failed_doctor_puts_the_old_folder_back_and_starts_the_gateway(self):
        os.environ["FAKE_DOCTOR_RC"] = "1"
        rc, result = self.restore()
        self.assertEqual((rc, result["result"]), (1, "failed"))
        self.assertEqual(self.live(), {"agents": {"entries": {"acme": {}}}})
        self.assertEqual(self.calls()[-2:], ["gateway stop", "gateway start"])
        self.assertFalse(os.path.exists(os.path.join(self.home, ".openclaw-before-restore")))
        self.assertEqual(self.leftovers(), [])

    def test_an_older_backup_with_other_agents_may_go_live(self):
        os.environ["FAKE_AGENTS"] = '{"other": {}}'
        rc, _ = self.restore()
        self.assertEqual(rc, 0)
        self.assertEqual(list(self.live()["agents"]["entries"]), ["other"])

    def test_a_restore_names_one_listed_key(self):
        for point in ("latest", "../x.tar.gz"):
            rc, result = self.restore(point)
            self.assertEqual((rc, result["result"]), (1, "failed"))
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))


class ImportTests(Fixture):
    """An uploaded stock archive from another machine becomes this box's agent."""

    LIVE_CONFIG = {"agents": {"entries": {"golden-test": {}}},
                   "gateway": {"port": 18789, "bind": "loopback", "auth": {"mode": "trusted-proxy"}},
                   "mcp": {"apps": {"sandboxPort": 18790}}}

    def setUp(self):
        super().setUp()
        self.archive = os.path.join(self.seen, "import.tar.gz")
        with open(self.archive, "wb") as f:
            f.write(b"stock archive")
        os.environ["FAKE_SOURCE"] = "/home/jordan/.openclaw"
        os.environ["FAKE_AGENTS"] = '{"main": {}}'

    def imp(self, *extra):
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            rc = rt.main(["--namespace", "prod-gw-c0test-01", "--port", "19789", "--archive", self.archive,
                          "--switch", *extra])
        return rc, out[-1]

    def live(self):
        with open(os.path.join(self.home, ".openclaw", "openclaw.json")) as f:
            return json.load(f)

    def test_an_import_verifies_restores_and_goes_live_on_the_box_paths_and_gateway(self):
        rc, result = self.imp()
        self.assertEqual((rc, result["result"], result["imported"]), (0, "ok", "main"), result)
        # Names only: no plugin config or channel token reaches the report.
        self.assertEqual((result["plugins"], result["channels"]), (["voice-call"], ["telegram"]))
        self.assertNotIn("not-shown", json.dumps(result))
        calls = self.calls()
        self.assertEqual(calls[0], "backup create --verify --to offsite --namespace prod-gw-c0test-01")
        self.assertEqual(calls[1], f"backup verify {self.archive}")
        self.assertTrue(calls[2].startswith(f"backup restore {self.archive} --target {self.home}/.openclaw-restore-"))
        self.assertEqual(calls[3:], ["gateway stop", "doctor --fix --non-interactive", "gateway start"])
        with open(os.path.join(self.seen, "gateway.json")) as f:
            throwaway = json.load(f)
        state = throwaway["env"]["OPENCLAW_STATE_DIR"]
        # The other machine's paths point into the restored folder for the check ...
        self.assertEqual(throwaway["config"]["agents"]["defaults"]["workspace"], state + "/workspace")
        self.assertEqual(throwaway["config"]["gateway"]["auth"], {"mode": "trusted-proxy"})
        live = self.live()
        # ... and into this box's state folder once live, with the box's own Gateway and widget port.
        self.assertEqual(live["agents"]["defaults"]["workspace"], self.home + "/.openclaw/workspace")
        self.assertEqual(live["gateway"], self.LIVE_CONFIG["gateway"])
        self.assertEqual(live["mcp"]["apps"]["sandboxPort"], 18790)
        self.assertEqual(list(live["agents"]["entries"]), ["main"])
        self.assertEqual(self.leftovers(), [])

    def test_an_archive_with_two_agents_is_refused_before_the_switch(self):
        os.environ["FAKE_AGENTS"] = '{"main": {}, "work": {}}'
        rc, result = self.imp()
        self.assertEqual((rc, result["result"]), (1, "failed"))
        self.assertIn("2 agents", result["reason"])
        self.assertNotIn("gateway stop", self.calls())
        self.assertEqual(list(self.live()["agents"]["entries"]), ["golden-test"])
        self.assertEqual(self.leftovers(), [])

    def test_an_archive_with_parts_outside_its_state_folder_is_refused(self):
        os.environ["FAKE_OUTSIDE"] = "1"
        rc, result = self.imp()
        self.assertEqual((rc, result["result"]), (1, "failed"))
        self.assertIn("outside the state folder", result["reason"])
        self.assertNotIn("gateway stop", self.calls())

    def test_an_archive_that_fails_stock_verify_changes_nothing(self):
        os.environ["FAKE_VERIFY_RC"] = "1"
        rc, result = self.imp()
        self.assertEqual((rc, result["result"]), (1, "failed"))
        self.assertEqual(self.calls()[-1], f"backup verify {self.archive}")
        self.assertEqual(self.live(), self.LIVE_CONFIG)

    def test_an_import_needs_a_real_file_and_the_switch(self):
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            rc = rt.main(["--namespace", "n", "--port", "1", "--archive", self.archive])
            rc2 = rt.main(["--namespace", "n", "--port", "1", "--archive", "relative.tar.gz", "--switch"])
        self.assertEqual((rc, rc2), (1, 1))
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))


if __name__ == "__main__":
    unittest.main()
