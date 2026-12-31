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
import re
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import textwrap
import time
import unittest
from contextlib import closing

real_sleep = time.sleep
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("restore_test", os.path.join(HERE, "..", "files", "restore-test.py"))
rt = importlib.util.module_from_spec(importlib.util.spec_from_loader("restore_test", loader))
loader.exec_module(rt)

FAKE = textwrap.dedent("""\
    from contextlib import closing
    import json, os, shutil, sqlite3, sys, time
    home, seen = os.environ["FAKE_HOME"], os.environ["FAKE_SEEN"]
    a = sys.argv[1:]
    namespace = a[a.index("--namespace") + 1] if "--namespace" in a else "other"
    worktree_name = f".arcforge-{namespace}-worktrees.tar"
    offsite_worktrees = os.path.join(seen, worktree_name)
    supplement = namespace + ".state.tar"
    stopped = os.path.join(home, ".openclaw", supplement)
    saved = os.path.join(seen, supplement)
    def log(*x):
        with open(seen + "/calls", "a") as f: f.write(" ".join(x) + "\\n")
    if a == ["backup", "disable", "--offsite"] and "OPENCLAW_CONFIG_PATH" in os.environ:
        config = json.load(open(os.environ["OPENCLAW_CONFIG_PATH"]))
        assert os.environ["OPENCLAW_STATE_DIR"] != home + "/.openclaw"
        assert config["gateway"]["port"] == int(os.environ["OPENCLAW_GATEWAY_PORT"])
        assert os.environ.get("OPENCLAW_SKIP_CRON") == "1"
        assert "OPENCLAW_GATEWAY_URL" not in os.environ
        log(*a)
        sys.exit(int(os.environ.get("FAKE_DISABLE_RC", "0")))
    if a[:2] == ["backup", "create"]:
        log(*a)
        if "--output" in a:
            import io, tarfile
            source = home + "/.openclaw"
            state = "point/payload/posix/" + source.lstrip("/")
            raw = json.dumps({"archiveRoot": "point", "createdAt": "2026-11-17T06:00:00Z",
                              "assets": [{"kind": "state", "archivePath": state}],
                              "postgresSnapshots": [], "sqliteSnapshots": [{"role": "global"},
                                                                            {"role": "agent"}]}).encode()
            with tarfile.open(a[a.index("--output")+1], "w:gz") as tar:
                item = tarfile.TarInfo("point/manifest.json")
                item.size = len(raw)
                tar.addfile(item, io.BytesIO(raw))
                tar.add(source + "/openclaw.json", arcname=state + "/openclaw.json")
                tar.add(os.environ["FAKE_HISTORY"], arcname=state + "/agents/acme/agent/openclaw-agent.sqlite")
        if os.path.isfile(stopped):
            shutil.copyfile(stopped, saved)
        worktrees = os.path.join(home, ".openclaw", worktree_name)
        if os.path.isfile(worktrees) and not os.environ.get("FAKE_OMIT_WORKTREES"):
            shutil.copyfile(worktrees, offsite_worktrees)
        if "--json" in a:
            if os.environ.get("FAKE_BAD_RECEIPT"):
                print(os.environ["FAKE_BAD_RECEIPT"])
                sys.exit(0)
            print(json.dumps({"verified": True, "skipped": [], "location": {
                "namespace": a[a.index("--namespace") + 1], "name": "offsite",
                "key": "20261117T060000Z-a1b2c3d4.tar.gz", "storedBytes": 500,
            }}))
        sys.exit(0)
    if a[:2] == ["backup", "list"]:
        log(*a)
        print(json.dumps({"namespace": a[a.index("--namespace") + 1], "backups": [] if
                          os.environ.get("FAKE_ARCHIVE_MISSING") else [
                              {"key": "20261117T060000Z-a1b2c3d4.tar.gz", "storedBytes": 500}
                          ]}))
        sys.exit(0)
    if a[:2] == ["backup", "verify"]:
        log(*a); sys.exit(int(os.environ.get("FAKE_VERIFY_RC", "0")))
    if a[:2] == ["backup", "restore"]:
        log(*a[:7]); target = a[a.index("--target") + 1]
        # An import comes from another machine: its state folder is FAKE_SOURCE.
        source = os.environ.get("FAKE_SOURCE", home + "/.openclaw")
        root = "2026-11-04T12-00-00.000Z-openclaw-backup"
        state = os.path.join(root, "payload", "posix", source.lstrip("/"))
        os.makedirs(os.path.join(target, state, "workspace"))
        if os.path.isfile(saved):
            shutil.copyfile(saved, os.path.join(target, state, supplement))
        if os.path.isfile(offsite_worktrees):
            shutil.copyfile(offsite_worktrees, os.path.join(target, state, worktree_name))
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
        history = os.environ.get("FAKE_HISTORY")
        if history:
            dest = os.path.join(target, state, "agents/acme/agent")
            os.makedirs(dest)
            shutil.copyfile(history, os.path.join(dest, "openclaw-agent.sqlite"))
        fixture = os.environ.get("FAKE_KNOWLEDGE")
        if fixture:
            state_dir = os.path.join(target, state)
            vault_id = "11111111-1111-4111-8111-111111111111"
            store = f"knowledge/stores/{vault_id}"
            vault = f"{store}/vault"
            os.makedirs(os.path.join(state_dir, vault, "private"))
            with open(os.path.join(state_dir, "knowledge/registry.id"), "w") as f:
                f.write("registry-id")
            with closing(sqlite3.connect(os.path.join(state_dir, "knowledge/registry.sqlite"))) as db, db:
                db.executescript('''
                    CREATE TABLE meta(key, value);
                    INSERT INTO meta VALUES ('registry_id', 'registry-id');
                    CREATE TABLE stores(vault_id, root, state_path, state);
                ''')
                db.execute("INSERT INTO stores VALUES (?, ?, ?, 'ready')",
                           (vault_id, f"{source}/{vault}", f"{source}/{store}/state.sqlite"))
            manifest = {"format": "knowledge-vault-v2", "vaultId": vault_id,
                        "generation": 1, "publicationId": "22222222-2222-4222-8222-222222222222"}
            with open(os.path.join(state_dir, vault, "vault.json"), "w") as f:
                json.dump(manifest, f)
            if fixture == "different-publication":
                manifest["generation"] = 0
            with closing(sqlite3.connect(os.path.join(state_dir, store, "state.sqlite"))) as db, db:
                db.executescript("CREATE TABLE identities(agent_key, manifest); CREATE TABLE mutations(state);")
                db.execute("INSERT INTO identities VALUES (?, ?)", (f"store:{vault_id}", json.dumps(manifest)))
            cfg["plugins"] = {"entries": {"lossless-claw": {"config": {"dbPath": f"{source}/history.db"}}}}
            files_dir = os.path.join(state_dir, "lcm-files")
            os.makedirs(files_dir)
            if fixture == "linked-file":
                os.symlink(os.path.join(home, ".openclaw", "openclaw.json"),
                           os.path.join(files_dir, "1.txt"))
            elif fixture != "missing-file":
                with open(os.path.join(files_dir, "1.txt"), "wb") as f:
                    f.write(b"synthetic")
            with closing(sqlite3.connect(os.path.join(state_dir, "history.db"))) as db, db:
                db.executescript('''
                    CREATE TABLE conversations(id);
                    CREATE TABLE messages(id);
                    CREATE TABLE summaries(id);
                    CREATE TABLE large_files(storage_uri, byte_size);
                    INSERT INTO conversations VALUES (1);
                    INSERT INTO messages VALUES (1);
                    INSERT INTO summaries VALUES (1);
                ''')
                db.execute("INSERT INTO large_files VALUES (?, 9)", (f"{source}/lcm-files/1.txt",))
        open(os.path.join(target, state, "openclaw.json"), "w").write(json.dumps(cfg))
        open(os.path.join(target, state, "secrets.json"), "w").write("{}")
        assets = [{"kind": "state", "sourcePath": source, "archivePath": state},
                  {"kind": "workspace", "sourcePath": source + "/workspace", "archivePath": state + "/workspace"}]
        if os.environ.get("FAKE_OUTSIDE"):
            assets.append({"kind": "workspace", "sourcePath": "/srv/work", "archivePath": root + "/payload/posix/srv/work"})
        manifest = {"archiveRoot": root, "createdAt": "2026-11-17T06:00:00Z", "assets": assets,
                    "postgresSnapshots": [], "sqliteSnapshots": [{"role": "global"}, {"role": "agent"}]}
        json.dump(manifest, open(os.path.join(target, root, "manifest.json"), "w"))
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

    def restore(self, point="20261116T060000Z-d4c3b2a1.tar.gz"):
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            rc = rt.main(["--namespace", "prod-gw-c0test-01", "--port", "19789", "--point", point, "--switch"])
        return rc, out[-1]

    def calls(self):
        with open(os.path.join(self.seen, "calls")) as f:
            return f.read().splitlines()

    def leftovers(self):
        return [d for d in os.listdir(self.home) if d.startswith(".openclaw-restore-")]



def seed_history(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE session_nodes(session_key,current_session_id);
            INSERT INTO session_nodes VALUES ('chat','s');
            CREATE TABLE transcript_events(session_id,seq,event_json,event_zstd,message_role,created_at);
            INSERT INTO transcript_events VALUES ('s',1,'private fixture',NULL,'user',1);
            CREATE TABLE transcript_event_identities(session_id,seq,event_id,event_type,parent_id);
            INSERT INTO transcript_event_identities VALUES ('s',1,'m','message',NULL);
            CREATE TABLE session_transcript_active_events(
                session_id,active_position,event_seq,message_position,context_eligible);
            INSERT INTO session_transcript_active_events VALUES ('s',0,1,0,1);
            CREATE TABLE session_transcript_archives(session_id);
            CREATE TABLE session_transcript_cold_archives(session_id);
        """)


