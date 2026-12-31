#!/usr/bin/env python3
"""The leak guard finds each kind of leak and fails closed (platform#1306 step 6).

    python3 -I scripts/leak-guard/test-leak-guard.py

Uses the made-up examples in testdata/ only. Secret shapes and public
addresses are built from parts here, so the repo's own secret scanners do
not see them as literals.
"""
import base64
import contextlib
import gzip
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "testdata"
REPO = HERE.parents[1]
spec = importlib.util.spec_from_file_location("leak_guard", HERE / "leak-guard.py")
lg = importlib.util.module_from_spec(spec)
sys.modules["leak_guard"] = lg  # dataclasses look the module up by name
spec.loader.exec_module(lg)

# Made up for these tests. It guards nothing.
TEST_KEY = hashlib.sha256(b"leak-guard made-up test key; it guards nothing").digest()
OTHER_KEY = hashlib.sha256(b"another made-up key").digest()
DENY_LIST = DATA / "deny-hashes.txt"
ENV = {"PLATFORM_DENY_KEY": TEST_KEY.hex()}
denylist = lg.load_denylist_module()


def deny() -> "lg.Names":
    return lg.Names.ready(DENY_LIST, ENV)


def scanner(public_runners=False, names=True):
    return lg.Scanner(lg.load_rules(), deny() if names else None, public_runners)


def rules_of(s):
    return sorted((f.kind, f.rule) for f in s.findings)


def run_cli(*args, env=None):
    out, err = io.StringIO(), io.StringIO()
    old = dict(os.environ)
    os.environ.update(env or {})
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lg.main(list(args))
    finally:
        os.environ.clear()
        os.environ.update(old)
    return code, out.getvalue(), err.getvalue()


def j(*parts):
    return "".join(parts)


# A made-up mail domain that the guard must flag. Built from parts, so the
# guard's own files stay clean (OwnFiles below).
MADE_UP_MAIL = j("ilvaro-made-up", "-mail.au")


class DenyListFile(unittest.TestCase):
    """The guards use the one public-guard deny list; these pin the contract."""

    def test_committed_list_is_made_from_the_names_with_the_test_key(self):
        terms = denylist.read_terms(DATA / "names.txt")
        self.assertEqual(DENY_LIST.read_text(), denylist.build(TEST_KEY, terms))

    def test_the_list_holds_no_name_text(self):
        text = DENY_LIST.read_text().lower()
        for name in (DATA / "names.txt").read_text().lower().replace("-", " ").split():
            self.assertNotIn(name, text)

    def test_no_key_a_short_key_or_no_list_is_refused(self):
        for env, path, why in [
            ({}, DENY_LIST, "not set"),
            ({"PLATFORM_DENY_KEY": "ab" * 8}, DENY_LIST, "shorter"),
            ({"PLATFORM_DENY_KEY": "zz" * 32}, DENY_LIST, "not hex"),
            (ENV, DATA / "no-such-list.txt", "no deny list"),
        ]:
            with self.subTest(why=why):
                with self.assertRaisesRegex(lg.Refusal, why):
                    lg.Names.ready(path, env)

    def test_an_empty_list_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "deny-hashes.txt"
            empty.write_text("# no digests yet\n")
            with self.assertRaisesRegex(lg.Refusal, "empty"):
                lg.Names.ready(empty, ENV)


class Names(unittest.TestCase):
    def test_each_written_form_matches(self):
        for text in [
            "Zephyrine Quortlebaum",
            "ZEPHYRINE  QUORTLEBAUM",
            "zephyrine.quortlebaum@",
            "Zéphyrine Quortlebaum",
            "zephyrinequortlebaum",
            "by odalric fennimore-vask today",
            "Odalric_Fennimore_Vask",
            "the bramblecote-dental box",
        ]:
            with self.subTest(text=text):
                self.assertEqual(deny().matches(text), 1)

    def test_a_part_or_another_name_does_not_match(self):
        for text in ["Zephyrine", "Quortlebaum family", "Tamsin", "Dental clinic", "Samuel"]:
            with self.subTest(text=text):
                self.assertEqual(deny().matches(text), 0)

    def test_another_key_is_refused_not_passed(self):
        with self.assertRaisesRegex(lg.Refusal, "cannot run"):
            lg.Names.ready(DENY_LIST, {"PLATFORM_DENY_KEY": OTHER_KEY.hex()})


