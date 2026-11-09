#!/usr/bin/env python3
"""Real __main__ subprocess + stateful HTTP proof; no production credentials.

Authoring gate: protect fixed-target effect ordering, bounded authority, and
preservation. A permissive cleanup or source/run-list truncation breaks this
proof. No existing owner covers this new entry. Substitute only installed paths,
UID, App JWT signing and HTTPS transport; production has no test flags/hooks.
"""
import base64
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
SHA = "a" * 40
BASE = "/repos/arcforgelabs/clownfish"
CANARY = "synthetic-value-never-output"


def entry():
    root, url = Path(sys.argv[2]), sys.argv[3]
    args = sys.argv[4:]
    original_exec = importlib.machinery.SourceFileLoader.exec_module
    original_open = urllib.request.OpenerDirector.open

    def load(loader, module):
        if loader.path == "/usr/local/sbin/platform-role-self":
            actual = importlib.machinery.SourceFileLoader(loader.name, str(FILES / "platform-role-self"))
            original_exec(actual, module)
            module.TARGET = str(root / "target")
            module.CONFIG = str(root / "config")
            old_lock = module.host_lock
            def lock(name, shared=False):
                with mock.patch.object(os, "geteuid", return_value=os.getuid()):
                    return old_lock(name, shared, str(root / "locks"))
            module.host_lock = lock
            old_load = module.load

            def owner(name, path):
                if path.endswith("/platform-github-token"):
                    tt = old_load(name, str(FILES / "platform-github-token"))
                    tt.CONFIG = module.CONFIG
                    tt.app_jwt = lambda *args: "synthetic-app-jwt"
                    return tt
                return old_load(name, path)
            module.load = owner
        else:
            original_exec(loader, module)

    def transport(opener, request, *args, **kwargs):
        # Every real request must retain the fixed GitHub HTTPS origin before
        # transport substitution. Redirects retain the real opener's policy.
        if not request.full_url.startswith("https://api.github.com/"):
            raise AssertionError("unexpected network authority")
        request.full_url = url + request.full_url[len("https://api.github.com"):]
        return original_open(opener, request, *args, **kwargs)

    sys.argv = [str(FILES / "platform-clownfish-retire"), *args]
    with (mock.patch.object(os, "geteuid", return_value=int((root / "uid").read_text())),
          mock.patch.object(importlib.machinery.SourceFileLoader, "exec_module", load),
          mock.patch.object(urllib.request.OpenerDirector, "open", transport)):
        runpy.run_path(str(FILES / "platform-clownfish-retire"), run_name="__main__")


