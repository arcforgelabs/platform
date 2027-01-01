#!/usr/bin/env python3
"""Offline tests for platform-batch (piece E). No credentials, sudo or GitHub.

Gate: a run deploys every change merged since the last good run, once, in a
fixed order; a changed file with no map rule, a step outside the no-stop lane
or a step that deletes stops it with nothing run; a failed step keeps the last
good run; the timer runs nothing while it is off; every repo file has a rule.
"""
import base64
import contextlib
import importlib.machinery
import importlib.util
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
import unittest
from unittest import mock

import yaml

FILES = Path(__file__).resolve().parent.parent / "files"
ROLE = FILES.parent
REPO = Path(__file__).resolve().parents[4]
SHA, BASE = "b" * 40, "a" * 40


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


batch = load("platform_batch", FILES / "platform-batch")
forced = load("forced", FILES / "platform-operator-command")
client = load("client", REPO / "scripts/gateway/operator-client.py")
MAP_TEXT = (REPO / "scripts/gateway/batch-map.toml").read_text()
LANES_TEXT = (REPO / "scripts/gateway/lanes.toml").read_text()
RULES = batch.load_map(MAP_TEXT)


class FakeGitHub:
    def __init__(self, status="ahead", paths=(), partial=False, lanes=LANES_TEXT):
        self.status, self.paths, self.partial, self.lanes = status, list(paths), partial, lanes

    def resolve(self, ref):
        return SHA if ref == "main" else ref

    def changes(self, base, sha):
        return self.status, self.paths, self.partial

    def file(self, path, sha):
        return {batch.MAP: MAP_TEXT, batch.LANES: self.lanes}[path]


def lanes_with(**rows):
    lanes = tomllib.loads(LANES_TEXT)["job"]
    lanes.update(rows)
    return "\n".join(f'[job."{k}"]\n' + "\n".join(f"{f} = {json.dumps(v)}" for f, v in row.items()) + "\n" for k, row in lanes.items())


class Plan(unittest.TestCase):
    def plan(self, paths, base=BASE, **kw):
        gh = FakeGitHub(paths=paths, **kw)
        return batch.plan(gh, SHA, (base, base is None), *batch.read_rules(gh, SHA))

    def test_role_batch_cannot_self_declare_no_stop(self):
        p = self.plan(["versions.yaml"], lanes=lanes_with(**{"role-self.run": {"lane": "no-stop"}}))
        self.assertIn("role-run", p["held"])

    def test_docs_only_needs_no_step(self):
        p = self.plan(["docs/tracking.md", "README.md", ".github/workflows/ci.yml"])
        self.assertEqual((p["steps"], p["unknown"], p["held"]), ([], [], []))

    def test_a_role_change_runs_the_role_once(self):
        p = self.plan(["ansible/roles/gateway-runner/files/platform-tofu", "versions.yaml", "scripts/gateway/place-key"])
        self.assertEqual(p["steps"], ["role-run"])

    def test_inventory_runs_the_role_then_the_manager_check_then_the_manager(self):
        p = self.plan(["ansible/inventory/hosts.yml"])
        self.assertEqual(p["steps"], ["role-run", "wazuh-manager-check", "wazuh-manager"])
        self.assertEqual(p["outside"][0]["paths"], ["ansible/inventory/hosts.yml"])

    def test_outside_paths_are_named_and_run_nothing(self):
        p = self.plan(["tofu/console/main.tf", "ansible/roles/openbao/tasks/main.yml"])
        self.assertEqual(p["steps"], [])
        self.assertEqual(sorted(i["count"] for i in p["outside"]), [1, 1])

    def test_a_path_with_no_rule_is_listed(self):
        self.assertEqual(self.plan(["new-top-folder/x"])["unknown"], ["new-top-folder/x"])

    def test_no_last_good_run_runs_every_job_and_a_partial_list_refuses(self):
        self.assertEqual(self.plan([], base=None)["steps"], ["role-run", "wazuh-manager-check", "wazuh-manager"])
        with self.assertRaisesRegex(batch.Refused, "at most 300 changed files"):
            self.plan(["docs/x.md"], partial=True)

    def test_nothing_new_when_the_last_good_run_is_at_or_after_the_commit(self):
        for status in ("identical", "behind"):
            self.assertTrue(self.plan([], status=status)["current"])
        with self.assertRaisesRegex(batch.Refused, "not after the last good run"):
            self.plan([], status="diverged")

    def test_a_step_outside_no_stop_or_that_deletes_is_held(self):
        p = self.plan(["ansible/inventory/hosts.yml"], lanes=lanes_with(**{"wazuh.manager": {"lane": "yubikey"}}))
        self.assertEqual(p["held"], ["role-run", "wazuh-manager-check", "wazuh-manager"])
        p = self.plan(["versions.yaml"], lanes=lanes_with(**{"role-self.run": {"lane": "no-stop", "deletes": True}}))
        self.assertEqual(p["held"], ["role-run"])
        p = self.plan(["versions.yaml"], lanes=LANES_TEXT.replace('[job."role-self.run"]', '[job."role-self.gone"]'))
        self.assertEqual(p["held"], ["role-run"])

    def test_a_top_level_pattern_matches_only_top_level_files(self):
        self.assertTrue(batch.matches("README.md", "*.md"))
        self.assertFalse(batch.matches("new-top-folder/README.md", "*.md"))
        self.assertEqual(self.plan(["new-top-folder/README.md"])["unknown"], ["new-top-folder/README.md"])

    def test_the_compare_reader_keeps_moves_and_refuses_no_list(self):
        def gh(answer):
            g = batch.GitHub.__new__(batch.GitHub)
            g.get = lambda path: answer
            return g
        files = [{"filename": "b"}, {"filename": "c", "previous_filename": "a"}]
        self.assertEqual(gh({"status": "ahead", "files": files}).changes(BASE, SHA), ("ahead", ["a", "b", "c"], False))
        with self.assertRaisesRegex(batch.Refused, "no file list"):
            gh({"status": "ahead"}).changes(BASE, SHA)

    def test_a_bad_map_is_refused(self):
        for text in ('[[rule]]\njobs = ["role-run"]\n', '[[rule]]\npaths = ["x"]\njobs = ["tofu-apply"]\n',
                     '[[rule]]\npaths = ["x"]\noutside = 1\n'):
            with self.assertRaises(batch.Refused):
                batch.load_map(text)