class SecretShapes(unittest.TestCase):
    CASES = {
        "private-key": j("-----BEGIN ", "OPENSSH PRIVATE", " KEY-----"),
        "aws-access-key-id": j("AKIA", "Q" * 16),
        "github-token": j("ghp", "_", "a1" * 18),
        "github-fine-grained-token": j("github", "_pat_", "B2" * 31),
        "stripe-secret-key": j("sk", "_live_", "c3" * 12),
        "slack-token": j("xox", "b-", "1234567890-abcdef"),
        "slack-webhook": j("https://hooks.slack", ".com/services/", "T000/B000/" + "x" * 16),
        "google-api-key": j("AIza", "D4" * 17, "x"),
        "anthropic-key": j("sk-", "ant-", "e5" * 12),
        "openai-key": j("sk-", "proj-", "f6" * 21),
        "age-secret-key": j("AGE-SECRET", "-KEY-1", "G7" * 29),
        "tailscale-key": j("tskey", "-auth-", "kAbc123", "-", "Z" * 12),
        "jwt": j("ey", "JhbGciOiJIUzI1NiJ9.", "ey", "JzdWIiOiIxMjM0In0.", "s" * 20),
        "url-password": j("postgres://app", ":", "hunter2hunter2", "@db.internal"),
    }

    def test_each_shape_is_found_and_never_shown(self):
        for rule, text in self.CASES.items():
            with self.subTest(rule=rule):
                s = scanner(names=False)
                s.line("f.txt", 7, f"value = {text}")
                self.assertIn(("secret", rule), rules_of(s))
                out = io.StringIO()
                lg.report(s, False, out)
                self.assertNotIn(text, out.getvalue())
                self.assertIn("f.txt:7: secret/" + rule, out.getvalue())

    def test_placeholders_and_names_of_secrets_are_not_found(self):
        for text in [
            "postgres://app:${DB_PASSWORD}@db.internal",
            "https://user:<token>@example.com",
            "https://user:password@example.com",
            "AWS_ACCESS_KEY_ID = (from OpenBao)",
            "CLOUDFLARE_API_TOKEN",
            "-----BEGIN PUBLIC KEY-----",
            "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI made-up",
        ]:
            with self.subTest(text=text):
                s = scanner(names=False)
                s.line("f", 1, text)
                self.assertEqual(rules_of(s), [])


class Addresses(unittest.TestCase):
    def found(self, text):
        s = scanner(names=False)
        s.line("f", 1, text)
        return rules_of(s)

    def test_public_addresses_are_found(self):
        self.assertEqual(self.found(j("ssh root@", "45.76.", "1.2")), [("address", "public-ipv4")])
        self.assertEqual(self.found(j("host 2a01", ":", "7e01", "::", "f03c", ":", "93ff")), [("address", "public-ipv6")])
        self.assertEqual(self.found("mail tamsin@" + MADE_UP_MAIL), [("address", "email")])

    def test_private_example_and_allowed_values_are_not_found(self):
        for text in [
            "127.0.0.1", "10.42.0.0/16", "100.70.1.1", "192.168.0.0", "169.254.169.254",
            "192.0.2.10", "198.51.100.7", "203.0.113.9", "0.0.0.0", "1.1.1.1", "1.2.3.4",
            "version 102.082.185.185", "1.3.132.0.34", "v1.2.3", "2001:db8::1", "::1",
            "fe80::1", "a::b", "dead::beef", "12:30:45", "aa:bb:cc:dd:ee:ff", "a@example.com", "x@sub.example.org",
            "12345+bot@users.noreply.github.com", "noreply@anthropic.com",
            "git@github.com:arcforgelabs/x.git", "icon@2x.png", "@scope/pkg@1.2.3",
            "ops@box.invalid",
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.found(text), [])


