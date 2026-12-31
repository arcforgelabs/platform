"""Exercise the operator command without changing GitHub settings."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import textwrap
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("selector", Path(__file__).with_name("ci-runner.py"))
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class HostedLanes(unittest.TestCase):
    def test_public_ci_has_only_standard_hosted_jobs(self):
        import re
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        jobs = re.split(r"^  [a-z0-9-]+:$", text.split("\njobs:\n", 1)[1], flags=re.M)[1:]
        self.assertGreater(len(jobs), 1)
        self.assertEqual(text.count('    uses: ./.github/workflows/shared-tests.yml'), 1)
        for job in jobs:
            if '    uses: ./.github/workflows/shared-tests.yml' in job:
                self.assertNotIn('secrets:', job)
                self.assertNotIn(': write', job)
                continue
            labels = re.findall(r"^    runs-on: (.*)$", job, re.M)
            self.assertEqual(len(labels), 1)
            self.assertIn(labels[0], {"ubuntu-latest", "ubuntu-slim", "ubuntu-24.04"})
            self.assertNotRegex(job, r"(?m)^    uses:")
        self.assertNotIn("self-hosted", text)
        self.assertNotIn("vars.PLATFORM_CI_RUNNER", text)
        self.assertNotIn("secrets.", text)
        self.assertIn("    name: platform/ci-gate\n", text)
        self.assertIn("    if: ${{ always() }}", text.split("  ci-gate:", 1)[1])

    def test_workflow_sanity_runs_directly_on_github(self):
        import re
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        text = (root / "workflow-sanity.yml").read_text()
        jobs = text.split("\njobs:\n", 1)[1]
        self.assertEqual(re.findall(r"^  ([^ ]+):$", jobs, re.M), ["actionlint"])
        self.assertEqual(re.findall(r"^    runs-on: (.+)$", jobs, re.M), ["ubuntu-slim"])
        self.assertNotRegex(jobs, r"(?m)^    (uses|needs):")
        for term in ("self-hosted", "secrets.", ": write", "PLATFORM_CI_", "disposable"):
            self.assertNotIn(term, text)
        self.assertIn("github.event_name != 'pull_request' || !github.event.pull_request.draft", jobs)
        self.assertIn("persist-credentials: false", jobs)
        self.assertIn('"$RUNNER_TEMP/actionlint" -color', jobs)
        self.assertIn('"$RUNNER_TEMP/z/bin/zizmor" --offline', jobs)

    def test_runner_labels_stay_in_unprivileged_routes(self):
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        target = """fromJSON(format('["self-hosted","linux","x64","platform-gce-main","google-{0}"]', github.run_id))"""
        text = (root / "native-boat.yml").read_text()
        self.assertEqual(text.count(target), 1)
        for route in text.split("    runs-on: >-")[1:]:
            if target in route:
                guard = route.split(target)[0]
                for term in ("github.ref_protected", "github.event_name == 'push'",
                             "github.event.before == vars.PLATFORM_CI_GCE_BASE",
                             "github.run_attempt == 1"):
                    self.assertIn(term, guard)
        trial = (root / "ci-security-canary.yml").read_text()
        self.assertIn("runs-on: [self-hosted, linux, x64, platform-security]", trial)
        self.assertIn("permissions: {}", trial)
        self.assertNotIn("secrets.", trial)
        self.assertNotIn("uses:", trial)
        for name in ("security-review", "leak-guard-private", "labeler"):
            flow = (root / (name + ".yml")).read_text()
            self.assertIn("platform-security", flow)
            self.assertNotIn("platform-security-trusted", flow)
            self.assertNotIn(target, flow)

    def test_native_boat_disposable_call_stays_restricted_and_pinned(self):
        import re
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        workflow = (root / "native-boat.yml").read_text()
        wrapper = workflow.split("  disposable:\n", 1)[1].split("    uses:", 1)[0]
        for clause in ("github.event_name == 'pull_request'", "github.run_attempt == 1",
                       "!github.event.pull_request.draft", "github.actor_id == '7961255'",
                       "github.event.repository.private", "head.repo.id == github.event.repository.id",
                       "head.sha == vars.PLATFORM_CI_DISPOSABLE_SHA",
                       "head.ref == vars.PLATFORM_CI_DISPOSABLE_BRANCH", "base.ref == 'main'"):
            self.assertIn(clause, wrapper)
        self.assertNotIn(": write", wrapper)
        matches = re.findall(r"uses: arcforgelabs/platform/.github/workflows/disposable-[a-z-]+\.yml@([a-f0-9]{40})\n", workflow)
        self.assertEqual(len(matches), 1)

    def test_disposable_route_is_separate_and_pinned(self):
        import re
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        for name in ("native-boat", "security-review", "leak-guard-private", "labeler"):
            workflow = (root / (name + ".yml")).read_text()
            security = name in ("security-review", "leak-guard-private", "labeler")
            group = ('[self-hosted, linux, x64, platform-security, "google-${{ github.run_id }}"]' if name == 'leak-guard-private'
                     else '["self-hosted","linux","x64","platform-security","google-{0}"]')
            if security:
                self.assertIn(group, workflow)
            else:
                self.assertNotIn(group, workflow)
                self.assertIn("uses: arcforgelabs/platform/.github/workflows/disposable-" + name + ".yml@", workflow)
            self.assertNotIn("platform-disposable-build", workflow)
            self.assertNotIn("platform-security-trusted", workflow)
            if not security:
                self.assertNotRegex(workflow, r"\bsecrets(?:\.|\[)[A-Z_]+")
            for route in re.findall(r"^    runs-on: >-\n((?:      .*\n)+)", workflow, re.M):
                if group not in route:
                    continue
                guard = route.split('fromJSON(', 1)[0]
                self.assertIn("github.run_attempt == 1", guard)
                for rule in ("github.repository_id == '1409878220'", "github.event.repository.private",
                             "head.repo.id == github.event.repository.id", "base.ref == 'main'",
                             "head.ref == vars.PLATFORM_CI_DISPOSABLE_BRANCH",
                             "head.sha == vars.PLATFORM_CI_DISPOSABLE_SHA"):
                    self.assertIn(rule, guard, name)
                if security:
                    self.assertIn("github.ref == 'refs/heads/main' && github.ref_protected", guard)
        public = (root / "leak-guard.yml").read_text()
        private = (root / "leak-guard-private.yml").read_text()
        self.assertIn("runs-on: ubuntu-slim", public)
        self.assertNotIn("workflow_call", private)
        self.assertIn("environment: leak-guard", private)
        self.assertIn("github.workflow_ref == 'arcforgelabs/platform/.github/workflows/leak-guard-private.yml@refs/heads/main'", private)
        self.assertEqual(public.split("    timeout-minutes:", 1)[1].strip(),
                         private.split("    timeout-minutes:", 1)[1].strip())
        self.assertEqual(public.split("  pull_request_target:", 1)[1].split("permissions:", 1)[0],
                         private.split("  pull_request_target:", 1)[1].split("permissions:", 1)[0])
        self.assertEqual(public.split("    if: >-", 1)[1].split(" }}", 1)[0].replace("!(", "("),
                         private.split("    if: >-", 1)[1].split(" }}", 1)[0].replace("leak-guard-private.yml@", "leak-guard.yml@"))
        review = (root / "security-review.yml").read_text()
        for rule in ("matrix.head == (github.event.pull_request.head.sha || github.event.workflow_run.head_sha)", "matrix.ciRunAttempt == 1",
                     "matrix.ciRunId == github.event.workflow_run.id", "workflow_run.workflow_id == 413289633"):
            self.assertIn(rule, review)
        self.assertEqual(review.count("!startsWith(runner.name, 'security-slot-')"), 2)

    def test_google_default_is_scoped_to_the_reviewed_jobs(self):
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        private = "vars.PLATFORM_CI_GOOGLE == 'on'"
        extra = {"cato-runtime"}
        selected = {f.stem for f in root.glob("*.yml") if private in f.read_text()}
        self.assertEqual(selected, extra | {"labeler", "leak-guard", "leak-guard-private",
                                           "native-boat", "security-review"})
        for name in extra:
            text = (root / (name + ".yml")).read_text()
            self.assertEqual(text.count("platform-google-extra"), 1)
            self.assertNotIn("secrets.", text)
            self.assertNotIn(": write", text)
            guard = text.split(private, 1)[1].split("platform-google-extra", 1)[0]
            for term in ("github.event.repository.private", "github.actor_id == '7961255'",
                         "github.run_attempt == 1", "github.ref_protected",
                         "github.event.pull_request.head.repo.id == github.event.repository.id"):
                self.assertIn(term, guard, name)
            self.assertIn("github.workflow_ref == 'arcforgelabs/platform/.github/workflows/" + name + ".yml@refs/heads/main'", guard)
            self.assertNotIn("platform-release.yml", guard)
        trusted = {f.stem for f in root.glob("*.yml") if "vars.PLATFORM_CI_GOOGLE_SECURITY" in f.read_text()}
        self.assertEqual(trusted, {"labeler", "leak-guard", "leak-guard-private", "security-review"})
        for name in trusted:
            text = (root / (name + ".yml")).read_text()
            self.assertEqual(text.count(private), text.count("vars.PLATFORM_CI_GOOGLE_SECURITY == 'on' && " + private))
            for term in ("!github.event.pull_request.draft", "github.event.pull_request.user.id == 7961255",
                         "github.event.pull_request.head.repo.id == github.event.repository.id"):
                self.assertIn(term, text, name)
        review = (root / "security-review.yml").read_text()
        self.assertEqual(review.count("github.event.workflow_run.pull_requests[0].head.sha == github.event.workflow_run.head_sha"), 2)

    def test_only_publish_reusable_markers(self):
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        marker = text.split("\n  lane-pass-markers:\n", 1)[1].split("\n  pr-failure-report:", 1)[0]
        self.assertIn("    runs-on: ubuntu-slim\n", marker)
        self.assertIn("needs.checks-ui.result == 'success' && needs.preflight.outputs.ui_full == 'true'", marker)
        self.assertIn("needs.checks-customers-recommended-setup.result == 'success' && needs.preflight.outputs.customer_full == 'true'", marker)
        self.assertNotIn("checks-extensions", marker)
        self.assertEqual(text.count("key: ci-lane-pass-v1-checks-extensions-"), 1)
        plugin = text.split("\n  checks-extensions:\n", 1)[1].split("\n  checks-customers-recommended-setup:", 1)[0]
        self.assertIn("!startsWith(runner.name, 'blacksmith-')", plugin)
        self.assertIn("if: steps.extension-marker.outcome == 'success'", plugin)

    def test_only_passed_non_draft_pr_gate_records_coverage(self):
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        for key in ("tested_tree", "tested_lanes"):
            self.assertIn(key + ": ${{ steps.scope.outputs." + key + " }}", text)
        after_gate = text.split("    - name: Every selected lane passed", 1)[1]
        self.assertIn("    - name: PR coverage v1 ${{ needs.preflight.outputs.tested_tree }} "
                      "${{ needs.preflight.outputs.tested_lanes }}\n"
                      "      if: success() && github.event_name == 'pull_request' && !github.event.pull_request.draft\n",
                      after_gate)

    def test_auxiliary_jobs_avoid_a_paused_blacksmith(self):
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        text = (root / "native-boat.yml").read_text()
        route = text.split("    runs-on: >-", 1)[1].split("    timeout-minutes:", 1)[0]
        self.assertIn("vars.PLATFORM_CI_PR_LOCAL != 'on' &&", route)
        self.assertIn("github.run_attempt == 1 && vars.PLATFORM_CI_RUNNER == 'blacksmith'", route)
        self.assertIn("'blacksmith-2vcpu-ubuntu-2404' || 'ubuntu-slim'", route)

    def test_skipped_local_ancestor_does_not_suppress_selected_jobs(self):
        # GitHub evaluates implicit success() across the entire dependency chain.
        import re
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        jobs = re.split(r"^  ([a-z0-9-]+):$", workflow, flags=re.M)
        checked = set()
        for name, body in zip(jobs[1::2], jobs[2::2]):
            if not re.search(r"^    needs: (preflight|\[preflight, native-build\])$", body, re.M):
                continue
            checked.add(name)
            guard = body.split("    if: ", 1)[1].splitlines()[0]
            expected = "!cancelled() && needs.preflight.result == 'success' && "
            if name == "shared-tests":
                self.assertIn(expected[:-4], guard)
                self.assertIn("uses: ./.github/workflows/shared-tests.yml", body)
                continue
            if name == "checks-c0test-native":
                expected += "needs.native-build.result == 'success' && "
            self.assertIn(expected + "(", guard, name)
            self.assertIn("needs.preflight.outputs.", guard)
            self.assertTrue(guard.endswith(") }}"))
        self.assertTrue({"security-policy", "native-build", "checks-c0test-native", "checks-roles"} <= checked)


class Settings(unittest.TestCase):
    def test_repository_override_on_later_page(self):
        pages = ['[{"total_count":1,"variables":[{"name":"PLATFORM_CI_RUNNER","value":"boat"}]}]',
                 '[{"total_count":2,"variables":[{"name":"OTHER","value":"off"}]},'
                 '{"total_count":2,"variables":[{"name":"PLATFORM_CI_RUNNER","value":"off"}]}]']
        with patch.object(ci, "gh", side_effect=pages) as api:
            self.assertEqual(ci.settings(), ("off", "off"))
            for call in api.call_args_list:
                self.assertIn("--paginate", call.args)


class Selector(unittest.TestCase):
    def setUp(self):
        self.state = {ci.BOX: "off", ci.RUNNER: "off"}
        self.writes = []
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))
        self.enterContext(patch.object(ci, "settings", lambda: tuple(self.state.values())))
        self.enterContext(patch.object(ci, "gh", self.write))

    def write(self, *args):
        self.assertEqual(args[:2], ("variable", "set"))
        self.state[args[2]] = args[-1]
        self.writes.append(tuple(self.state.values()))

    def test_clear_hidden_paid_choice_before_box(self):
        self.state.update({ci.BOX: "on", ci.RUNNER: "blacksmith"})
        ci.switch("native", False)
        self.assertEqual(self.writes, [("on", "off"), ("off", "off")])

    def test_paid_opt_in_and_rollback(self):
        for mode in ci.PAID:
            with self.assertRaises(ValueError):
                ci.switch(mode, False)
            self.assertEqual(self.state[ci.RUNNER], "off")
            ci.switch(mode, True)
            self.assertEqual(self.state[ci.RUNNER], mode)
            ci.switch("native", False)
            self.assertEqual(self.state[ci.RUNNER], "off")

    def test_slot_requires_a_passing_job_on_current_main(self):
        slot = "a" * 32
        run = dict(status="completed", conclusion="success", run_attempt=1,
                   path=".github/workflows/workstation-runner.yml",
                   event="workflow_dispatch", actor={"id": 7961255},
                   head_branch="main", display_title=f"Workstation ready {slot}", head_sha="new")
        job = dict(name="manage", conclusion="skipped")
        def read(path):
            if path.endswith("/commits/main"):
                return dict(sha="new")
            if "/jobs?" in path:
                return dict(total_count=1, jobs=[job])
            return run

        with patch.object(ci, "require_repository"), patch.object(ci, "read", read), patch.object(
                ci, "gh", return_value='{"workflow_run_id":1}'):
            with self.assertRaises(ValueError):
                ci.require_local(slot)
            job["conclusion"] = "success"
            ci.require_local(slot)
            for field, value in [("head_sha", "old"), ("run_attempt", 2), ("conclusion", "failure"),
                                 ("display_title", "other"), ("actor", {"id": 2})]:
                with patch.dict(run, {field:value}), self.assertRaises(ValueError):
                    ci.require_local(slot)

    def test_workstation_admission(self):
        repo = dict(id=1, private=True, allow_forking=True, default_branch="main")
        branch = dict(protected=True)
        policy = dict(run_workflows_from_fork_pull_requests=False)
        group = dict(name="platform-workstation-ci", id=2, visibility="selected",
                     default=False, inherited=False, allows_public_repositories=False,
                     restricted_to_workflows=True,
                     selected_workflows=[ci.REPO + "/.github/workflows/ci.yml@refs/heads/main"])
        runner = dict(id=3, busy=False, ephemeral=True, status="offline",
                      labels=[dict(name=x) for x in ("self-hosted", "linux", "x64", "platform-workstation")])
        def read(path):
            if path == ci.API:
                return repo
            if path == ci.API + "/branches/main":
                return branch
            if "fork-pr-workflows" in path:
                return policy
            if "repositories?" in path:
                return dict(total_count=1, repositories=[dict(id=1)])
            if "runner-groups?" in path:
                return dict(total_count=1, runner_groups=[group])
            self.assertEqual(path, ci.ORG + "/2/runners?per_page=100")
            return dict(total_count=1, runners=[runner])

        with patch.object(ci, "read", read):
            with self.assertRaises(ValueError):
                ci.switch("local", False)
            runner["status"] = "online"
            runner["labels"].append(dict(name="arcforge-ci"))
            with self.assertRaises(ValueError):
                ci.switch("local", False)
            self.assertFalse(self.writes)
            runner["labels"].pop()
            for obj, field, value in [
                (repo, "private", False), (repo, "default_branch", "dev"),
                (branch, "protected", False),
                (policy, "run_workflows_from_fork_pull_requests", True),
                (group, "name", "platform-ci"), (group, "visibility", "all"),
                (group, "default", True), (group, "inherited", True),
                (group, "allows_public_repositories", True),
                (group, "restricted_to_workflows", False),
                (group, "selected_workflows", [ci.REPO + "/.github/workflows/ci.yml@refs/heads/dev"]),
                (group, "selected_workflows", group["selected_workflows"] + ["other"]),
                (runner, "busy", True), (runner, "ephemeral", False),
            ]:
                with self.subTest(field=field), patch.dict(obj, {field: value}):
                    with self.assertRaises(ValueError):
                        ci.switch("local", False)
                    self.assertFalse(self.writes)
            ci.switch("local", False)
            ci.switch("native", False)
            self.assertEqual(self.writes, [("off", "local"), ("off", "off")])


@unittest.skipUnless(sys.platform == "linux", "CI uses Bash on Linux")
class Recovery(unittest.TestCase):
    def setUp(self):
        self.run = dict(status="completed", conclusion="failure", run_attempt=2,
                        path=".github/workflows/ci.yml", event="pull_request", head_sha="abc",
                        pull_requests=[dict(number=12)], repository={"private": True}, head_repository={"full_name": ci.REPO})
        self.pr = dict(state="open", draft=False, head=dict(sha="abc", repo=dict(full_name=ci.REPO)))
        self.job = dict(labels=["ubuntu-latest"], id=17, name="checks-edge", runner_id=0, runner_name="",
                        steps=[], conclusion="failure")
        self.note = "The job was not started because recent account payments have failed"
        self.enterContext(patch.object(ci, "settings", return_value=("off", "blacksmith")))
        self.enterContext(patch.object(ci, "read", self.read))
        self.enterContext(patch.object(ci, "gh", side_effect=AssertionError("Unexpected write")))

    def read(self, path):
        if path == ci.API + "/actions/runs/33":
            return self.run
        if path == ci.API + "/pulls/12":
            return self.pr
        if path in [ci.API + f"/actions/runs/33/attempts/{n}/jobs?per_page=100" for n in (1, 2)]:
            return dict(total_count=2, jobs=[self.job, dict(name="preflight", labels=["ubuntu-slim"],
                                                          conclusion="success")])
        if path == ci.API + "/check-runs/17/annotations?per_page=100":
            return [{"message": self.note}]
        if path == ci.API + "/contents/.github/workflows/ci.yml?ref=abc":
            import base64
            return dict(content=base64.b64encode((Path(ci.__file__).resolve().parents[1]
                                                  / self.run["path"]).read_bytes()))
        self.fail(path)

    def report(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            ci.plan(33)
        return output.getvalue()

    def test_exact_next_attempt_and_failed_only(self):
        self.assertNotIn("PLATFORM_CI_RETRY=", self.report())
        # Exercise the operator's legacy diagnostic with a synthetic old workflow.
        with patch.object(Path, "read_bytes", return_value=b"vars.PLATFORM_CI_RETRY"):
            self.assertIn("PLATFORM_CI_RETRY=33:3 and retry failed jobs only", self.report())
        self.run["head_repository"]["full_name"] = "fork/platform"
        self.assertNotIn("PLATFORM_CI_RETRY", self.report())
        self.run["conclusion"] = "success"
        self.assertIn("No recovery", self.report())

    def test_pause_and_real_failures_never_recommend_a_pin(self):
        for message in ("services-paused", "Services are paused"):
            self.note = message
            self.assertIn("services-paused", self.report())
            self.assertNotIn("PLATFORM_CI_RETRY", self.report())
        self.note = "spending limit needs to be increased"
        self.job.update(runner_id=7, steps=[{}])
        self.assertIn("inspect", self.report())
        self.assertNotIn("PLATFORM_CI_RETRY", self.report())

    def test_stale_draft_and_box(self):
        self.pr["draft"] = True
        self.assertNotIn("PLATFORM_CI_RETRY", self.report())
        self.pr["draft"] = False
        self.pr["head"]["sha"] = "different"
        self.assertNotIn("PLATFORM_CI_RETRY", self.report())
        self.pr["head"]["sha"] = "abc"
        self.job["labels"] = ["self-hosted", "arcforge-ci"]
        self.assertNotIn("PLATFORM_CI_RETRY", self.report())

    def test_hosted_boundaries(self):
        for name in ("native-build (a)", "checks-workstation", "checks-c0test-native"):
            self.job["name"] = name
            self.assertIn("Outside the retry route", self.report())
        for workflow in ("security-review", "leak-guard"):
            self.run["path"] = f".github/workflows/{workflow}.yml"
            self.job["name"] = "resolve"
            self.assertIn("Outside the retry route", self.report())



@unittest.skipUnless(sys.platform == "linux", "CI uses Bash on Linux")
class PublicOutput(unittest.TestCase):
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()

    def run_step(self, script, cwd, **env):
        import os
        result = subprocess.run(["bash", "-eo", "pipefail", "-c", textwrap.dedent(script)],
                                cwd=cwd, env={**os.environ, **env}, text=True, capture_output=True)
        self.assertNotIn("c0test", result.stdout + result.stderr)
        return result

    def test_preflight_loads_ancestors_without_listing_other_branches(self):
        job = self.workflow.split("  preflight:\n", 1)[1].split("    - name: Reject a second", 1)[0]
        self.assertIn("fetch-depth: ${{ github.event.repository.private && '0' || '1' }}\n", job)
        step = job.split("      run: |\n", 1)[1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Fixture", "-c",
                    "user.email=test@example.invalid", *args], cwd=root, text=True).strip()
            git("init", "-q", "-b", "main", "source")
            git("-C", "source", "commit", "--allow-empty", "-qm", "base")
            base = git("-C", "source", "rev-parse", "HEAD")
            git("-C", "source", "branch", "c0test")
            git("-C", "source", "commit", "--allow-empty", "-qm", "head")
            sha = git("-C", "source", "rev-parse", "HEAD")
            git("-c", "protocol.file.allow=always", "clone", "-q", "--depth=1",
                (root / "source").as_uri(), "copy")
            self.assertEqual(self.run_step(step, root / "copy", GITHUB_SHA=sha,
                                           GIT_ALLOW_PROTOCOL="file").returncode, 0)
            self.assertEqual(git("-C", "copy", "rev-parse", "HEAD^"), base)
            self.assertNotIn("c0test", git("-C", "copy", "branch", "-r"))
            self.assertNotEqual(self.run_step(step, root / "copy", GITHUB_SHA=base).returncode, 0)

    def test_failed_suites_and_subprocesses_cannot_replay_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = root / "agent-venv/bin/python3"
            runner.parent.mkdir(parents=True)
            runner.write_text("#!/bin/bash\necho c0test\nbash -c 'echo c0test >&2'\nexit 7\n")
            runner.chmod(0o755)
            for name in ("test-queue-check", "test-platform-reviewed-apply.py",
                         "test-platform-billing-watch.py", "test-platform-customer-gateway.py"):
                command = next(line for line in self.workflow.splitlines() if "/" + name + " " in line)
                step = command + self.workflow.split(command, 1)[1].split("\n        }", 1)[0] + "\n        }"
                result = self.run_step(step, root, RUNNER_TEMP=tmp, PATH=str(runner.parent) + ":/usr/bin:/bin")
                self.assertEqual(result.returncode, 1)
                self.assertIn("::error::" + name, result.stdout)

    def test_suite_summary_preserves_exit_code_without_raw_output(self):
        root = Path(__file__).resolve().parents[1]
        self.assertIn("bash scripts/ci-test-summary python3 -I scripts/gateway/test-operator-client.py", self.workflow)
        script = """bash scripts/ci-test-summary bash -c 'echo c0test; echo c0test >&2; exit "$RESULT"' tests/sample.py"""
        for code in (0, 17):
            with self.subTest(code=code):
                result = self.run_step(script, root, RESULT=str(code))
                self.assertEqual(code, result.returncode)
                self.assertEqual(result.stderr, "")
                self.assertEqual(result.stdout.strip(), "sample.py passed" if not code else
                                 "::error::sample.py failed (exit 17)")

    def test_workspace_failures_are_aggregated_and_still_block(self):
        job = self.workflow.split("      name: One state for each box", 1)[1]
        step = job.split("      run: |\n", 1)[1].split("\n    - ", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            import shutil
            source = Path(__file__).resolve().parents[1] / "tofu/customers"
            stack = root / "tofu/customers"
            (stack / "tests").mkdir(parents=True)
            shutil.copy(source / "tests/run-workspaces.py", stack / "tests")
            shutil.copy(source / "reef-move.tf", stack)
            shutil.copytree(source / "tests/fixtures/reef-move", stack / "tests/fixtures/reef-move")
            stub = root / "tofu-bin/tofu"
            stub.parent.mkdir()
            stub.write_text('#!/bin/bash\necho "c0test $TF_WORKSPACE"\necho "$*" >&2\necho ran >>calls\nexit "$FAIL"\n')
            stub.chmod(0o755)
            script = 'export PATH="$PWD/tofu-bin:$PATH"\n' + textwrap.dedent(step)
            self.assertNotEqual(self.run_step(script, root, FAIL="0").returncode, 0)
            shutil.copytree(source / "tests/state", stack / "tests/state")
            count = len(list((stack / "tests/state").glob("*/")))
            self.assertNotEqual(self.run_step(script, root, FAIL="1").returncode, 0)
            self.assertEqual((stack / "calls").read_text().splitlines(), ["ran"] * count)
            self.assertEqual(self.run_step(script, root, FAIL="0").returncode, 0)
            self.assertFalse(list(stack.glob("mock-workspaces-*")))
            (stack / "reef-move.tf").write_text('  reef_move = terraform.workspace == "box-c0test" ? {} : {}')
            self.assertNotEqual(self.run_step(script, root, FAIL="0").returncode, 0)
            self.assertFalse(list(stack.glob("mock-workspaces-*")))

    def test_profile_command_requires_one_suite_and_propagates_failure(self):
        step = "        profiles=(" + self.workflow.split("        profiles=(", 1)[1].split("\n        python3 -I ", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = root / "agent-venv/bin/python3"
            runner.parent.mkdir(parents=True)
            runner.symlink_to(sys.executable)
            suite = root / "ansible/roles/gateway-runner/tests/test-c0test-bwrap-profile.py"
            suite.parent.mkdir(parents=True)
            def check():
                return self.run_step(step, root, RUNNER_TEMP=tmp).returncode
            self.assertNotEqual(check(), 0)
            suite.write_text("import sys; print(__file__); sys.exit('c0test')")
            self.assertNotEqual(check(), 0)
            suite.write_text("print(__file__)")
            self.assertEqual(check(), 0)
            suite.with_name("test-second-bwrap-profile.py").touch()
            self.assertNotEqual(check(), 0)

if __name__ == "__main__":
    unittest.main()