class HistoryChecks(Fixture):
    POINT = "20261117T060000Z-a1b2c3d4.tar.gz"
    NS = "prod-gw-c0test-01"

    def setUp(self):
        super().setUp()
        agent = rt.Path(rt.LIVE) / "agents/acme/agent"
        agent.mkdir(parents=True)
        self.db = agent / "openclaw-agent.sqlite"
        seed_history(self.db)
        self.copy = rt.Path(self.seen) / "history.sqlite"
        shutil.copyfile(self.db, self.copy)
        os.environ["FAKE_HISTORY"] = str(self.copy)

    def audit(self, mode="scheduled"):
        with mock.patch("builtins.print") as output:
            rc = rt.main(["--namespace", self.NS, "--history", mode])
        line = output.call_args.args[0]
        self.assertNotIn("private fixture", line)
        return rc, json.loads(line)

    def test_schedule_captures_the_upload_without_restore_or_pruning(self):
        self.assertEqual(self.audit("capture"), (0, {"result": "captured", "point": self.POINT,
                                                    "history": {"status": "matched", "stores": 1, "messages": 1}}))
        receipt = rt.history_receipt(self.NS, self.POINT).with_suffix(".capture")
        saved = json.loads(receipt.read_text())
        self.assertEqual(saved["creation"]["point"], self.POINT)
        self.assertEqual(saved["creation"]["stored_bytes"], 500)
        self.assertEqual(receipt.stat().st_mode & 0o777, 0o600)
        self.assertFalse(list(rt.Path(self.home).glob(".capture-*")))
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("backup create --verify --to offsite", self.calls()[0])
        self.assertNotIn("--keep", self.calls()[0])

    def test_schedule_rejects_a_changed_transcript_even_when_no_skips_reported(self):
        with closing(sqlite3.connect(self.copy)) as db, db:
            db.execute("UPDATE transcript_events SET event_json='changed'")
        self.assertEqual(self.audit("capture")[0], 1)
        self.assertFalse(rt.history_receipt(self.NS, self.POINT).with_suffix(".capture").exists())

    def test_schedule_rejects_omitted_chats(self):
        os.environ["FAKE_BAD_RECEIPT"] = json.dumps({
            "verified": True, "location": {"key": self.POINT, "name": "offsite", "namespace": self.NS,
                                            "storedBytes": 10},
            "skipped": [{"sourcePath": "agent/sessions/private fixture.jsonl", "reason": "volatile"}]})
        self.assertEqual(self.audit("capture")[0], 1)
        self.assertFalse(rt.history_receipt(self.NS, self.POINT).with_suffix(".capture").exists())
        self.assertFalse(list(rt.Path(self.home).glob(".capture-*")))

    def test_timer_restores_exactly_once_without_upload_or_gateway(self):
        rc, result = self.audit()
        self.assertEqual((rc, result["history"]), (0, {"status": "matched", "stores": 1, "messages": 1}))
        self.assertEqual(self.audit()[1]["history"]["status"], "already checked")
        listed = f"backup list --from offsite --namespace {self.NS} --json"
        self.assertEqual(self.calls(), [listed, f"backup restore --from offsite --namespace {self.NS} {self.POINT}", listed])
        self.assertFalse((rt.Path(self.seen) / "gateway.json").exists())
        self.assertFalse(list(rt.Path(self.home).glob(".openclaw-history-*")))

    def test_manual_backup_reads_its_own_upload_and_detects_later_tampering(self):
        self.assertEqual(self.audit("now")[0], 0)
        self.assertIn(self.POINT, self.calls()[1])
        inventory = json.loads(rt.history_receipt(self.NS, self.POINT).with_suffix(".capture").read_text())
        self.assertEqual(inventory["point"], self.POINT)
        self.assertEqual(inventory["postgresSnapshots"], [])
        self.assertNotIn(self.home, str(inventory))
        with closing(sqlite3.connect(self.copy)) as db, db:
            db.execute("UPDATE transcript_events SET event_json='changed'")
        rc, result = self.restore(self.POINT)
        self.assertEqual(rc, 1)
        self.assertIn("recorded backup", result["reason"])
        self.assertFalse((rt.Path(self.seen) / "gateway.json").exists())

    def test_creation_result_must_rule_out_omitted_transcripts(self):
        upload = dict(verified=True, location=dict(namespace=self.NS, key=self.POINT, storedBytes=500, name="offsite"))
        for skipped in (None, [{"sourcePath": "/agent/sessions/chat.jsonl", "reason": "volatile"}],
                        [{"sourcePath": "/workspace/notes", "reason": "vanished"}]):
            with self.subTest(skipped=skipped):
                self.assertIsNone(rt.creation_evidence(dict(upload, skipped=skipped), self.NS, self.POINT))
        self.assertIsNone(rt.creation_evidence(dict(upload, skipped=[]), self.NS, "other"))

    def test_later_appends_do_not_invalidate_the_captured_prefix(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO transcript_events VALUES ('s',2,'later',NULL,'user',1893456000000)")
            db.execute("INSERT INTO transcript_event_identities VALUES ('s',2,'b','message','m')")
            db.execute("INSERT INTO session_transcript_active_events VALUES ('s',1,2,1,1)")
        self.assertEqual(self.audit()[1]["history"]["messages"], 1)
        self.assertEqual(self.restore(self.POINT)[1]["history"]["status"], "matched")

    def test_new_store_after_capture_is_excluded_but_missing_older_store_fails(self):
        new = self.db.parents[2] / "later/agent/openclaw-agent.sqlite"
        new.parent.mkdir(parents=True)
        shutil.copyfile(self.db, new)
        self.assertEqual(self.audit()[0], 1)
        with closing(sqlite3.connect(new)) as db, db:
            db.execute("UPDATE transcript_events SET created_at=1893456000000")
        self.assertEqual(self.audit()[1]["history"]["stores"], 1)

    def test_missing_tail_before_capture_blocks_receipt(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO transcript_events VALUES ('s',2,'earlier',NULL,'user',2)")
        self.assertEqual(self.audit()[0], 1)
        self.assertFalse(rt.history_receipt(self.NS, self.POINT).exists())

    def test_unreferenced_older_point_allows_legacy_recovery(self):
        with closing(sqlite3.connect(self.copy)) as db, db:
            db.execute("DROP TABLE transcript_events")
        self.assertEqual(self.restore()[1]["history"]["status"], "unreferenced")

    def test_missing_database_blocks_fresh_check_and_can_retry(self):
        with mock.patch.dict(os.environ, FAKE_HISTORY=""):
            self.assertEqual(self.gate()[0], 1)
            self.assertEqual(self.audit()[0], 1)
        self.assertFalse(rt.history_receipt(self.NS, self.POINT).exists())
        self.assertEqual(self.audit()[0], 0)

    def test_logical_damage_even_with_intact_sqlite(self):
        for query in ("DELETE FROM transcript_events", "UPDATE transcript_events SET event_json='edited'",
                      "UPDATE transcript_event_identities SET parent_id='other'",
                      "UPDATE session_nodes SET current_session_id='other'",
                      "DELETE FROM session_transcript_active_events"):
            with self.subTest(query=query):
                shutil.copyfile(self.db, self.copy)
                with closing(sqlite3.connect(self.copy)) as db, db:
                    db.execute(query)
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                rc, result = self.audit()
                self.assertEqual(rc, 1)
                self.assertIn("incomplete", result["reason"])

    def test_cold_and_legacy_stores_do_not_claim_a_match(self):
        with closing(sqlite3.connect(self.copy)) as db, db:
            db.execute("INSERT INTO session_transcript_cold_archives VALUES ('s')")
        self.assertIn("archived chats", self.audit()[1]["reason"])
        shutil.copyfile(self.db, self.copy)
        legacy = rt.Path(rt.LIVE) / "agents/acme/sessions"
        legacy.mkdir()
        (legacy / "old.jsonl").touch()
        self.assertIn("legacy", self.audit()[1]["reason"])



class RestoreGateTests(Fixture):
    def test_bad_upload_receipt_stops_before_restore(self):
        for receipt in ("[]", '{"verified":true,"location":"other"}', json.dumps({
                "verified": True, "location": {"name": "offsite", "namespace": "other",
                                               "storedBytes": 500, "key": "20261117T060000Z-a1b2c3d4.tar.gz"}})):
            with self.subTest(receipt=receipt), mock.patch.dict(os.environ, FAKE_BAD_RECEIPT=receipt):
                rc, result = self.gate()
                self.assertEqual((rc, result["result"]), (1, "failed"))
                self.assertIn("verified key", result["reason"])
                with open(os.path.join(self.seen, "calls")) as f:
                    self.assertNotIn("backup restore", f.read())

    def test_a_fresh_backup_restores_and_answers_as_a_quiet_throwaway_gateway_then_is_removed(self):
        rc, result = self.gate()
        self.assertEqual((rc, result["result"]), (0, "ok"), result)
        self.assertEqual((result["assets"], result["agents"]), (2, 1))
        with open(os.path.join(self.seen, "calls")) as f:
            calls = f.read().splitlines()
        self.assertEqual(calls[0], "backup create --verify --to offsite --namespace prod-gw-c0test-01 --json")
        self.assertEqual(calls[1], "backup restore --from offsite --namespace prod-gw-c0test-01 20261117T060000Z-a1b2c3d4.tar.gz")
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


class RecoveryInspectionTests(Fixture):
    POINT = "20261117T060000Z-a1b2c3d4.tar.gz"

    def inspect(self, point=POINT, extra=()):
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            rc = rt.main(["--namespace", "prod-gw-c0test-01", "--point", point, "--inspect-only", *extra])
        self.assertFalse(os.path.exists(os.path.join(self.seen, "gateway.json")))
        self.assertFalse(any(d.startswith(".openclaw-inspect-") for d in os.listdir(self.home)))
        return rc, out[-1]

    def test_restores_one_exact_point_and_checks_both_plugins(self):
        os.environ["FAKE_KNOWLEDGE"] = "complete"
        other_restore = os.path.join(self.home, ".openclaw-restore-in-progress")
        os.mkdir(other_restore)
        rc, result = self.inspect()
        self.assertEqual((rc, result["result"], result["point"]), (0, "ok", self.POINT))
        self.assertEqual(result["inspection"], "storage")
        self.assertEqual(result["knowledge_stores"], 1)
        self.assertEqual(result["lossless"], {"conversations": 1, "messages": 1, "summaries": 1, "files": 1})
        self.assertEqual(self.calls(), [f"backup restore --from offsite --namespace prod-gw-c0test-01 {self.POINT}"])
        self.assertTrue(os.path.isdir(other_restore))

    def test_refuses_a_mismatched_knowledge_publication(self):
        os.environ["FAKE_KNOWLEDGE"] = "different-publication"
        rc, result = self.inspect()
        self.assertEqual(rc, 1)
        self.assertIn("publication do not match", result["reason"])

    def test_refuses_missing_or_linked_lossless_files(self):
        for fixture in ("missing-file", "linked-file"):
            with self.subTest(fixture=fixture), mock.patch.dict(os.environ, FAKE_KNOWLEDGE=fixture):
                rc, result = self.inspect()
                self.assertEqual((rc, result["result"]), (1, "failed"))

    def test_refuses_an_unpinned_point_or_switch_before_restore(self):
        for point, flags in (("latest", ()), ("../backup.tar.gz", ()), (self.POINT, ("--switch",))):
            with self.subTest(point=point, flags=flags):
                rc, result = self.inspect(point, flags)
                self.assertEqual((rc, result["result"]), (1, "failed"))
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))