class Runners(unittest.TestCase):
    def scan(self, name):
        s = scanner(public_runners=True, names=False)
        s.text(f".github/workflows/{name}", (DATA / "workflows" / name).read_text(), whole_file=True)
        return s

    def test_hosted_runners_pass(self):
        self.assertEqual(rules_of(self.scan("hosted.yml")), [])

    def test_each_own_box_form_fails(self):
        s = self.scan("own-box.yml")
        lines = sorted(f.line for f in s.findings)
        self.assertEqual(
            rules_of(s),
            [("runner", "not-github-hosted")] * 4 + [("runner", "remote-reusable-workflow")],
        )
        self.assertEqual(lines, [5, 9, 13, 18, 24])

    def test_rule_is_off_for_the_private_tree_and_for_other_paths(self):
        text = (DATA / "workflows" / "own-box.yml").read_text()
        s = scanner(public_runners=False, names=False)
        s.text(".github/workflows/own-box.yml", text, whole_file=True)
        self.assertEqual(rules_of(s), [])
        s = scanner(public_runners=True, names=False)
        s.text("docs/own-box.yml", text, whole_file=True)
        self.assertEqual(rules_of(s), [])

    def test_this_repo_guard_workflows_pass_the_public_rule(self):
        for name in ["leak-guard.yml", "leak-guard-ci.yml", "prepublish-check.yml"]:
            with self.subTest(name=name):
                s = scanner(public_runners=True, names=False)
                path = REPO / ".github" / "workflows" / name
                s.text(f".github/workflows/{name}", path.read_text(), whole_file=True)
                self.assertEqual(rules_of(s), [])


class PullRequestAsData(unittest.TestCase):
    def load(self, name):
        return json.loads((DATA / "pr" / name).read_text().replace("{{made-up-mail}}", MADE_UP_MAIL))

    def test_title_body_commits_and_added_lines_are_read(self):
        s = scanner()
        lg.scan_pull_request(s, self.load("pull.json"), self.load("files.json"), self.load("commits.json"))
        self.assertEqual(
            rules_of(s),
            # One finding per line. Body: 1 line. Commit 4444: the name in 2
            # lines, and the mail in 2 lines holds the name again
            # (tamsin@ilvaro-...). Added file line: 1.
            [("address", "email")] * 2 + [("name", "deny-list")] * 6
            # ui/logo.png (binary) and docs/huge.md (too large) have no patch:
            # without a fetch they are not passed.
            + [("unchecked", "not-fetched")] * 2,
        )
        places = {(f.where, f.line) for f in s.findings if f.kind == "name"}
        self.assertIn(("docs/onboarding.md", 3), places)
        self.assertNotIn("docs/old-customer.md", {w for w, _ in places})

    def test_public_output_hides_where_a_name_is(self):
        s = scanner()
        lg.scan_pull_request(s, self.load("pull.json"), self.load("files.json"), self.load("commits.json"))
        out = io.StringIO()
        self.assertEqual(lg.report(s, True, out), 1)
        text = out.getvalue()
        self.assertIn("name/deny-list: 6 match(es)", text)
        self.assertNotIn("onboarding.md", text)
        self.assertNotIn("pull request body", text)
        for word in (DATA / "names.txt").read_text().split():
            self.assertNotIn(word.lower(), text.lower())

    def test_cli_needs_the_key_or_an_explicit_skip(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: [p.unlink() for p in tmp.iterdir()] and tmp.rmdir())
        files = []
        for n in ("pull.json", "files.json", "commits.json"):
            (tmp / n).write_text(json.dumps(self.load(n)))
            files.append(str(tmp / n))
        args = ["pr-scan", "--pr-json", files[0], "--files-json", files[1], "--commits-json", files[2]]
        code, _, err = run_cli(*args)
        self.assertEqual(code, 2)
        self.assertIn("needs --names", err)
        code, _, err = run_cli(*args, "--names", "--deny-list", str(DENY_LIST))
        self.assertEqual(code, 2)
        self.assertIn("not set", err)
        code, out, _ = run_cli(*args, "--names", "--deny-list", str(DENY_LIST), "--hide-name-place", env=ENV)
        self.assertEqual(code, 1)
        self.assertIn("6 match(es)", out)

    def test_over_the_limit_a_clean_scan_is_still_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "p.json").write_text(json.dumps({"title": "docs: fix", "body": ""}))
            (t / "f.json").write_text("[]")
            (t / "c.json").write_text("[]")
            code, _, _ = run_cli(
                "pr-scan", "--pr-json", str(t / "p.json"), "--files-json", str(t / "f.json"),
                "--commits-json", str(t / "c.json"), "--skip-names",
            )
            self.assertEqual(code, 2)