class LargeComparison(unittest.TestCase):
    def setUp(self):
        # Git computes the IDs independently of the batch code. Include a
        # directory with a dotted sibling, a rename, a deletion and a mode change.
        self.listed = [f"docs/{i}.md" for i in range(300)]
        self.answers = {f"/compare/{BASE}...{SHA}?per_page=1":
                        {"status": "ahead", "files": [{"filename": p} for p in self.listed]}}
        self.gh = batch.GitHub.__new__(batch.GitHub)
        self.gh.get = mock.Mock(side_effect=self.answers.__getitem__)
        with tempfile.TemporaryDirectory() as folder:
            def git(*args, data=""):
                return subprocess.check_output(["git", "-C", folder, *args], input=data, text=True).strip()

            git("init", "-q")
            blob = git("hash-object", "-w", "--stdin", data="example")
            for commit, names, mode in ((BASE, ["docs/old.md", "docs/deleted.md"], "100644"),
                                        (SHA, self.listed + ["docs/new.md", "unknown/file"], "100755")):
                git("read-tree", "--empty")
                git("update-index", "--index-info", data="".join(
                    f"100644 {blob}\t{name}\n" for name in names + ["docs.md"]) + f"{mode} {blob}\tversions.yaml\n")
                tree = git("write-tree")
                entries = []
                for line in git("ls-tree", "-rt", tree).splitlines():
                    attrs, path = line.split("\t")
                    mode, kind, oid = attrs.split()
                    entries.append(dict(mode=mode, type=kind, sha=oid, path=path))
                self.answers[f"/git/commits/{commit}"] = {"sha": commit, "tree": {"sha": tree}}
                self.snapshot = dict(sha=tree, tree=entries, truncated=False)
                self.answers[f"/git/trees/{tree}?recursive=1"] = self.snapshot

    def test_every_change_reaches_rules_including_an_unknown_path_beyond_the_limit(self):
        expected = self.listed + ["docs/old.md", "docs/new.md", "docs/deleted.md", "versions.yaml", "unknown/file"]
        self.assertEqual(self.gh.changes(BASE, SHA), ("ahead", sorted(expected), False))
        self.assertEqual(self.gh.get.call_count, 5)
        plan = batch.plan(self.gh, SHA, (BASE, False), RULES, tomllib.loads(LANES_TEXT)["job"])
        self.assertEqual(plan["unknown"], ["unknown/file"])
        self.assertIn("role-run", plan["held"])

    def test_wrong_commit_truncation_omission_mode_drift_and_duplicate_stop_planning(self):
        commit = self.answers[f"/git/commits/{SHA}"]
        entries = self.snapshot["tree"]
        omitted = [e for e in entries if e["path"] != "unknown/file"]
        for item, edits in ((commit, dict(sha=BASE)), (self.snapshot, dict(sha=BASE)),
                            (self.snapshot, dict(tree=omitted)),
                            (self.snapshot, dict(truncated=True)), (self.snapshot, dict(tree=entries[:-1])),
                            (self.snapshot, dict(tree=entries + entries[:1])), (entries[-1], dict(mode="100644"))):
            with self.subTest(fields=list(edits)), mock.patch.dict(item, edits), self.assertRaises(batch.Refused):
                self.gh.changes(BASE, SHA)

    def test_compare_disagreement_refuses_and_divergence_never_uses_the_fallback(self):
        answer = self.answers[f"/compare/{BASE}...{SHA}?per_page=1"]
        answer["files"][0]["filename"] = "docs.md"
        with self.assertRaisesRegex(batch.Refused, "disagree"):
            self.gh.changes(BASE, SHA)
        self.gh.get.reset_mock()
        answer["status"] = "diverged"
        with self.assertRaisesRegex(batch.Refused, "not after"):
            batch.plan(self.gh, SHA, (BASE, False), RULES, {})
        self.gh.get.assert_called_once()


