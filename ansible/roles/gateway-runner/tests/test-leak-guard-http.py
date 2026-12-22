#!/usr/bin/env python3
"""Real loopback HTTP boundary; fixed fake credential, no GitHub or provider calls."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
from runpy import run_path
import subprocess
import tempfile
import threading
import unittest
from urllib.error import HTTPError

SOURCE = Path(__file__).resolve().parents[4] / "tofu/github/leak_guard_preflight.py"
ENV_PATH = "/repos/arcforgelabs/platform/environments/leak-guard"
LIST_PATH = "/repos/arcforgelabs/platform/environments?per_page=100&page=1"
POLICY_PATH = ENV_PATH + "/deployment-branch-policies?per_page=100&page=1"


def default_environment():
    return dict(name="leak-guard", can_admins_bypass=True, protection_rules=[],
                deployment_branch_policy=None, wait_timer=None, prevent_self_review=None)


class HTTPPreflight(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("leak_guard", SOURCE)
        self.guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.guard)
        self.routes = {
            LIST_PATH: [(200, dict(total_count=1, environments=[dict(name="leak-guard")]))],
            ENV_PATH: [(200, default_environment())],
            # GitHub does NOT list policies when the exact environment has null policy.
            POLICY_PATH: [(404, dict(message="Not Found"))],
        }
        self.requests = []
        self.inventory_token = "local-test-only"
        self.authorizations = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                owner.requests.append(self.path)
                authorization = self.headers.get("Authorization")
                owner.authorizations.append(authorization)
                # Administration/issues write alone cannot enumerate environments.
                if authorization != f"Bearer {owner.inventory_token}":
                    status, body = 403, dict(message="Actions read required")
                elif self.path not in owner.routes:
                    status, body = 500, dict(message="unexpected fixture request")
                else:
                    replies = owner.routes[self.path]
                    status, body = replies.pop(0) if len(replies) > 1 else replies[0]
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=0.01))
        thread.start()

        def stop():
            self.server.shutdown()
            self.server.server_close()
            thread.join()

        self.addCleanup(stop)
        self.guard.BASE = f"http://127.0.0.1:{self.server.server_port}/repos/arcforgelabs/platform/environments"
        self.guard.ENV = self.guard.BASE + "/leak-guard"
        self.get = self.guard.fetcher("local-test-only")

    def protected(self):
        env = default_environment()
        env.update(can_admins_bypass=False, deployment_branch_policy=dict(
            protected_branches=False, custom_branch_policies=True))
        return env

    def test_null_policy_is_affirmative_not_a_policy_list_404_exception(self):
        # The handler really returns 404 if called; acceptance must not depend on swallowing it.
        with self.assertRaises(HTTPError) as caught:
            self.get(self.guard.ENV + "/deployment-branch-policies?per_page=100&page=1")
        self.assertEqual(caught.exception.code, 404)
        self.requests.clear()
        self.guard.check(self.get, "fresh")
        self.assertEqual(self.requests, [LIST_PATH, ENV_PATH, ENV_PATH])

    def test_environment_403_and_404_are_not_absence_on_either_read(self):
        for status in (403, 404):
            for second in (False, True):
                with self.subTest(status=status, second=second):
                    self.requests.clear()
                    self.routes[ENV_PATH] = ([(200, default_environment())] if second else []) + [
                        (status, dict(message="refused"))]
                    with self.assertRaises(HTTPError) as caught:
                        self.guard.check(self.get, "fresh")
                    self.assertEqual(caught.exception.code, status)
                    self.assertNotIn(POLICY_PATH, self.requests)

    def test_inventory_403_and_404_are_not_absence(self):
        for status in (403, 404):
            with self.subTest(status=status):
                self.routes[LIST_PATH] = [(status, dict(message="refused"))]
                with self.assertRaises(HTTPError) as caught:
                    self.guard.check(self.get, "fresh")
                self.assertEqual(caught.exception.code, status)

    def test_recheck_rejects_environment_changes(self):
        for change in (dict(deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True)),
                       dict(protection_rules=[dict(type="required_reviewers")]),
                       dict(can_admins_bypass=False), dict(can_admins_bypass=1), dict(wait_timer=1),
                       dict(prevent_self_review=True), dict(name="other"),
                       dict(id=9)):
            with self.subTest(change=change):
                before = default_environment()
                before["id"] = 8
                after = dict(before, **change)
                self.routes[ENV_PATH] = [(200, before), (200, after)]
                with self.assertRaises(self.guard.Refused):
                    self.guard.check(self.get, "fresh")

    def test_only_explicit_null_empty_default_can_skip_policy_inventory(self):
        for change in (dict(protection_rules=[dict(type="branch_policy")]),
                       dict(protection_rules=[dict(type="required_reviewers")]),
                       dict(deployment_branch_policy={}), dict(can_admins_bypass=1),
                       dict(wait_timer=0), dict(prevent_self_review=False)):
            with self.subTest(change=change):
                self.routes[ENV_PATH] = [(200, dict(default_environment(), **change))]
                with self.assertRaises(self.guard.Refused):
                    self.guard.check(self.get, "fresh")
        for key in ("deployment_branch_policy", "protection_rules"):
            with self.subTest(missing=key):
                env = default_environment()
                del env[key]
                self.routes[ENV_PATH] = [(200, env)]
                with self.assertRaises(self.guard.Refused):
                    self.guard.check(self.get, "fresh")

    def test_enabled_policy_list_errors_remain_errors(self):
        self.routes[ENV_PATH] = [(200, self.protected())]
        for mode in ("resume", "verify"):
            for status in (403, 404):
                with self.subTest(mode=mode, status=status):
                    self.routes[POLICY_PATH] = [(status, dict(message="refused"))]
                    with self.assertRaises(HTTPError) as caught:
                        self.guard.check(self.get, mode)
                    self.assertEqual(caught.exception.code, status)

    def test_enabled_policy_rules_are_checked(self):
        self.routes[ENV_PATH] = [(200, self.protected())]
        for mode, rules, accepted in (
            ("resume", [], True), ("verify", [dict(type="branch", name="main")], True),
            ("resume", [dict(type="branch", name="main")], False),
            ("verify", [dict(type="tag", name="main")], False),
            ("verify", [dict(type="branch", name="main"), dict(type="branch", name="*")], False),
        ):
            with self.subTest(mode=mode, rules=rules):
                self.routes[POLICY_PATH] = [(200, dict(total_count=len(rules), branch_policies=rules))]
                if accepted:
                    self.guard.check(self.get, mode)
                else:
                    with self.assertRaises(self.guard.Refused):
                        self.guard.check(self.get, mode)

    # Fixed synthetic modern-format token; production validates the documented ghs_ alphabet.
    def run_apply(self, *, answer="yes\n", resume=False, flag="--leak-guard-only", stack="tofu/github",
                  mint_output="ghs_fixture_opaque_installation.token_payload.signature\n", mint_status=0, fail_mint_at=1):
        tests = Path(__file__).resolve().parent
        data = run_path(str(tests / "test-leak-guard-cut.py"))["plan"](resume)
        wrapper = (tests.parent / "files/platform-tofu").read_text()
        functions = wrapper[wrapper.index("check_clawhub_plan() {"):].split("# One resource, by address", 1)[0]
        self.inventory_token = "ghs_fixture_opaque_installation.token_payload.signature"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source_dir = root / "tree/tofu/github"
            source_dir.mkdir(parents=True)
            # Substitute only the HTTP origin in this temporary main-source fixture.
            # The real CLI, fetcher, decoding, checks and exit statuses all run.
            source = SOURCE.read_text().replace(
                'BASE = "https://api.github.com/repos/arcforgelabs/platform/environments"',
                "BASE = " + repr(self.guard.BASE))
            (source_dir / "leak_guard_preflight.py").write_text(source)
            (root / "tofu/github").mkdir(parents=True)
            (root / "plan.json").write_text(json.dumps(data))
            # A fake installed helper is the only mint seam. The actual Bash
            # preflight/apply functions and real Python CLI/HTTP run unchanged.
            mint = root / "platform-github-token"
            mint.write_text('''#!/usr/bin/python3 -I
import json
import os
from pathlib import Path
import sys
root = Path(__file__).resolve().parent
log = root / "mints.jsonl"
count = len(log.read_text().splitlines()) + 1 if log.exists() else 1
with log.open("a") as stream:
    stream.write(json.dumps(sys.argv[1:]) + "\\n")
assert sys.argv[1:] == ["platform:actions=read"]
assert os.environ["GITHUB_TOKEN"] == "local_provider_token"
if count == int((root / "fail_mint_at").read_text()):
    # Neither stream may leak on refusal, even with partial stdout.
    sys.stderr.write("sensitive mint diagnostic ghs_fixture_opaque_installation.token_payload.signature")
    sys.stdout.buffer.write((root / "mint_output").read_bytes())
    sys.exit(int((root / "mint_status").read_text()))
print("ghs_fixture_opaque_installation.token_payload.signature")
''')
            mint.chmod(0o700)
            (root / "mint_output").write_text(mint_output)
            (root / "mint_status").write_text(str(mint_status))
            (root / "fail_mint_at").write_text(str(fail_mint_at))
            provider_env = "GITHUB_TOKEN=local_provider_token\n"
            (root / "provider.env").write_text(provider_env)
            script = '''set -euo pipefail
tmp=$PWD
src=$PWD
LIBEXEC=$PWD
workspace=''
die() { echo "$*" >&2; exit 1; }
usage() { exit 2; }
stack_name() { echo github; }
main_commit() { [[ "$1" =~ ^[a-f0-9]{40}$ ]]; }
root_only() { :; }
lock() { :; }
main_source() { :; }
load_env() {
  while IFS='=' read -r key value; do export "$key=$value"; done <"$tmp/provider.env"
}
box_state() { :; }
applied_commit() { echo "floor $*"; }
tofu() {
  # Every provider-facing call must keep the original write token.
  [[ "$GITHUB_TOKEN" = local_provider_token ]] || { echo "wrong provider token" >&2; return 90; }
  if [ "$1" = show ]; then
    [[ "$*" = "show -json $tmp/tfplan" ]] || return 91
    cat "$tmp/plan.json"
  else
    if [ "$1" = apply ]; then
      [[ "$*" = "apply -input=false $tmp/tfplan" ]] || return 92
    fi
    echo "tofu $*"
  fi
}
'''
            (root / "guard-functions.sh").write_text(functions)
            result = subprocess.run(["bash", "-c", script + 'source ./guard-functions.sh' + '\napply "$@"',
                                   "test", stack, "a" * 40, flag], cwd=root,
                                  env={"PATH": "/usr/bin:/bin"},
                                  input=answer, text=True, capture_output=True, check=False)
            self.assertEqual((root / "provider.env").read_text(), provider_env)
            log = root / "mints.jsonl"
            self.mints = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            self.assertEqual(self.mints, [["platform:actions=read"]] * len(self.mints))
            for token in ("local_provider_token", "ghs_fixture_opaque_installation.token_payload.signature"):
                self.assertNotIn(token, result.stdout + result.stderr)
            self.assertNotIn("sensitive mint diagnostic", result.stdout + result.stderr)
            return result

    def test_apply_wrapper_runs_real_http_preflight_and_readback(self):
        for resume in (False, True):
            with self.subTest(resume=resume):
                self.requests.clear()
                self.authorizations.clear()
                if resume:
                    self.routes[ENV_PATH] = [(200, self.protected())]
                    self.routes[POLICY_PATH] = [
                        (200, dict(total_count=0, branch_policies=[])),
                        (200, dict(total_count=0, branch_policies=[])),
                        (200, dict(total_count=1, branch_policies=[dict(type="branch", name="main")]))]
                else:
                    self.routes[ENV_PATH] = [(200, default_environment()) for _ in range(4)] + [
                        (200, self.protected())]
                    self.routes[POLICY_PATH] = [(200, dict(
                        total_count=1, branch_policies=[dict(type="branch", name="main")]))]
                result = self.run_apply(resume=resume)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(len(self.mints), 3)
                self.assertTrue(self.authorizations)
                self.assertEqual(set(self.authorizations), {"Bearer ghs_fixture_opaque_installation.token_payload.signature"})
                mode = "resume" if resume else "fresh"
                self.assertEqual(result.stdout.count("leak-guard: verified " + mode), 2)
                self.assertIn("leak-guard: verified verify", result.stdout)
                self.assertIn("tofu apply -input=false", result.stdout)
                self.assertEqual(self.requests.count(POLICY_PATH), 3 if resume else 1)

    def test_provider_token_is_rejected_by_inventory(self):
        with self.assertRaises(HTTPError) as caught:
            self.guard.fetcher("local_provider_token")(self.guard.BASE + "?per_page=100&page=1")
        self.assertEqual(caught.exception.code, 403)

    def test_mint_refusal_and_malformed_output_stop_before_floor_or_apply(self):
        for fail_mint_at in (1, 2):
            for output, status in (("ghs_fixture_opaque_installation.token_payload.signature\n", 1), ("", 0),
                                   ("ghs_fixture_opaque_installation.token_payload.signature\nsecond_line\n", 0),
                                   ("token with spaces\n", 0), ("{invalid}\n", 0), ("token\r\n", 0)):
                with self.subTest(at=fail_mint_at, output=output, status=status):
                    self.requests.clear()
                    result = self.run_apply(mint_output=output, mint_status=status, fail_mint_at=fail_mint_at)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("nothing applied", result.stderr)
                    self.assertIn("inventory token mint", result.stderr)
                    self.assertNotIn("floor", result.stdout)
                    self.assertNotIn("tofu apply", result.stdout)
                    self.assertEqual(len(self.mints), fail_mint_at)
                    self.assertEqual(len(self.requests), 0 if fail_mint_at == 1 else 3)

    def test_post_apply_mint_refusal_requires_reconciliation(self):
        result = self.run_apply(mint_status=1, fail_mint_at=3)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.mints), 3)
        self.assertIn("floor", result.stdout)
        self.assertIn("tofu apply", result.stdout)
        self.assertIn("reconcile before retry", result.stderr)

    def test_apply_wrapper_refuses_failed_live_checks_before_write(self):
        for successful_reads in (0, 2):
            for status in (403, 404):
                with self.subTest(reads=successful_reads, status=status):
                    self.routes[ENV_PATH] = [(200, default_environment()) for _ in range(successful_reads)] + [
                        (status, dict(message="refused"))]
                    result = self.run_apply()
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("nothing applied", result.stderr)
                    self.assertNotIn("floor", result.stdout)
                    self.assertNotIn("tofu apply", result.stdout)

    def test_apply_wrapper_failed_readback_requires_reconciliation(self):
        self.routes[ENV_PATH] = [(200, default_environment()) for _ in range(4)] + [
            (403, dict(message="refused"))]
        result = self.run_apply()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reconcile before retry", result.stderr)
        self.assertIn("tofu apply", result.stdout)
        self.assertNotIn("leak-guard: verified verify", result.stdout)

    def test_apply_wrapper_keeps_confirmation_and_fixed_arguments(self):
        result = self.run_apply(answer="no\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not applied", result.stderr)
        self.assertNotIn("floor", result.stdout)
        self.assertNotIn("tofu apply", result.stdout)
        for stack, flag in (("tofu/other", "--leak-guard-only"), ("tofu/github", "--other")):
            with self.subTest(stack=stack, flag=flag):
                self.requests.clear()
                result = self.run_apply(stack=stack, flag=flag)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(self.requests, [])

    def test_pagination_is_not_short_circuited_by_finding_environment(self):
        self.routes[LIST_PATH] = [(200, dict(total_count=101, environments=[
            dict(name="leak-guard"), *[dict(name=f"env-{n}") for n in range(99)]]))]
        second = LIST_PATH.rsplit("page=", 1)[0] + "page=2"
        self.routes[second] = [(403, dict(message="refused"))]
        with self.assertRaises(HTTPError):
            self.guard.check(self.get, "fresh")
        self.assertEqual(self.requests, [LIST_PATH, second])


if __name__ == "__main__":
    unittest.main()