class NewMachineTests(Fixture):
    def setUp(self):
        super().setUp()
        self.stage = rt.Path(self.home) / ".arcforge-recovery"
        self.job = dict(job="11111111-1111-4111-8111-111111111111",
                        source_id="22222222-2222-4222-8222-222222222222",
                        target_id="33333333-3333-4333-8333-333333333333",
                        target="prod-gw-b4x9tz-01", namespace="prod-gw-c0test-01",
                        point=RecoveryInspectionTests.POINT, account="a" * 32, prefix="saved",
                        expires=int(time.time()) + 600,
                        reader={k: "private-fixture-" + k for k in
                                ("accessKeyId", "secretAccessKey", "sessionToken", "passphrase")})
        with tempfile.TemporaryDirectory(dir=self.home) as target:
            rt.fetch_point(self.job["namespace"], self.job["point"], rt.CLI, target)
            self.job["capture"] = rt.recovery_inventory(target, self.job["namespace"], self.job["point"])
        os.unlink(os.path.join(self.seen, "calls"))
        self.job["capture"]["creation"] = dict(namespace=self.job["namespace"], point=self.job["point"],
                                               stored_bytes=500, skipped_transcripts=0)
        self.job["capture"]["binding"] = {k: self.job[k] for k in
                                          ("source_id", "namespace", "point", "account", "prefix")}
        shutil.rmtree(rt.LIVE)
        identity = mock.patch.object(rt, "destination_identity",
                                     return_value=(self.job["target"], self.job["target_id"]))
        self.identity = identity.start()
        self.addCleanup(identity.stop)
        # Exercise the subprocess boundary with only the CLI stub and its own private environment.
        self.binary = rt.Path(self.seen) / "openclaw"
        self.binary.write_text(f"#!{sys.executable}\nimport os\n"
                               f"os.environ.update(FAKE_HOME={self.home!r}, FAKE_SEEN={self.seen!r})\n"
                               "assert 'ARC_RESTORE_SESSIONTOKEN' in os.environ\n"
                               "assert 'UNRELATED_SECRET' not in os.environ\n" + FAKE)
        self.binary.chmod(0o700)
        self.env_patch = mock.patch.dict(os.environ, PATH=self.seen, UNRELATED_SECRET="private-fixture")
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def invoke(self, transform=None, **changes):
        import io
        job = dict(self.job, **changes)
        order = {k: v for k, v in job.items() if k != "reader"}

        def exchange(recipient):
            request = dict(job=job, recipient=recipient,
                           pin=rt.hashlib.sha256(recipient["certificate"].encode()).hexdigest())
            if transform:
                return transform(request)
            return rt.seal_delivery(request)

        stream = io.BytesIO(json.dumps(order).encode())
        with (mock.patch.object(rt.sys, "stdin", mock.Mock(buffer=stream)),
              mock.patch.object(rt, "exchange_recipient", side_effect=exchange),
              mock.patch.object(rt.os, "geteuid", return_value=1001),
              mock.patch("builtins.print") as output):
            rc = rt.main(["--restore-new-machine"])
        self.assertNotIn("private-fixture", str(output.call_args))
        return rc, json.loads(output.call_args.args[0])

    def test_refuse_unpinned_changed_and_damaged_delivery(self):
        for transform in (lambda r: rt.seal_delivery(dict(r, pin="a" * 64)),
                          lambda r: rt.seal_delivery(dict(r, job=dict(r["job"], expires=r["job"]["expires"]+1))),
                          lambda r: dict(rt.seal_delivery(r), sha256="0" * 64)):
            self.assertEqual(self.invoke(transform)[0], 1)
        self.assertFalse(self.stage.exists())

    def test_private_start_requires_closed_reader_isolation_and_unchanged_stage(self):
        self.assertEqual(self.invoke()[0], 0)
        receipt = json.loads((self.stage / "staged.json").read_text())
        request = dict(receipt, reader_closed=True, expires=self.job["expires"])
        self.binary.write_text(self.binary.read_text().replace("assert 'ARC_RESTORE_SESSIONTOKEN' in",
                                                              "assert 'ARC_RESTORE_SESSIONTOKEN' not in"))
        with (mock.patch.object(rt.os, "geteuid", return_value=1001),
              mock.patch.object(rt.socket, "if_nameindex", return_value=[(1, "lo")]) as interfaces):
            with self.assertRaises(rt.Failed):
                rt.private_boot(dict(request, reader_closed=False))
            interfaces.return_value.append((2, "eth0"))
            with self.assertRaises(rt.Failed):
                rt.private_boot(request)
            interfaces.return_value.pop()
            with self.assertRaises(rt.Failed):
                rt.private_boot(dict(request, sha256="0" * 64))
            self.assertFalse((self.stage / "boot-attempt").exists())
            self.assertEqual(rt.private_boot(request)["result"], "rpc-checked")
            with self.assertRaises(FileExistsError):
                rt.private_boot(request)
        gateway = json.loads((rt.Path(self.seen) / "gateway.json").read_text())
        self.assertFalse(gateway["config"]["plugins"]["enabled"])
        self.assertNotIn("secrets", gateway["config"])
        self.assertFalse(os.path.exists(gateway["env"]["OPENCLAW_STATE_DIR"]))
        self.assertFalse(os.path.lexists(rt.LIVE))

    def test_exact_read_only_restore_leaves_private_copy_without_activation(self):
        self.assertEqual(self.invoke(), (0, {"result": "staged", "assets": 2, "history": "unverified"}))
        self.assertFalse(os.path.lexists(rt.LIVE))
        self.assertEqual({p.name for p in self.stage.iterdir()}, {"state", "staged.json", "attempt.json"})
        receipt = (self.stage / "staged.json").read_text()
        self.assertNotIn("private-fixture", receipt)
        self.assertEqual(json.loads(receipt)["point"], self.job["point"])
        self.assertEqual(self.stage.stat().st_mode & 0o777, 0o700)
        self.assertTrue((self.stage / "state/workspace").is_dir())
        self.assertEqual(self.invoke()[0], 1)
        self.assertEqual(self.calls(), ["backup restore --from offsite --namespace prod-gw-c0test-01 "
                                        "20261117T060000Z-a1b2c3d4.tar.gz"])

    def test_refuse_before_fetch(self):
        for change in (dict(target=self.job["namespace"]), dict(point="latest"), dict(namespace="../other"),
                       dict(target_id=self.job["source_id"]), dict(source_id=self.job["target_id"]),
                       dict(reader={}), dict(expires=0), dict(prefix="../other"),
                       dict(target="prod-gw-c7k2mq-01")):
            with self.subTest(fields=list(change)):
                self.assertEqual(self.invoke(**change)[0], 1)
        rt.Path(rt.LIVE).mkdir()
        self.assertEqual(self.invoke()[0], 1)
        self.assertFalse(self.stage.exists())
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))

    def test_no_native_restore_for_unknown_mixed_or_other_capture(self):
        record = self.job["capture"]
        for capture in ({}, dict(record, creation=dict(record["creation"], skipped_transcripts=1)),
                        dict(record, postgresSnapshots=[{"archivePath": "db.postgres"}]),
                        dict(record, postgresAnchors=[{}]), dict(record, profile="local-companion"),
                        dict(record, sqliteSnapshots=[]), dict(record, binding=dict(record["binding"], point="other")),
                        {k: v for k, v in record.items() if k != "postgresSnapshots"}):
            with self.subTest(keys=list(capture)):
                self.assertEqual(self.invoke(capture=capture)[0], 1)
        self.assertFalse(self.identity.called)
        self.assertFalse(self.stage.exists())
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))

    def test_failed_download_never_falls_back_or_publishes(self):
        self.binary.write_text(f"#!{sys.executable}\nimport sys\nprint('private-fixture', file=sys.stderr)\nsys.exit(1)\n")
        self.assertEqual(self.invoke()[0], 1)
        self.assertEqual([p.name for p in self.stage.iterdir()], ["attempt.json"])
        self.assertEqual(self.invoke()[0], 1)
        self.assertFalse(os.path.lexists(rt.LIVE))

    def test_exact_history_survives_sealed_restore(self):
        root = rt.Path(self.seen)
        db = root / "agents/acme/agent/openclaw-agent.sqlite"
        db.parent.mkdir(parents=True)
        seed_history(db)
        (root / "openclaw.json").write_text(json.dumps(self.LIVE_CONFIG))
        self.job["capture"]["history"] = rt.history_snapshot(root)
        self.binary.write_text(self.binary.read_text().replace("import os\n", f"import os\nos.environ['FAKE_HISTORY']={str(db)!r}\n", 1))
        self.assertEqual(self.invoke(), (0, {"result": "staged", "assets": 2, "history": "matched"}))
        self.assertNotIn("private fixture", (self.stage / "staged.json").read_text())

    def test_missing_captured_history_blocks_new_machine(self):
        self.job["capture"]["history"] = dict(stores=1, messages=1, digest="f" * 64)
        self.assertEqual(self.invoke()[0], 1)
        self.assertFalse((self.stage / "staged.json").exists())

    def test_different_manifest_cannot_be_published(self):
        self.job["capture"]["manifest_sha256"] = "e" * 64
        self.assertEqual(self.invoke()[0], 1)
        self.assertEqual(len(self.calls()), 1)
        self.assertFalse((self.stage / "state").exists())

    def test_missing_workspace_blocks_publication(self):
        self.binary.write_text(self.binary.read_text().replace('os.makedirs(os.path.join(target, state, "workspace"))',
                                                              'os.makedirs(os.path.join(target, state))'))
        self.assertEqual(self.invoke()[0], 1)
        self.assertFalse((self.stage / "state").exists())
        self.assertFalse((self.stage / "staged.json").exists())
        self.assertEqual(len(self.calls()), 1)

    def test_expiry_during_fetch_blocks_publication(self):
        def identity():
            if os.path.exists(os.path.join(self.seen, "calls")):
                clock.return_value = self.job["expires"]
            return self.job["target"], self.job["target_id"]
        self.identity.side_effect = identity
        with mock.patch.object(rt.time, "time", return_value=time.time()) as clock:
            self.assertEqual(self.invoke()[0], 1)
        self.assertFalse((self.stage / "state").exists())
        self.assertEqual(len(self.calls()), 1)

    def test_identity_change_blocks_publication(self):
        self.identity.side_effect = [(self.job["target"], self.job["target_id"])] * 2 + [("other", self.job["source_id"])]
        self.assertEqual(self.invoke()[0], 1)
        self.assertEqual([p.name for p in self.stage.iterdir()], ["attempt.json"])
        self.assertEqual(len(self.calls()), 1)



