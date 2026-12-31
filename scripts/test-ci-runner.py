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
    def test_disposable_result_requires_all_three_successes(self):
        from itertools import product
        import subprocess
        text = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        result = text.split("  disposable-result:\n")[1].split("  pr-local:\n")[0]
        self.assertIn("|| 'platform/ci-gate' }}", result)
        self.assertIn("needs: [disposable, disposable-verdict]", result)
        self.assertIn("permissions: {}", result)
        self.assertIn("VERDICT: ${{ needs.disposable-verdict.result }}", result)
        self.assertIn("GATE: ${{ needs.disposable.outputs.gate }}", result)
        self.assertIn("GRAPH: ${{ needs.disposable.result }}", result)
        script = result.split("      run: |\n", 1)[1].strip()
        for states in product(("success", "failure", "cancelled", "skipped", ""), repeat=3):
            env = dict(zip(("GRAPH", "GATE", "VERDICT"), states))
            rc = subprocess.run(["bash", "-ec", script], env=env).returncode
            self.assertEqual(rc == 0, states == ("success",) * 3, states)

    def test_runner_labels_stay_in_unprivileged_routes(self):
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        target = """fromJSON(format('["self-hosted","linux","x64","platform-gce-main","google-{0}"]', github.run_id))"""
        for name, count in (("ci", 20), ("workflow-sanity", 1), ("native-boat", 1)):
            text = (root / (name + ".yml")).read_text()
            native = target.replace("google-", "google-native-")
            self.assertEqual(text.count(native), int(name == "ci"))
            if name == "ci":
                native_job = text.split("\n  native-build:", 1)[1].split("\n    steps:", 1)[0]
                self.assertIn(native, native_job)
            text = text.replace(native, target)
            self.assertEqual(text.count(target), count)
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

    def test_disposable_verdict_requires_graph_and_lane_gate(self):
        import re
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        pins = set()
        for flow in ("ci", "native-boat", "workflow-sanity"):
            workflow = (root / (flow + ".yml")).read_text()
            wrapper = workflow.split("  disposable:\n", 1)[1].split("    uses:", 1)[0]
            for clause in ("github.event_name == 'pull_request'", "github.run_attempt == 1",
                           "!github.event.pull_request.draft", "github.actor_id == '7961255'",
                           "github.event.repository.private", "head.repo.id == github.event.repository.id",
                           "head.sha == vars.PLATFORM_CI_DISPOSABLE_SHA",
                           "head.ref == vars.PLATFORM_CI_DISPOSABLE_BRANCH", "base.ref == 'main'"):
                self.assertIn(clause, wrapper)
            self.assertNotIn(": write", wrapper)
            matches = re.findall(r"uses: arcforgelabs/platform/.github/workflows/disposable-[a-z-]+\.yml@([a-f0-9]{40})\n", workflow)
            self.assertEqual(len(matches), 2 if flow == "ci" else 1)
            pins.update(matches)
        self.assertEqual(len(pins), 1)
        ci = (root / "ci.yml").read_text()
        verdict = ci.split("  disposable-verdict:\n")[1].split("  pr-local:\n")[0]
        self.assertIn("always() &&", verdict)
        self.assertIn("permissions: {}", verdict)
        self.assertIn("graph: ${{ needs.disposable.result }}", verdict)
        self.assertIn("gate: ${{ needs.disposable.outputs.gate }}", verdict)
        self.assertIn("needs.disposable.result == 'skipped' && 'platform/ci-gate'", ci)
        self.assertIn("always() && needs.disposable.result == 'skipped'", ci)

    def test_disposable_route_is_separate_and_pinned(self):
        import re
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        for name in ("ci", "native-boat", "workflow-sanity", "security-review", "leak-guard-private", "labeler"):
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
                if "needs.preflight.outputs.disposable == 'true'" in guard:
                    self.assertEqual(name, "ci")
                    continue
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
        extra = {"console-release-staging", "cato-runtime"}
        selected = {f.stem for f in root.glob("*.yml") if private in f.read_text()}
        self.assertEqual(selected, extra | {"ci", "labeler", "leak-guard", "leak-guard-private",
                                           "native-boat", "workflow-sanity", "security-review"})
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
        guard, route = marker.split("    runs-on: >-", 1)
        # Match the Blacksmith retry selector in runs-on, including the exact run and attempt.
        retry = route.split("(needs.preflight.outputs.retry_eligible", 1)[1].split(" &&\n          'blacksmith-", 1)[0]
        self.assertIn("!(needs.preflight.outputs.retry_eligible " + " ".join(retry.split()), guard)
        self.assertIn("!(github.run_attempt == 1 && needs.preflight.outputs.blacksmith == 'true' && "
                      "needs.preflight.outputs.boat_all == '')", guard)
        self.assertIn("needs.preflight.outputs.disposable != 'true'", guard)
        self.assertIn("'ubuntu-slim'", route)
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
        for name in ("workflow-sanity.yml", "native-boat.yml"):
            with self.subTest(workflow=name):
                text = (root / name).read_text()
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
class WorkflowRetry(unittest.TestCase):
    def test_local_pr_proof_and_hosted_fallback(self):
        root = Path(__file__).resolve().parents[1] / ".github/workflows"
        caller = (root / "ci.yml").read_text()
        worker = (root / "ci-pr-local.yml").read_text()
        local, pre = caller.split("  pr-local:\n", 1)[1].split("  preflight:\n", 1)
        pre = pre.split("  check-additional:\n", 1)[0]
        for clause in ("github.run_attempt == 1", "github.event_name == 'pull_request'",
                       "!github.event.pull_request.draft", "github.event.repository.private",
                       "github.event.pull_request.base.ref == 'main'",
                       "github.event.pull_request.head.repo.id == github.event.repository.id",
                       "vars.PLATFORM_CI_PR_LOCAL == 'on'"):
            self.assertIn(clause, local)
            self.assertIn(clause, worker)
        self.assertIn("ci-pr-local.yml@6f40e664decdffa1005522b10893aa67a9a9a774", local)
        self.assertIn("needs.pr-local.result == 'skipped'", pre)
        self.assertEqual(pre.count("needs.pr-local.result == 'success' && needs.pr-local.outputs.tested_merge == github.sha"), 3)
        self.assertNotIn("secrets:", local + worker)
        self.assertIn("persist-credentials: false", worker)
        self.assertIn("group: platform-workstation-pr", worker)
        suites = [line.strip() for line in worker.splitlines() if line.strip().startswith("python3 -I ")]
        self.assertEqual(len(suites), 4)
        for suite in suites:
            self.assertIn('if [ "${{ needs.pr-local.result }}" != success ]; then ' + suite, pre)
        script = textwrap.dedent(pre.split("      id: runner\n", 1)[1].split("    - name:", 1)[0].split("      run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            for local_result, expected in (("true", "false"), ("false", "true")):
                output.write_text("")
                subprocess.run(["bash", "-ec", script], check=True, stdout=subprocess.PIPE,
                               env={"GITHUB_OUTPUT": str(output), "ATTEMPT": "1", "EVENT": "pull_request",
                                    "REPO": "arcforgelabs/platform", "HEAD_REPO": "arcforgelabs/platform",
                                    "RUNNER": "blacksmith", "PR_LOCAL": local_result,
                                    "BOAT_UNTIL": str(int(time.time()) + 300)})
                values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual(values["blacksmith"], expected)
                if local_result == "true":
                    self.assertEqual((values["box"], values["boat"]), ("false", ""))

    def test_retry_provider_used_for_role_reuse_without_boat(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        runner = workflow.split("      id: runner\n", 1)[1].split("    - name:", 1)[0]
        script = textwrap.dedent(runner.split("      run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            for pinned in ("true", "false"):
                output.write_text("")
                subprocess.run(["bash", "-ec", script], check=True, stdout=subprocess.PIPE,
                               env={"GITHUB_OUTPUT": str(output), "ATTEMPT": "2",
                                    "RUNNER": "blacksmith", "RETRY_BLACKSMITH": pinned,
                                    "BOAT_UNTIL": str(int(time.time()) + 300)})
                values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual(values["blacksmith"], pinned)
                self.assertEqual(values["boat"], "")
                self.assertEqual(values["box"], "false")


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

    def test_workspace_failures_are_aggregated_and_still_block(self):
        job = self.workflow.split("      name: One state for each box", 1)[1]
        step = job.split("      run: |\n", 1)[1].split("\n    - ", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stub = 'tofu() { echo "$TF_WORKSPACE"; echo "$*" >&2; echo ran >>calls; return "$FAIL"; }\n'
            script = stub + textwrap.dedent(step)
            self.assertNotEqual(self.run_step(script, root, FAIL="0").returncode, 0)
            for name in ("c0test", "other"):
                (root / "tofu/customers/tests/state" / name).mkdir(parents=True)
            self.assertNotEqual(self.run_step(script, root, FAIL="1").returncode, 0)
            self.assertEqual((root / "calls").read_text().splitlines(), ["ran", "ran"])
            self.assertEqual(self.run_step(script, root, FAIL="0").returncode, 0)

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