class Retirement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.root.joinpath("target").write_text("prod-forge-gateway")
        self.root.joinpath("uid").write_text("0")
        self.root.joinpath("config").write_text(json.dumps({"repo": "arcforgelabs/platform", "secrets_dir": str(self.root)}))
        self.root.joinpath("github-app.json").write_text('{"app_id":1,"installation_id":2}')
        self.state = {"enabled": True, "sha": SHA, "secrets": ["CODEX_API_KEY", "OPENAI_API_KEY", "SHARED_KEY"],
                      "variables": ["CLOWNFISH_ALLOW_EXECUTE", "OTHER_SETTING"],
                      "calls": []}
        self.server.state = self.state

    def tearDown(self):
        self.tmp.cleanup()

    def run_entry(self, *args):
        result = subprocess.run([sys.executable, "-I", __file__, "--entry", str(self.root),
                                 "http://127.0.0.1:" + str(self.server.server_port), *args],
                                capture_output=True, text=True, timeout=5)
        self.assertNotIn(CANARY, result.stdout + result.stderr)
        self.assertNotIn("synthetic-installation-token", result.stdout + result.stderr)
        return result

    def effects(self):
        return [(method, path) for method, path, body in self.state["calls"]
                if method != "GET" and path != "/app/installations/2/access_tokens"]

    def test_stop_removes_only_observed_copies_preserves_history_and_is_repeatable(self):
        result = self.run_entry("stop", SHA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.state["enabled"])
        self.assertEqual(self.state["secrets"], ["SHARED_KEY"])
        self.assertEqual(self.state["variables"], ["OTHER_SETTING"])
        self.assertEqual(self.effects(), [("PUT", BASE + "/actions/permissions"),
                                          ("DELETE", BASE + "/actions/secrets/CODEX_API_KEY"),
                                          ("DELETE", BASE + "/actions/secrets/OPENAI_API_KEY"),
                                          ("DELETE", BASE + "/actions/variables/CLOWNFISH_ALLOW_EXECUTE")])
        token_body = self.state["calls"][0][2]
        self.assertEqual(token_body, {"repositories": ["clownfish"], "permissions": {
            "contents": "read", "administration": "write", "actions": "read",
            "secrets": "write", "variables": "write"}})
        self.assertEqual(json.loads(result.stdout)["provider_key_revocation"], "not performed")
        self.state["calls"].clear()
        self.assertEqual(self.run_entry("stop", SHA).returncode, 0)
        self.assertEqual(self.effects(), [("PUT", BASE + "/actions/permissions")])

    def test_metadata_pagination_cannot_hide_a_dedicated_copy(self):
        shared = ["SHARED_" + str(i) for i in range(100)]
        self.state["secrets"] = shared + ["CODEX_API_KEY"]
        result = self.run_entry("stop", SHA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.state["secrets"], shared)

    def test_inspect_before_source_stop_has_read_permissions_and_no_effect(self):
        self.state["operational"] = True
        result = self.run_entry("inspect", SHA)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.effects(), [])
        self.assertTrue(all(level == "read" for level in self.state["calls"][0][2]["permissions"].values()))
        self.assertEqual(json.loads(result.stdout)["dedicated_secret_copies"], ["CODEX_API_KEY", "OPENAI_API_KEY"])

    def test_every_unsettled_status_even_hidden_beyond_recent_history_stops_before_cleanup(self):
        for status in ("queued", "in_progress", "waiting", "requested", "pending", "action_required"):
            with self.subTest(status=status):
                self.state.update(blocked=status, calls=[])
                result = self.run_entry("stop", SHA)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("unsettled", result.stderr)
                self.assertEqual(self.effects(), [])
                self.assertIn("CODEX_API_KEY", self.state["secrets"])

    def test_unknown_status_and_truncated_run_inventory_fail_closed(self):
        for option, message in (("unknown", "unknown Actions"), ("truncated", "incomplete")):
            self.state.update(calls=[], **{option: True})
            result = self.run_entry("stop", SHA)
            self.assertIn(message, result.stderr)
            self.assertEqual(self.effects(), [])
            del self.state[option]

    def test_sha_owner_host_uid_and_arguments_cannot_expand_authority(self):
        for args in (("stop", "main"), ("stop", SHA, "--force"), ("other/repo", SHA),
                     ("stop", SHA.upper()), ("archive", SHA)):
            self.assertNotEqual(self.run_entry(*args).returncode, 0)
        self.assertEqual(self.state["calls"], [])
        for filename, value, message in (("target", "other-host", "fixed gateway"),
                                         ("uid", "1000", "run as root")):
            original = self.root.joinpath(filename).read_text()
            self.root.joinpath(filename).write_text(value)
            self.assertIn(message, self.run_entry("stop", SHA).stderr)
            self.root.joinpath(filename).write_text(original)
        self.state["sha"] = "b" * 40
        self.assertIn("SHA changed", self.run_entry("stop", SHA).stderr)
        self.assertEqual(self.effects(), [])

    def test_missing_app_permissions_and_redirect_never_fallback_or_leak(self):
        for key, expected in (("denied", "HTTP 403"), ("redirect", "HTTP 302")):
            self.state.update(calls=[], **{key: True})
            self.assertIn(expected, self.run_entry("stop", SHA).stderr)
            self.assertEqual(self.effects(), [])
            del self.state[key]

    def test_unknown_prefixed_variable_blocks_not_wildcard_delete(self):
        self.state["variables"].append("CLOWNFISH_UNREVIEWED")
        self.assertIn("allowlist review", self.run_entry("stop", SHA).stderr)
        self.assertEqual(self.effects(), [])

    def test_verification_detects_retained_copy_and_new_work(self):
        for key, message in (("retain", "verification incomplete"), ("late", "unsettled")):
            self.state.update(calls=[], **{key: True})
            self.assertIn(message, self.run_entry("stop", SHA).stderr)
            del self.state[key]

    def test_source_preflight_refuses_handlers_missing_notice_and_truncated_tree_before_effects(self):
        for key, message in (("operational", "workflow"), ("no_notice", "notice"),
                             ("tree_truncated", "truncated")):
            with self.subTest(key=key):
                self.state.update(calls=[], **{key: True})
                result = self.run_entry("stop", SHA)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(message, result.stderr)
                self.assertEqual(self.effects(), [])
                del self.state[key]

    def test_work_arriving_after_disable_blocks_cleanup(self):
        self.state["after_disable"] = True
        result = self.run_entry("stop", SHA)
        self.assertIn("unsettled", result.stderr)
        self.assertEqual(self.effects(), [("PUT", BASE + "/actions/permissions")])
        self.assertIn("CODEX_API_KEY", self.state["secrets"])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle_request(self):
        s = self.server.state
        parsed = urllib.parse.urlsplit(self.path)
        path, query = parsed.path, urllib.parse.parse_qs(parsed.query)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"null")
        s["calls"].append((self.command, path, body))
        status, result = 200, {}
        if path == "/app/installations/2/access_tokens" and self.command == "POST":
            if s.get("denied"):
                status, result = 403, {"message": CANARY}
            else:
                result = {"token": "synthetic-installation-token"}
        elif not path.startswith(BASE):
            status = 404
        elif s.get("redirect"):
            status = 302
        elif path == BASE:
            result = {"full_name": "arcforgelabs/clownfish", "default_branch": "main"}
        elif path.endswith("/commits/main"):
            result = {"sha": s["sha"]}
        elif path == BASE + "/git/trees/" + SHA and query.get("recursive") == ["1"]:
            rows = [{"path": ".github/workflows/validate.yml", "type": "blob"}]
            if s.get("operational"):
                rows.append({"path": ".github/workflows/publish.yml", "type": "blob"})
            result = {"truncated": s.get("tree_truncated", False), "tree": rows}
        elif path == BASE + "/contents/README.md" and query.get("ref") == [SHA]:
            notice = ("Historical README" if s.get("no_notice") else
                      "**Arc Forge retirement. Do not dispatch new work.**")
            result = {"type": "file", "encoding": "base64",
                      "content": base64.b64encode(notice.encode()).decode()}
        elif path.endswith("/actions/permissions"):
            if self.command == "PUT":
                s["enabled"] = body["enabled"]
                status = 204
            result = {"enabled": s["enabled"]}
        elif path.endswith("/actions/runs"):
            rows = [{"status": "completed", "conclusion": "success"}]
            if "status" in query:
                rows = ([{"status": s["blocked"]}] if query["status"] == [s.get("blocked")] else [])
            elif s.get("unknown"):
                rows = [{"status": "new_unsettled_status"}]
            if ((s.get("late") and any(method == "DELETE" for method, _, _ in s["calls"]))
                    or (s.get("after_disable") and not s["enabled"])):
                rows = [{"status": "in_progress"}]
            result = {"workflow_runs": rows, "total_count": len(rows)}
            if s.get("truncated") and "status" in query:
                result = {"workflow_runs": [], "total_count": 1001}
        elif path.endswith("/actions/secrets") or path.endswith("/actions/variables"):
            field = path.rsplit("/", 1)[1]
            start = (int(query.get("page", ["1"])[0]) - 1) * 100
            result = {field: [{"name": name, "value": CANARY} for name in s[field][start:start + 100]],
                      "total_count": len(s[field])}
        elif self.command == "DELETE" and ("/actions/secrets/" in path or "/actions/variables/" in path):
            field, name = path.rsplit("/", 2)[1:]
            if not s.get("retain"):
                s[field].remove(name)
            status = 204
        else:
            status = 404
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "https://example.invalid/" + CANARY)
        self.end_headers()
        if status != 204:
            self.wfile.write(json.dumps(result).encode())

    do_GET = do_POST = do_PUT = do_DELETE = handle_request


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--entry":
        entry()
    else:
        unittest.main()