class RateLimit(unittest.TestCase):
    def test_limit(self):
        self.assertEqual(lg.rate_limit({"total_count": 5}, 5, False), (True, 5))
        self.assertEqual(lg.rate_limit({"total_count": 6}, 5, False), (False, 6))
        self.assertEqual(lg.rate_limit({"total_count": 600}, 5, True), (True, 600))
        self.assertEqual(lg.rate_limit({}, 5, False), (True, 0))

    def test_cli_refuses_over_the_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs.json"
            runs.write_text(json.dumps({"total_count": 13}))
            self.assertEqual(run_cli("rate-limit", "--runs-json", str(runs), "--limit", "12")[0], 2)
            self.assertEqual(run_cli("rate-limit", "--runs-json", str(runs), "--limit", "13")[0], 0)
            self.assertEqual(run_cli("rate-limit", "--runs-json", str(runs), "--limit", "1", "--trusted")[0], 0)


class GitHubGuard(unittest.TestCase):
    """github-guard with a fake API: the order is rate limit, then key, then scan."""

    def setUp(self):
        self.answers = {}
        self.asked = []
        self.pages_max = {}
        self.raw = {"ui/logo.png": b"\x89PNG\0\0\0", "docs/huge.md": b"plain words\n"}
        real = lg.github_get
        real_raw = lg.github_raw
        lg.github_raw = lambda path, token: self.raw[path.split("/contents/", 1)[1].split("?")[0].replace("%2F", "/")]
        self.addCleanup(setattr, lg, "github_raw", real_raw)

        def fake(path, token, accept=None, pages_max=lg.MAX_PAGES):
            self.asked.append(path)
            self.pages_max[path.split("?")[0]] = pages_max
            for prefix, answer in self.answers.items():
                if path.startswith(prefix):
                    if isinstance(answer, Exception):
                        raise answer
                    return [answer]
            raise AssertionError(f"unexpected API path {path}")

        lg.github_get = fake
        self.addCleanup(setattr, lg, "github_get", real)
        load = lambda n: json.loads((DATA / "pr" / n).read_text().replace("{{made-up-mail}}", MADE_UP_MAIL))
        pr = {**load("pull.json"), "changed_files": 4, "commits": 2}
        pr["head"] = {**pr["head"], "repo": {"full_name": "made-up-fork/r"}}
        self.answers.update({
            "repos/o/r/pulls/4242/files": load("files.json"),
            "repos/o/r/pulls/4242/commits": load("commits.json"),
            "repos/o/r/pulls/4242": pr,
            "repos/o/r/collaborators/": RuntimeError("404"),
        })
        self.env = {"GITHUB_TOKEN": "made-up", **ENV}

    def guard(self, runs, actor="made-up-outside-person", limit="12"):
        self.answers["repos/o/r/actions/workflows/leak-guard.yml/runs"] = {"total_count": runs}
        return run_cli(
            "github-guard", "--repo", "o/r", "--pr", "4242", "--actor", actor, "--workflow",
            "leak-guard.yml", "--limit", limit, "--deny-list", str(DENY_LIST), env=self.env,
        )

    def public_ci(self):
        pr = self.answers["repos/o/r/pulls/4242"]
        pr.update(id=81, state="open")
        repo = dict(id=lg.PLATFORM_ID, full_name=lg.PLATFORM, private=False)
        pr["base"]["repo"] = repo
        pr["head"]["repo"]["id"] = 22
        run = dict(id=7, run_attempt=1, workflow_id=413289633, path=".github/workflows/ci.yml",
                   repository=repo, event="pull_request", status="completed", conclusion="success",
                   actor=dict(login="made-up-outside-person", id=44), head_sha=pr["head"]["sha"],
                   head_branch=pr["head"]["ref"], head_repository=pr["head"]["repo"].copy(),
                   pull_requests=[json.loads(json.dumps(pr))])
        root = "repos/" + lg.PLATFORM
        self.answers.update({path.replace("repos/o/r", root): value for path, value in self.answers.items()})
        self.answers[root + "/actions/runs/7"] = run
        self.answers[root + "/actions/workflows/leak-guard-ci.yml/runs"] = {"total_count": 1}
        self.env.update(CI_RUN="7", CI_ATTEMPT="1", CI_HEAD=run["head_sha"],
                        GITHUB_ACTOR_ID="44", GITHUB_ACTOR=run["actor"]["login"])
        return run, pr

    def ci_result(self):
        return run_cli("ci-guard", "--public-runners", "--limit", "12",
                       "--deny-list", str(DENY_LIST), env=self.env)

    def test_public_ci_reads_trusted_pr_data_and_counts_original_actor(self):
        self.public_ci()
        code, out, _ = self.ci_result()
        self.assertEqual(code, 1)
        self.assertIn("name/deny-list: 6 match(es)", out)
        self.assertTrue(any("leak-guard-ci.yml/runs?actor=made-up-outside-person&" in p for p in self.asked))
        self.assertEqual(sum(p.endswith("/pulls/4242") for p in self.asked), 2)
        for total in (0, 13):
            self.answers["repos/" + lg.PLATFORM + "/actions/workflows/leak-guard-ci.yml/runs"] = {"total_count": total}
            code, out, _ = self.ci_result()
            self.assertEqual(code, 2)
            self.assertNotIn("name/deny-list", out)

    def test_public_ci_refuses_other_workflows_actors_and_unlinked_heads(self):
        run, _ = self.public_ci()
        for key, other in (("event", "push"), ("status", "queued"), ("workflow_id", 10),
                           ("path", "unrelated.yml"), ("id", 77), ("run_attempt", 2),
                           ("actor", dict(login="other", id=44)), ("actor", dict(id=33)),
                           ("repository", dict(run["repository"], private=True)),
                           ("repository", dict(run["repository"], id=21)),
                           ("head_sha", "c" * 40), ("head_repository", dict(id=74)),
                           ("pull_requests", []), ("pull_requests", run["pull_requests"] * 2)):
            with self.subTest(key=key):
                old, run[key] = run[key], other
                self.assertEqual(self.ci_result()[0], 2)
                run[key] = old
        self.assertTrue(all(p.endswith("/actions/runs/7") for p in self.asked))

    def test_public_ci_refuses_changed_pr_before_and_after_reading_files(self):
        _, pr = self.public_ci()
        for fields, key, other in ((pr, "number", 84), (pr, "state", "closed"),
                                   (pr["head"], "sha", "c" * 40), (pr["head"], "ref", "other"),
                                   (pr["head"]["repo"], "id", 19), (pr["head"]["repo"], "full_name", "else/r"),
                                   (pr["base"], "ref", "other"), (pr["base"], "sha", "d" * 40),
                                   (pr["base"], "repo", dict(id=42))):
            with self.subTest(key=key):
                old, fields[key] = fields[key], other
                self.assertEqual(self.ci_result()[0], 2)
                fields[key] = old
        initial = lg.github_get
        seen = []
        def changed(path, *args, **kwargs):
            if path.endswith("/pulls/4242"):
                if seen:
                    return [dict(pr, title="later edit")]
                seen.append(path)
            return initial(path, *args, **kwargs)
        lg.github_get = changed
        code, out, _ = self.ci_result()
        self.assertEqual(code, 2)
        self.assertNotIn("name/deny-list", out)

    def test_under_the_limit_names_are_counted_but_not_placed(self):
        code, out, _ = self.guard(3)
        self.assertEqual(code, 1)
        self.assertIn("outside person: allowed", out)
        self.assertIn("name/deny-list: 6 match(es)", out)
        self.assertNotIn("onboarding.md", out)

    def test_over_the_limit_the_name_check_does_not_run(self):
        code, out, _ = self.guard(13)
        self.assertEqual(code, 2)
        self.assertIn("refused", out)
        self.assertNotIn("name/deny-list", out)
        self.assertIn("address/email", out)  # the public rules still run

    def test_a_variable_cannot_raise_the_limit_past_the_hard_limit(self):
        code, out, _ = self.guard(lg.HARD_LIMIT + 1, limit="1000")
        self.assertEqual(code, 2)
        self.assertIn(f"limit {lg.HARD_LIMIT}", out)

    def test_a_writer_is_not_limited(self):
        self.answers["repos/o/r/collaborators/"] = {"permission": "write"}
        code, out, _ = self.guard(500, actor="made-up-writer")
        self.assertEqual(code, 1)
        self.assertIn("write access: allowed", out)

    def test_missing_key_fails_closed_after_the_limit(self):
        self.env["PLATFORM_DENY_KEY"] = ""
        code, _, err = self.guard(1)
        self.assertEqual(code, 2)
        self.assertIn("cannot run", err)

    def test_a_short_file_list_fails_closed(self):
        self.answers["repos/o/r/pulls/4242"] = {**self.answers["repos/o/r/pulls/4242"], "changed_files": 9}
        code, _, err = self.guard(1)
        self.assertEqual(code, 2)
        self.assertIn("fewer files", err)

    def test_the_run_count_reads_one_page_only(self):
        code, out, _ = self.guard(31, limit="40")
        self.assertIn("31 run(s)", out)
        self.assertEqual(self.pages_max["repos/o/r/actions/workflows/leak-guard.yml/runs"], 1)

    def test_a_binary_addition_is_fetched_and_read(self):
        self.raw["ui/logo.png"] = b"\x89PNG\0\0" + b"made by " + b"Bramblecote Dental" + b"\0"
        code, out, _ = self.guard(1)
        self.assertIn("name/deny-list: 7 match(es)", out)

    def test_bad_inputs_are_refused_before_any_api_call(self):
        code, _, _ = self.guard(1, actor="a&b")
        self.assertEqual(code, 2)
        self.assertEqual(self.asked, [])


