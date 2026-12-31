#!/usr/bin/env python3
from base64 import b64encode
import json
import hashlib
import io
import zipfile
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from pathlib import Path


tool = runpy.run_path(str(Path(__file__).with_name("resolve-platform-deploy.py")))


def release(tag, *, draft=False, prerelease=False):
    return {"tag_name": tag, "draft": draft, "prerelease": prerelease,
            "published_at": "2026-12-11T00:00:00Z"}


class ReleaseCutTests(unittest.TestCase):
    def test_legal_release_checks_published_bodies_against_workflow_policy(self):
        verify = tool["verify_legal_pages"]
        routes = ("terms", "privacy", "legal/use", "legal/dpa", "legal/subprocessors", "legal/choices")
        docs = {name: hashlib.sha256(name.encode() + b"\n").hexdigest() for name in routes}
        pages = {name: f'<main id="main">\n{name}\n    </main>200'.encode() for name in routes}
        pages["legal/choices"] = b'<main id="main">\nlegal/choices\n<script>switch()</script></main>200'

        def command(*args):
            self.assertEqual(args[0], "curl")
            self.assertTrue(args[-1].startswith("https://arcforge.au/"))
            return pages[args[-1].removeprefix("https://arcforge.au/")]

        def manifest(path):
            self.assertEqual(path, Path(__file__).resolve().parents[2] / "ui/legal-release.json")
            return json.dumps({"schema": 1, "documents": docs}).encode()

        with patch.dict(verify.__globals__, {"run": command}), patch.object(Path, "read_bytes", manifest):
            verify()
            for route in routes:
                with self.subTest(route=route), patch.dict(pages, {route: pages[route].replace(b"\n", b"\nnew ", 1)}):
                    with self.assertRaisesRegex(ValueError, "differs"):
                        verify()
            changed = pages["legal/choices"].replace(b"</main>", b"<p>New disclosure</p><script></script></main>")
            with patch.dict(pages, {"legal/choices": changed}), self.assertRaisesRegex(ValueError, "differs"):
                verify()
            with patch.dict(pages, {"terms": b"redirect301"}), self.assertRaisesRegex(ValueError, "cannot read"):
                verify()
            del docs["terms"]
            with self.assertRaisesRegex(ValueError, "invalid Console legal release"):
                verify()

    def test_read_exact_hosted_confirmation(self):
        reader = runpy.run_path(str(Path(__file__).with_name("read-confirmation.py")))
        read = reader["confirmation"]
        sha, workflow = "a" * 40, "b" * 40
        target = "console-production"
        path = "actions/runs/73"
        repo = {"id": 1409878220}
        record = dict(id=73, repository=repo, head_repository=repo, head_branch="main", head_sha=workflow,
                      status="completed", conclusion="success", run_attempt=1, event="workflow_dispatch",
                      path=".github/workflows/platform-deploy.yml", created_at="2026-12-15T00:00:00Z")
        jobs = [dict(name=name, run_id=73, run_attempt=1, head_sha=workflow, runner_group_id=0,
                     labels=["ubuntu-latest"], runner_group_name="GitHub Actions", conclusion="success")
                for name in ("resolve", "confirm")]
        cut = dict(target=target, channel="dev", tag=None, source_sha=sha,
                   bundle_sha256=hashlib.sha256(b"bundle").hexdigest(), publication_run=None)
        receipt = dict(cut, reviewer="owner", run_id=73, workflow_sha=workflow)
        rows, downloads = [], {}
        paths = self.protection()
        paths.update({
            path: record, path + "/jobs?filter=all&per_page=100": dict(total_count=2, jobs=jobs),
            path + "/artifacts?per_page=100": dict(total_count=2, artifacts=rows),
            path + "/approvals": [dict(state="approved", user=dict(login="owner"),
                                       environments=[dict(id=42, name="production-release")])],
            f"compare/{sha}...main?per_page=1": dict(status="ahead"),
            f"actions/workflows/ci.yml/runs?head_sha={sha}&per_page=100": [
                dict(workflow_runs=[dict(id=72, head_sha=sha, event="push", head_branch="main",
                    path=".github/workflows/ci.yml", head_repository=dict(full_name="arcforgelabs/platform"),
                    status="completed", run_number=2)])],
            "actions/runs/72/jobs?filter=all&per_page=100": [dict(jobs=[dict(name="platform/ci-gate",
                head_sha=sha, run_attempt=1, id=91, status="completed", conclusion="success")])],
        })
        for number, (name, data) in enumerate([("platform-release-cut", cut),
                                                ("platform-release-confirmation", receipt)], 1):
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as archive:
                archive.writestr(name + ".json", json.dumps(data, indent=2) + "\n")
            raw = stream.getvalue()
            downloads[f"repos/arcforgelabs/platform/actions/artifacts/{number}/zip"] = raw
            rows.append(dict(name=name, id=number, expired=False, size_in_bytes=len(raw),
                             digest="sha256:" + hashlib.sha256(raw).hexdigest(),
                             workflow_run=dict(id=73, repository_id=repo["id"], head_repository_id=repo["id"],
                                               head_branch="main", head_sha=workflow)))

        def command(*args):
            if args[0] == "gh":
                return downloads[args[-1]]
            if args[1] == "show":
                return (reader["ROOT"] / args[-1].split(":")[1]).read_bytes()
            return b"bundle"

        args = (73, workflow, target, "dev", sha)
        with patch.dict(read.__globals__, {"get": lambda key, **kw: paths[key], "run": command}), \
                patch.dict(reader["OWNER"]["resolve"].__globals__, {"run": command}):
            self.assertEqual(receipt, read(*args))
            for obj, key, value, reason in [
                (record, "run_attempt", 2, "first Platform"),
                (jobs[1], "runner_group_id", 7, "hosted release"),
                (paths["environments/production-release"], "updated_at", "2026-12-16T00:00:00Z", "protection changed"),
                (rows[1]["workflow_run"], "id", 74, "artifact identity"),
                (rows[1], "digest", rows[0]["digest"], "digest mismatch"),
                (paths[path + "/approvals"][0]["user"], "login", "different", "confirmation mismatch"),
            ]:
                with self.subTest(reason=reason), patch.dict(obj, {key: value}), self.assertRaisesRegex(ValueError, reason):
                    read(*args)

    def test_stable_uses_numeric_order_and_ignores_other_releases(self):
        listed = [release("v2026.12.9"), release("v2026.12.10"), release("v2026.12.11-beta.3", prerelease=True),
                  release("v2026.12.12", draft=True), release("accounts-theme-v2026.12.99")]
        self.assertEqual("v2026.12.10", tool["latest_release"](listed, "stable")["tag_name"])

    def test_beta_selects_a_newer_stable_or_the_latest_beta(self):
        stable = release("v2026.12.10")
        older = release("v2026.12.9-beta.22", prerelease=True)
        newer = release("v2026.12.11-beta.2", prerelease=True)
        self.assertEqual(stable, tool["latest_release"]([older, stable], "beta"))
        self.assertEqual(newer, tool["latest_release"]([newer, stable], "beta"))

    def test_no_beta_fallback_from_stable(self):
        with self.assertRaisesRegex(ValueError, "no published"):
            tool["latest_release"]([release("v2026.12.9-beta.2", prerelease=True)], "stable")

    def test_release_metadata_must_agree_with_the_selected_tag(self):
        with self.assertRaisesRegex(ValueError, "metadata disagrees"):
            tool["latest_release"]([release("v2026.12.10", prerelease=True)], "stable")

    def test_only_the_configured_console_is_admitted(self):
        self.assertIn(tool["configured_channel"]("console-production"), {"dev", "beta", "stable"})
        with TemporaryDirectory() as directory:
            config = Path(directory) / "channels.json"
            for channel in ("dev", "beta", "stable"):
                config.write_text(f'{{"console-production":"{channel}"}}', encoding="utf-8")
                self.assertEqual(channel, tool["configured_channel"]("console-production", config))
        with self.assertRaisesRegex(ValueError, "unknown deployment destination"):
            tool["configured_channel"]("gateway")

    def test_dev_uses_the_dispatch_commit_or_an_explicit_reviewed_main_sha(self):
        resolve = tool["resolve"]
        dispatch, earlier = "a" * 40, "b" * 40
        verify = Mock()
        with patch.dict(resolve.__globals__["os"].environ, {"GITHUB_SHA": dispatch}), patch.dict(resolve.__globals__, {
            "configured_channel": lambda _: "stable",
            "bundle_digest": lambda sha: f"bundle:{sha}",
            "verify_source": verify,
        }):
            for explicit, expected in [("", dispatch), (earlier, earlier)]:
                record = resolve("console-production", "dev", explicit)
                self.assertEqual({"target": "console-production", "channel": "dev", "tag": None,
                                  "source_sha": expected, "bundle_sha256": f"bundle:{expected}",
                                  "publication_run": None}, record)
                verify.assert_called_with(expected, "main", tool["github"])
                self.assertEqual(record, resolve("console-production", "dev", explicit, prepared=record))
            with self.assertRaisesRegex(ValueError, "only for dev"):
                resolve("console-production", "configured", earlier)
            with self.assertRaisesRegex(ValueError, "requested target and channel"):
                resolve("console-production", "stable", "", prepared=record)

    def test_channel_override_keeps_the_exact_published_tag_during_confirmation(self):
        resolve = tool["resolve"]
        stable = release("v2026.12.10")
        beta = release("v2026.12.11-beta.1", prerelease=True)
        sha = "a" * 40
        with patch.dict(resolve.__globals__, {
            "configured_channel": lambda _: "stable",
            "verify_release": lambda *_: (sha, 123),
            "bundle_digest": lambda _: "bundle",
        }):
            listed = lambda _, **kwargs: [[stable, beta]]
            self.assertEqual(stable["tag_name"], resolve("console-production", "configured", "", get=listed)["tag"])
            record = resolve("console-production", "beta", "", get=listed)
            self.assertEqual(beta["tag_name"], record["tag"])
            exact = {f"releases/tags/{beta['tag_name']}": beta}.__getitem__
            self.assertEqual(record, resolve("console-production", "beta", "", prepared=record, get=exact))

    def test_only_the_latest_ci_attempt_for_the_exact_branch_can_admit_a_cut(self):
        sha = "a" * 40
        good = {"head_sha": sha, "head_branch": "main", "path": tool["CI_WORKFLOW"], "event": "push",
                "head_repository": {"full_name": tool["REPO"]}, "status": "completed", "conclusion": "success",
                "run_number": 20, "id": 40, "run_attempt": 2}
        runs = [good, {**good, "run_number": 19, "conclusion": "failure"},
                {**good, "run_number": 21, "head_branch": "feature", "conclusion": "failure"}]
        gate = {"name": "platform/ci-gate", "head_sha": sha, "status": "completed", "conclusion": "success",
                "run_attempt": 1, "id": 41}
        gates = [gate]

        def get(path, *, pages):
            self.assertTrue(pages)
            if path.startswith("actions/workflows/ci.yml/runs?"):
                return [{"workflow_runs": runs}]
            self.assertEqual("actions/runs/40/jobs?filter=all&per_page=100", path)
            return [{"jobs": gates}]

        tool["verify_ci"](sha, "main", get)
        good["conclusion"] = "failure"
        tool["verify_ci"](sha, "main", get)
        gate["head_sha"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "lacks exact-source evidence"):
            tool["verify_ci"](sha, "main", get)
        gate["head_sha"] = sha
        gates.append({**gate, "run_attempt": 2, "id": 43, "conclusion": "failure"})
        with self.assertRaisesRegex(ValueError, "platform/ci-gate did not pass"):
            tool["verify_ci"](sha, "main", get)
        gates.pop()

        runs[:] = [{**good, "head_branch": "release/2026.12.10"}]
        tool["verify_ci"](sha, "release/2026.12.11", get)
        with self.assertRaisesRegex(ValueError, "no Platform CI run"):
            tool["verify_ci"](sha, "main", get)
        runs.append({**good, "head_branch": "release/2026.12.11", "status": "in_progress"})
        with self.assertRaisesRegex(ValueError, "latest Platform CI run is incomplete"):
            tool["verify_ci"](sha, "release/2026.12.11", get)

    def test_last_published_beta_ignores_other_trains_and_drafts(self):
        most_recent = release("v2026.12.10-beta.2", prerelease=True)
        entries = [most_recent, release("v2026.12.10-beta.3", draft=True, prerelease=True),
                   release("v2026.12.11-beta.5", prerelease=True)]
        lookup = tool["published_beta"]
        get = lambda _, **kwargs: [entries]
        verify = Mock(return_value=("a" * 40, 123))
        with patch.dict(lookup.__globals__, {"verify_release": verify}):
            self.assertEqual("a" * 40, lookup("2026.12.10", get))
            verify.assert_called_once_with(most_recent, get)
            verify.side_effect = ValueError("no publication evidence")
            with self.assertRaisesRegex(ValueError, "no publication evidence"):
                lookup("2026.12.10", get)

    def test_release_branch_rejects_a_commit_without_a_reviewed_main_pick(self):
        sha = "a" * 40
        branch = "release/2026.12.10"
        endpoints = {
            f"compare/{sha}...main?per_page=1": {"status": "diverged"},
            f"compare/main...{branch}?per_page=100": {
                "commits": [{"sha": sha, "commit": {"message": "Unreviewed branch commit"}}],
                "ahead_by": 1, "merge_base_commit": {"sha": "b" * 40},
            },
        }
        check = tool["verify_source"]
        with patch.dict(check.__globals__, {"run": lambda *args: b""}):
            with self.assertRaisesRegex(ValueError, "not a `git cherry-pick -x`"):
                check(sha, branch, endpoints.__getitem__)

    def test_attested_publication_requires_the_matching_successful_attempt(self):
        tag = "v2026.12.10"
        sha = "a" * 40
        branch = "release/2026.12.10"
        scanner = tool["attested_publication"]
        attempt = {"path": tool["PUBLISHER"], "head_branch": "main", "event": "workflow_dispatch",
                   "status": "completed", "conclusion": "success",
                   "head_repository": {"full_name": tool["REPO"]}}
        manifest = {"tag": tag, "source_sha": sha, "branch": branch, "run_id": 123, "attempt": 2}
        payload = json.dumps(manifest).encode()
        encoded = b64encode(payload).decode()

        def run(*args):
            self.assertEqual(args[1:3], ("attestation", "verify"))
            self.assertIn(f"{tool['REPO']}/{tool['PUBLISHER']}", args)
            self.assertEqual(payload, Path(args[3]).read_bytes())
            return b""

        def get(url):
            self.assertEqual("actions/runs/123/attempts/2", url)
            return attempt

        with patch.dict(scanner.__globals__, {"run": run}):
            self.assertEqual(123, scanner(tag, sha, branch, encoded, get))
            attempt["conclusion"] = "failure"
            with self.assertRaisesRegex(ValueError, "not successful"):
                scanner(tag, sha, branch, encoded, get)

    def test_legacy_release_remains_verifiable_after_a_failed_rerun(self):
        sha = "a" * 40
        tag, branch = "v2026.12.10", "release/2026.12.10"
        published = release(tag)
        published_attempt = {"id": 123, "run_attempt": 2, "path": tool["PUBLISHER"], "conclusion": "success",
                    "created_at": "2026-12-01T23:58:00Z", "run_started_at": "2026-12-10T23:58:00Z",
                    "updated_at": "2026-12-11T00:01:00Z", "head_repository": {"full_name": tool["REPO"]}}
        original = {**published_attempt, "run_attempt": 1, "conclusion": "failure",
                    "run_started_at": "2026-12-01T23:58:00Z", "updated_at": "2026-12-02T00:01:00Z"}
        rerun = {**published_attempt, "run_attempt": 3, "conclusion": "failure",
                 "run_started_at": "2026-12-11T01:00:00Z", "updated_at": "2026-12-11T01:01:00Z"}
        check = tool["legacy_publication"]

        def get(path, *, pages=False):
            if pages:
                self.assertNotIn("status=success", path)
                self.assertIn("created=2026-11-10..2026-12-11", path)
                return [{"workflow_runs": [rerun]}]
            return {"actions/runs/123/attempts/1": original, "actions/runs/123/attempts/2": published_attempt,
                    "actions/runs/123/attempts/3": rerun}[path]

        def run(*args):
            self.assertEqual(args[-3:], ("--attempt", "2", "--log"))
            return f"release\tName the tag\t2026-12-10T23:59:00Z Release {tag} at {sha} on {branch}\n".encode()

        with patch.dict(check.__globals__, {"run": run}):
            self.assertEqual(123, check(published, tag, sha, branch, get))

    def protection(self):
        environment = {
            "id": 42, "name": "production-release", "can_admins_bypass": False,
            "updated_at": "2026-12-11T00:00:00Z",
            "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True},
            "protection_rules": [{"type": "branch_policy"},
                                 {"type": "required_reviewers",
                                  "reviewers": [{"type": "Team", "reviewer": {"id": 17535378}}]}],
        }
        path = "environments/production-release"
        paths = {
            path: environment,
            path + "/deployment-branch-policies?per_page=100":
                {"total_count": 1, "branch_policies": [{"name": "main", "type": "branch"}]},
        }
        return paths

    def test_protection_is_main_only_and_has_the_existing_deployment_team(self):
        paths = self.protection()
        environment = paths["environments/production-release"]
        self.assertEqual((42, "2026-12-11T00:00:00Z"), tool["verify_environment"](paths.__getitem__))
        environment["can_admins_bypass"] = True
        with self.assertRaisesRegex(ValueError, "bypass"):
            tool["verify_environment"](paths.__getitem__)
        environment["can_admins_bypass"] = False
        environment["protection_rules"][1]["reviewers"][0]["reviewer"]["id"] = 41
        with self.assertRaisesRegex(ValueError, "production-deployers"):
            tool["verify_environment"](paths.__getitem__)

    def test_approval_must_bind_to_the_exact_environment(self):
        good = {"state": "approved", "environments": [{"id": 42, "name": "production-release"}],
                "user": {"login": "release-reviewer"}}
        other = {**good, "environments": [{"id": 43, "name": "production-release"}]}
        self.assertEqual("release-reviewer", tool["reviewer_for_run"]("123", 42, lambda _: [other, good]))
        for history in [[other], [good, good], [{**good, "state": "rejected"}]]:
            with self.subTest(history=history), self.assertRaisesRegex(ValueError, "missing, rejected or ambiguous"):
                tool["reviewer_for_run"]("123", 42, lambda _: history)


def load_tests(loader, tests, pattern):
    route = runpy.run_path(str(Path(__file__).with_name("test-console-route.py")))
    tests.addTests(loader.loadTestsFromTestCase(route["ConsoleTests"]))
    proof = runpy.run_path(str(Path(__file__).with_name("test-console-proof.py")))
    tests.addTests(loader.loadTestsFromTestCase(proof["ProofTests"]))
    compute = runpy.run_path(str(Path(__file__).with_name("test-console-compute.py")))
    tests.addTests(loader.loadTestsFromTestCase(compute["Compute"]))
    return tests


if __name__ == "__main__":
    unittest.main()