class SuccessReceipt(unittest.TestCase):
    def test_only_private_exact_success_and_verified_install_count_not_role_pin(self):
        with tempfile.TemporaryDirectory() as folder:
            receipt = Path(folder, "success")
            pin = Path(folder, "role")
            pin.write_text(SHA + "\n")
            approved = mock.Mock()
            approved.snapshot.return_value = "verified-retained-source"
            with mock.patch.object(batch.role, "SUCCESS", str(receipt)), mock.patch.object(batch, "ROLE_REF", str(pin)), \
                    mock.patch.object(batch.role, "installed_source", return_value=approved):
                self.assertFalse(batch.successful_role(SHA))
                receipt.write_text(SHA + "\n")
                receipt.chmod(0o600)
                original = batch.os.lstat
                def root(path):
                    values = list(original(path)); values[4] = 0
                    return os.stat_result(values)
                with mock.patch.object(batch.os, "lstat", side_effect=root):
                    self.assertTrue(batch.successful_role(SHA))
                    self.assertFalse(batch.successful_role(BASE))
                    approved.verify_install.assert_called_with("verified-retained-source", SHA)
                    pin.write_text(BASE + "\n")
                    self.assertTrue(batch.successful_role(SHA), "a moved pin must not erase historical verified full-role success")
                    approved.verify_install.side_effect = ValueError("installed bytes differ")
                    self.assertFalse(batch.successful_role(SHA))
                    approved.verify_install.side_effect = None
                    pin.write_text(SHA + "\n")
                    receipt.chmod(0o644)
                    self.assertFalse(batch.successful_role(SHA))


