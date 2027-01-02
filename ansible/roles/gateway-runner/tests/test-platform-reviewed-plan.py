#!/usr/bin/env python3
"""Offline source-to-plan boundary proof; no credentials, sudo or provider.

Gate: protect fixed source/argv, isolation and locks; regressions include using
caller cwd, accepting non-main or reusing dirty source. Existing source tests
cover redirect/token custody, not this new composition. Only installed-path and
external GitHub/plan boundaries are substituted; no production test hook.
"""
import contextlib
import http.client
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import threading
import types
import unittest
import urllib.request
from unittest.mock import Mock, patch
from jinja2 import Template

FILES = Path(__file__).resolve().parent.parent / "files"
LOADER = importlib.machinery.SourceFileLoader
SHA = "a" * 40
REPO = "arcforgelabs/platform"


def load(name, path):
    loader = LOADER(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


plan = load("reviewed_plan", FILES / "platform-reviewed-plan")


class InventoryHTTP:
    """Real loopback HTTP; only the transport destination is injected.

    The production endpoint allowlist, opener, HTTP/JSON handling and inventory
    algorithm still run. No production hook, credential or network is used.
    """
    def __init__(self):
        self.requests = []
        self.respond = lambda path: (200, {}, {"total_count": 0, "environments": []})
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.requests.append((self.command, self.path, dict(self.headers)))
                status, headers, data = owner.respond(self.path)
                body = data if isinstance(data, bytes) else json.dumps(data).encode()
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def transport(self):
        port = self.server.server_port

        class LoopbackHTTPS(urllib.request.HTTPSHandler):
            def https_open(self, request):
                return self.do_open(lambda host, **kwargs: http.client.HTTPConnection(
                    "127.0.0.1", port, timeout=kwargs.get("timeout", 10)), request)

        original = urllib.request.build_opener

        def build(*handlers):
            return original(*handlers, LoopbackHTTPS())

        return patch.object(plan.urllib.request, "build_opener", side_effect=build)


def default_environment():
    return {"id": 17, "name": "leak-guard", "can_admins_bypass": True,
            "protection_rules": [], "deployment_branch_policy": None}


def protected_environment():
    return {**default_environment(), "can_admins_bypass": False,
            "protection_rules": [{"id": 1, "type": "branch_policy"}],
            "deployment_branch_policy": {"protected_branches": False, "custom_branch_policies": True}}


class InventoryHTTPTests(unittest.TestCase):
    def setUp(self):
        self.http = InventoryHTTP()
        self.addCleanup(self.http.close)
        boundary = self.http.transport()
        boundary.start()
        self.addCleanup(boundary.stop)
        self.env = default_environment()
        self.policies = [{"id": 4, "name": "main", "type": "branch"}]
        self.http.respond = self.response

    def response(self, path):
        if path.endswith("/environments?per_page=100&page=1"):
            data = {"total_count": 1, "environments": [{"name": "leak-guard"}]}
        elif "/deployment-branch-policies?" in path:
            data = {"total_count": len(self.policies), "branch_policies": self.policies}
        else:
            data = self.env
        return 200, {}, data

    def check(self):
        return plan.leak_guard_inventory(plan.inventory_fetcher("synthetic-actions-secret"))

    def test_exact_default_reread_skips_unavailable_policy_endpoint(self):
        self.assertEqual(self.check(), "empty-default")
        self.assertEqual(len(self.http.requests), 3)
        self.assertFalse(any("deployment-branch" in path for _, path, _ in self.http.requests))
        for method, _, headers in self.http.requests:
            self.assertEqual(method, "GET")
            self.assertEqual(headers["Authorization"], "Bearer synthetic-actions-secret")
            self.assertEqual(headers["Host"], "api.github.com")

    def test_complete_paginated_absence_and_maximum_bound(self):
        for count in (0, 101, 2000):
            with self.subTest(count=count):
                self.http.requests.clear()
                def respond(path):
                    page = int(path.rsplit("=", 1)[1])
                    rows = [{"name": f"other-{n}"} for n in range((page-1)*100, min(page*100, count))]
                    return 200, {}, {"total_count": count, "environments": rows}
                self.http.respond = respond
                self.assertEqual(self.check(), "absent")
                self.assertEqual(len(self.http.requests), max(1, (count + 99)//100))

    def test_main_only_protected_requires_exact_policies_and_rereads(self):
        self.env = protected_environment()
        self.assertEqual(self.check(), "main-only-protected")
        self.assertEqual(sum("deployment-branch" in path for _, path, _ in self.http.requests), 2)
        for rows in ([], [{"name": "main", "type": "tag"}],
                     [{"name": "*", "type": "branch"}],
                     self.policies + [{"name": "other", "type": "branch"}]):
            self.policies = rows
            with self.subTest(rows=rows), self.assertRaises(Exception):
                self.check()

    def test_non_default_missing_null_and_unknown_protection_refuse(self):
        changes = [{"can_admins_bypass": False}, {"protection_rules": [{"type": "wait_timer"}]},
                   {"wait_timer": 0}, {"prevent_self_review": False}, {"id": True},
                   {"deployment_branch_policy": {}}, {"name": "LEAK-GUARD"}]
        for change in changes:
            self.env = {**default_environment(), **change}
            with self.subTest(change=change), self.assertRaises(Exception):
                self.check()
        self.env = default_environment()
        del self.env["deployment_branch_policy"]
        with self.assertRaises(Exception):
            self.check()
        self.env = protected_environment()
        self.env["protection_rules"][0]["unexpected"] = True
        with self.assertRaises(Exception):
            self.check()

    def test_environment_and_policy_races_refuse(self):
        for protected in (False, True):
            self.env = protected_environment() if protected else default_environment()
            reads = 0
            def respond(path):
                nonlocal reads
                result = self.response(path)
                if path.endswith("/leak-guard"):
                    reads += 1
                    if reads == 2:
                        return 200, {}, {**self.env, "id": 18}
                return result
            self.http.respond = respond
            with self.subTest(protected=protected), self.assertRaises(Exception):
                self.check()
        self.env = protected_environment()
        reads = 0
        def policies_change(path):
            nonlocal reads
            if "/deployment-branch-policies?" in path:
                reads += 1
                if reads == 2:
                    return 200, {}, {"total_count": 0, "branch_policies": []}
            return self.response(path)
        self.http.respond = policies_change
        with self.assertRaises(Exception):
            self.check()

    def test_incomplete_duplicate_count_change_and_bad_shapes_refuse(self):
        bodies = [[], {}, {"total_count": True, "environments": []},
                  {"total_count": -1, "environments": []},
                  {"total_count": 2001, "environments": []},
                  {"total_count": 1, "environments": []},
                  {"total_count": 0, "environments": [{}]},
                  {"total_count": 1, "environments": [None]},
                  {"total_count": 1, "environments": [{"name": ""}]},
                  {"total_count": 2, "environments": [{"name": "a"}, {"name": "A"}]}]
        for body in bodies:
            self.http.respond = lambda path: (200, {}, body)
            with self.subTest(body=body), self.assertRaises(Exception):
                self.check()
        for second in (100, 102):
            def respond(path):
                if path.endswith("page=1"):
                    return 200, {}, {"total_count": 101, "environments": [{"name": str(n)} for n in range(100)]}
                return 200, {}, {"total_count": second, "environments": [{"name": "end"}]}
            self.http.respond = respond
            with self.assertRaises(Exception):
                self.check()

    def test_http_errors_redirects_and_bad_json_never_mean_absence(self):
        cases = [(status, {}, b"synthetic-private-error") for status in (201, 204, 401, 403, 404, 429, 500)]
        cases += [(status, {"Location": f"http://127.0.0.1:{self.http.server.server_port}/stolen"}, b"")
                  for status in (301, 302, 303, 307, 308)]
        cases += [(200, {}, body) for body in (b'{"total_count":', b'{"total_count":0,"total_count":0,"environments":[]}',
                                               b'NaN', b'\xff', b'x' * (1024*1024 + 1))]
        for response in cases:
            self.http.requests.clear()
            self.http.respond = lambda path: response
            with self.subTest(status=response[0], body=response[2][:50]), self.assertRaises(Exception):
                self.check()
            self.assertEqual(len(self.http.requests), 1)

    def test_protected_policy_endpoint_errors_never_mean_empty_rules(self):
        self.env = protected_environment()
        for status in (403, 404):
            def respond(path):
                if "/deployment-branch-policies?" in path:
                    return status, {}, b"synthetic-policy-error"
                return self.response(path)
            self.http.respond = respond
            with self.subTest(status=status), self.assertRaises(Exception):
                self.check()

    def test_cross_page_duplicate_names_refuse(self):
        def respond(path):
            rows = ([{"name": f"other-{n}"} for n in range(100)] if path.endswith("page=1")
                    else [{"name": "OTHER-0"}])
            return 200, {}, {"total_count": 101, "environments": rows}
        self.http.respond = respond
        with self.assertRaises(plan.InventoryRefused):
            self.check()
        # A protected object's policy endpoint 404 is never a null policy.
        self.env = protected_environment()
        self.http.respond = lambda path: ((404, {}, b"private") if "deployment-branch" in path else self.response(path))
        with self.assertRaises(Exception):
            self.check()

    def test_fixed_endpoint_allowlist_and_proxy_disable(self):
        get = plan.inventory_fetcher("synthetic-actions-secret")
        for url in ("http://example.invalid", plan.BASE, plan.BASE + "?per_page=100&page=21",
                    plan.ENV + "?other=1", plan.BASE.replace("api.github.com", "evil.invalid") + "?per_page=100&page=1"):
            with self.assertRaises(plan.InventoryRefused):
                get(url)
        self.assertEqual(self.http.requests, [])
        with patch.dict(os.environ, {"HTTPS_PROXY": "http://127.0.0.1:1", "https_proxy": "http://127.0.0.1:1", "NO_PROXY": "", "no_proxy": ""}):
            self.assertEqual(self.check(), "empty-default")


def archive(top=None, member="tofu/console/main.tf", link=None):
    top = top or REPO.replace("/", "-") + "-" + SHA
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        info = tarfile.TarInfo(top)
        info.type = tarfile.DIRTYPE
        tar.addfile(info)
        info = tarfile.TarInfo(top + "/" + member)
        if link:
            info.type, info.linkname = tarfile.SYMTYPE, link
            tar.addfile(info)
        else:
            body = b"# selected main fixture\n"
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    stream.seek(0)
    return stream


class ReviewedPlanTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.base = Path(self.work.name)
        self.locks = self.base / "locks"
        self.locks.mkdir(mode=0o700)
        self.config = self.base / "runner.json"
        self.config.write_text(json.dumps({"repo": REPO}))
        self.status = "ahead"
        self.source = lambda: archive()
        self.api = []
        self.copies = []
        self.permissions = []
        self.token_repos = []
        self.rs = None
        self.role_patch = lambda module: None
        owner = self

        class InstalledRole(LOADER):
            def exec_module(self, module):
                super().exec_module(module)
                module.CONFIG, module.LOCK_DIR = str(owner.config), str(owner.locks)
                module.LOCK_WAIT = 0  # a held lock stops at once here; waiting is tested in test-role-self
                def github(method, path, token):
                    owner.api.append(path)
                    return {"status": owner.status}
                def installation_token(permissions, repo=None):
                    owner.permissions.append(permissions)
                    owner.token_repos.append(repo)
                    return "synthetic-actions-secret" if permissions == {"actions": "read"} else "synthetic-source-token"
                module.load = lambda name, path: (types.SimpleNamespace(github=github, installation_token=installation_token)
                    if name == "platform_github_token" else (_ for _ in ()).throw(AssertionError("unexpected candidate source load")))
                def installed_copy(sha, dest):
                    # Synthetic installed snapshot input, not an activation receipt.
                    owner.copies.append((repo_name := REPO, sha))
                    module.unpack(owner.source(), dest, (repo_name.replace("/", "-") + "-" + sha, repo_name.replace("/", "-") + "-" + sha[:7]))
                module.installed_source = lambda: types.SimpleNamespace(checkout=installed_copy)
                owner.rs = module
                owner.role_patch(module)

        for p in (patch.object(plan.importlib.machinery, "SourceFileLoader", side_effect=lambda name, path: InstalledRole(name, str(FILES / "platform-role-self"))),
                  # Root admission is synthetic; lock/path IO still runs as the
                  # fixture user, in a real private directory, never /run.
                  patch.object(plan, "os", types.SimpleNamespace(geteuid=lambda: 0, close=os.close, path=os.path))):
            p.start()
            self.addCleanup(p.stop)

    def test_both_stacks_use_selected_main_fresh_tree_and_existing_plan_owner(self):
        seen = []
        for stack in ("console", "keycloak", "customers", "estate"):
            self.source = lambda: archive(member="tofu/" + stack + "/main.tf")
            def boundary(argv, cwd, env, stdin):
                dest = Path(cwd)
                seen.append(dest)
                self.assertEqual(argv, ["/usr/local/sbin/platform-tofu", "plan", "tofu/" + stack])
                self.assertEqual(dest.parent, self.locks)
                self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
                self.assertEqual((dest / "tofu" / stack / "main.tf").read_bytes(), b"# selected main fixture\n")
                self.assertEqual(set(env), {"PATH", "HOME", "LANG"})
                self.assertEqual(stdin, subprocess.DEVNULL)
                # Shared lock survives into the plan: role installation refuses.
                with self.assertRaises(self.rs.Refused):
                    self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
                (dest / "dirty").write_text("not reusable")
                return subprocess.CompletedProcess(argv, 7)
            with patch.object(plan.subprocess, "run", side_effect=boundary), patch.dict(os.environ, {"TF_CLI_ARGS": "-destroy", "BAO_TOKEN": "not-inherited"}):
                self.assertEqual(plan.main(["tofu/" + stack, SHA]), 7)
            self.assertFalse(seen[-1].exists())
            fd = self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
            os.close(fd)
        self.assertEqual(len(set(seen)), 4)
        self.assertEqual(self.api, [f"/repos/{REPO}/compare/{SHA}...main?per_page=1"] * 4)
        self.assertEqual(self.copies, [(REPO, SHA)] * 4)
        self.assertEqual(self.permissions, [{"contents": "read"}] * 4)

    def retirement_source(self, changed=None):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as tar:
            top = tarfile.TarInfo(REPO.replace("/", "-") + "-" + SHA)
            top.type = tarfile.DIRTYPE
            tar.addfile(top)
            for name in ("platform-reviewed-plan", "platform-tofu", "platform-tofu-sandbox"):
                data = (FILES / name).read_bytes() + (b"# changed" if name == changed else b"")
                info = tarfile.TarInfo(REPO.replace("/", "-") + "-" + SHA + "/ansible/roles/gateway-runner/files/" + name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        stream.seek(0)
        return stream

    def test_operator_preview_private_pin_and_no_apply_receipt(self):
        builtin_open = open
        def installed(path, *args, **kwargs):
            mapping = {plan.TOFU: FILES / "platform-tofu",
                       plan.TOOLS + "/libexec/platform-runner/platform-tofu-sandbox": FILES / "platform-tofu-sandbox"}
            return builtin_open(mapping.get(str(path), path), *args, **kwargs)
        payload = {"box": "b00001", "stage_browser": {"hostname": "b00001.arcforge.space",
                   "oidc_id": "browser", "app_id": "app", "audience": "browser-audience"},
                   "stage_operator": {"email": "fixture@example.invalid", "staff_idp": "staff", "posture": "device"}}
        data = "1" * 40
        receipt = self.locks / "must-not-exist"
        def stage(stack, dest, **opts):
            self.assertEqual(stack, "tofu/customers")
            self.assertTrue(opts["planning"])
            stack = Path(dest) / "tofu/customers"
            stack.mkdir(parents=True)
            (stack / "staff-stage.tf").write_text(
                '  staff_stage     = terraform.workspace == "box-b00001" ? { b00001 = "prod-gw-b00001-01" } : {}')
            folder = Path(dest) / "customers"
            folder.mkdir()
            (folder / "operator-route.json").write_text(json.dumps(payload))
            return pin
        self.role_patch = lambda module: setattr(module, "provider_customers", stage)
        def run_plan(argv, cwd, env, **opts):
            self.assertEqual(argv, [plan.TOFU, "plan", "tofu/customers@box-b00001", "--operator-route-preview"])
            self.assertEqual(set(env), {"HOME", "PATH", "LANG"})
            self.assertEqual(opts["stderr"], subprocess.DEVNULL)
            self.assertEqual(opts["stdout"], subprocess.PIPE)
            self.assertEqual(json.loads((Path(cwd) / "operator-preview.tfvars.json").read_text()),
                             {k: v for k, v in payload.items() if k != "box"})
            return subprocess.CompletedProcess(argv, 0, result)
        ok = b"operator-route: 3 creates, 1 update, 0 deletes\n"
        for pin, changed, result, invoked, code in (
                ((receipt, data), None, ok, 1, 0), (None, None, ok, 0, 1),
                ((receipt, "2"*40), None, ok, 0, 1),
                ((receipt, data), "platform-tofu-sandbox", ok, 0, 1),
                ((receipt, data), None, b"private-output", 1, 1)):
            self.source = lambda: self.retirement_source(changed)
            out, err = io.StringIO(), io.StringIO()
            with patch.object(plan, "open", side_effect=installed, create=True), patch.object(
                    plan.subprocess, "run", side_effect=run_plan) as run, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(plan.main(["operator-route-preview", SHA, data]), code)
                self.assertEqual(run.call_count, invoked)
            self.assertFalse(receipt.exists())
            self.assertNotIn("private-output", out.getvalue()+err.getvalue())
            self.assertNotIn("fixture@", out.getvalue()+err.getvalue())
            self.assertFalse(list(self.locks.glob("reviewed-plan-*")))
            if not code:
                self.assertNotIn(data, out.getvalue())
                self.assertIn("Counts only.", out.getvalue())

    def test_explicit_pilot_input_only(self):
        for extra, valid in (({"approval": "staff-job-v0"}, True), ({}, False),
                             ({"approval": "other"}, False), ({"posture": ""}, False),
                             ({"approval": "staff-job-v0", "posture": "device"}, False)):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as dest:
                path = Path(dest)
                (path / "customers").mkdir()
                (path / "tofu/customers").mkdir(parents=True)
                (path / "tofu/customers/staff-stage.tf").write_text(
                    '  staff_stage     = terraform.workspace == "box-b00001" ? { b00001 = "prod-gw-b00001-01" } : {}')
                payload = dict(box="b00001", stage_browser=dict(hostname="b00001.arcforge.space",
                               oidc_id="browser", app_id="app", audience="aud"),
                               stage_operator=dict(email="fixture@example.invalid", staff_idp="staff", **extra))
                (path / "customers/operator-route.json").write_text(json.dumps(payload))
                if valid:
                    self.assertEqual(plan.route_inputs(dest), "b00001")
                else:
                    self.assertRaises(ValueError, plan.route_inputs, dest)
                    self.assertFalse((path / "operator-preview.tfvars.json").exists())

    def test_preview_refuses_another_private_box_before_access(self):
        with tempfile.TemporaryDirectory() as dest:
            path = Path(dest)
            (path / "customers").mkdir()
            (path / "tofu/customers").mkdir(parents=True)
            (path / "tofu/customers/staff-stage.tf").write_text(
                '  staff_stage     = terraform.workspace == "box-b00001" ? { b00001 = "prod-gw-b00001-01" } : {}')
            (path / "customers/operator-route.json").write_text(json.dumps({
                "box":"b00002", "stage_browser":{"hostname":"b00002.arcforge.space",
                "oidc_id":"browser", "app_id":"app", "audience":"aud"},
                "stage_operator":{"email":"fixture@example.invalid", "staff_idp":"staff", "posture":"device"}}))
            with self.assertRaisesRegex(ValueError, "wrong pilot workspace"):
                plan.route_inputs(dest)
            self.assertFalse((path / "operator-preview.tfvars.json").exists())

    def test_operator_preview_rejects_extra_actions_and_wrong_workspace(self):
        sandbox = (FILES / "platform-tofu-sandbox").read_text()
        fragment = sandbox.split('tofu show -json -plan="$top/operator.plan"', 1)[1].split("python3 -I -c '", 1)[1].split("' \"$workspace\"", 1)[0]
        rows = []
        for name in ("cloudflare_dns_record", "cloudflare_zero_trust_access_application",
                     "cloudflare_zero_trust_access_policy", "cloudflare_zero_trust_tunnel_cloudflared_config"):
            update = name.endswith("_config")
            rows.append({"mode": "managed", "address": name + (".staff_stage" if update else ".stage_operator") + '["b00001"]',
                         "change": {"before": {"name":"old"} if update else None, "after":{"name":"new"}, "actions": ["update" if update else "create"]}})
        bad = json.loads(json.dumps(rows))
        del bad[0]["change"]["after"]
        for box, changes, extra, ok in (
                ("b00001", bad, {}, False),
                ("b00001", rows, {}, True), ("b00002", rows, {}, False),
                ("b00001", rows[:-1], {}, False), ("b00001", rows + rows[:1], {}, False),
                ("b00001", rows, {"resource_drift": ["private-value"]}, False),
                ("b00001", rows, {"complete": False}, False),
                ("b00001", rows, {"output_changes": {"a": {"actions": ["update"]}}}, False)):
            got = subprocess.run(["python3", "-I", "-c", fragment, "box-"+box],
                                 input=json.dumps(dict(resource_changes=changes, **extra)), capture_output=True, text=True)
            self.assertEqual(got.returncode == 0, ok)
            self.assertNotIn("private-value", got.stdout + got.stderr)

    def test_profile_plan_binds_installed_bytes_before_the_read_only_owner(self):
        builtin_open = open
        def installed(path, *args, **kwargs):
            mapping = {plan.TOFU: FILES / "platform-tofu",
                       plan.TOOLS + "/libexec/platform-runner/platform-tofu-sandbox": FILES / "platform-tofu-sandbox"}
            return builtin_open(mapping.get(str(path), path), *args, **kwargs)
        for changed in (None, "platform-reviewed-plan", "platform-tofu", "platform-tofu-sandbox"):
            self.source = lambda: self.retirement_source(changed)
            def boundary(argv, cwd, env, stdin):
                self.assertEqual(argv, [plan.TOFU, "warp-profile-plan"])
                self.assertEqual(set(env), {"PATH", "HOME", "LANG"})
                with self.assertRaises(self.rs.Refused):
                    self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
                return subprocess.CompletedProcess(argv, 0)
            with patch.object(plan, "open", side_effect=installed, create=True), patch.object(plan.subprocess, "run", side_effect=boundary) as run:
                self.assertEqual(plan.main(["warp-profile", SHA]), 0 if changed is None else 1)
                self.assertEqual(run.call_count, 1 if changed is None else 0)

    def test_github_inventory_composes_source_lock_custody_and_separate_plan_status(self):
        self.source = self.retirement_source
        http = InventoryHTTP()
        self.addCleanup(http.close)
        out, err = io.StringIO(), io.StringIO()
        def respond(path):
            self.assertEqual(self.permissions, [{"contents": "read"}, {"actions": "read"}])
            self.assertEqual(self.token_repos, [None, "platform"])
            with self.assertRaises(self.rs.Refused):
                self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
            self.assertIn("page=1", path)
            return 200, {}, {"total_count": 0, "environments": []}
        http.respond = respond
        def run(argv, cwd, env, stdin):
            self.assertEqual(argv, [plan.TOFU, "plan", "tofu/github"])
            self.assertEqual(set(env), {"PATH", "HOME", "LANG"})
            self.assertEqual(stdin, subprocess.DEVNULL)
            with self.assertRaises(self.rs.Refused):
                self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
            for path in Path(cwd).rglob("*"):
                if path.is_file():
                    # Tokens never enter the fresh source tree or plan argv/env.
                    self.assertNotIn(b"synthetic-actions-secret", path.read_bytes())
                    self.assertNotIn(b"synthetic-source-token", path.read_bytes())
            self.assertNotIn("secret", repr((argv, env)))
            self.assertEqual(json.loads(out.getvalue())["result"], "passed")
            return subprocess.CompletedProcess(argv, 7)
        with http.transport(), patch.object(plan.subprocess, "run", side_effect=run), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(plan.main(["tofu/github", SHA]), 7)
        receipts = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(receipts[0], {"operation": "leak-guard-app-inventory", "source": SHA,
                         "shelf": plan.TOOLS, "repository": REPO, "result": "passed", "environment_state": "absent"})
        self.assertEqual(receipts[1], {"operation": "reviewed-plan", "source": SHA, "stack": "tofu/github", "exit_code": 7})
        self.assertNotIn("secret", out.getvalue() + err.getvalue())
        self.assertEqual(list(self.locks.glob("reviewed-plan-*")), [])
        fd = self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
        os.close(fd)

    def test_github_source_mismatch_stops_before_inventory_token_or_http(self):
        for source in (lambda: self.retirement_source("platform-reviewed-plan"), lambda: archive()):
            self.source = source
            self.permissions.clear()
            with patch.object(plan, "inventory_fetcher") as fetch, patch.object(plan.subprocess, "run") as run:
                self.assertEqual(plan.main(["tofu/github", SHA]), 1)
                fetch.assert_not_called()
                run.assert_not_called()
            self.assertEqual(self.permissions, [{"contents": "read"}])

    def test_github_inventory_http_failure_is_sanitized_and_never_plans(self):
        self.source = self.retirement_source
        http = InventoryHTTP()
        self.addCleanup(http.close)
        for status in (403, 404, 500):
            http.respond = lambda path: (status, {}, b"synthetic-private-response synthetic-actions-secret")
            out, err = io.StringIO(), io.StringIO()
            with http.transport(), patch.object(plan.subprocess, "run") as run, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(plan.main(["tofu/github", SHA]), 1)
                run.assert_not_called()
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn("synthetic", err.getvalue())
        self.assertEqual(len(http.requests), 3)  # no hidden retry
        self.assertEqual(list(self.locks.glob("reviewed-plan-*")), [])

    def test_retirement_read_binds_main_installed_owners_and_sanitized_environment(self):
        self.source = self.retirement_source
        tool = self.base / "libexec/platform-runner/platform-tofu-sandbox"
        tool.parent.mkdir(parents=True)
        tool.write_bytes((FILES / tool.name).read_bytes())
        def run(argv, **kwargs):
            self.assertEqual(argv, [str(FILES / "platform-tofu"), "retire-state"])
            self.assertEqual(set(kwargs["env"]), {"PATH", "HOME", "LANG"})
            self.assertEqual(kwargs["stderr"], subprocess.PIPE)
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            return subprocess.CompletedProcess(argv, 0, b' {"state_serial": 12, "entries": []} ')
        out = io.StringIO()
        with patch.object(plan, "TOOLS", str(self.base)), patch.object(plan, "TOFU", str(FILES / "platform-tofu")), patch.object(plan.subprocess, "run", side_effect=run), contextlib.redirect_stdout(out):
            self.assertEqual(plan.main(["retire-state", SHA]), 0)
        self.assertEqual(json.loads(out.getvalue()), {"source": SHA, "operation": "retire-state-inspect", "stack": "tofu/retire", "state": "read", "state_serial": 12, "entries": []})
        self.assertEqual(self.api, [f"/repos/{REPO}/compare/{SHA}...main?per_page=1"])
        secret = b"synthetic-private-error-must-not-escape"
        for message, label in ((b"retirement state read: init failed", "backend-init-failed"),
                               (secret, "unclassified-private-failure")):
            out, err = io.StringIO(), io.StringIO()
            failed = subprocess.CompletedProcess([], 1, secret, message + b"\n" + secret)
            with patch.object(plan, "TOOLS", str(self.base)), patch.object(plan, "TOFU", str(FILES / "platform-tofu")), patch.object(plan.subprocess, "run", return_value=failed), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(plan.main(["retire-state", SHA]), 1)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("retirement-read-failure=" + label, err.getvalue())
            self.assertNotIn(secret.decode(), err.getvalue())

    def test_retirement_reader_mismatch_and_non_main_refuse_before_state_read(self):
        tool = self.base / "libexec/platform-runner/platform-tofu-sandbox"
        tool.parent.mkdir(parents=True)
        tool.write_bytes((FILES / tool.name).read_bytes())
        for changed in ("platform-reviewed-plan", "platform-tofu", "platform-tofu-sandbox"):
            self.source = lambda: self.retirement_source(changed)
            with patch.object(plan, "TOOLS", str(self.base)), patch.object(plan, "TOFU", str(FILES / "platform-tofu")), patch.object(plan.subprocess, "run") as run:
                self.assertEqual(plan.main(["retire-state", SHA]), 1)
                run.assert_not_called()
        self.status = "diverged"
        with patch.object(plan.subprocess, "run") as run:
            self.assertEqual(plan.main(["retire-state", SHA]), 1)
            run.assert_not_called()
        self.assertFalse(any("matching-refs" in path for path in self.api))

    def test_retirement_failure_labels_never_echo_subprocess_values(self):
        secret = b"synthetic-secret-url-must-not-escape"
        cases = [
            (b"platform-tofu: no /etc/arcforge/secrets/platform/plan/retire.env; the stack has no plan keys on this host", "backend-read-file-missing"),
            (b"platform-tofu: OpenBao gave no plan keys for retire; a switched stack never reads its old key file", "backend-read-custody-unavailable"),
            (b"platform-tofu: retire state read key absent", "backend-read-key-missing"),
            (b"platform-tofu: no /etc/arcforge/platform/tofu-state/retire.sops.yaml; see tofu/bootstrap/README.md, state keys", "state-passphrase-file-missing"),
            (b"retirement state read: init failed", "backend-init-failed"),
            (b"retirement state read: pull failed", "saved-state-pull-failed"),
            (b"retirement state read: invalid saved state", "saved-state-format-invalid"),
        ]
        for message, expected in cases:
            self.assertEqual(plan.retirement_failure(secret + b"\n" + message + b"\n" + secret), expected)
            self.assertEqual(plan.retirement_failure(message + secret), "unclassified-private-failure")
        self.assertEqual(plan.retirement_failure(secret), "unclassified-private-failure")

    def test_invalid_root_arguments_stop_before_source_or_plan(self):
        bad = [[], ["tofu/console"], ["tofu/other", SHA], ["tofu/../console", SHA],
               ["/tofu/console", SHA], ["tofu/console", "main"], ["tofu/console", "A" * 40],
               ["tofu/console", SHA[:-1]], ["tofu/console", SHA + ";id"],
               ["tofu/console", SHA + "\n"], ["tofu/console", SHA, "-destroy"],
               ["apply", "tofu/console", SHA], ["tofu/console --target=x", SHA]]
        with patch.object(plan.subprocess, "run") as run:
            for argv in bad:
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    plan.main(argv)
            with patch.object(plan.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                plan.main(["tofu/console", SHA])
            run.assert_not_called()
        self.assertEqual(self.api, [])
        self.assertEqual(self.copies, [])

    def test_non_main_or_wrong_repo_never_fetches_or_plans(self):
        with patch.object(plan.subprocess, "run") as run:
            for status in ("behind", "diverged", None):
                self.status = status
                self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            self.config.write_text(json.dumps({"repo": "other/platform"}))
            self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            run.assert_not_called()
        self.assertEqual(self.copies, [])
        self.assertEqual(len(self.permissions), 3)  # wrong repo stops before token

    def test_wrong_source_top_path_escape_and_symlink_never_reach_plan(self):
        for source in (lambda: archive(top="arcforgelabs-platform-" + "b" * 40),
                       lambda: archive(member="../../escape"),
                       lambda: archive(member="outside", link="/etc/shadow")):
            self.source = source
            with patch.object(plan.subprocess, "run") as run:
                self.assertEqual(plan.main(["tofu/console", SHA]), 1)
                run.assert_not_called()
            self.assertEqual(list(self.locks.glob("reviewed-plan-*")), [])
            self.assertFalse((self.base / "escape").exists())

    def test_fixed_failure_labels_cover_preplan_boundaries_without_leaks_or_retry(self):
        private = "synthetic-secret https://credential.invalid/private /private/secret.env"
        errors = [
            (lambda: FileNotFoundError(2, private, private), "missing-file"),
            (lambda: PermissionError(13, private, private), "permission-denied"),
            (lambda: type("synthetic_secret_class", (RuntimeError,), {})(private), "operation-failed"),
        ]
        phases = ("module", "module-load", "lock", "config", "token-module", "token",
                  "source-resolution", "source-workspace", "installed-source", "checkout", "subprocess")
        for case in phases:
            phase = {"module-load": "module", "installed-source": "checkout"}.get(case, case)
            for make_error, label in errors:
                with self.subTest(case=case, label=label), contextlib.ExitStack() as patches:
                    error = make_error()
                    self.rs = None
                    self.role_patch = lambda module: None
                    fail = Mock(side_effect=error)
                    def configure(module):
                        if case == "module-load":
                            fail()
                        elif case == "installed-source":
                            module.installed_source = fail
                        elif phase == "lock":
                            module.host_lock = fail
                        elif phase == "token-module":
                            module.load = fail
                        elif phase == "token":
                            module.load = lambda *args: types.SimpleNamespace(installation_token=fail)
                        elif phase == "source-resolution":
                            module.resolve = fail
                        elif phase == "checkout":
                            module.installed_source = lambda: types.SimpleNamespace(checkout=fail)
                    self.role_patch = configure
                    if case == "module":
                        boundary = patches.enter_context(patch.object(plan.importlib.machinery, "SourceFileLoader", side_effect=fail))
                    elif phase == "config":
                        boundary = patches.enter_context(patch.object(plan, "open", side_effect=fail, create=True))
                    elif phase == "source-workspace":
                        boundary = patches.enter_context(patch.object(plan.tempfile, "TemporaryDirectory", side_effect=fail))
                    run = patches.enter_context(patch.object(plan.subprocess, "run", side_effect=fail))
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        self.assertEqual(plan.main(["tofu/console", SHA]), 1)
                    expected = f"platform-reviewed-plan: phase={phase} failure={label}; reconcile before retry\n"
                    if phase == "subprocess":
                        expected = f"platform-reviewed-plan: tofu/console main source {SHA}\n" + expected
                    self.assertEqual(err.getvalue(), expected)
                    self.assertEqual(out.getvalue(), "")
                    self.assertEqual(run.call_count, int(phase == "subprocess"))
                    self.assertEqual(fail.call_count, 1)
                    self.assertEqual(list(self.locks.glob("reviewed-plan-*")), [])
                    if self.rs is not None and phase != "lock":
                        fd = self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
                        os.close(fd)

    def test_subprocess_timeout_is_fixed_and_cleans_source_and_lock(self):
        error = subprocess.TimeoutExpired(["synthetic-secret-command"], 1,
                                          output=b"synthetic-secret-output", stderr=b"synthetic-secret-error")
        err = io.StringIO()
        with patch.object(plan.subprocess, "run", side_effect=error) as run, contextlib.redirect_stderr(err):
            self.assertEqual(plan.main(["tofu/console", SHA]), 1)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(err.getvalue(), f"platform-reviewed-plan: tofu/console main source {SHA}\n"
                         "platform-reviewed-plan: phase=subprocess failure=subprocess-timeout; reconcile before retry\n")
        self.assertEqual(list(self.locks.glob("reviewed-plan-*")), [])
        fd = self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
        os.close(fd)

    def test_cleanup_failures_are_fixed_and_do_not_skip_lock_release(self):
        real_cleanup = tempfile.TemporaryDirectory.cleanup
        for phase in ("source-cleanup", "lock-cleanup"):
            with self.subTest(phase=phase):
                order = []
                def cleanup(workspace):
                    # The role lock stays held until source disposal finishes.
                    with self.assertRaises(self.rs.Refused):
                        self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
                    real_cleanup(workspace)
                    order.append("source")
                    if phase == "source-cleanup":
                        raise FileNotFoundError(2, "synthetic-secret", "/private/synthetic-secret")
                def close(fd):
                    os.close(fd)
                    order.append("lock")
                    if phase == "lock-cleanup":
                        raise FileNotFoundError(2, "synthetic-secret", "/private/synthetic-secret")
                err = io.StringIO()
                with patch.object(plan.tempfile.TemporaryDirectory, "cleanup", cleanup), patch.object(plan.os, "close", side_effect=close), patch.object(plan.subprocess, "run", return_value=subprocess.CompletedProcess([], 7)) as run, contextlib.redirect_stderr(err):
                    self.assertEqual(plan.main(["tofu/console", SHA]), 1)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(order, ["source", "lock"])
                self.assertEqual(err.getvalue(), f"platform-reviewed-plan: tofu/console main source {SHA}\n"
                                 f"platform-reviewed-plan: phase={phase} failure=missing-file; reconcile before retry\n")
                self.assertEqual(list(self.locks.glob("reviewed-plan-*")), [])
                fd = self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
                os.close(fd)

    def test_source_error_is_private_and_never_retried(self):
        def unavailable():
            raise OSError("synthetic-secret-url-must-not-escape")
        self.source = unavailable
        output = io.StringIO()
        with patch.object(plan.subprocess, "run") as run, contextlib.redirect_stderr(output):
            self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            run.assert_not_called()
        self.assertNotIn("synthetic-secret", output.getvalue())
        self.assertEqual(len(self.copies), 1)

    def test_unsafe_lock_source_parent_and_exclusive_role_lock_refuse(self):
        self.locks.chmod(0o755)
        with patch.object(plan.subprocess, "run") as run:
            self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            self.locks.chmod(0o700)
            fd = self.rs.host_lock(self.rs.ROLE_LOCK, lock_dir=str(self.locks))
            try:
                self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            finally:
                os.close(fd)
            run.assert_not_called()
        self.assertEqual(self.api, [])
        self.assertEqual(self.permissions, [])

    def test_sudo_template_grants_only_arc_exact_stacks_sha_and_no_raw_tofu(self):
        template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
        for account in ("arc-operator", "aegis-operator"):
            rendered = template.render(ansible_managed="offline", platform_cert_operator={"account": account})
            grants = []
            for line in rendered.splitlines():
                if "NOPASSWD:" in line:
                    for rule in line.split("NOPASSWD:", 1)[1].split(", "):
                        path, _, args = rule.strip().partition(" ")
                        grants.append((path, args))
            def allowed(path, args):
                return any(p == path and re.fullmatch(pattern, args) for p, pattern in grants)
            for stack in ("console", "keycloak", "customers", "estate", "other", "../console", "github", "bootstrap", "modules"):
                for ref in (SHA, "main", "A" * 40, SHA + " --target=x"):
                    self.assertEqual(bool(allowed("/usr/local/sbin/platform-reviewed-plan", "tofu/" + stack + " " + ref)),
                                     account == "arc-operator" and stack in ("console", "keycloak", "customers", "estate", "github") and ref == SHA)
            # Deploy gate step 4: the no-stop modes for one box ID at a full SHA; never model-login, main or options.
            for args, ok in (("check c0test " + SHA, True), ("apply c0test " + SHA, True), ("check c7k2mq " + SHA, True),
                             ("users c0test " + SHA, True), ("backup-now c0test " + SHA, True), ("check c0test main", False),
                             ("check c0test " + SHA + " --diff", False), ("model-login c0test " + SHA, False),
                             ("apply prod-arc-haven-02 " + SHA, False), ("destroy c0test " + SHA, False)):
                self.assertEqual(bool(allowed("/usr/local/sbin/platform-customer-gateway", args)),
                                 account == "arc-operator" and ok, args)
            for target in ("hooks", "connect", "other", "hooks connect"):
                for ref in (SHA, "main", "A" * 40, SHA + " --target=x"):
                    self.assertEqual(bool(allowed("/usr/local/sbin/platform-retire-worker", target + " " + ref)),
                                     account == "arc-operator" and target in ("hooks", "connect") and ref == SHA)
            self.assertFalse(any(path == "/usr/local/sbin/platform-tofu" for path, args in grants))


if __name__ == "__main__":
    unittest.main()