class ReviewFindings(unittest.TestCase):
    """The six defects of the ClawSweeper review of #1383 (16 Nov 2026)."""

    def test_p1_names_in_paths_file_names_and_member_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            (tree / "docs" / "tamsin-ilvaro").mkdir(parents=True)
            (tree / "docs" / "tamsin-ilvaro" / "notes.md").write_text("plain words\n")
            s = scanner()
            s.path(tree, ".")
            self.assertEqual(rules_of(s), [("name", "deny-list")] * 2)  # the folder, then the file path
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as z:
            z.writestr("bramblecote_dental.txt", b"plain words")
        s = scanner()
        s.blob("artifact a.zip", zbuf.getvalue())
        self.assertEqual(rules_of(s), [("name", "deny-list")])
        s = scanner()
        lg.scan_pull_request(s, {}, [{"filename": "docs/zephyrine-quortlebaum.md", "status": "added",
                                      "additions": 1, "patch": "@@ -0,0 +1 @@\n+plain words"}], [])
        self.assertEqual(rules_of(s), [("name", "deny-list")])

    def test_p1_a_block_runner_change_is_read_with_the_whole_file(self):
        before = "jobs:\n  a:\n    runs-on:\n      - ubuntu-latest\n    steps:\n      - run: echo\n"
        after = before.replace("      - ubuntu-latest\n", "      - self-hosted\n")
        files = [{"filename": ".github/workflows/x.yml", "status": "modified", "additions": 1,
                  "patch": "@@ -4 +4 @@\n-      - ubuntu-latest\n+      - self-hosted"}]
        s = scanner(public_runners=True, names=False)
        lg.scan_pull_request(s, {}, files, [], fetch=lambda path: after.encode())
        self.assertEqual(rules_of(s), [("runner", "not-github-hosted")])
        new = [{"filename": ".github/workflows/x.yml", "status": "added", "additions": 6,
                "patch": "@@ -0,0 +1,6 @@\n" + "".join("+" + l + "\n" for l in before.splitlines())}]
        s = scanner(public_runners=True, names=False)
        lg.scan_pull_request(s, {}, new, [], fetch=lambda path: before.encode())
        self.assertEqual(rules_of(s), [])

    def test_p1_a_binary_addition_with_no_patch_is_not_passed(self):
        files = [{"filename": "ui/logo.png", "status": "added", "additions": 0}]
        s = scanner()
        lg.scan_pull_request(s, {}, files, [])
        self.assertEqual(rules_of(s), [("unchecked", "not-fetched")])
        s = scanner()
        lg.scan_pull_request(s, {}, files, [], fetch=lambda path: b"\x89PNG\0\0" + b"Tamsin Ilvaro" + b"\0")
        self.assertEqual(rules_of(s), [("name", "deny-list")])

    def test_p2_an_added_line_that_starts_with_two_plus_signs_is_content(self):
        s = scanner()
        s.unified_diff("f", "+++ b/a.md\n@@ -1 +1,2 @@\n ok\n+++ Tamsin Ilvaro\n")
        self.assertEqual([(f.where, f.line) for f in s.findings], [("a.md", 2)])

    def test_p2_a_header_after_a_hunk_still_names_the_next_file(self):
        s = scanner()
        s.unified_diff("f", "+++ b/a.md\n@@ -1 +1 @@\n-x\n+y\n--- a/b.md\n+++ b/b.md\n@@ -0,0 +1 @@\n+Tamsin Ilvaro\n")
        self.assertEqual([(f.where, f.line) for f in s.findings], [("b.md", 1)])

    def test_p2_archives_past_the_depth_limit_are_not_passed(self):
        data = b"Tamsin Ilvaro"
        for level in range(lg.MAX_ARCHIVE_DEPTH + 1):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr(f"layer{level}.zip" if level else "x.txt", data)
            data = buf.getvalue()
        s = scanner()
        s.blob("artifact deep.zip", data)
        self.assertEqual(rules_of(s), [("unchecked", "archive-too-deep")])