class Run(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.state = Path(work.name) / "state"
        locks = Path(work.name) / "locks"
        for patcher in (mock.patch.object(batch, "STATE", str(self.state)), mock.patch.object(batch, "LOCK_DIR", str(locks)),
                        mock.patch.object(batch, "ROLE_REF", str(Path(work.name) / "role.ref"))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.state.mkdir(mode=0o700)
        self.calls = []

    def good(self, commit, role=""):
        (self.state / "last-good").write_text(json.dumps({"commit": commit, "role": role}))

    HEALTHY = (b"status: done\ntailscaled: active\nwazuh-indexer: active\n"
               b"wazuh-manager: active\nwazuh-dashboard: active\n\nlogs\n")

    def run_batch(self, gh, fail=None, status=HEALTHY):
        def owner(row, **kw):
            self.calls.append(row)
            return subprocess.CompletedProcess(row, 7 if fail and fail in row else 0, stdout=status)
        with mock.patch.object(batch.subprocess, "run", side_effect=owner), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            code = batch.run("hubspot-c9v6zy", SHA, "arc-operator", gh)
        return code, out.getvalue()

    def test_exact_successful_attended_runs_recover_batch_without_candidate_execution(self):
        self.good(BASE)
        Path(batch.ROLE_REF).write_text(SHA + "\n")
        with mock.patch.object(batch, "successful_role", return_value=True), mock.patch.object(batch, "successful_step", return_value=True):
            code, out = self.run_batch(FakeGitHub(paths=["ansible/inventory/hosts.yml"]))
        self.assertEqual(code, 0)
        self.assertEqual([row[1:] for row in self.calls], [["status"]])
        good = json.loads((self.state / "last-good").read_text())
        self.assertEqual(good["commit"], SHA)
        self.assertEqual([step["step"] for step in json.loads(out)["steps"]], ["wazuh-status"])

    def test_installed_role_allows_remaining_no_stop_operations(self):
        self.good(BASE)
        Path(batch.ROLE_REF).write_text(SHA + "\n")
        with mock.patch.object(batch, "successful_role", return_value=True), mock.patch.object(batch, "successful_step", return_value=False):
            code, out = self.run_batch(FakeGitHub(paths=["ansible/inventory/hosts.yml"]))
        self.assertEqual(code, 0)
        self.assertEqual([row[1:] for row in self.calls], [["manager", SHA, "--check"], ["manager", SHA], ["status"]])
        self.assertEqual(json.loads((self.state / "last-good").read_text())["commit"], SHA)

    def test_no_last_good_recovers_from_success_receipts_not_fabricated_state(self):
        Path(batch.ROLE_REF).write_text(SHA + "\n")
        with mock.patch.object(batch, "successful_role", return_value=True), mock.patch.object(batch, "successful_step", return_value=True):
            self.assertEqual(self.run_batch(FakeGitHub())[0], 0)
        self.assertEqual([row[1:] for row in self.calls], [["status"]])
        self.assertEqual(json.loads((self.state / "last-good").read_text())["commit"], SHA)

    def test_failed_status_retries_only_health_before_advancing(self):
        self.good(BASE)
        Path(batch.ROLE_REF).write_text(SHA + "\n")
        gh = FakeGitHub(paths=["ansible/inventory/hosts.yml"])
        with mock.patch.object(batch, "successful_role", return_value=True), \
                mock.patch.object(batch, "successful_step", return_value=False) as complete:
            self.assertEqual(self.run_batch(gh, fail="status")[0], 7)
            self.assertEqual(batch.last_good()["commit"], BASE)
            complete.return_value = True
            self.calls.clear()
            for bad in (b"", self.HEALTHY.replace(b"manager: active", b"manager: failed")):
                self.assertNotEqual(self.run_batch(gh, status=bad)[0], 0)
                self.assertEqual(batch.last_good()["commit"], BASE)
            self.assertEqual(self.run_batch(gh)[0], 0)
            self.assertEqual([row[1:] for row in self.calls], [["status"]] * 3)
            self.assertEqual(batch.last_good()["commit"], SHA)

    def test_failed_or_absent_attended_role_does_not_recover_from_pin_alone(self):
        Path(batch.ROLE_REF).write_text(SHA + "\n")
        with mock.patch.object(batch, "successful_role", return_value=False):
            with self.assertRaisesRegex(batch.Refused, "role-run"):
                self.run_batch(FakeGitHub())
        self.assertEqual(self.calls, [])
        self.assertFalse((self.state / "last-good").exists())

    def test_unknown_files_held_steps_and_deletes_run_nothing(self):
        self.good(BASE)
        for gh, reason in ((FakeGitHub(paths=["versions.yaml", "new-top-folder/x"]), "no rule in batch-map.toml"),
                           (FakeGitHub(paths=["versions.yaml"], lanes=lanes_with(**{"role-self.run": {"lane": "one-sitting"}})), "not in the no-stop lane"),
                           (FakeGitHub(paths=["versions.yaml"], lanes=lanes_with(**{"role-self.run": {"lane": "no-stop", "deletes": True}})), "deletes")):
            with self.subTest(reason=reason), self.assertRaisesRegex(batch.Refused, reason):
                self.run_batch(gh)
        self.assertEqual(self.calls, [])
        self.assertFalse((self.state / "receipts").exists())

    def test_a_role_run_outside_the_batch_makes_every_job_run(self):
        self.good(SHA, role=SHA)
        Path(batch.ROLE_REF).write_text(BASE + "\n")  # a direct role-run at an older commit
        with self.assertRaisesRegex(batch.Refused, "role-run"):
            self.run_batch(FakeGitHub(status="identical"))
        self.assertEqual(self.calls, [])

    def test_after_a_role_drift_the_map_and_the_behind_check_still_hold(self):
        self.good(SHA, role=SHA)
        Path(batch.ROLE_REF).write_text(BASE + "\n")
        with self.assertRaisesRegex(batch.Refused, "no rule in batch-map.toml"):
            self.run_batch(FakeGitHub(paths=["new-top-folder/x"]))
        self.assertEqual(self.run_batch(FakeGitHub(status="behind"))[0], 0)
        self.assertEqual(self.calls, [])
        self.assertEqual(json.loads((self.state / "last-good").read_text())["commit"], SHA)

    def test_nothing_new_runs_nothing(self):
        self.good(SHA)
        self.assertEqual(self.run_batch(FakeGitHub(status="identical"))[0], 0)
        self.assertEqual(self.calls, [])

    def test_docs_only_moves_the_last_good_run_with_no_step(self):
        self.good(BASE)
        self.assertEqual(self.run_batch(FakeGitHub(paths=["docs/x.md"]))[0], 0)
        self.assertEqual((self.calls, json.loads((self.state / "last-good").read_text())["commit"]), ([], SHA))

    def test_two_runs_never_overlap(self):
        held = batch.batch_lock()
        self.addCleanup(os.close, held)
        with mock.patch.object(batch.role, "LOCK_WAIT", 0), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(batch.Refused, "another batch run still holds"):
                batch.batch_lock()

    def test_the_timer_runs_nothing_while_off_or_with_no_record(self):
        with mock.patch.object(batch, "run") as run, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(batch.timer_run(), 0)
            for bad in ("", "0", "Big", "-x"):
                with self.assertRaisesRegex(batch.Refused, "needs the journal"):
                    batch.timer("on", "arc-operator", bad)
            self.assertFalse((self.state / "timer-on").exists())
            (self.state / "timer-on").write_text('{"by": "x"}')
            with self.assertRaisesRegex(batch.Refused, "names no journal"):
                batch.timer_run()
            self.assertEqual(batch.timer("on", "arc-operator", "hubspot-c9v6zy")["timer"]["record"], "hubspot-c9v6zy")
            batch.timer_run()
            run.assert_called_once_with("hubspot-c9v6zy", "main", "timer")
            self.assertEqual(batch.timer("off", "arc-operator"), {"timer": "off"})
            self.assertEqual(batch.timer_run(), 0)
            run.assert_called_once()

    def test_status_hashes_original_bytes_only(self):
        name = "20260101T000000Z-" + BASE[:12] + ".json"
        good = dict(commit=BASE, role=BASE, receipt=name)
        marker = (json.dumps(good, indent=2) + "\n").encode()
        receipt = b'{"result":"good"}\n'
        (self.state / "last-good").write_bytes(marker)
        with mock.patch.object(batch.role, "diagnostic_file", side_effect=[marker, receipt]) as read:
            self.assertEqual(batch.status(FakeGitHub())["evidence"], {
                "last_good_sha256": hashlib.sha256(marker).hexdigest(),
                "receipt_sha256": hashlib.sha256(receipt).hexdigest()})
            self.assertEqual(read.call_args.args[0], str(self.state / "receipts" / name))
            read.reset_mock()
            self.assertIsNone(batch.evidence_hashes(dict(good, receipt="../" + name)))
            read.assert_not_called()
            read.side_effect = [marker, FileNotFoundError()]
            self.assertIsNone(batch.evidence_hashes(good))
            read.side_effect = [b"{}"]
            self.assertIsNone(batch.evidence_hashes(good))

    def test_status_reads_and_changes_nothing(self):
        self.good(BASE)
        before = sorted(p.name for p in self.state.iterdir())
        answer = batch.status(FakeGitHub(paths=["versions.yaml"]))
        self.assertEqual((answer["timer"], answer["main"]["steps"]), ("off", ["role-run"]))
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), before)