class ArchiveCaptureAndStageTests(Fixture):
    NAMESPACE = "archive-11111111-1111-4111-8111-111111111111"
    POINT = RecoveryInspectionTests.POINT

    def setUp(self):
        super().setUp()
        os.mkdir(os.path.join(self.home, ".arcforge"))
        os.environ["FAKE_KNOWLEDGE"] = "complete"
        self.service_calls = []
        self.epoch = "123"
        self.worktrees = rt.Path(self.home) / "worktrees"
        self.worktrees.mkdir(mode=0o700)
        self.mountinfo = rt.Path(self.home) / "mountinfo"
        self.mountinfo_patch = mock.patch.object(rt, "MOUNTINFO", self.mountinfo)
        self.mountinfo_patch.start()
        self.addCleanup(self.mountinfo_patch.stop)
        self.mount_mode(writable=True)
        worktrees_patch = mock.patch.object(rt, "WORKTREES", self.worktrees)
        worktrees_patch.start()
        self.addCleanup(worktrees_patch.stop)
        self.mount_probe = mock.patch.object(rt, "worktree_mount_verified", return_value=True)
        self.mount_verified = self.mount_probe.start()
        self.addCleanup(self.mount_probe.stop)
        self.service_patch = mock.patch.object(rt, "gateway_service", side_effect=self.service)
        self.service_patch.start()
        self.addCleanup(self.service_patch.stop)
        with tempfile.TemporaryDirectory(dir=self.home) as target:
            rt.fetch_point(self.NAMESPACE, self.POINT, rt.CLI, target)
            state, _, _ = rt.state_asset(target)
            self.digest = rt.fingerprint(rt.Path(state), [rt.Path(state)])
            self.source = rt.Path(self.home) / ".openclaw"
            shutil.copytree(state, self.source, dirs_exist_ok=True)
        os.unlink(os.path.join(self.seen, "calls"))

    def test_reef_move_preserves_latest_hidden_files_and_empty_folders(self):
        folder = self.source / ".notes"
        folder.mkdir()
        (folder / "empty").mkdir()
        (folder / "latest").write_text("newer than private boot")
        (folder / "alias").symlink_to("latest")
        os.link(folder / "latest", folder / "other")
        with rt.stopped_state(rt.REEF_MOVE):
            restored = rt.unpack_stopped(self.source)
        self.assertFalse((self.source / rt.MOVE_FILE).exists())
        self.assertEqual(rt.fingerprint(restored, [restored]), rt.fingerprint(self.source, [self.source]))
        self.assertEqual((restored / ".notes/alias").read_text(), "newer than private boot")

    def test_reef_handover_catches_external_links_before_stop(self):
        (self.source / "outside").symlink_to(self.source.parent / "other")
        with self.assertRaisesRegex(rt.Failed, "nonportable stopped link"):
            rt.prepare_archive(rt.REEF_HANDOVER)
        self.assertNotIn(("disable", "--now"), self.service_calls)
        self.assertFalse((self.source / (rt.REEF_HANDOVER + ".state.tar")).exists())

    def test_reef_move_refuses_escape_and_never_overwrites(self):
        path = self.source / rt.MOVE_FILE
        path.write_text("existing")
        with self.assertRaises(FileExistsError), rt.stopped_state(rt.REEF_MOVE):
            self.fail()
        self.assertEqual(path.read_text(), "existing")
        with rt.tarfile.open(path, "w") as tar:
            tar.addfile(rt.tarfile.TarInfo("../escape"))
        with self.assertRaises(rt.Failed):
            rt.unpack_stopped(self.source)

    def service(self, *args):
        self.service_calls.append(args)
        response = {"is-enabled": "enabled", "is-active": "active"}.get(args[0], "")
        if args[0] == "show":
            response = f"ActiveState=inactive\nUnitFileState=disabled\nActiveEnterTimestampMonotonic={self.epoch}"
        return mock.Mock(returncode=0, stdout=response)

    def mount_mode(self, *, writable):
        mode = "rw" if writable else "ro"
        self.mountinfo.write_text(f"41 38 0:32 / {self.worktrees} {mode},noatime - btrfs /dev/loop7 {mode}\n")

    def capture(self):
        prepared = rt.prepare_archive(self.NAMESPACE)
        self.mount_mode(writable=False)
        try:
            return rt.capture_archive(self.NAMESPACE, rt.CLI)
        except BaseException:
            if not prepared["verified"]:
                self.mount_mode(writable=True)
                rt.resume_after_archive(self.NAMESPACE)
            raise

    def stage(self, digest, storage, point=POINT):
        self.mount_mode(writable=True)
        return rt.stage_archive(self.NAMESPACE, point, digest, rt.CLI, storage)

    def test_capture_stops_then_verifies_one_exact_backup_and_reuses_it_on_retry(self):
        result = self.capture()
        self.assertEqual((result["namespace"], result["point"]), (self.NAMESPACE, self.POINT))
        self.assertIn(("disable", "--now"), self.service_calls)
        self.assertEqual(self.calls(), [
            f"backup create --to offsite --namespace {self.NAMESPACE} --verify --json",
            f"backup restore --from offsite --namespace {self.NAMESPACE} {self.POINT}",
        ])
        self.assertEqual(self.capture(), result)
        self.assertEqual(self.calls()[-2:], [
            f"backup list --from offsite --namespace {self.NAMESPACE} --json",
            f"backup restore --from offsite --namespace {self.NAMESPACE} {self.POINT}",
        ])
        with mock.patch.dict(os.environ, FAKE_ARCHIVE_MISSING="1"):
            with self.assertRaisesRegex(rt.Failed, "archive is missing"):
                self.capture()
        self.epoch = "124"
        with self.assertRaisesRegex(rt.Failed, "reconciliation"):
            self.capture()
        self.assertEqual(len(self.calls()), 5)

    def test_new_worktree_data_blocks_reconfirmation_of_an_empty_archive(self):
        worktree = self.worktrees / "unarchived-worktree"
        self.capture()
        worktree.mkdir()
        with self.assertRaisesRegex(rt.Failed, "missing the worktree payload"):
            self.capture()

    def test_reef_saves_only_idle_unmarked_folder_without_replacement(self):
        folder = self.source.parent / ".arcforge-reef-2779-before-recheck"
        root = self.source
        root.rename(root.with_name("retained"))
        root.mkdir()
        (root / ".cache").write_text("keep")
        unit = mock.Mock(returncode=0, stdout="LoadState=not-found\nActiveState=inactive\nMainPID=0\n")
        # Exercise the restore guard against the host admitted by the separate backup-off task.
        task = Path(HERE).parent / "tasks/reef-backup-off.yml"
        host, = re.findall(r"inventory_hostname == '(prod-gw-[a-z0-9]+-02)'", task.read_text())
        with mock.patch.object(rt.socket, "gethostname", return_value=host), \
                mock.patch.object(rt, "gateway_service", return_value=unit):
            before = rt.reef_idle_folder(root)
            folder.mkdir()
            with self.assertRaises(rt.Failed):
                rt.reef_save_folder(root, before)
            folder.rmdir()
            for name in ("agents", ".arcforge-unarchive.json", "openclaw.json"):
                (root / name).touch()
                with self.assertRaises(rt.Failed):
                    rt.reef_idle_folder(root)
                (root / name).unlink()
            with mock.patch.object(unit, "stdout", "ActiveState=active\nMainPID=22"):
                with self.assertRaises(rt.Failed):
                    rt.reef_idle_folder(root)
            rt.reef_save_folder(root, rt.reef_idle_folder(root))
            self.assertFalse(root.exists())
            self.assertEqual((folder / ".cache").read_text(), "keep")

    def test_reef_snapshot_restores_handover_without_upload_or_later_writes(self):
        self.NAMESPACE = rt.REEF_SNAPSHOT
        key = "20261229T044450Z-01234567.tar.gz"
        (self.source / "note").write_text("saved")
        (self.worktrees / "repo").mkdir()
        (self.worktrees / "repo/head").write_text("saved work")
        with rt.capture_worktree_payload(rt.REEF_HANDOVER), rt.stopped_state(rt.REEF_HANDOVER):
            for path in (self.source / (rt.REEF_HANDOVER + ".state.tar"),
                         rt.worktree_payload_path(self.source, rt.REEF_HANDOVER)):
                shutil.copyfile(path, rt.Path(self.seen) / path.name)
        (self.source / "note").write_text("after cutoff")
        listing = dict(namespace=rt.REEF_HANDOVER, backups=[dict(key=key, storedBytes=500)])
        real = rt.run
        def existing(args, **kwargs):
            self.assertNotEqual(args[1], "create")
            self.assertIn(rt.REEF_HANDOVER, args)
            if args[1] == "list":
                return json.dumps(listing)
            self.assertIn(key, args)
            return real(args, **kwargs)
        with mock.patch.object(rt, "run", side_effect=existing):
            archive = self.capture()
            self.assertEqual(archive["recovery_namespace"], rt.REEF_HANDOVER)
            self.assertEqual(archive["point"], key)
            self.source.rename(self.source.with_name("retained"))
            (self.worktrees / "repo").rename(self.source.with_name("retained-work"))
            self.assertTrue(self.stage(archive["sha256"], "storage.json", key)["staged"])
        self.assertEqual((self.source / "note").read_text(), "saved")
        self.assertEqual((self.worktrees / "repo/head").read_text(), "saved work")

    def test_reef_snapshot_refuses_wrong_or_ambiguous_point_before_stop(self):
        for items in ([], [dict(key=self.POINT, storedBytes=1)], [{}, {}]):
            response = dict(namespace=rt.REEF_HANDOVER, backups=items)
            with mock.patch.object(rt, "run", return_value=json.dumps(response)), self.assertRaises(rt.Failed):
                rt.prepare_archive(rt.REEF_SNAPSHOT)
            self.assertNotIn(("disable", "--now"), self.service_calls)

    def test_reef_move_round_trip_with_latest_files_on_both_disks(self):
        self.NAMESPACE = rt.REEF_HANDOVER
        (self.source / "pointer").symlink_to(self.source / ".latest")
        (self.source / ".latest").write_bytes(b"updated")
        with closing(sqlite3.connect(self.source / "extra.sqlite")) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE records (value text)")
            db.execute("INSERT INTO records VALUES ('recent')")
            db.commit()
        folder = self.worktrees / "repo"
        folder.mkdir()
        (folder / ".git").write_bytes(b"work")
        archive = self.capture()
        self.source.rename(self.source.with_name("old"))
        folder.rename(self.source.with_name("old-work"))
        self.assertTrue(self.stage(archive["sha256"], os.path.join(self.home, "storage.json"))["staged"])
        self.assertEqual((self.source / ".latest").read_bytes(), b"updated")
        self.assertEqual((self.source / "pointer").read_bytes(), b"updated")
        self.assertEqual(os.readlink(self.source / "pointer"), ".latest")
        with closing(sqlite3.connect(self.source / "extra.sqlite")) as db:
            self.assertEqual(db.execute("SELECT value FROM records").fetchone(), ("recent",))
        self.assertEqual((folder / ".git").read_bytes(), b"work")
        self.assertFalse((self.source / rt.MOVE_FILE).exists())

    def test_exact_offsite_point_restores_worktrees_with_agent_state(self):
        worktree = self.worktrees / "git tree"
        worktree.mkdir()
        file = worktree / ".git"
        file.write_bytes(b"gitdir: something\n")
        file.chmod(0o750)
        os.setxattr(file, "user.test", b"retained")
        os.link(file, worktree / "-hardlink")
        (worktree / "link").symlink_to(".git")
        with (worktree / "sparse").open("wb") as stream:
            stream.seek(2 * 1024**2)
            stream.write(b"end")
        archive = self.capture()
        self.assertEqual(archive["worktree_entries"], 5)
        self.assertFalse(rt.worktree_payload_path(self.source, self.NAMESPACE).exists())
        self.assertEqual(self.capture(), archive)
        file.write_bytes(b"changed after verification")
        with self.assertRaisesRegex(rt.Failed, "differs from the stopped worktree"):
            self.capture()

        shutil.rmtree(self.source)
        shutil.rmtree(worktree)
        storage = os.path.join(self.home, "storage.json")
        evidence = self.stage(archive["sha256"], storage)
        self.assertTrue(evidence["staged"])
        self.assertEqual(file.read_bytes(), b"gitdir: something\n")
        self.assertEqual(file.stat().st_mode & 0o777, 0o750)
        self.assertEqual(os.getxattr(file, "user.test"), b"retained")
        self.assertTrue((worktree / "-hardlink").samefile(file))
        self.assertEqual(os.readlink(worktree / "link"), ".git")
        with (worktree / "sparse").open("rb") as stream:
            stream.seek(2 * 1024**2)
            self.assertEqual(stream.read(), b"end")
        self.assertFalse(rt.worktree_payload_path(self.source, self.NAMESPACE).exists())
        self.assertFalse((self.worktrees / rt.WORKTREE_STAGE).exists())
        self.assertFalse(self.stage(archive["sha256"], storage)["staged"])

    def test_missing_worktree_payload_resumes_service_and_writes_no_receipt(self):
        (self.worktrees / "notes").write_text("must be in the backup")
        with mock.patch.dict(os.environ, FAKE_OMIT_WORKTREES="1"):
            with self.assertRaisesRegex(rt.Failed, "missing the worktree payload"):
                self.capture()
        self.assertIn(("enable", "--now"), self.service_calls)
        self.assertFalse(rt.worktree_payload_path(self.source, self.NAMESPACE).exists())
        self.assertFalse((self.source.parent / ".arcforge" / (self.NAMESPACE + ".json")).exists())

    def test_drills_all_three_components_without_the_source_server(self):
        (self.worktrees / "notes").write_text("must survive the restore")
        receipt = self.capture()
        shutil.rmtree(self.source)
        shutil.rmtree(self.worktrees)
        self.service_calls.clear()
        args = ["--namespace", self.NAMESPACE, "--point", self.POINT, "--inspect-only", "--inspect-worktrees"]
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            self.assertEqual(rt.main(args), 0)
            self.assertEqual(self.calls()[-1], f"backup restore --from offsite --namespace {self.NAMESPACE} {self.POINT}")
            (rt.Path(self.seen) / rt.worktree_payload_path(self.source, self.NAMESPACE).name).unlink()
            self.assertEqual(rt.main(args), 1)
        self.assertEqual(out[0]["point"], self.POINT)
        self.assertEqual(out[0]["knowledge_stores"], 1)
        self.assertEqual(out[0]["lossless"]["files"], 1)
        self.assertEqual(out[0]["worktree_entries"], 1)
        self.assertEqual(out[0]["sha256"], receipt["sha256"])
        self.assertEqual(out[1]["reason"], "the offsite copy is missing the worktree payload")
        self.assertEqual(self.service_calls, [])
        self.assertFalse(self.source.exists())
        self.assertFalse(self.worktrees.exists())
        self.assertFalse(any("drill-" in name or ".openclaw-inspect-" in name for name in os.listdir(self.home)))

    def test_worktree_restore_retries_a_partial_promotion_from_the_same_point(self):
        (self.worktrees / "one").write_text("first")
        (self.worktrees / "two").write_text("second")
        archive = self.capture()
        shutil.rmtree(self.source)
        for path in self.worktrees.iterdir():
            path.unlink()

        rename = rt.Path.rename
        def interrupt_second(path, dest):
            if dest == self.worktrees / "two":
                raise OSError("interrupted after the first rename")
            return rename(path, dest)

        with mock.patch.object(rt.Path, "rename", interrupt_second):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.stage(archive["sha256"], self.home)
        self.assertEqual((self.worktrees / "one").read_text(), "first")
        self.assertFalse(self.source.exists())

        self.stage(archive["sha256"], self.home)
        self.assertEqual((self.worktrees / "two").read_text(), "second")
        self.assertFalse((self.worktrees / rt.WORKTREE_STAGE).exists())

    def test_an_empty_but_unmounted_worktree_directory_cannot_pass_archive(self):
        self.mount_verified.return_value = False
        with self.assertRaisesRegex(rt.Failed, "mount and verify"):
            self.capture()
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))
        self.assertEqual(self.service_calls, [])

    def test_a_writable_worktree_mount_cannot_capture_a_removal_receipt(self):
        rt.prepare_archive(self.NAMESPACE)
        with self.assertRaisesRegex(rt.Failed, "required read/write mode"):
            rt.capture_archive(self.NAMESPACE, rt.CLI)
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))

    def test_freeze_locks_the_boot_and_live_mount_until_exact_archive_thaws_it(self):
        fstab = self.worktrees.parent / "fstab"
        entry = f"{rt.WORKTREE_IMAGE} {self.worktrees} btrfs loop,noatime 0 0 # leave the rest of fstab alone\n"
        unrelated = "UUID=root / ext4 defaults 0 1\n"
        fstab.write_text(unrelated + entry)
        record = self.worktrees.parent / "freeze.json"
        def mount(args, **kwargs):
            self.assertEqual(args[-1], str(self.worktrees))
            self.mount_mode(writable=args[2] == "remount,rw")
            return mock.Mock(returncode=0)

        with (mock.patch.object(rt, "FSTAB", fstab), mock.patch.object(rt, "WORKTREE_FREEZE_RECORD", record),
              mock.patch.object(rt.os, "geteuid", return_value=0), mock.patch.object(rt, "sync_filesystem"),
              mock.patch.object(rt.subprocess, "run", side_effect=mount)):
            rt.set_worktree_freeze(self.NAMESPACE, freeze=True)
            self.assertEqual(fstab.read_text(), unrelated + entry.replace("loop,noatime", "loop,noatime,ro"))
            rt.check_archive_worktree_mount(writable=False)
            with self.assertRaisesRegex(rt.Failed, "different archive"):
                rt.set_worktree_freeze("archive-other", freeze=False)
            rt.set_worktree_freeze(self.NAMESPACE, freeze=True)
            rt.set_worktree_freeze(self.NAMESPACE, freeze=False)
            self.assertEqual(fstab.read_text(), unrelated + entry)
            rt.check_archive_worktree_mount(writable=True)
            self.assertFalse(record.exists())

    def check_mount_loss_from_cli(self, *, after_upload):
        rt.prepare_archive(self.NAMESPACE)
        self.mount_mode(writable=False)
        self.mount_verified.side_effect = [True, False] if after_upload else [False]
        out = []
        with mock.patch("builtins.print", lambda line: out.append(json.loads(line))):
            with mock.patch.object(rt, "write_archive_record", wraps=rt.write_archive_record) as writes:
                rc = rt.main(["--namespace", self.NAMESPACE, "--capture-archive"])
        self.mount_verified.side_effect = None
        self.mount_mode(writable=True)
        rt.resume_after_archive(self.NAMESPACE)
        self.assertEqual((rc, out[-1]["result"]), (1, "failed"))
        self.assertIn("mount and verify", out[-1]["reason"])
        self.assertIn(("disable", "--now"), self.service_calls)
        self.assertIn(("enable", "--now"), self.service_calls)
        writes.assert_not_called()

    def test_archive_refuses_a_mount_lost_at_shutdown_before_creating_a_backup(self):
        self.check_mount_loss_from_cli(after_upload=False)
        self.assertFalse(os.path.exists(os.path.join(self.seen, "calls")))

    def test_archive_refuses_a_mount_lost_after_backup_before_publishing_a_receipt(self):
        self.check_mount_loss_from_cli(after_upload=True)
        self.assertEqual(self.calls(), [
            f"backup create --to offsite --namespace {self.NAMESPACE} --verify --json",
            f"backup restore --from offsite --namespace {self.NAMESPACE} {self.POINT}",
        ])

    def test_only_the_configured_loop_image_counts_as_the_mounted_worktree_filesystem(self):
        self.mount_probe.stop()
        fstab = self.worktrees.parent / "fstab"
        fstab.write_text(f"{rt.WORKTREE_IMAGE} {self.worktrees} btrfs loop,noatime 0 0\n")
        devices = self.worktrees.parent / "block"
        backing = devices / "loop7" / "loop" / "backing_file"
        backing.parent.mkdir(parents=True)
        mount = {"source": "/dev/loop7", "fstype": "btrfs", "fsroot": "/", "uuid": "disk-id"}
        probe = mock.Mock(returncode=0, stdout=json.dumps({"filesystems": [mount]}))
        with mock.patch.object(rt, "FSTAB", fstab), mock.patch.object(rt, "BLOCK_DEVICES", devices):
            with mock.patch.object(rt.subprocess, "run", return_value=probe):
                backing.write_text("/var/lib/a-different-disk.img\n")
                self.assertFalse(rt.worktree_mount_verified())
                backing.write_text(rt.WORKTREE_IMAGE + " \n")
                self.assertFalse(rt.worktree_mount_verified())
                backing.write_text(rt.WORKTREE_IMAGE + "\n")
                self.assertTrue(rt.worktree_mount_verified())
                mount["fsroot"] = "/empty-snapshot"
                probe.stdout = json.dumps({"filesystems": [mount]})
                self.assertFalse(rt.worktree_mount_verified())

    def test_labeled_disk_must_be_a_member_of_the_mounted_btrfs(self):
        self.mount_probe.stop()
        root = self.worktrees.parent
        fstab = root / "fstab"
        fstab.write_text(f"LABEL={rt.WORKTREE_LABEL} {self.worktrees} btrfs noatime 0 0\n")
        filesystem = "11111111-2222-4333-8444-555555555555"
        blocks = root / "block"
        labels = root / "labels"
        filesystems = root / "btrfs"
        members = filesystems / filesystem / "devices"
        members.mkdir(parents=True)
        labels.mkdir()
        blocks.mkdir()
        first = blocks / "sda"
        second = blocks / "sdb"
        first.mkdir()
        second.mkdir()
        (labels / rt.WORKTREE_LABEL).symlink_to(first)
        (members / second.name).symlink_to(second)
        mount = {"source": str(second), "fstype": "btrfs", "fsroot": "/", "uuid": filesystem}
        probe = mock.Mock(returncode=0, stdout=json.dumps({"filesystems": [mount]}))
        with mock.patch.object(rt, "FSTAB", fstab), mock.patch.object(rt, "BLOCK_DEVICES", blocks):
            with mock.patch.object(rt, "BTRFS_FILESYSTEMS", filesystems), mock.patch.object(rt, "DISK_LABELS", labels):
                with mock.patch.object(rt.subprocess, "run", return_value=probe):
                    self.assertFalse(rt.worktree_mount_verified())
                    (members / first.name).symlink_to(first)
                    self.assertTrue(rt.worktree_mount_verified())

    def test_bad_knowledge_snapshot_recovers_service_and_writes_no_receipt(self):
        os.environ["FAKE_KNOWLEDGE"] = "different-publication"
        with self.assertRaisesRegex(rt.Failed, "publication do not match"):
            self.capture()
        self.assertIn(("enable", "--now"), self.service_calls)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".arcforge", self.NAMESPACE + ".json")))

    def test_missing_knowledge_document_blocks_capture_even_with_matching_manifests(self):
        private, = self.source.glob("knowledge/stores/*/vault/private")
        (private / "latest.md").write_text("missing from the restored copy")
        with self.assertRaisesRegex(rt.Failed, "backup omits or changes stopped Knowledge"):
            self.capture()
        self.assertIn(("enable", "--now"), self.service_calls)

    def test_cancel_resumes_the_original_service_when_the_backup_is_missing(self):
        self.capture()
        self.mount_mode(writable=True)
        with mock.patch.dict(os.environ, FAKE_ARCHIVE_MISSING="1"):
            self.assertEqual(rt.resume_after_archive(self.NAMESPACE)["result"], "ok")
        self.assertIn(("enable", "--now"), self.service_calls)
        self.assertEqual(rt.resume_after_archive(self.NAMESPACE)["result"], "ok")

    def test_missing_ordinary_agent_state_blocks_capture(self):
        (self.source / "ordinary.md").write_text("workspace data omitted from the backup")
        with self.assertRaisesRegex(rt.Failed, "backup omits or changes stopped workspace"):
            self.capture()
        self.assertIn(("enable", "--now"), self.service_calls)

    def test_sqlite_snapshot_compaction_preserves_the_durable_comparison(self):
        path = self.source / "history.db"
        before = path.read_bytes()
        db = sqlite3.connect(path)
        try:
            db.executescript("CREATE TABLE scratch (value); DROP TABLE scratch; VACUUM;")
        finally:
            db.close()
        self.assertNotEqual(path.read_bytes(), before)
        self.assertEqual(self.capture()["result"], "ok")

    def test_configured_workspace_is_not_treated_as_runtime_scratch(self):
        config = self.source / "openclaw.json"
        content = json.loads(config.read_text())
        workspace = self.source / "tmp" / "custom-workspace"
        content["agents"]["defaults"] = {"workspace": str(workspace)}
        config.write_text(json.dumps(content))
        paths = rt.workspace_paths(self.source)
        before = rt.fingerprint(self.source, [self.source], durable_only=True, workspaces=paths)
        workspace.mkdir(parents=True)
        (workspace / "notes-shm").write_text("durable work")
        after = rt.fingerprint(self.source, [self.source], durable_only=True, workspaces=paths)
        self.assertNotEqual(before, after)

    def test_recovery_comparison_reads_sqlite_text_past_a_nul(self):
        path = self.source / "history.db"
        db = sqlite3.connect(path)
        try:
            db.execute("INSERT INTO messages VALUES (?)", ("prefix\x00before",))
            db.commit()
            before = rt.sqlite_contents(path)
            db.execute("UPDATE messages SET id = ? WHERE typeof(id) = 'text'", ("prefix\x00after",))
            db.commit()
            self.assertNotEqual(rt.sqlite_contents(path), before)
        finally:
            db.close()

    def test_recovery_comparison_hashes_vec0_storage_without_loading_the_extension(self):
        path = self.source / "vectors.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE vectors_info (key TEXT PRIMARY KEY, value);
                CREATE TABLE vectors_chunks (chunk_id INTEGER PRIMARY KEY, validity BLOB);
                CREATE TABLE vectors_rowids (rowid INTEGER PRIMARY KEY, chunk_id INTEGER);
                CREATE TABLE vectors_vector_chunks00 (rowid PRIMARY KEY, vectors BLOB);
                INSERT INTO vectors_vector_chunks00 VALUES (1, X'0102');
                PRAGMA writable_schema = ON;
                INSERT INTO sqlite_schema VALUES
                    ('table', 'vectors', 'vectors', 0,
                     'CREATE VIRTUAL TABLE "vectors" USING vec0(id TEXT PRIMARY KEY, embedding float[2])');
                PRAGMA writable_schema = OFF;
            """)
        before = rt.sqlite_contents(path)
        snapshot = self.source / "snapshot.sqlite"
        with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(snapshot)) as copy:
            source.backup(copy)
        self.assertEqual(rt.sqlite_contents(snapshot), before)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE vectors_vector_chunks00 SET vectors = X'0304'")
        self.assertNotEqual(rt.sqlite_contents(path), before)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TABLE vectors_vector_chunks00")
            db.execute("CREATE TABLE vectors_vector_chunks01 (rowid PRIMARY KEY, vectors BLOB)")
        with self.assertRaisesRegex(rt.Failed, "a durable SQLite database could not be compared"):
            rt.sqlite_contents(path)

    def test_stage_binds_the_replacement_to_one_point_and_never_starts_it(self):
        shutil.rmtree(self.source)
        storage = os.path.join(self.home, "source-storage.json")
        with open(storage, "w") as stream:
            stream.write("{}")
        with self.assertRaisesRegex(rt.Failed, "differs from the verified archive"):
            self.stage("a" * 64, storage)
        evidence = self.stage(self.digest, storage)
        self.assertTrue(evidence["staged"])
        self.assertEqual(self.calls(), [f"backup restore --from offsite --namespace {self.NAMESPACE} {self.POINT}"] * 2)
        self.assertFalse(os.path.exists(os.path.join(self.seen, "gateway.json")))
        self.assertFalse(self.stage(self.digest, storage)["staged"])
        with self.assertRaisesRegex(rt.Failed, "different agent state"):
            self.stage(self.digest, storage, point="20261117T060001Z-a1b2c3d4.tar.gz")


class RestoreSwitchTests(Fixture):
    """platform#1052 Restore: the checked copy goes live, or the box stays as it was."""

    def live(self):
        with open(os.path.join(self.home, ".openclaw", "openclaw.json")) as f:
            return json.load(f)

    def test_a_checked_restore_goes_live_with_its_own_paths_and_the_old_folder_kept(self):
        rc, result = self.restore()
        self.assertEqual((rc, result["result"], result["switched"]), (0, "ok", "20261116T060000Z-d4c3b2a1.tar.gz"))
        calls = self.calls()
        # The safety backup first, then the named key, never latest.
        self.assertEqual(calls[0], "backup create --verify --to offsite --namespace prod-gw-c0test-01 --json")
        self.assertEqual(calls[1], "backup restore --from offsite --namespace prod-gw-c0test-01 20261116T060000Z-d4c3b2a1.tar.gz")
        self.assertEqual(calls[2:], ["backup disable --offsite", "gateway stop", "doctor --fix --non-interactive", "gateway start"])
        self.assertTrue((rt.Path(rt.LIVE) / ".arcforge-backup-off").is_file())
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

    def test_cannot_remove_inherited_schedule_keeps_live_state(self):
        os.environ["FAKE_DISABLE_RC"] = "1"
        rc, _ = self.restore()
        self.assertEqual(rc, 1)
        self.assertNotIn("gateway stop", self.calls())
        self.assertEqual(self.live(), self.LIVE_CONFIG)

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
        self.assertEqual(calls[0], "backup create --verify --to offsite --namespace prod-gw-c0test-01 --json")
        self.assertEqual(calls[1], f"backup verify {self.archive}")
        self.assertTrue(calls[2].startswith(f"backup restore {self.archive} --target {self.home}/.openclaw-restore-"))
        self.assertEqual(calls[3:], ["backup disable --offsite", "gateway stop", "doctor --fix --non-interactive", "gateway start"])
        self.assertTrue((rt.Path(rt.LIVE) / ".arcforge-backup-off").is_file())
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
