"""Offline tests. No Linux lab, credentials or network required."""
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("lab_ci", Path(__file__).with_name("ci.py"))
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)
spec = importlib.util.spec_from_file_location("lab_inference", Path(__file__).with_name("inference.py"))
inference = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inference)
spec = importlib.util.spec_from_file_location("lab_boat", Path(__file__).with_name("boat.py"))
boat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boat)


class LabChecks(unittest.TestCase):
    def test_boat_revision_is_checked_without_a_user_git_config(self):
        sha = "a" * 40
        with patch.object(ci, "ROOT", Path("/opt/support-lab")), patch.object(Path, "stat") as stat_call, \
                patch.object(ci.subprocess, "run") as run:
            stat_call.return_value = SimpleNamespace(st_uid=0, st_mode=0o755)
            run.return_value = SimpleNamespace(returncode=0, stdout=sha.encode())
            ci.verify_revision(sha)
            self.assertEqual(run.call_args.args[0], [
                "/usr/bin/git", "-c", f"safe.directory={ci.ROOT}", "rev-parse", "HEAD",
            ])
            self.assertEqual(run.call_args.kwargs["env"], {"PATH": "/usr/bin:/bin"})
            with self.assertRaises(SystemExit):
                ci.verify_revision("b" * 40)
            stat_call.return_value = SimpleNamespace(st_uid=0, st_mode=0o777)
            with self.assertRaises(SystemExit):
                ci.verify_revision(sha)

    def test_boat_tunnel_leaves_gateway_listener_free(self):
        self.assertNotEqual(boat.TUNNEL_PORT, inference.PORT)
        gateway = Path(__file__).with_name("gateway").read_text()
        self.assertIn(f"TCP4-LISTEN:{inference.PORT},bind=127.0.0.1", gateway)
        self.assertIn(f"TCP4:127.0.0.1:{boat.TUNNEL_PORT}", gateway)

    def test_boat_requires_the_dispatched_main_revision(self):
        repo = {"full_name": "arcforgelabs/platform"}
        run = dict(repository=repo, head_repository=repo, id=42, run_attempt=1,
                   path=".github/workflows/support-lab.yml", event="workflow_dispatch",
                   head_branch="main", head_sha="a" * 40, status="in_progress")
        boat.verify_run(run, 42, "a" * 40)
        for change in (dict(event="pull_request"), dict(head_branch="fork"), dict(run_attempt=2),
                       dict(head_sha="b" * 40), dict(path="ci.yml"), dict(id=41),
                       dict(head_repository={"full_name": "other/platform"})):
            with self.assertRaises(SystemExit):
                boat.verify_run(run | change, 42, "a" * 40)

    def test_boat_requires_matching_live_large_job(self):
        sha = "a" * 40
        job = dict(run_id=42, id=55, run_attempt=1, head_sha=sha, name="lab", labels=["boat-large"],
                   status="in_progress", steps=[dict(name=boat.WAIT, status="in_progress")])
        provider = dict(id="55", runId="42", repo=boat.REPO, headSha=sha, headBranch="main",
                        state="running", label="boat-large", machineClass="large", sandboxId="bx_example")
        self.assertEqual(boat.verify_job(job, provider, 42, sha), "bx_example")
        for change in (dict(labels=["other"]), dict(steps=[]), dict(status="completed")):
            with self.assertRaises(SystemExit):
                boat.verify_job(job | change, provider, 42, sha)
        for change in (dict(id="56"), dict(runId="43"), dict(state="paused"),
                       dict(headSha="b" * 40), dict(machineClass="xlarge"),
                       dict(sandboxId="current"), dict(label="boat-large/debug")):
            with self.assertRaises(SystemExit):
                boat.verify_job(job, provider | change, 42, sha)

    def test_stream_requires_both_a_complete_draft_and_the_terminator(self):
        partial = b'data: {"choices":[{"delta":{"content":"fixture"}}]}\n\n'
        stop = b'data: {"choices":[{"finish_reason":"stop"}]}\n\n'
        done = b'data: [DONE]\n\n'
        body, _ = inference.read_completion(BytesIO(partial + stop + done), True, float("inf"))
        self.assertEqual(body, partial + stop + done)
        for incomplete in (partial, partial + stop, partial + done):
            with self.assertRaises(ValueError):
                inference.read_completion(BytesIO(incomplete), True, float("inf"))

    def test_api_request_is_pinned_to_text_model_reasoning_and_cost(self):
        turn_id = "12345678-1234-1234-1234-123456789abc"
        evidence = {"question": "a fixture", "publicConversation": []}
        active = (turn_id, evidence, float("inf"))
        marker = f"PLATFORM_SUPPORT_LAB_TURN={turn_id}"
        incoming = {"model": "gpt-6.2-sol", "messages": [
                        {"role": "system", "content": marker}, {"role": "user", "content": "a fixture"}
                    ],
                    "stream": True, "store": True, "service_tier": "priority",
                    "reasoning_effort": "high", "max_completion_tokens": 65000,
                    "tools": [{"type": "function"}], "tool_choice": "required"}
        result = inference.payload(json.dumps(incoming), active)
        self.assertEqual(result, {
            "model": "gpt-6.2-sol",
            "messages": [{"role": "developer", "content": inference.LAB_INSTRUCTIONS},
                         {"role": "user", "content": json.dumps(evidence, separators=(",", ":"))}],
            "stream": True,
            "reasoning_effort": "low", "service_tier": "default", "store": False,
            "max_completion_tokens": 640, "stream_options": {"include_usage": True},
        })
        for override in ({"model": "other"},
                         {"messages": [{"role": "tool", "content": "fixture"}]},
                         {"messages": [{"role": "user", "content": [{"type": "image_url"}]}]}):
            with self.assertRaises(ValueError):
                inference.payload(json.dumps({**incoming, **override}), active)
        with self.assertRaises(ValueError):
            inference.payload(json.dumps(incoming), ("different-turn", evidence, float("inf")))
        with self.assertRaises(ValueError):
            inference.payload(json.dumps(incoming), (turn_id, evidence, 0))
        incoming["messages"] += [
            {"role": "assistant", "content": "earlier private draft"},
            {"role": "user", "content": "a fixture"},
        ]
        with self.assertRaises(ValueError):
            inference.payload(json.dumps(incoming), active)
        incoming["messages"].append({"role": "user", "content": marker})
        self.assertEqual(inference.payload(json.dumps(incoming), active), result)

    def test_api_relay_caps_attempts_and_input_reservations(self):
        ledger = SimpleNamespace(calls=0, reserved=0)
        for _ in range(inference.MAX_REQUESTS):
            self.assertTrue(inference.Relay.reserve(ledger, 100))
        self.assertFalse(inference.Relay.reserve(ledger, 1))
        ledger.calls = 1
        ledger.reserved = inference.MAX_INPUT_BUDGET
        self.assertFalse(inference.Relay.reserve(ledger, 1))

    def test_api_relay_retries_the_same_turn_until_it_completes(self):
        turn_id = "12345678-1234-1234-1234-123456789abc"
        active = (turn_id, {"question": "a fixture"}, float("inf"))
        incoming = json.dumps({
            "model": inference.MODEL,
            "messages": [{"role": "user", "content": f"PLATFORM_SUPPORT_LAB_TURN={turn_id}"}],
        }).encode()
        handler = inference.Handler.__new__(inference.Handler)
        handler.path = inference.ROUTE
        handler.headers = {"Content-Length": str(len(incoming)), "Authorization": "Bearer fixture"}
        handler.server = SimpleNamespace(token=b"Bearer fixture", active_turn=active, addresses=[], key="fixture",
                                         calls=0, reserved=0)
        handler.server.reserve = lambda size: inference.Relay.reserve(handler.server, size)
        handler.send_error = Mock()
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = BytesIO()
        with patch.object(inference, "ProviderConnection") as provider, patch("builtins.print"):
            provider.return_value.getresponse.side_effect = [
                SimpleNamespace(status=429),
                SimpleNamespace(status=200, read=lambda _: b'{"choices":[{"finish_reason":"stop"}]}'),
            ]
            for _ in range(3):
                handler.rfile = BytesIO(incoming)
                handler.do_POST()
        self.assertEqual([call.args for call in handler.send_error.call_args_list], [(429,), (400,)])
        handler.send_response.assert_called_once_with(200)
        self.assertEqual(handler.server.calls, 2)
        self.assertIsNone(handler.server.active_turn)

    def test_paid_checks_require_explicit_api_mode(self):
        mode = SimpleNamespace(
            lstat=lambda: SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_uid=0),
            read_text=lambda: "api\n",
        )
        with patch.object(ci, "MODE", mode), patch.object(ci, "require_api_relay") as relay:
            with self.assertRaises(SystemExit):
                ci.require_mode(False)
            relay.assert_not_called()
            ci.require_mode(True)
            relay.assert_called_once()
        with patch.object(ci, "MODE") as absent:
            absent.lstat.side_effect = FileNotFoundError
            for api in (False, True):
                with self.assertRaises(SystemExit):
                    ci.require_mode(api)

    def test_context(self):
        event = dict(GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="workflow_dispatch",
                     GITHUB_REPOSITORY="arcforgelabs/platform", GITHUB_REF="refs/heads/main",
                     GITHUB_REF_PROTECTED="true", RUNNER_ENVIRONMENT="self-hosted",
                     GITHUB_SHA="a" * 40)
        self.assertTrue(ci.eligible({}))
        self.assertTrue(ci.eligible(event))
        self.assertFalse(ci.eligible({"CI": "true"}))
        for key in event:
            self.assertFalse(ci.eligible({**event, key: ""}), key)
        for name in ("pull_request", "pull_request_target", "push", "workflow_run"):
            self.assertFalse(ci.eligible({**event, "GITHUB_EVENT_NAME": name}))

    def test_no_implicit_launch(self):
        with patch.object(ci.sys, "argv", ["ci.py"]), patch.object(ci.subprocess, "run") as run:
            with self.assertRaises(SystemExit):
                ci.main()
            run.assert_not_called()

    def test_private_profiles(self):
        def accepted(mode, uid=0):
            return ci.private_file(SimpleNamespace(st_mode=mode, st_uid=uid), 0)
        self.assertTrue(accepted(stat.S_IFREG | 0o600))
        self.assertFalse(accepted(stat.S_IFREG | 0o640))
        self.assertFalse(accepted(stat.S_IFREG | 0o600, 1000))
        self.assertFalse(accepted(stat.S_IFLNK | 0o600))

    @patch.object(ci.subprocess, "run")
    def test_both_real_drivers_are_required(self, run):
        run.side_effect = [
            SimpleNamespace(returncode=0, stdout=b"Verified follow-up recall and separate user, account and ticket drafts.\n"),
            SimpleNamespace(returncode=0, stdout=b"Verified separate ticket, member and account drafts.\n"),
        ]
        ci.checks("node")
        private, multiplayer = run.call_args_list
        self.assertEqual(private.args[0], ["node", "ui/e2e/fixtures/support-lab-check.mjs", "--real"])
        self.assertEqual(private.kwargs["stdin"], ci.subprocess.DEVNULL)
        self.assertEqual(multiplayer.args[0], ["/usr/bin/python3", "-I", "scripts/support-lab/multiplayer.py"])
        self.assertIs(multiplayer.kwargs["stdin"], ci.sys.stdin)

    @patch.object(ci.subprocess, "run")
    def test_requires_full_proof_and_sanitizes_children(self, run):
        for status, output in [(1, b"done"), (0, b"short run")]:
            run.return_value = SimpleNamespace(returncode=status, stdout=output)
            with self.assertRaises(SystemExit):
                ci.run("fixture", ["test"], b"done")
        run.return_value = SimpleNamespace(returncode=0, stdout=b"done\n")
        ci.run("fixture", ["test"], b"done")
        self.assertEqual(run.call_args.kwargs["env"], {"PATH": "/usr/bin:/bin"})
        self.assertEqual(run.call_args.kwargs["stdin"], ci.subprocess.DEVNULL)
        ci.run("fixture", ["test"], b"done", staff=True)
        self.assertIs(run.call_args.kwargs["stdin"], ci.sys.stdin)


if __name__ == "__main__":
    unittest.main()