class Repo(unittest.TestCase):
    def test_every_repo_file_has_a_rule(self):
        files = subprocess.run(["git", "-C", str(REPO), "ls-files"], capture_output=True, text=True, check=True).stdout.split()
        self.assertGreater(len(files), 100)
        self.assertEqual([f for f in files if batch.rule_for(f, RULES) is None], [])

    def test_every_repo_file_the_gateway_role_reads_runs_the_role(self):
        defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        read = [s["src"] for s in defaults["platform_mint_scripts"] + defaults.get("platform_shelf_tools", [])]
        for task in yaml.safe_load((ROLE / "tasks/clawhub-monitor.yml").read_text()):
            read.extend(item["src"] for item in task.get("loop", []) if isinstance(item, dict))
        for task in (ROLE / "tasks").glob("*.yml"):
            for path in re.findall(r"platform_repo_root \}\}/([^\"' ]+)", task.read_text()):
                if not path.startswith("{{"):  # the mint script list, read above
                    read.append(re.sub(r"\{\{ *item *\}\}|\*", "x", path))
        read += ["ansible/playbooks/gateway-runner.yml", "ansible/inventory/hosts.yml", "versions.yaml"]
        read += [str(p.relative_to(REPO)) for p in ROLE.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
        self.assertGreater(len(read), 40)
        for path in read:
            with self.subTest(path=path):
                self.assertIn("role-run", batch.rule_for(path, RULES).get("jobs", []))

    def test_only_staged_support_files_use_the_customer_role(self):
        prefix = "components/support-session/"
        staged = {"arc-support-lease.py", "arc-support-lease@.service",
                  "arc-staff-terminal@.service", "staff_terminal.py", "host_manager.py", "supervisor.py"}
        rule = batch.rule_for(prefix + "arc-support-lease.py", RULES)
        self.assertIn("customer role", rule["outside"])
        self.assertFalse(rule.get("jobs"))
        self.assertEqual(set(rule["paths"]), {prefix + name for name in staged})
        for name in staged:
            self.assertIs(batch.rule_for(prefix + name, RULES), rule)
        for name in ("arc-support-sshd@.service", "test_supervisor.py", "README.md"):
            other = batch.rule_for(prefix + name, RULES)
            self.assertFalse(other.get("outside") or other.get("jobs"))

    def test_the_security_manager_files_run_the_manager(self):
        read = ["ansible/roles/wazuh-manager/tasks/main.yml", "ansible/roles/security-agent/tasks/main.yml",
                "ansible/playbooks/security-monitoring.yml"]
        for name in ("wazuh-manager", "security-agent"):
            for path in re.findall(r"playbook_dir \}\}/\.\./\.\./([^\"' ]+)", (REPO / f"ansible/roles/{name}/defaults/main.yml").read_text()):
                read.append(path + "/x")
        self.assertIn("secrets/wazuh/x", read)
        self.assertIn("secrets/age-recipients/x", read)
        for path in read:
            self.assertIn("wazuh-manager", batch.rule_for(path, RULES)["jobs"])

    def test_batch_rows_are_the_fixed_menu_rows(self):
        for step in ("role-run", "wazuh-manager-check", "wazuh-manager", "wazuh-status"):
            wire = step if step == "wazuh-status" else f"{step} {SHA}"
            menu = [[os.path.basename(r[0]), *r[1:]] for r in forced.commands(wire)]
            self.assertEqual([[os.path.basename(r[0]), *r[1:]] for r in batch.rows(step, SHA)], menu)

    def test_each_step_takes_the_shelf_that_is_current_when_it_starts(self):
        with tempfile.TemporaryDirectory() as work:
            old, new = Path(work) / "releases/old", Path(work) / "releases/new"
            for shelf in (old, new):
                (shelf / "sbin").mkdir(parents=True)
            link = Path(work) / "current"
            link.symlink_to(old)
            with mock.patch.object(batch, "CURRENT", str(link)):
                self.assertEqual(batch.rows("role-run", SHA)[0][0], str(old / "sbin/platform-role-self"))
                link.unlink()
                link.symlink_to(new)  # the role run step moved current
                self.assertEqual(batch.rows("wazuh-manager", SHA)[0][0], str(new / "sbin/platform-wazuh"))

    def test_every_batch_step_is_no_stop_in_the_lane_list(self):
        lanes = tomllib.loads(LANES_TEXT)["job"]
        for step, kind in batch.LANE.items():
            self.assertEqual(lanes[kind]["lane"], "yubikey" if step == "role-run" else "no-stop", step)
            self.assertFalse(lanes[kind].get("deletes"), step)

    def test_the_timer_copies_upstream_and_is_off_until_an_operator_turns_it_on(self):
        timer = (FILES / "platform-batch.timer").read_text()
        self.assertIn("OnCalendar=*-*-* 05/6:17:00 UTC", timer)
        self.assertIn("RandomizedDelaySec=10min", timer)
        self.assertIn("ConditionPathExists=/var/lib/platform-batch/timer-on", (FILES / "platform-batch.service").read_text())
        code = [line for line in (ROLE / "tasks/batch.yml").read_text().splitlines() if not line.lstrip().startswith("#")]
        self.assertFalse([line for line in code if "timer-on" in line])
        status = (FILES / "platform-batch-status.service").read_text()
        self.assertIn("ExecStart=/usr/local/sbin/platform-batch status", status)


class Menu(unittest.TestCase):
    """The fixed menu rows (Samuel, 14 November 2026, 02:53 UTC)."""
    GOOD = {"batch-status": ["status"], "batch-timer-on hubspot-c9v6zy": ["timer", "on", "hubspot-c9v6zy"], "batch-timer-off": ["timer", "off"],
            f"batch-plan {SHA}": ["plan", SHA], f"batch-run hubspot-c9v6zy {SHA}": ["run", "hubspot-c9v6zy", SHA]}
    BAD = ["batch-plan main", f"batch-run Big {SHA}", f"batch-run hubspot-c9v6zy main", f"batch-run hubspot-c9v6zy {SHA} --x",
           "batch-timer-run", "batch-timer on", "batch-timer-on", "batch-timer-on ab", "batch-timer-off hubspot-c9v6zy", f"batch-plan {SHA[:39]}", f"batch-run {SHA}", "batch-baseline " + SHA]

    def sudo_rules(self, account):
        from jinja2 import Template
        text = Template((ROLE / "templates/openclaw-operator-sudoers.j2").read_text()).render(
            ansible_managed="offline", platform_cert_operator={"account": account})
        rules = []
        for line in text.splitlines():
            if "NOPASSWD:" in line:
                for rule in line.split("NOPASSWD:", 1)[1].split(", "):
                    path, _, args = rule.strip().partition(" ")
                    rules.append((path, args))
        return rules

    def test_each_wire_is_one_fixed_owner_command_and_sudo_allows_only_those(self):
        for account in ("arc-operator", "aegis-operator"):
            rules = self.sudo_rules(account)
            allowed = lambda args: any(p == "/usr/local/sbin/platform-batch" and re.fullmatch(a, args) for p, a in rules)  # noqa: E731
            for wire, args in self.GOOD.items():
                with self.subTest(account=account, wire=wire):
                    rows = forced.commands(wire)
                    self.assertEqual(rows, [("/usr/local/sbin/platform-batch", *args)])
                    self.assertTrue(forced.admitted(rows, account))
                    self.assertTrue(allowed(" ".join(args)))
            for args in ("timer-run", "plan main", f"run hubspot-c9v6zy main", "timer on", "timer on ab", "timer off x-one", f"run -x {SHA}", "status --x"):
                self.assertFalse(allowed(args), args)

    def test_bad_wires_are_refused_by_the_selector_and_the_client(self):
        config = {"machine_identity": "prod-arc-maint-01", "gateway_host": "!"}
        for wire in self.BAD:
            with self.subTest(wire=wire):
                with self.assertRaises(ValueError):
                    forced.commands(wire)
                with self.assertRaisesRegex(client.Refused, "invalid command"):
                    client.request(wire, config)
        for wire in self.GOOD:  # both machines pass the command check (then stop at the bad host)
            with self.subTest(wire=wire), self.assertRaisesRegex(client.Refused, "invalid fixed gateway host"):
                client.request(wire, config)
            with self.assertRaisesRegex(client.Refused, "invalid fixed gateway host"):
                client.request("job-start-as cloud-thread " + wire, config)

    def test_lane_rows(self):
        lanes = tomllib.loads(LANES_TEXT)["job"]
        self.assertEqual({k: v["lane"] for k, v in lanes.items() if k.startswith("batch.")},
                         {"batch.plan": "no-stop", "batch.status": "no-stop", "batch.run": "no-stop",
                          "batch.timer-off": "no-stop", "batch.timer-on": "yubikey"})


if __name__ == "__main__":
    unittest.main()