class Bundles(unittest.TestCase):
    def test_zip_tar_gzip_and_binary_members_are_read(self):
        name = b"made by Tamsin Ilvaro"
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as z:
            z.writestr("dist/app.js", b"const who = '" + name + b"';\n")
            z.writestr("dist/blob.bin", b"\0\0\0" + name + b"\0")
        tbuf = io.BytesIO()
        with tarfile.open(fileobj=tbuf, mode="w:gz") as t:
            inner = zbuf.getvalue()
            info = tarfile.TarInfo("bundle.zip")
            info.size = len(inner)
            t.addfile(info, io.BytesIO(inner))
        s = scanner()
        s.blob("artifact release.tgz", tbuf.getvalue())
        self.assertEqual(
            sorted(f.where for f in s.findings),
            [
                "artifact release.tgz!gunzip!bundle.zip!dist/app.js",
                "artifact release.tgz!gunzip!bundle.zip!dist/blob.bin",
            ],
        )

    def test_a_bad_gzip_is_not_passed(self):
        s = scanner()
        s.blob("a.gz", b"\x1f\x8b" + b"broken")
        self.assertEqual(rules_of(s), [("unchecked", "bad-archive")])

    def test_a_large_file_is_not_passed(self):
        s = scanner()
        s.blob("big.js", b"a" * (lg.MAX_FILE_BYTES + 1))
        self.assertEqual(rules_of(s), [("unchecked", "too-large")])


class TrustedCheck(unittest.TestCase):
    def git(self, repo, *args, env=None):
        full_env = {
            **os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
            **(env or {}),
        }
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=full_env)

    def test_commits_people_and_added_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.git(repo, "init", "-q", "-b", "main")
            clean = {"GIT_AUTHOR_NAME": "Made Up", "GIT_AUTHOR_EMAIL": "1+m@users.noreply.github.com",
                     "GIT_COMMITTER_NAME": "Made Up", "GIT_COMMITTER_EMAIL": "1+m@users.noreply.github.com"}
            (repo / "a.md").write_text("Bramblecote Dental notes\n")
            self.git(repo, "add", "a.md")
            self.git(repo, "commit", "-q", "-m", "base", env=clean)
            (repo / "a.md").write_text("general notes\n")
            self.git(repo, "commit", "-q", "-am", "docs: remove the customer name", env=clean)
            leaky = {**clean, "GIT_AUTHOR_EMAIL": "tamsin@" + MADE_UP_MAIL}
            (repo / "b.md").write_text("ok\nask Odalric Fennimore-Vask\n")
            self.git(repo, "add", "b.md")
            self.git(repo, "commit", "-q", "-m", "docs: add b", env=leaky)
            s = scanner()
            s.git_range(repo, "HEAD~2..HEAD")
            # The mail holds the name too (tamsin@ilvaro-...).
            self.assertEqual(rules_of(s), [("address", "email"), ("name", "deny-list"), ("name", "deny-list")])
            self.assertEqual(
                sorted((f.where.split(" ")[0], f.line) for f in s.findings),
                [("b.md", 2), ("commit", 0), ("commit", 0)],
            )
            one = scanner()
            one.git_range(repo, "HEAD~1^!")  # the one commit before head
            self.assertEqual(rules_of(one), [])

    def test_a_strange_range_is_refused(self):
        with self.assertRaisesRegex(lg.Refusal, "range"):
            scanner().git_range(Path("."), "HEAD;rm -rf /")

    def test_cli_names_fail_closed_without_the_key(self):
        code, _, err = run_cli("scan", "--names", "--deny-list", str(DENY_LIST), "--metadata", "/dev/null")
        self.assertEqual(code, 2)
        self.assertIn("not set", err)

    def test_cli_tree_metadata_and_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "tree").mkdir()
            (t / "tree" / "ok.md").write_text("plain words\n")
            (t / "meta.json").write_text(json.dumps([{"where": "release notes", "text": "Thanks Tamsin Ilvaro"}]))
            (t / "bundle.js.gz").write_bytes(gzip.compress(b"var a = 'Zephyrine Quortlebaum';"))
            code, out, _ = run_cli(
                "scan", "--names", "--deny-list", str(DENY_LIST),
                "--tree", str(t / "tree"), "--metadata", str(t / "meta.json"),
                "--artifact", str(t / "bundle.js.gz"),
                env=ENV,
            )
            self.assertEqual(code, 1)
            self.assertIn("release notes: name/deny-list", out)
            self.assertIn("artifact bundle.js.gz!gunzip:1: name/deny-list", out)
            self.assertNotIn("Tamsin", out)
            (t / "meta.json").write_text("[]")
            code, out, _ = run_cli(
                "scan", "--names", "--deny-list", str(DENY_LIST),
                "--tree", str(t / "tree"), "--metadata", str(t / "meta.json"),
                env=ENV,
            )
            self.assertEqual(code, 0, out)


class OwnFiles(unittest.TestCase):
    def test_the_guard_files_are_clean_without_names(self):
        s = scanner(public_runners=True, names=False)
        for path in sorted(HERE.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                s.path(path, str(path.relative_to(REPO)))
        self.assertEqual([f.show(False) for f in s.findings], [])

    def test_the_rules_file_gives_a_reason_for_each_entry(self):
        rules = lg.load_rules()
        self.assertIn("ubuntu-latest", rules.hosted_runner_labels)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "rules.toml"
            bad.write_text(lg.RULES_FILE.read_text().replace('reason = "Quad9 public resolver"', 'reason = ""'))
            with self.assertRaisesRegex(lg.Refusal, "no reason"):
                lg.load_rules(bad)


if __name__ == "__main__":
    unittest.main()
