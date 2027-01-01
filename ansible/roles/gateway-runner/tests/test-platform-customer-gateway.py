#!/usr/bin/env python3
"""Offline tests for platform-customer-gateway: python3 ansible/roles/gateway-runner/tests/test-platform-customer-gateway.py"""
import runpy
import base64
import contextlib
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import io
from pathlib import Path
import json
import multiprocessing
import os
import shutil
import subprocess
import tempfile
import types
import unittest
from unittest import mock

operator_hosts = runpy.run_path(str(Path(__file__).with_name("fixtures") / "operator-host.py"))
TEAM_BOX = operator_hosts["roboforge_box"]()
REEF_BOX = operator_hosts["reef_box"]()
REHEARSAL_BOX = operator_hosts["rehearsal_box"]()

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "..", "files")
ROOT = os.path.join(HERE, "..", "..", "..", "..")


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


pcg = load("platform_customer_gateway", os.path.join(FILES, "platform-customer-gateway"))
SHA = "a" * 40
INTERNAL_SECRETS = {"r2_access_key_id": "SYNTHETIC-ID", "r2_secret_access_key": "SYNTHETIC-SECRET", "backup_passphrase": "SYNTHETIC-RECOVERY"}
OUTPUTS = {"host_secrets": {"value": {"c0test": {"tunnel_token": "tun-1"}}},
           "build_service_token": {"value": {"client_id": "svc-id-1.access", "client_secret": "svc-secret-1"}},
           "gateways": {"value": {"c0test": {"ssh_ca_key": "ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTY= open-ssh-ca@cloudflareaccess.org",
                                              "support_expiry": "20271112000000"}}}}


class PlatformCustomerGatewayTests(unittest.TestCase):
    def test_refresh_real_classifier_requires_exact_owner_go_before_work(self):
        claim = load("refresh_real_claim", os.path.join(FILES, "platform-go-claim"))
        claim.FORCED_COMMAND = os.path.join(FILES, "platform-operator-command")
        args = ["roboforge-client-refresh", TEAM_BOX, SHA]
        self.assertEqual(claim.owner_wire("platform-customer-gateway", args), "1585 roboforge-client-refresh " + SHA)
        self.assertTrue(claim.operation_requires_go("platform-customer-gateway", args))
        rs, work, secrets = self.fake(box=TEAM_BOX, customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n")
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        rs.operation_requires_go = claim.operation_requires_go
        rs.require_owner_go.side_effect = ValueError("no approved sitting")
        with self.patched(rs, work, secrets), mock.patch.object(pcg, "run_roboforge_client_refresh") as refresh:
            self.assertEqual(pcg.main(args), 1)
        rs.require_owner_go.assert_called_once_with("platform-customer-gateway", args)
        self.assertEqual(rs.locks[-1], ("gateway-role", True))
        rs.installed_source().checkout.assert_called_once()
        refresh.assert_not_called()

    def test_real_classifier_keeps_team_users_and_roboforge_data_users_automatic(self):
        claim = load("users_real_claim", os.path.join(FILES, "platform-go-claim"))
        claim.FORCED_COMMAND = os.path.join(FILES, "platform-operator-command")
        self.assertFalse(claim.operation_requires_go("platform-team-gateway", ["users", SHA]))
        self.assertFalse(claim.operation_requires_go("platform-customer-gateway", ["users", TEAM_BOX, SHA]))
        self.assertTrue(claim.operation_requires_go("platform-customer-gateway", ["roboforge-install", TEAM_BOX, SHA]))
        for team in (False, True):
            rs, work, secrets = self.fake(box=TEAM_BOX if not team else "c0test", customer_file=f"id: {TEAM_BOX}\nlogin: email_code\nsupport_email: support@arcforge.example\nagent_name: Test\nstaff:\n  emails: [test@arcforge.example]\n" if not team else "id: c0test\nlogin: email_code\nsupport_email: support@arcforge.example\nagent_name: Test\nstaff:\n  emails: [test@arcforge.example]\n")
            self.addCleanup(shutil.rmtree, work)
            self.addCleanup(shutil.rmtree, secrets)
            rs.operation_requires_go = claim.operation_requires_go
            unpack = rs.unpack
            def with_host(stream, dest, tops):
                unpack(stream, dest, tops)
                host = Path(dest, "hosts", pcg.TEAM_HOST if team else f"prod-gw-{TEAM_BOX}-01")
                host.mkdir(parents=True, exist_ok=True)
                (host / "gateway.yml").write_text("openclaw_gateway_profile: team\n")
                if tops and not team:
                    roster = Path(dest, f"customers/{TEAM_BOX}.yaml")
                    roster.write_text(roster.read_text().replace("test@arcforge.example", "new@arcforge.example"))
            rs.unpack = with_host
            commands, data_seen = [], []
            rs.resolve = mock.Mock(wraps=rs.resolve)
            def effect(cmd, **kwargs):
                commands.append(cmd)
                if cmd[0] == "ansible-playbook" and not team:
                    data_seen.append(Path(kwargs["cwd"]).parent.joinpath(f"customers/{TEAM_BOX}.yaml").read_text())
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS if not team else {"gateway_config": {"value": {"hostname":"team.arcforge.space", "widget_hostname":"widgets.arcforge.space", "box":{"account":pcg.STAFF_ACCOUNT,"id":pcg.TEAM_BOX}, "staff":{"emails":[]}, "support_email":"admin@arcforge.au"}}}).encode())
            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=effect), mock.patch.object(pcg, "keycloak_box_users", return_value={"users":["admin@arcforge.au"],"administrators":[]}):
                result = pcg.run_gateway("users", pcg.TEAM_HOST if team else TEAM_BOX, SHA, team=team, data="b" * 40 if not team else "")
            self.assertEqual(result, 0)
            rs.require_owner_go.assert_not_called()
            self.assertTrue(any("ansible-playbook" in cmd for cmd in commands))
            if not team:
                self.assertIn("new@arcforge.example", data_seen[0])
                rs.resolve.assert_called_with(rs.load("", "").github, "arcforgelabs/platform", "t", "b" * 40, trains=False)

    def test_split_requires_explicit_pins_before_fetching(self):
        rs, work, secrets = self.fake()
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        tools = rs.load("platform_github_token", "")
        tools.repos.return_value["data"] = "arcforgelabs/sample-data"
        tools.installation_token = mock.Mock()
        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
            for code, data in ((SHA, ""), ("main", SHA)):
                self.assertEqual(pcg.run_gateway("users", "c0test", code, data=data), 1)
        tools.installation_token.assert_not_called()
        run.assert_not_called()

    def test_split_timer_pins_private_data_before_forms_and_provider(self):
        rs, work, secrets = self.fake()
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        repo = "arcforgelabs/sample-data"
        rs.load("", "").repos.return_value["data"] = repo
        runner = load("timer_runner", os.path.join(FILES, "platform-backup-runner"))
        modes = set(runner.MODES.values()) | set(runner.DEVICE_MODES.values()) | {"backup-list", "reef-rpc"}
        def overlay(dest, selected):
            self.assertEqual(selected, repo)
            self.assertEqual(Path(dest, ".platform-approved-source").read_text().strip(), SHA)
            Path(dest, "customers", "proof").write_text("private")
            return "c" * 40
        def checked(dest):
            self.assertEqual(Path(dest, "customers", "proof").read_text(), "private")
        rs.private_customers = mock.Mock(side_effect=overlay)
        with (self.patched(rs, work, secrets), mock.patch.dict(os.environ, {}, clear=True),
              mock.patch.object(os, "geteuid", return_value=0),
              mock.patch.object(pcg, "check_forms", side_effect=checked) as forms,
              mock.patch.object(pcg, "start_provider_job", side_effect=ValueError("test boundary")) as provider,
              mock.patch.object(pcg.subprocess, "run") as run):
            for mode in sorted(modes):
                with self.subTest(mode=mode):
                    for call in (rs.private_customers, forms, provider):
                        call.reset_mock()
                    target = "c0test"
                    kw = {}
                    if mode == "reef-rpc":
                        unit = Path(FILES, "platform-reef-diagnostics.service").read_text()
                        target = next(line.split()[-2] for line in unit.splitlines() if line.startswith("ExecStart="))
                        kw["diagnostics"] = mock.Mock()
                    if mode in ("device-approve", "device-reject", "device-remove"):
                        kw["point"] = "a" * 64 if mode == "device-remove" else "11111111-2222-4333-8444-555555555555"
                    self.assertEqual(pcg.run_gateway(mode, target, "main", **kw), 1)
                    rs.private_customers.assert_called_once()
                    forms.assert_called_once()
                    provider.assert_called_once()
            run.assert_not_called()

    def test_split_timer_never_falls_back_or_accepts_operator_inputs(self):
        rs, work, secrets = self.fake()
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        rs.load("", "").repos.return_value["data"] = "arcforgelabs/sample-data"
        rs.private_customers = mock.Mock(side_effect=rs.Refused("missing snapshot"))
        with (self.patched(rs, work, secrets), mock.patch.dict(os.environ, {}, clear=True),
              mock.patch.object(os, "geteuid", return_value=0),
              mock.patch.object(pcg, "check_forms") as forms,
              mock.patch.object(pcg, "start_provider_job") as provider):
            self.assertEqual(pcg.run_gateway("backup-list", "c0test", "main"), 1)
            rs.private_customers.assert_called_once()
            rs.private_customers.reset_mock()
            self.assertEqual(pcg.run_gateway("backup-list", "c0test", SHA), 1)
            self.assertEqual(pcg.run_gateway("apply", "c0test", "main"), 1)
            with mock.patch.dict(os.environ, {"SUDO_USER": "operator"}):
                self.assertEqual(pcg.run_gateway("backup-list", "c0test", "main"), 1)
            with mock.patch.object(os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                pcg.run_gateway("backup-list", "c0test", "main")
            rs.private_customers.assert_not_called()
            forms.assert_not_called()
            provider.assert_not_called()

    def test_split_reads_only_pinned_main_data_even_when_code_sha_matches(self):
        rs, work, secrets = self.fake()
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        tools = rs.load("platform_github_token", "")
        data_repo = "arcforgelabs/sample-data"
        tools.repos.return_value["data"] = data_repo
        tools.installation_token = mock.Mock(side_effect=["code-read", "data-read"])
        tools.github = mock.Mock(return_value={"private": True})
        tools.tarball = mock.Mock(return_value=contextlib.nullcontext(None))
        rs.resolve = mock.Mock(wraps=rs.resolve)
        rs.unpack = mock.Mock(wraps=rs.unpack)
        def tree(gh, repo, sha):
            self.assertEqual((repo, sha), (data_repo, SHA))
            gh("GET", "/repos/" + repo)
            return "b" * 40
        rs.customer_tree = tree
        # A rejected tree must stop before checking forms or starting providers.
        rs.overlay_customers = mock.Mock(side_effect=rs.Refused("different customer tree"))
        with self.patched(rs, work, secrets), mock.patch.object(pcg, "check_forms") as forms, \
                mock.patch.object(pcg.subprocess, "run") as run:
            self.assertEqual(pcg.main(["users", "c0test", SHA, "--data", SHA]), 1)
        tools.repos.assert_called_once_with(split_data=True)
        tools.installation_token.assert_has_calls([mock.call({"contents": "read"}),
                                                 mock.call({"contents": "read"}, "sample-data")])
        rs.resolve.assert_called_with(tools.github, data_repo, "data-read", SHA, trains=False)
        tools.github.assert_called_once_with("GET", "/repos/" + data_repo, "data-read")
        tools.tarball.assert_called_once_with(data_repo, "data-read", SHA)
        self.assertEqual(rs.unpack.call_args.args[2], ("arcforgelabs-sample-data-" + SHA,
                                                       "arcforgelabs-sample-data-" + SHA[:7]))
        rs.overlay_customers.assert_called_once_with(rs.installed_source().checkout.call_args.args[1],
                                                     rs.unpack.call_args.args[1], expected_tree="b" * 40)
        self.assertFalse(Path(rs.unpack.call_args.args[1]).exists())
        forms.assert_not_called()
        run.assert_not_called()

    def test_installed_code_reaches_ansible_without_a_new_owner_key(self):
        rs, work, secrets = self.fake()
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        commands = []

        def run(cmd, **kwargs):
            commands.append(cmd)
            return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["check", "c0test", SHA]), 0)
        rs.require_owner_go.assert_not_called()
        self.assertEqual(commands[-1][:2], ["ansible-playbook", "playbooks/openclaw-gateway.yml"])
        rs.installed_source().checkout.assert_called_once()

    def test_installed_source_does_not_waive_existing_permission_operation_key(self):
        rs, work, secrets = self.fake(box=TEAM_BOX, customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n")
        rs.operation_requires_go.return_value = True
        rs.require_owner_go.side_effect = ValueError("operation hardware denied")
        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
            self.assertEqual(pcg.main(["roboforge-groups-recover-drained", TEAM_BOX, SHA]), 1)
        self.assertEqual(rs.locks[-1], ("gateway-role", True))
        rs.require_owner_go.assert_called_once()
        run.assert_not_called()

    def test_candidate_python_cannot_replace_the_installed_form_reader(self):
        rs, work, secrets = self.fake()
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        helper = rs.installed_source()
        with tempfile.TemporaryDirectory() as dest:
            helper.checkout(SHA, dest)
            sentinel = Path(dest, "candidate-executed")
            Path(dest, "scripts/customers/forms.py").write_text(
                f"from pathlib import Path\nPath({str(sentinel)!r}).touch()\nraise RuntimeError('candidate')\n")
            text = Path(dest, "customers/c0test.yaml").read_text()
            with self.patched(rs, work, secrets):
                self.assertEqual(pcg.check_form(dest, text), 0)
                with self.assertRaisesRegex(ValueError, "unsupported code and data pair"):
                    pcg.check_form(dest, text + "unknown_field: true\n")
            self.assertFalse(sentinel.exists())

    def test_sibling_candidate_check_and_users_fail_before_locks_or_code(self):
        for mode in ("check", "apply", "users", "sandbox-test", "backup-now", "restore-test"):
            rs, work, secrets = self.fake(installed=False)
            rs.require_owner_go.side_effect = ValueError("required YubiKey denied")
            with self.subTest(mode=mode), self.patched(rs, work, secrets), mock.patch.object(pcg, "check_form") as forms, mock.patch.object(pcg.subprocess, "run") as run:
                self.assertEqual(pcg.main([mode, "c0test", SHA]), 1)
                rs.require_owner_go.assert_not_called()
                rs.installed_source().snapshot.assert_called_once_with(SHA)
                rs.installed_source().checkout.assert_not_called()
                self.assertEqual(rs.locks, [])
                forms.assert_not_called()
                run.assert_not_called()

    def test_roboforge_root_and_nested_calls_cannot_skip_owner_hardware_gate(self):
        for mode in ("check", "apply", "users", "sandbox-test", "backup-now", "restore-test",
                     "bubblewrap-only", "bubblewrap-audit", "bubblewrap-profile", "roboforge-install", "roboforge-withdraw",
                     "roboforge-groups-recover-drained", "roboforge-client-refresh"):
            rs, work, secrets = self.fake(box=TEAM_BOX, customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n")
            rs.operation_requires_go.return_value = True
            rs.require_owner_go.side_effect = ValueError("required YubiKey denied")
            with self.subTest(mode=mode), self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
                self.assertEqual(pcg.main([mode, TEAM_BOX, SHA]), 1)
                rs.require_owner_go.assert_called_once_with("platform-customer-gateway", [mode, TEAM_BOX, SHA])
                self.assertEqual(rs.locks[-1], ("gateway-role", True))
                rs.installed_source().checkout.assert_called_once()
                run.assert_not_called()

    def test_groups_entry_holds_exclusive_target_and_shared_role_without_issuer_lock(self):
        for mode in pcg.GROUP_MODES:
            rs, work, secrets = self.fake(customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n", box=TEAM_BOX)
            self.addCleanup(shutil.rmtree, work)
            self.addCleanup(shutil.rmtree, secrets)
            rs.not_older = mock.Mock()
            rs.resolve = mock.Mock(wraps=rs.resolve)
            with self.patched(rs, work, secrets), mock.patch.object(pcg, "run_roboforge_groups", return_value=0) as run:
                self.assertEqual(pcg.main([mode, TEAM_BOX, SHA]), 0)
                self.assertEqual(run.call_args.args[2:4], (mode, SHA))
            self.assertEqual(rs.locks, [(f"customer-{TEAM_BOX}", False), ("gateway-role", True)])
            self.assertEqual(rs.not_older.call_count, int(mode.endswith("recover-drained")))
            self.assertEqual(rs.resolve.call_args.kwargs, {"trains": False})

    def test_argv_takes_only_a_mode_a_client_id_and_a_commit(self):
        with mock.patch.object(pcg.os, "geteuid", return_value=0):
            for argv in ([], ["check", "c0test"], ["run", "c0test", SHA], ["model-login", "c0test"], ["apply", "acme", SHA],
                         ["apply", "c0test", SHA, "--tags=x"],
                         ["check", "-e", SHA], ["apply", "../c0te", SHA]):
                with self.assertRaises(SystemExit, msg=argv):
                    pcg.main(argv)

    def test_device_modes_take_only_a_request_or_device_id(self):
        req, dev = "1f0e2d3c-4b5a-4697-8a8b-9c0d1e2f3a4b", "ab" * 32
        self.assertEqual(pcg.parse(["device-list", "c0test", SHA]), ("device-list", "c0test", SHA, ""))
        self.assertEqual(pcg.parse(["device-approve", "c0test", SHA, req]), ("device-approve", "c0test", SHA, req))
        self.assertEqual(pcg.parse(["device-remove", "c0test", SHA, dev]), ("device-remove", "c0test", SHA, dev))
        for argv in (["device-approve", "c0test", SHA], ["device-approve", "c0test", SHA, dev],
                     ["device-remove", "c0test", SHA, req], ["device-reject", "c0test", SHA, req + ";x"],
                     ["device-list", "c0test", SHA, req]):
            with self.assertRaises(SystemExit, msg=argv):
                pcg.parse(argv)
        self.assertEqual(pcg.MODE_TAGS["device-approve"], "preflight,device-jobs")

    def test_device_modes_pass_their_id_to_the_role_run(self):
        req, dev = "1f0e2d3c-4b5a-4697-8a8b-9c0d1e2f3a4b", "ab" * 32
        reached = []

        class Reached(Exception):
            pass

        def stop():
            reached.append(True)
            raise Reached()
        with mock.patch.object(pcg.os, "geteuid", return_value=0), mock.patch.object(pcg, "load_role_self", stop):
            for mode, point in (("device-approve", req), ("device-reject", req), ("device-remove", dev), ("device-list", "")):
                with self.assertRaises(Reached, msg=mode):
                    pcg.run_gateway(mode, "c0test", "main", point=point)
            with self.assertRaises(SystemExit):
                pcg.run_gateway("backup-on", "c0test", "main", point=req)
        self.assertEqual(len(reached), 4)

    def test_refused_devices_reads_only_valid_ids(self):
        with tempfile.TemporaryDirectory() as work:
            self.assertEqual(pcg.refused_devices("c0test", work), [])
            os.makedirs(os.path.join(work, "device-refused"))
            path = os.path.join(work, "device-refused", "c0test.json")
            Path(path).write_text(json.dumps(["cd" * 32, "ab" * 32, "cd" * 32]))
            self.assertEqual(pcg.refused_devices("c0test", work), ["ab" * 32, "cd" * 32])
            Path(path).write_text(json.dumps(["../etc"]))
            with self.assertRaises(ValueError):
                pcg.refused_devices("c0test", work)

    def test_binding_input_uses_plan_credentials_and_only_named_own_state_output(self):
        wrapper = (Path(FILES) / "platform-tofu").read_text()
        start = wrapper.index("roboforge_binding_input() {")
        function = wrapper[start:wrapper.index("\n}", start) + 2]
        stubs = """
set -eu
workspace=""
usage() { exit 64; }
root_tree() { echo root-tree >&2; }
lock() { echo "lock $1 $workspace" >&2; }
load_env() { echo "credentials $*" >&2; }
box_state() { export TF_WORKSPACE="$workspace"; }
tofu() {
    echo "tofu $* workspace=${TF_WORKSPACE:-unset}" >&2
    if [ "$1" = init ]; then echo "OpenTofu initialized"; else echo '__GATEWAYS__'; fi
}
"""
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "tofu/customers").mkdir(parents=True)
            script = stubs.replace("__GATEWAYS__", json.dumps({TEAM_BOX: {}}, separators=(",", ":"))) + function + '\nroboforge_binding_input "$@"'
            for args in ([], ["another-workspace"]):
                result = subprocess.run(["bash", "-c", script, "test", *args], cwd=folder,
                                        env={"PATH": "/usr/bin:/bin"}, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True)
                if args:
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (64, "", ""))
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout), {TEAM_BOX: {}})
                    self.assertEqual(result.stderr.splitlines(), [
                        "root-tree", f"lock customers box-{TEAM_BOX}", "credentials plan customers",
                        "tofu init -input=false -lockfile=readonly -no-color workspace=unset",
                        "OpenTofu initialized",
                        f"tofu output -json gateways workspace=box-{TEAM_BOX}",
                    ])

    def test_provider_binding_requires_one_exact_match_and_complete_inventory(self):
        adapter = load("provider_binding", os.path.join(ROOT, "scripts/vultr/roboforge-binding.py"))
        row = {"label": adapter.HOST, "id": "12345678-1234-1234-1234-123456789abc"}
        for rows, total, cursor, valid in [
            ([row], 1, "", True), ([], 0, "", False), ([row, row], 2, "", False),
            ([row], 2, "", False), ([row], 1, "more", False),
            ([{**row, "id": "invalid"}], 1, "", False),
            ([{**row, "label": "other"}], 1, "", False),
        ]:
            page = {"bare_metals": rows, "meta": {"total": total, "links": {"next": cursor}}}
            with self.subTest(page=page):
                if valid:
                    self.assertEqual(adapter.unique_server(page), row["id"])
                else:
                    with self.assertRaises(ValueError):
                        adapter.unique_server(page)

    def test_fixed_provider_adapter_get_host_bound_and_response_limit(self):
        adapter = load("provider_get", os.path.join(ROOT, "scripts/vultr/roboforge-binding.py"))
        server = "12345678-1234-1234-1234-123456789abc"
        good = json.dumps({"bare_metals": [{"label": adapter.HOST, "id": server}],
                           "meta": {"total": 1, "links": {"next": ""}}}).encode()
        for status, payload, accepted in ((200, good, True), (302, good, False),
                                          (403, good, False), (200, b"x" * (4 * 1024 * 1024 + 1), False)):
            conn = mock.Mock()
            conn.getresponse.return_value.status = status
            conn.getresponse.return_value.read.return_value = payload
            with self.subTest(status=status, size=len(payload)), \
                    mock.patch.object(adapter.http.client, "HTTPSConnection", return_value=conn) as https:
                if accepted:
                    self.assertEqual(adapter.observe("fixture-key"), server)
                else:
                    with self.assertRaises(ValueError): adapter.observe("fixture-key")
            https.assert_called_once_with("api.vultr.com", timeout=20)
            conn.request.assert_called_once_with("GET", "/v2/bare-metals?per_page=500",
                                                headers={"Authorization": "Bearer fixture-key"})
            if status == 200: conn.getresponse.return_value.read.assert_called_once_with(4 * 1024 * 1024 + 1)
            conn.close.assert_called_once()

    def test_provider_compare_fails_on_host_refusal_and_never_runs_enrollment(self):
        server = "12345678-1234-1234-1234-123456789abc"
        for exit_code, observed in ((0, f"prod-gw-{TEAM_BOX}-01\n".encode() + server.encode() + b"\n"),
                                    (2, b""), (0, b"wrong host\n"), (0, b"x" * 256)):
            with self.subTest(exit_code=exit_code, observed=observed), tempfile.TemporaryDirectory() as dest:
                controller = Path(dest, "ansible/roles/gateway-runner/files/platform-customer-gateway")
                controller.parent.mkdir(parents=True)
                controller.write_bytes(pcg.INSTALLED_SOURCE)
                def ssh(argv, env):
                    if exit_code:
                        raise ValueError(f"{TEAM_BOX} pinned host comparison failed")
                    return observed
                with mock.patch.object(pcg, "roboforge_provider_id", return_value=server),                         mock.patch.object(pcg, "pinned_roboforge_env", return_value={}),                         mock.patch.object(pcg, "bounded_observation", side_effect=ssh) as run:
                    if exit_code or observed != f"prod-gw-{TEAM_BOX}-01\n".encode() + server.encode() + b"\n":
                        with self.assertRaisesRegex(ValueError, "pinned host comparison failed"):
                            pcg.compare_roboforge_provider(dest, {})
                    else:
                        self.assertEqual(pcg.compare_roboforge_provider(dest, {}), server)
                argv = run.call_args.args[0]
                self.assertEqual(argv[0], "/usr/bin/ssh")
                self.assertEqual(argv[-2:], [f"arcforge@{TEAM_BOX}-ssh.arcforge.space",
                    "/usr/bin/hostnamectl --static && /usr/bin/cloud-init query instance_id"])
                self.assertIn("StrictHostKeyChecking=yes", argv)

    def test_bounded_observation_limits_output_timeout_and_reaps_transport(self):
        import sys
        # Real pipes and child groups, no SSH, disk spool, credentials or network.
        for body, reason in (("import os; os.write(1, b'x' * 1000000)", "exceeded bound"),
                             ("import signal; signal.pause()", "timed out"),
                             ("import os; os.close(1); import signal; signal.pause()", "timed out"),
                             ("import os, signal; pid=os.fork(); "
                              "os._exit(0) if pid else signal.pause()", "timed out"),
                             ("raise SystemExit(2)", "comparison failed"),
                             ("import os; os.write(1, b'ok')", None)):
            groups = []
            killpg = os.killpg
            def terminate(pid, sig):
                groups.append(pid)
                return killpg(pid, sig)
            with mock.patch.object(pcg.os, "killpg", side_effect=terminate):
                if reason:
                    with self.assertRaisesRegex(ValueError, reason):
                        pcg.bounded_observation([sys.executable, "-I", "-c", body], {}, timeout=0.5)
                else:
                    self.assertEqual(pcg.bounded_observation([sys.executable, "-I", "-c", body], {}, timeout=2), b"ok")
            self.assertEqual(len(groups), 1)
            with self.assertRaises(ProcessLookupError):
                os.kill(groups[0], 0)  # wait() reaped the exact child

    def test_provider_compare_rejects_source_controller_before_credentials(self):
        with tempfile.TemporaryDirectory() as dest, mock.patch.object(pcg, "roboforge_provider_id") as provider:
            with self.assertRaises(OSError):
                pcg.compare_roboforge_provider(dest, {})
            provider.assert_not_called()

    def test_provider_observations_identify_only_their_own_private_receipts(self):
        server = "12345678-1234-1234-1234-123456789abc"
        rs, work, secrets = self.fake(customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n")
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        unpack = rs.unpack

        def prepare(stream, dest, tops):
            unpack(stream, dest, tops)
            (Path(dest) / "customers/c0test.yaml").rename(Path(dest) / f"customers/{TEAM_BOX}.yaml")

        rs.unpack = prepare
        receipts = Path(work) / TEAM_BOX
        seen = set()
        with self.patched(rs, work, secrets), mock.patch.object(
                pcg, "compare_roboforge_provider", side_effect=[server, server, ValueError("mismatch")]):
            for expected_exit in (0, 0, 1):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(pcg.main(["roboforge-provider-compare", TEAM_BOX, SHA]), expected_exit)
                if expected_exit:
                    self.assertEqual(output.getvalue(), "")
                    continue
                public = json.loads(output.getvalue())
                ref = public["observation"]
                self.assertRegex(ref, r"^[0-9a-f]{32}$")
                self.assertNotIn(ref, seen)
                seen.add(ref)
                self.assertEqual(public, dict(observation=ref, box=TEAM_BOX, source=SHA, provider_host_match=True))
                private = receipts / f"binding-receipt-{ref}"
                self.assertEqual(private.stat().st_mode & 0o777, 0o600)
                self.assertEqual(json.loads(private.read_text()), dict(observation=ref, box=TEAM_BOX, source=SHA, server_id=server))
        self.assertEqual({p.name for p in receipts.iterdir()}, {f"binding-receipt-{ref}" for ref in seen})

    def test_roboforge_binding_reads_only_own_state_and_filters_receipt(self):
        server = "12345678-1234-1234-1234-123456789abc"
        box = dict(account=TEAM_BOX, host=f"prod-gw-{TEAM_BOX}-01", server_id=server,
                   linode_id=None, ssh_hostname=f"{TEAM_BOX}-ssh.arcforge.space")
        reasons = {
            "account": "account", "host": "host", "server_id": "server id",
            "ssh_hostname": "ssh hostname", "linode_id": "linode id",
        }
        for change in ({}, {"account": "other"}, {"host": f"prod-gw-{TEAM_BOX}-02"},
                       {"server_id": "not-an-instance"}, {"server_id": None},
                       {"ssh_hostname": "other.example"}, {"linode_id": 100}):
            with self.subTest(change=change):
                rs, work, secrets = self.fake(customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n")
                self.addCleanup(shutil.rmtree, work)
                self.addCleanup(shutil.rmtree, secrets)
                unpack = rs.unpack

                def prepare(stream, dest, tops):
                    unpack(stream, dest, tops)
                    os.rename(os.path.join(dest, "customers/c0test.yaml"), os.path.join(dest, f"customers/{TEAM_BOX}.yaml"))

                rs.unpack = prepare
                outputs = {TEAM_BOX: {**box, **change, "access_aud": "SYNTHETIC-NOT-FOR-RECEIPT"}}
                result = types.SimpleNamespace(stdout=json.dumps(outputs), returncode=0)
                output = __import__("io").StringIO()
                error = __import__("io").StringIO()
                with self.patched(rs, work, secrets), contextlib.redirect_stdout(output), \
                        contextlib.redirect_stderr(error), \
                        mock.patch.object(pcg.subprocess, "run", return_value=result) as run:
                    self.assertEqual(pcg.main(["roboforge-binding", TEAM_BOX, SHA]), int(bool(change)))
                self.assertEqual(run.call_args.args[0], [pcg.PLATFORM_TOFU, "roboforge-binding-input"])
                self.assertEqual(run.call_count, 1)
                self.assertEqual(rs.locks, [(f"customer-{TEAM_BOX}", True), ("gateway-role", True)])
                self.assertEqual(os.listdir(os.path.join(work, TEAM_BOX)), [])
                if change:
                    self.assertFalse(output.getvalue())
                    field = next(iter(change))
                    self.assertIn("mismatch: " + reasons[field], error.getvalue())
                    self.assertNotIn("SYNTHETIC-NOT-FOR-RECEIPT", error.getvalue())
                    self.assertNotIn(str(change[field]), error.getvalue())
                else:
                    self.assertEqual(json.loads(output.getvalue()), dict(box=TEAM_BOX, account=TEAM_BOX,
                                     host=f"prod-gw-{TEAM_BOX}-01", server_id=server, source=SHA))
        for argv in (["roboforge-binding", "c0test", SHA], ["roboforge-binding", TEAM_BOX, "main"],
                     ["roboforge-binding", TEAM_BOX, SHA, "--other"]):
            with self.assertRaises(SystemExit):
                pcg.main(argv)

    def test_enrollment_selects_one_plain_record_for_the_pinned_host(self):
        binding = {"host": f"prod-gw-{TEAM_BOX}-01"}
        with tempfile.TemporaryDirectory() as work:
            hosts = Path(work) / "hosts"
            legacy = hosts / binding["host"] / "operator-enrollment.json"
            neutral = hosts / "roboforge" / legacy.name
            for path in (legacy, neutral):
                path.parent.mkdir(parents=True)
                path.write_text('{"slot": 1}')
                self.assertEqual(pcg.roboforge_enrollment(work, binding), {"slot": 1})
                path.unlink()
            neutral.write_text('{"slot": 2}')
            with self.assertRaisesRegex(ValueError, "unexpected enrollment host"):
                pcg.roboforge_enrollment(work, {"host": binding["host"] + "-other"})
            legacy.write_text('{"slot": 2}')
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                pcg.roboforge_enrollment(work, binding)
            neutral.unlink()
            legacy.unlink()
            neutral.symlink_to(legacy)
            with self.assertRaisesRegex(ValueError, "invalid"):
                pcg.roboforge_enrollment(work, binding)
            neutral.unlink()
            neutral.parent.rmdir()
            neutral.parent.symlink_to(legacy.parent, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "linked"):
                pcg.roboforge_enrollment(work, binding)

    def test_roboforge_agent_refuses_missing_mismatched_or_withdrawn_source_before_transport(self):
        with tempfile.TemporaryDirectory() as work:
            folder = os.path.join(work, "hosts", f"prod-gw-{TEAM_BOX}-01")
            os.makedirs(folder)
            binding = {"host": f"prod-gw-{TEAM_BOX}-01", "server_id": "12345678-1234-1234-1234-123456789abc"}
            approval = os.path.join(folder, "operator-enrollment.json")
            with mock.patch.object(pcg.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "no reviewed"):
                    pcg.run_roboforge_agent(work, {}, binding, withdraw=False)
                for replacement in ({"server_id": "another-instance"}, {"gateway_host_key": "ssh-ed25519 " + "A" * 68},
                                    {"extra_ansible_vars": "--limit all"}):
                    record = {**binding, "gateway_host_key": "ssh-ed25519 " + base64.b64encode(b"\0\0\0\x0bssh-ed25519\0\0\0\x20" + b"\xa9" * 32).decode()}
                    del record["host"]
                    with open(approval, "w") as stream:
                        json.dump({**record, **replacement}, stream)
                    with self.assertRaisesRegex(ValueError, "does not match"):
                        pcg.run_roboforge_agent(work, {}, binding, withdraw=False)
                with open(approval, "w") as stream:
                    json.dump(record, stream)
                os.makedirs(os.path.join(work, "scripts/openbao"))
                with open(os.path.join(work, "scripts/openbao/roboforge-withdrawn"), "w") as stream:
                    stream.write(binding["host"])
                with self.assertRaisesRegex(ValueError, "withdrawal is declared"):
                    pcg.run_roboforge_agent(work, {}, binding, withdraw=False)
                run.assert_not_called()

            def invoke(cmd, **kwargs):
                if cmd[0] == pcg.PLATFORM_TOFU:
                    self.assertEqual(cmd[1:], ["output", "tofu/customers"])
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS))
                self.assertEqual(cmd[0:2], ["ansible-playbook", "-i"])
                self.assertEqual(cmd[3:], ["playbooks/roboforge-agent.yml"])
                self.assertTrue(kwargs["env"]["TUNNEL_SERVICE_TOKEN_SECRET"])
                self.assertIn("StrictHostKeyChecking=yes", kwargs["env"]["ANSIBLE_SSH_ARGS"])
                self.assertIs(kwargs["stdout"], pcg.subprocess.DEVNULL)
                with open(cmd[2]) as stream:
                    hosts = json.load(stream)["all"]["hosts"]
                self.assertEqual(set(hosts), {binding["host"]})
                vars = hosts[binding["host"]]
                self.assertEqual(vars["roboforge_withdraw"], withdraw)
                self.assertEqual(vars["ansible_host"], f"{TEAM_BOX}-ssh.arcforge.space")
                self.assertEqual(vars["roboforge_server_id"], binding["server_id"])
                return types.SimpleNamespace(returncode=0)

            for withdraw in (True, False):
                if not withdraw:
                    os.unlink(os.path.join(work, "scripts/openbao/roboforge-withdrawn"))
                with mock.patch.object(pcg.subprocess, "run", side_effect=invoke) as run:
                    self.assertEqual(pcg.run_roboforge_agent(work, {}, binding, withdraw=withdraw), 0)
                    self.assertEqual(run.call_count, 2)

    def test_client_refresh_dispatch_is_main_only_and_locked(self):
        rs, work, secrets = self.fake(customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n", box=TEAM_BOX)
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        rs.roboforge_withdrawn = mock.Mock(return_value=False)
        rs.not_older = mock.Mock()
        rs.resolve = mock.Mock(wraps=rs.resolve)
        mode = pcg.CLIENT_REFRESH
        for target, source in ((REEF_BOX, SHA), (TEAM_BOX, "main")):
            with self.assertRaises(SystemExit):
                pcg.parse([mode, target, source])
        with self.patched(rs, work, secrets), \
                mock.patch.object(pcg, "roboforge_binding", return_value={}), \
                mock.patch.object(pcg, "run_roboforge_client_refresh", return_value=0) as refresh:
            self.assertEqual(pcg.main([mode, TEAM_BOX, SHA]), 0)
            refresh.assert_called_once()
            rs.roboforge_withdrawn.return_value = True
            self.assertEqual(pcg.main([mode, TEAM_BOX, SHA]), 1)
            self.assertEqual(refresh.call_count, 1)
        self.assertEqual(rs.resolve.call_args.kwargs, {"trains": False})
        rs.not_older.assert_called_once()
        self.assertEqual(rs.locks, [(f"customer-{TEAM_BOX}", False), ("openbao", False), ("gateway-role", True)] * 2)

    def test_client_refresh_binds_owner_payload_and_receipt(self):
        with tempfile.TemporaryDirectory() as work:
            binding = {"host": f"prod-gw-{TEAM_BOX}-01", "server_id": "bound-instance"}
            manifest = Path(work) / f"hosts/prod-gw-{TEAM_BOX}-01/operator-enrollment.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({"server_id": binding["server_id"], "gateway_host_key": "operator-key-fixture"}))
            target_pin = Path(work) / "target-known-hosts"
            target_pin.write_text(f"{TEAM_BOX}-ssh.arcforge.space target-key-fixture\n")
            ssh_args = pcg.ROBOFORGE_SSH_ARGS.replace(pcg.ROBOFORGE_INSTALLED_PIN, f"UserKnownHostsFile={target_pin}")
            observed_target_key = "target-key-fixture"
            owner = Path(work) / "ansible/roles/gateway-runner/files/platform-customer-gateway"
            owner.parent.mkdir(parents=True)
            owner.write_bytes(pcg.INSTALLED_SOURCE)
            worker = Path(work) / "ansible/files/roboforge-client-refresh.py"
            worker.parent.mkdir()
            shutil.copyfile(Path(ROOT) / "ansible/files/roboforge-client-refresh.py", worker)
            payload = b"fixed client fixture"
            digest = hashlib.sha256(payload).hexdigest()
            response = {"type": "file", "encoding": "base64", "content": base64.b64encode(payload).decode()}
            github = mock.Mock(return_value=response)

            def invoke(cmd, **kwargs):
                self.assertEqual(cmd[-2:], [f"arcforge@{TEAM_BOX}-ssh.arcforge.space", "sudo -n /usr/bin/python3 -I -"])
                self.assertIn("StrictHostKeyChecking=yes", cmd)
                pins = [arg.split("=", 1)[1] for arg in cmd if arg.startswith("UserKnownHostsFile=")]
                self.assertEqual(len(pins), 1)
                self.assertEqual(pins, [str(target_pin)])
                self.assertEqual(Path(pins[0]).read_text(), f"{TEAM_BOX}-ssh.arcforge.space target-key-fixture\n")
                if observed_target_key != "target-key-fixture":
                    # Model SSH refusal before it sends the worker program.
                    return types.SimpleNamespace(returncode=255)
                self.assertEqual(kwargs["pass_fds"], (3, 4, 5))
                self.assertTrue(kwargs["input"].endswith(b"report('bound-instance', b'fixed client fixture')\n"))
                kwargs["stdout"].write(f"updated {digest}\n".encode())
                return types.SimpleNamespace(returncode=0)

            def run():
                return pcg.run_roboforge_client_refresh(
                    work, {}, binding, SHA, "arcforgelabs/platform", "fixture", github, (3, 4, 5)
                )

            with mock.patch.object(pcg, "CLIENT_FIX_DIGEST", digest), \
                    mock.patch.object(pcg, "ROBOFORGE_SSH_ARGS", ssh_args), \
                    mock.patch.object(pcg, "roboforge_provider_id", return_value=binding["server_id"]), \
                    mock.patch.object(pcg, "valid_roboforge_host_key", return_value=True), \
                    mock.patch.object(pcg, "pinned_roboforge_env", return_value={}), \
                    mock.patch.object(pcg.subprocess, "run", side_effect=invoke) as ssh, \
                    contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(run(), 0)
                self.assertEqual(json.loads(stdout.getvalue()),
                                 {"box": TEAM_BOX, "source": SHA, "client_source": pcg.CLIENT_FIX_SHA,
                                  "sha256": digest, "status": "updated"})
                self.assertTrue(github.call_args.args[1].endswith("?ref=" + pcg.CLIENT_FIX_SHA))
                observed_target_key = "operator-key-fixture"
                with self.assertRaisesRegex(ValueError, "refused or unverified"):
                    run()
                self.assertEqual(Path(target_pin).read_text(), f"{TEAM_BOX}-ssh.arcforge.space target-key-fixture\n")
                response["content"] = base64.b64encode(b"unexpected bytes").decode()
                with self.assertRaisesRegex(ValueError, "pinned #1950"):
                    run()
                owner.write_bytes(b"different installed owner")
                with self.assertRaisesRegex(ValueError, "owner differs"):
                    run()
                self.assertEqual(ssh.call_count, 2)

    def test_client_refresh_replaces_only_expected_file_and_preserves_custody(self):
        worker = load("client_refresh", os.path.join(ROOT, "ansible/files/roboforge-client-refresh.py"))
        old, new = b"pre-fix fixture", b"fixed fixture"
        real_lstat = Path.lstat

        def pretend_root(path):
            st = real_lstat(path)
            return types.SimpleNamespace(st_mode=st.st_mode, st_uid=0, st_gid=0, st_size=st.st_size)

        with tempfile.TemporaryDirectory() as work:
            dest = Path(work) / "libexec"
            dest.mkdir(mode=0o755)
            client = dest / "roboforge-operator-client.py"
            state = Path(work) / "enrollment"
            state.mkdir(mode=0o700)
            (state / "enrolled").touch(mode=0o600)
            (state / "lock").touch(mode=0o600)
            neighbor = dest / "unrelated"
            neighbor.write_bytes(b"leave this alone")
            client.write_bytes(old)
            client.chmod(0o644)
            with mock.patch.object(worker, "CLIENT", client), mock.patch.object(worker, "ENROLLMENT", state), \
                    mock.patch.object(worker, "OLD_SHA256", hashlib.sha256(old).hexdigest()), \
                    mock.patch.object(worker, "NEW_SHA256", hashlib.sha256(new).hexdigest()), \
                    mock.patch.object(worker.os, "geteuid", return_value=0), mock.patch.object(worker.os, "fchown"), \
                    mock.patch.object(Path, "lstat", pretend_root), \
                    mock.patch.object(worker.subprocess, "check_output") as host:
                # /tmp is writable on the fixture host; bypass its ancestor check only.
                trusted = worker.trusted_dir
                with mock.patch.object(worker, "trusted_dir", side_effect=lambda p: trusted(p) if Path(work) in p.parents else None):
                    def run(instance="bound", payload=new, actual="bound"):
                        host.side_effect = [f"prod-gw-{TEAM_BOX}-01\n".encode(), actual.encode()]
                        return worker.refresh(instance, payload)

                    for kwargs in ({"actual": "other"}, {"payload": b"untrusted"}):
                        with self.assertRaises(ValueError):
                            run(**kwargs)
                    for marker in ("withdrawn", "pending", "reconcile-issuer"):
                        (state / marker).touch()
                        with self.assertRaisesRegex(ValueError, "settled"):
                            run()
                        (state / marker).unlink()
                    with (state / "lock").open() as guard:
                        fcntl.flock(guard, fcntl.LOCK_EX)
                        with self.assertRaises(BlockingIOError):
                            run()
                    self.assertEqual(client.read_bytes(), old)
                    self.assertEqual(run(), "updated")
                    self.assertEqual(client.read_bytes(), new)
                    self.assertEqual(client.stat().st_mode & 0o777, 0o644)
                    inode = client.stat().st_ino
                    self.assertEqual(run(), "already-current")
                    self.assertEqual(client.stat().st_ino, inode)
                    client.write_bytes(b"newer or drifted")
                    with self.assertRaisesRegex(ValueError, "installed version"):
                        run()
                    client.unlink()
                    with self.assertRaises(FileNotFoundError):
                        run()
                    client.symlink_to(neighbor)
                    with self.assertRaisesRegex(ValueError, "unsafe file"):
                        run()
                    self.assertEqual(neighbor.read_bytes(), b"leave this alone")
                    self.assertEqual(set(dest.iterdir()), {client, neighbor})
                    self.assertEqual({p.name for p in state.iterdir()}, {"lock", "enrolled"})

    def test_install_refuses_after_withdrawal_without_opening_source_or_transport(self):
        rs, work, secrets = self.fake(backup=None)
        rs.roboforge_withdrawn = lambda: True
        rs.resolve = mock.Mock(side_effect=AssertionError("must not resolve stale source"))
        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
            self.assertEqual(pcg.main(["roboforge-install", TEAM_BOX, SHA]), 1)
        rs.resolve.assert_not_called()
        run.assert_not_called()

    def test_health_ignores_broken_config_and_never_runs_role_or_reads_box_secrets(self):
        for state in (dict(LoadState="loaded", ActiveState="active", SubState="running", Result="success"),
                      dict(LoadState="loaded", ActiveState="inactive", SubState="dead", Result="success"),
                      dict(LoadState="loaded", ActiveState="failed", SubState="failed", Result="exit-code")):
            rs, work, secrets = self.fake(backup=None)
            unpack = rs.unpack
            def prepare(stream, dest, tops):
                unpack(stream, dest, tops)
                path = os.path.join(dest, "ansible/roles/gateway-runner/files/platform-customer-gateway")
                os.makedirs(os.path.dirname(path))
                shutil.copy(pcg.__file__, path)
                # Deliberately invalid runtime config: the health path never reads it.
                with open(os.path.join(dest, "openclaw.json"), "w") as f:
                    f.write("{ broken config")
            rs.unpack = prepare
            calls = []
            def run(cmd, **kw):
                calls.append(cmd)
                if cmd == [pcg.PLATFORM_TOFU, "c0test-health-inputs"]:
                    self.assertEqual(kw["stderr"], subprocess.DEVNULL)
                    self.assertNotIn("TUNNEL_SERVICE_TOKEN_SECRET", kw["env"])
                    return subprocess.CompletedProcess(cmd, 0, json.dumps({
                        "account": "c0test", "ssh_hostname": "c0test-ssh.arcforge.space",
                        "build_service_token": OUTPUTS["build_service_token"],
                    }).encode())
                self.assertEqual(cmd[-2:], ["arcforge@c0test-ssh.arcforge.space", "sudo -n /usr/bin/python3 -I -"])
                self.assertIn("StrictHostKeyChecking=yes", cmd)
                self.assertIn("UpdateHostKeys=no", cmd)
                self.assertIn(pcg.PROXY, cmd)
                self.assertEqual(kw["env"]["TUNNEL_SERVICE_TOKEN_SECRET"], "svc-secret-1")
                self.assertNotIn("svc-secret-1", " ".join(cmd))
                self.assertEqual(kw["timeout"], 45)
                kw["stdout"].write(json.dumps(state).encode())
                return types.SimpleNamespace(returncode=0)
            output = io.StringIO()
            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run), \
                    contextlib.redirect_stdout(output):
                self.assertEqual(pcg.main(["health", "c0test", SHA]), 0)
            self.assertEqual(len(calls), 2)
            receipt = json.loads(output.getvalue())
            self.assertEqual(receipt["state"], state)
            self.assertEqual(receipt["source"], SHA)
            self.assertRegex(receipt["observed_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")
            self.assertEqual(rs.locks, [("customer-c0test", True), ("gateway-role", True)])
            self.assertEqual(getattr(self, "custody_calls", []), [])
            self.assertEqual(os.listdir(os.path.join(work, "c0test")), [])

    def test_health_inputs_read_only_the_fixed_shared_state_outputs(self):
        shell = Path(FILES, "platform-tofu").read_text()
        owner = shell.split("c0test_health_inputs() {", 1)[1].split("\n}\n", 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "tofu/customers").mkdir(parents=True)
            (work / "scratch").mkdir()
            fixture = """
set -eu
workspace=""
tmp="$PWD/scratch"
root_tree() { :; }
lock() { [ "$*" = customers ]; }
load_env() { [ "$*" = "plan customers" ]; }
tofu() {
    case "$*" in
        "init -input=false -lockfile=readonly -no-color") ;;
        "output -json gateways")
            echo '{"c0test":{"account":"c0test","ssh_hostname":"c0test-ssh.arcforge.space","extra":"do not include"},"another":{"extra":"ignore"}}' ;;
        "output -json build_service_token")
            echo '{"client_id":"synthetic-id","client_secret":"synthetic-secret","extra":"do not include"}' ;;
        *) exit 42 ;;
    esac
}
"""
            run = subprocess.run(["/usr/bin/bash", "-c", fixture + "c0test_health_inputs() {" + owner + "\n}\nc0test_health_inputs"],
                                 cwd=work, capture_output=True, text=True, timeout=10, check=True)
        self.assertEqual(json.loads(run.stdout), {
            "account": "c0test", "ssh_hostname": "c0test-ssh.arcforge.space",
            "build_service_token": {"value": {"client_id": "synthetic-id", "client_secret": "synthetic-secret"}},
        })

    def test_health_worker_observes_systemd_not_openclaw_and_filters_diagnostics(self):
        import pwd
        for code, stdout, expected in (
                (0, b"LoadState=loaded\nActiveState=inactive\nSubState=dead\nResult=success\n", "inactive"),
                (0, b"LoadState=loaded\nActiveState=failed\nSubState=failed\nResult=exit-code\n", "failed"),
                (1, b"SYNTHETIC-SECRET", "unavailable"),
                (0, b"LoadState=SYNTHETIC-SECRET\n", "unavailable")):
            def run(cmd, **kw):
                self.assertEqual(cmd[-4:], ["show", "openclaw-gateway.service", "--property=LoadState,ActiveState,SubState,Result", "--no-pager"])
                self.assertIn("--user", cmd)
                self.assertEqual(kw["stderr"], subprocess.DEVNULL)
                self.assertEqual(kw["stdin"], subprocess.DEVNULL)
                return types.SimpleNamespace(returncode=code, stdout=stdout)
            output = io.StringIO()
            with mock.patch.object(pwd, "getpwnam", return_value=types.SimpleNamespace(pw_uid=1001)), \
                    mock.patch.object(subprocess, "run", side_effect=run), contextlib.redirect_stdout(output):
                try:
                    exec(compile(pcg.HEALTH_ONLY, "health-worker", "exec"), {})
                except SystemExit as stopped:
                    self.assertEqual(stopped.code, 1)
            self.assertIn(expected, output.getvalue())
            self.assertNotIn("SYNTHETIC-SECRET", output.getvalue())

    def test_audit_counts_kernel_truncated_codex_process_name(self):
        ns = {"__name__": "audit_test"}
        exec(pcg.BUBBLEWRAP_AUDIT, ns)
        result = ns["classify"](['apparmor="DENIED" comm="codex-linux-san" capname="net_admin"'])
        self.assertEqual(result, {"matching_denials": 1, "net_admin": 1, "userns_create": 0})

    def test_audit_reports_only_fixed_probe_categories_and_journal_counts(self):
        # Real pipe reader, harmless subprocess fixtures; no live Codex or journal.
        cases = [
            (0, b"SYNTHETIC-SECRET", "ok"),
            (1, b"bwrap: RTM_NEWADDR failed: Operation not permitted SYNTHETIC-SECRET", "loopback_setup_denied"),
            (1, b"bwrap: Creating new namespace failed: Operation not permitted", "namespace_setup_denied"),
            (2, b"error: unexpected argument '--permission-profile' found", "cli_usage"),
            (1, b"failed to resolve current directory: SYNTHETIC-SECRET", "directory_error"),
            (1, b"Error: Failed to determine current directory. SYNTHETIC-SECRET", "directory_error"),
            (1, b"failed to resolve config cwd: SYNTHETIC-SECRET", "directory_error"),
            (1, b"failed to load bootstrap configuration: SYNTHETIC-SECRET", "configuration_error"),
            (1, b"failed to canonicalize CODEX_HOME: SYNTHETIC-SECRET", "configuration_error"),
            (1, b"Missing optional dependency SYNTHETIC-SECRET", "launcher_error"),
            (127, b"bash: codex: command not found SYNTHETIC-SECRET", "launcher_error"),
            (1, b"error building bubblewrap command: SYNTHETIC-SECRET", "sandbox_start_error"),
            (1, b"failed to fork sandboxed command: SYNTHETIC-SECRET", "sandbox_start_error"),
            (1, b"Failed to execvp SYNTHETIC-SECRET", "sandbox_start_error"),
            (1, b"Permission denied SYNTHETIC-SECRET", "other_failure"),
            (1, b"Operation not permitted SYNTHETIC-SECRET", "other_failure"),
            (1, b"SYNTHETIC-SECRET unknown error", "other_failure"),
            (1, b"", "other_failure"),
        ]
        real_popen = subprocess.Popen
        for code, text, status in cases:
            with self.subTest(status=status, text=text):
                ns = {"__name__": "audit_test"}
                exec(pcg.BUBBLEWRAP_AUDIT, ns)
                calls, output = [], io.StringIO()
                def launch(argv, **kwargs):
                    calls.append("probe")
                    self.assertEqual(argv, ["/usr/bin/sudo", "-n", "-u", "openclaw", "-H", "bash", "-lc",
                                           'cd -- "$HOME" && exec codex sandbox --permission-profile :read-only -- /usr/bin/true'])
                    return real_popen([os.sys.executable, "-c", f"import os;os.write(2,{text!r});os._exit({code})"], **kwargs)
                def journal(argv, **kwargs):
                    calls.append("journal")
                    self.assertEqual(argv, ["/usr/bin/journalctl", "-q", "-k", "-b", "--since=-2min",
                                            "-n", "128", "--no-pager", "-o", "cat"])
                    return subprocess.CompletedProcess(argv, 0, stdout=b'apparmor="DENIED" comm="bwrap" operation="userns_create" SYNTHETIC-SECRET\n')
                with mock.patch.object(ns["socket"], "gethostname", return_value=f"prod-gw-{TEAM_BOX}-01"), \
                        mock.patch.object(ns["subprocess"], "Popen", side_effect=launch), \
                        mock.patch.object(ns["subprocess"], "run", side_effect=journal), \
                        mock.patch.object(ns["sys"], "argv", ["audit"]), contextlib.redirect_stdout(output):
                    self.assertEqual(ns["main"](), 0)
                self.assertEqual(calls, ["probe", "journal"])
                self.assertEqual(json.loads(output.getvalue()), {"probe_exit": code, "probe_status": status,
                    "visible_lines": 1, "matching_denials": 1, "net_admin": 0, "userns_create": 1})
                self.assertNotIn("SYNTHETIC-SECRET", output.getvalue())

    def test_audit_probe_starts_from_user_home_when_inherited_cwd_is_deleted(self):
        # Real shell and pipe reader; stand in only for sudo/account custody and Codex.
        # A synthetic executable exercises getcwd without credentials or a model call.
        with tempfile.TemporaryDirectory() as root:
            home = Path(root, "home")
            home.mkdir()
            binary = home / "codex"
            binary.write_text("#!/usr/bin/python3\nimport os,sys\n"
                              "try: here=os.getcwd()\n"
                              "except FileNotFoundError: sys.exit(1)\n"
                              "sys.exit(0 if here == os.environ['HOME'] else 9)\n")
            binary.chmod(0o700)
            real_popen = subprocess.Popen
            for corrected in (False, True):
                with self.subTest(corrected=corrected):
                    ns = {"__name__": "audit_test"}
                    exec(pcg.BUBBLEWRAP_AUDIT, ns)
                    dead = home / "deleted"
                    dead.mkdir()
                    def launch(argv, **kwargs):
                        command = argv[-1] if corrected else "exec codex sandbox --permission-profile :read-only -- /usr/bin/true"
                        return real_popen(["/bin/bash", "--noprofile", "--norc", "-c", command],
                                          cwd=dead, preexec_fn=lambda: os.rmdir(dead),
                                          env={"HOME": str(home), "PATH": str(home) + ":/usr/bin:/bin"}, **kwargs)
                    with mock.patch.object(ns["subprocess"], "Popen", side_effect=launch):
                        self.assertEqual(ns["probe"](), (0, "ok") if corrected else (1, "other_failure"))

    def test_audit_caps_stderr_and_reaps_timed_out_or_loud_probe(self):
        real_popen, real_killpg = subprocess.Popen, os.killpg
        for failure, script in (("output_limit", "import os;os.write(2,b'x'*20000)"),
                                ("timeout", "import signal;signal.pause()")):
            with self.subTest(failure=failure):
                ns = {"__name__": "audit_test"}
                exec(pcg.BUBBLEWRAP_AUDIT, ns)
                if failure == "timeout":
                    ns["PROBE_TIMEOUT"] = 0
                processes = []
                def launch(argv, **kwargs):
                    process = real_popen([os.sys.executable, "-c", script], **kwargs)
                    processes.append(process)
                    return process
                with mock.patch.object(ns["subprocess"], "Popen", side_effect=launch), \
                        mock.patch.object(ns["os"], "killpg", wraps=real_killpg) as kill:
                    self.assertEqual(ns["probe"](), (failure, failure))
                kill.assert_called_once_with(processes[0].pid, ns["signal"].SIGKILL)
                self.assertIsNotNone(processes[0].returncode)
                self.assertTrue(processes[0].stderr.closed)
        ns = {"__name__": "audit_test"}
        exec(pcg.BUBBLEWRAP_AUDIT, ns)
        with mock.patch.object(ns["subprocess"], "Popen", side_effect=OSError("SYNTHETIC-SECRET")):
            self.assertEqual(ns["probe"](), ("unavailable", "unavailable"))


    def test_profile_controller_binds_installed_worker_and_pinned_transport(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            library = root / f"libexec/platform-runner/{TEAM_BOX}-bwrap-profile-worker.py"
            library.parent.mkdir(parents=True)
            worker = b"def main(expected_server_id): return 0\n"
            library.write_bytes(worker)
            library.chmod(0o644)
            relative = root / "ansible/roles/gateway-runner/files"
            relative.mkdir(parents=True)
            (relative / "platform-customer-gateway").write_bytes(pcg.INSTALLED_SOURCE)
            reviewed = relative / "fixed-bwrap-profile-worker.py"
            reviewed.write_bytes(worker)
            receipt = {"status": "ok", "profile_sha256": "11d39094f044f0cda0febb3ad517b830301da6b2ce929664af09ee9e4dd264f9",
                       "prestate": "absent/unprofiled", "created": True, "probe_status": "ok", "stage": "complete"}
            real_lstat = os.lstat
            def root_metadata(path):
                st = real_lstat(path)
                return types.SimpleNamespace(st_mode=st.st_mode, st_uid=0, st_gid=0)
            def run(argv, env, **kwargs):
                self.assertIn("StrictHostKeyChecking=yes", argv)
                self.assertIn("IdentityAgent=none", argv)
                self.assertIn("ControlMaster=no", argv)
                self.assertEqual(argv[-2:], [f"arcforge@{TEAM_BOX}-ssh.arcforge.space", "sudo -n /usr/bin/python3 -I -"])
                self.assertNotIn("SYNTHETIC-SECRET", " ".join(argv))
                self.assertEqual(kwargs["pass_fds"], (41, 42))
                self.assertEqual(env, {"PRIVATE": "SYNTHETIC-SECRET"})
                program = kwargs["input_data"].decode()
                self.assertNotIn('if __name__ == "__main__":', program)
                compile(program, "fixed-profile-worker", "exec")
                self.assertIn('cd -- "$HOME" && exec codex sandbox --permission-profile :read-only -- /usr/bin/true', program)
                self.assertEqual(kwargs["limit"], 4096)
                return 0, json.dumps(receipt).encode()
            with mock.patch.object(pcg, "TOOLS", str(root)), mock.patch.object(pcg.os, "lstat", side_effect=root_metadata), \
                    mock.patch.object(pcg, "roboforge_binding", return_value={"server_id": "fixed-instance"}), \
                    mock.patch.object(pcg, "compare_roboforge_provider", return_value="fixed-instance"), \
                    mock.patch.object(pcg, "pinned_roboforge_env", return_value={"PRIVATE": "SYNTHETIC-SECRET"}), \
                    mock.patch.object(pcg, "bounded_exchange", side_effect=run) as remote, \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(pcg.run_bwrap_profile(str(root), {}, SHA, (41, 42)), 0)
                self.assertNotIn("SYNTHETIC-SECRET", output.getvalue())
                reviewed.write_bytes(b"different worker")
                with self.assertRaisesRegex(ValueError, "worker differs"):
                    pcg.run_bwrap_profile(str(root), {}, SHA, (41, 42))
                self.assertEqual(remote.call_count, 1)

    def test_profile_exchange_caps_stream_and_reaps_on_overflow_or_timeout(self):
        import sys
        real_popen = subprocess.Popen
        processes = []
        def launch(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            processes.append(process)
            return process
        with mock.patch.object(pcg.subprocess, "Popen", side_effect=launch):
            argv = [sys.executable, "-I", "-c", "import sys; assert sys.stdin.buffer.read()==b'fixed'; sys.stderr.write('SECRET'); print('ok'); sys.exit(1)"]
            self.assertEqual(pcg.bounded_exchange(argv, {}, input_data=b"fixed", limit=4096), (1, b"ok\n"))
            for body in ("import os; os.write(1,b'x'*65536)", "import time; time.sleep(10)"):
                with self.assertRaises(ValueError):
                    pcg.bounded_exchange([sys.executable, "-I", "-c", body], {}, timeout=0.2, limit=4096, input_data=b"fixed")
                self.assertIsNotNone(processes[-1].returncode)
                self.assertTrue(processes[-1].stdout.closed)
            with self.assertRaisesRegex(ValueError, "input exceeds bound"):
                pcg.bounded_exchange(argv, {}, input_data=b"x" * 131073)
        self.assertEqual(len(processes), 3)

    def test_profile_receipt_never_exports_arbitrary_target_text(self):
        good = {"status": "ok", "profile_sha256": "11d39094f044f0cda0febb3ad517b830301da6b2ce929664af09ee9e4dd264f9",
                "prestate": "absent/unprofiled", "created": True, "probe_status": "ok", "stage": "complete"}
        pcg.valid_bwrap_profile_receipt(good)
        policy_stages = (
            "metadata", "limit", "duplicate_name", "stock_conflict", "stock_hash",
            "attachment", "listing", "partial_stock", "source_scan", "source_closure",
            "source_names", "source_names_command", "source_names_decode",
            "source_names_count", "source_names_empty", "source_names_multiple",
            "source_names_stock_inventory", "source_names_mismatch", "source_hash", "source_missing",
            "complete_inventory", "complete_member", "complete_hash", "complete_preprocess",
            "complete_structure", "complete_equivalence", "complete_binding",
            "complete_structure_decode",
            "complete_structure_directive",
            "complete_structure_charset",
            "complete_structure_escape",
            "complete_structure_quote",
            "complete_structure_tokens",
            "complete_structure_pattern",
            "complete_structure_header",
            "complete_structure_name",
            "complete_structure_attachment",
            "complete_structure_body_abi",
            "complete_structure_body_construct",
            "complete_structure_body_terminator",
            "complete_structure_body_brace",
            "complete_structure_duplicate",
            "complete_structure_limit",
            "complete_structure_end",
            "closure_limit",
            "closure_custody",
            "closure_directory",
            "closure_read",
            "closure_decode",
            "closure_alias",
            "closure_syntax",
            "closure_path",
            "closure_optional_custody")
        for suffix in policy_stages:
            pcg.valid_bwrap_profile_receipt(dict(good, status="refused", created=False,
                                             probe_status="not_run", prestate="unknown",
                                             stage="loaded_policy_" + suffix))
        refused = dict(good, status="refused", created=False, probe_status="not_run", prestate="unknown")
        # No prefix/wildcard acceptance: suffixes cannot carry target details.
        for stage in ("loaded_policy_PRIVATE-PATH", "loaded_policy_complete_structure_PRIVATE",
                      "loaded_policy_complete_structure_header/private/path",
                      "loaded_policy_complete_structure_header:17",
                      "loaded_policy_complete_structure_header_" + "a" * 64,
                      "loaded_policy_complete_structure_header\nPRIVATE"):
            with self.subTest(stage=stage), self.assertRaises(ValueError):
                pcg.valid_bwrap_profile_receipt(dict(refused, stage=stage))
        for key, value in (("status", "SYNTHETIC-SECRET"), ("prestate", "/private/path"),
                           ("created", 1), ("profile_sha256", "a" * 64), ("probe_status", "stderr"), ("stage", "/secret/path")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "invalid fixed profile receipt"):
                pcg.valid_bwrap_profile_receipt({**good, key: value})
        for bad in (None, [], {**good, "stderr": "secret"}, {**good, "probe_status": "failed"}):
            with self.assertRaises(ValueError):
                pcg.valid_bwrap_profile_receipt(bad)

    def test_package_job_only_uses_the_pinned_box_and_exclusive_box_lock(self):
        for mode, marker, payload in (("bubblewrap-only", "already installed", pcg.BUBBLEWRAP_ONLY),
                                      ("bubblewrap-audit", "matching_denials", pcg.BUBBLEWRAP_AUDIT)):
            with self.subTest(mode=mode):
                self.check_pinned_worker(mode, marker, payload)

    def check_pinned_worker(self, mode, marker, payload):
        for matches in (False, True):
            rs, work, secrets = self.fake(customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n")
            unpack = rs.unpack
            reviewed_source = os.path.join(work, "reviewed-owner")
            with open(pcg.__file__) as source, open(reviewed_source, "w") as reviewed:
                text = source.read()
                reviewed.write(text if matches else text.replace(marker, "different worker"))
            # An in-flight process still holds its old literal after the shelf moves.
            current = os.path.join(work, "current-owner")
            os.symlink(reviewed_source, current)

            def prepare(stream, dest, tops):
                unpack(stream, dest, tops)
                os.rename(os.path.join(dest, "customers/c0test.yaml"), os.path.join(dest, f"customers/{TEAM_BOX}.yaml"))
                path = os.path.join(dest, "ansible/roles/gateway-runner/files/platform-customer-gateway")
                os.makedirs(os.path.dirname(path))
                shutil.copy(reviewed_source, path)

            def run(cmd, **kw):
                self.assertEqual(rs.locks, [(f"customer-{TEAM_BOX}", False), ("gateway-role", True)])
                self.assertEqual(cmd[-2:], [f"arcforge@{TEAM_BOX}-ssh.arcforge.space", "sudo -n /usr/bin/python3 -I -"])
                self.assertIn("StrictHostKeyChecking=yes", cmd)
                self.assertNotIn("svc-secret-1", " ".join(cmd))
                self.assertEqual(kw["env"]["TUNNEL_SERVICE_TOKEN_SECRET"], "svc-secret-1")
                self.assertEqual(kw["input"], payload)
                return types.SimpleNamespace(returncode=13)

            rs.unpack = prepare
            outputs = {**OUTPUTS, "gateways": {"value": {TEAM_BOX: {"account": TEAM_BOX}}}}
            with self.patched(rs, work, secrets), mock.patch.object(pcg, "__file__", current), \
                    mock.patch.object(pcg, "customer_outputs", return_value=outputs), \
                    mock.patch.object(pcg.subprocess, "run", side_effect=run) as ssh:
                self.assertEqual(pcg.main([mode, TEAM_BOX, SHA]), 13 if matches else 1)
                self.assertEqual(ssh.call_count, int(matches))

    def test_package_worker_commits_only_a_clean_single_install_under_lock(self):
        for case in ("install", "installed", "dirty", "untrusted", "mixed", "broken", "extra"):
            with self.subTest(case=case):
                events = []

                @contextlib.contextmanager
                def lock():
                    events.append("lock")
                    yield
                    events.append("unlock")

                pkg = types.SimpleNamespace(is_installed=case == "installed", marked_install=True, mark_install=mock.Mock(),
                    candidate=types.SimpleNamespace(origins=[types.SimpleNamespace(trusted=case != "untrusted", origin="Ubuntu")]))
                if case == "mixed":
                    pkg.candidate.origins.append(types.SimpleNamespace(trusted=True, origin="Other"))
                cache = mock.MagicMock(broken_count=int(case == "broken"))
                cache.__getitem__.side_effect = {"bubblewrap": pkg}.__getitem__
                cache.get_changes.return_value = [pkg, object()] if case == "extra" else [pkg]
                cache.commit.side_effect = lambda **kw: events.append(("commit", kw["allow_unauthenticated"])) or True
                modules = {"apt": types.SimpleNamespace(Cache=lambda **kw: cache), "apt_pkg": types.SimpleNamespace(SystemLock=lock),
                           "subprocess": types.SimpleNamespace(STDOUT=object(),
                               check_output=lambda *a, **kw: b"pending" if case == "dirty" else b"",
                               run=lambda cmd, **kw: events.append(cmd[-2:]))}
                with mock.patch.dict(pcg.sys.modules, modules), mock.patch.dict(pcg.os.environ):
                    if case in ("install", "installed"):
                        exec(pcg.BUBBLEWRAP_ONLY, {})
                        expected = [("commit", False)] if case == "install" else []
                        self.assertEqual(events, ["lock", *expected, ["/usr/bin/bwrap", "--version"], "unlock"])
                    else:
                        with self.assertRaisesRegex(SystemExit, "stopped before install"):
                            exec(pcg.BUBBLEWRAP_ONLY, {})
                        cache.commit.assert_not_called()

    def octopool_source(self, marker=b"octopool-only\n"):
        rs, work, secrets = self.fake(customer_file=f"id: {TEAM_BOX}\nlogin: arcforge\nsupport_email: support@arcforge.example\nagent_name: Test\n", box=TEAM_BOX)
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        unpack = rs.unpack

        def prepare(stream, dest, tops):
            unpack(stream, dest, tops)
            if marker is not None:
                path = Path(dest) / f"hosts/prod-gw-{TEAM_BOX}-01/octopool-only"
                path.parent.mkdir(parents=True)
                path.write_bytes(marker)

        rs.unpack = prepare
        return rs, work, secrets

    def test_octopool_selection_runs_only_the_fixed_play_and_propagates_its_status(self):
        box = dict(account=TEAM_BOX, host=f"prod-gw-{TEAM_BOX}-01", ssh_hostname=f"{TEAM_BOX}-ssh.arcforge.space",
                   server_id="12345678-1234-1234-1234-123456789abc", linode_id=None)
        for mode, flags, status in [("check", ["--check", "--diff"], 2), ("apply", [], 4)]:
            rs, work, secrets = self.octopool_source()

            def run(cmd, **kw):
                if cmd == [pcg.PLATFORM_TOFU, "roboforge-binding-input"]:
                    return subprocess.CompletedProcess(cmd, 0, json.dumps({TEAM_BOX: box}))
                if cmd == [pcg.PLATFORM_TOFU, "roboforge-build-transport"]:
                    return subprocess.CompletedProcess(cmd, 0, json.dumps(OUTPUTS["build_service_token"]["value"]))
                self.assertEqual(cmd[:2], ["ansible-playbook", "-i"])
                self.assertEqual(cmd[3:], ["playbooks/pinned-octopool.yml", *flags])
                hosts = json.loads(Path(cmd[2]).read_text())["all"]["hosts"]
                self.assertEqual(hosts, {box["host"]: {"ansible_host": box["ssh_hostname"], "ansible_user": "arcforge",
                                 "ansible_ssh_private_key_file": "/root/.ssh/customers-deploy", "roboforge_server_id": box["server_id"]}})
                self.assertIn("StrictHostKeyChecking=yes", kw["env"]["ANSIBLE_SSH_ARGS"])
                self.assertIn("cloudflared access ssh", kw["env"]["ANSIBLE_SSH_ARGS"])
                self.assertEqual(kw["env"]["TUNNEL_SERVICE_TOKEN_SECRET"], "svc-secret-1")
                return subprocess.CompletedProcess(cmd, status)

            with self.subTest(mode=mode), self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
                self.assertEqual(pcg.main([mode, TEAM_BOX, SHA]), status)
                self.assertEqual(rs.locks, [(f"customer-{TEAM_BOX}", mode == "check"), ("gateway-role", True)])
                self.assertFalse(getattr(self, "custody_calls", []))

    def test_octopool_worker_keeps_only_its_job_locks_after_wrapper_exit(self):
        for mode in ("check", "apply"):
            rs, work, secrets = self.octopool_source()
            gate = Path(work) / "finish"

            def hold(name, shared=False):
                fd = os.open(Path(work) / name, os.O_RDWR | os.O_CREAT, 0o600)
                fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
                return fd

            def start_then_exit(cmd, **kwargs):
                assert cmd[0] == "ansible-playbook"
                # A local worker stands in for Ansible. Only the parent test can open the gate.
                with subprocess.Popen(["/usr/bin/flock", "--no-fork", "-w", "10", gate, "/bin/true"], **kwargs):
                    os._exit(0)

            def wrapper():
                rs.host_lock = hold
                os.set_inheritable(hold("unrelated"), True)
                with self.patched(rs, work, secrets), mock.patch.object(pcg, "roboforge_binding", return_value={"server_id": "test"}), \
                        mock.patch.object(pcg, "pinned_roboforge_env", return_value={}), \
                        mock.patch.object(pcg.subprocess, "run", side_effect=start_then_exit):
                    pcg.main([mode, TEAM_BOX, SHA])
                raise AssertionError("worker did not start")

            with self.subTest(mode=mode), gate.open("w") as latch:
                fcntl.flock(latch, fcntl.LOCK_EX)
                owner = multiprocessing.get_context("fork").Process(target=wrapper)
                owner.start()
                owner.join(5)
                self.assertEqual(owner.exitcode, 0)
                with (Path(work) / "unrelated").open() as unrelated:
                    fcntl.flock(unrelated, fcntl.LOCK_EX | fcntl.LOCK_NB)
                for name in (f"customer-{TEAM_BOX}", rs.ROLE_LOCK):
                    with (Path(work) / name).open() as probe:
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        if mode == "apply" and name == f"customer-{TEAM_BOX}":
                            with self.assertRaises(BlockingIOError):
                                fcntl.flock(probe, fcntl.LOCK_SH | fcntl.LOCK_NB)
                        else:
                            fcntl.flock(probe, fcntl.LOCK_SH | fcntl.LOCK_NB)
            # Dropping the gate lets the worker exit and releases both locks.
            for name in (f"customer-{TEAM_BOX}", rs.ROLE_LOCK):
                subprocess.run(["/usr/bin/flock", "-w", "5", Path(work) / name, "/bin/true"], check=True)

    def test_invalid_octopool_selection_never_falls_through_to_the_full_route(self):
        for ref, mode, marker in [("main", "apply", b"octopool-only\n"), (SHA, "check", b"octopool-only\nx")]:
            rs, work, secrets = self.octopool_source(marker)
            with self.subTest(ref=ref, mode=mode, marker=marker), self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
                self.assertEqual(pcg.main([mode, TEAM_BOX, ref]), 1)
                run.assert_not_called()

    def test_unselected_roboforge_keeps_the_full_check_and_apply(self):
        for mode in ("check", "apply"):
            rs, work, secrets = self.octopool_source(None)
            outputs = {**OUTPUTS, "host_secrets": {"value": {TEAM_BOX: {"tunnel_token": "tun-1"}}}}
            with self.subTest(mode=mode), self.patched(rs, work, secrets), mock.patch.object(pcg, "customer_outputs", return_value=outputs), \
                    mock.patch.object(pcg, "keycloak_box_users", return_value={}), mock.patch.object(pcg, "keycloak_support_expiry", return_value=""), \
                    mock.patch.object(pcg.subprocess, "run", return_value=types.SimpleNamespace(returncode=0)) as run:
                self.assertEqual(pcg.main([mode, TEAM_BOX, SHA]), 0)
                cmd = run.call_args.args[0]
                self.assertEqual(cmd[:3], ["ansible-playbook", "playbooks/openclaw-gateway.yml", "--extra-vars"])
                self.assertEqual(cmd[6:], ["--check", "--diff"] if mode == "check" else [])
                self.assertEqual(self.custody_calls[-1], (TEAM_BOX, mode == "apply"))

    def test_root_only(self):
        with mock.patch.object(pcg.os, "geteuid", return_value=1000), \
                mock.patch.object(pcg.subprocess, "run") as run:
            with self.assertRaises(SystemExit):
                pcg.main(["apply", "c0test", SHA])
        run.assert_not_called()

    def test_refused_off_main_or_for_a_customer_without_a_file(self):
        for argv, on_main in ((["apply", "c0test", SHA], "behind"), (["apply", "cxthr0", SHA], "identical")):
            rs, work, secrets = self.fake(on_main)
            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
                self.assertEqual(pcg.main(argv), 1, argv)
            run.assert_not_called()

    def test_refused_for_a_code_and_data_pair_the_code_does_not_support(self):
        # docs/code-data-contract.md: the code commit's forms.py decides.
        for customer_file, forms in (("form: 9\nid: c0test\nlogin: email_code\n", True),
                                     ("id: c0test\nlogin: email_code\n", False)):
            rs, work, secrets = self.fake(customer_file=customer_file, forms=forms)
            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run") as run:
                self.assertEqual(pcg.main(["apply", "c0test", SHA]), 1, customer_file)
            run.assert_not_called()
        for customer_file in ("id: c0test\nlogin: email_code\nsupport_email: support@arcforge.example\nagent_name: Test\nstaff:\n  emails: [test@arcforge.example]\n", "form: 1\nid: c0test\nlogin: email_code\nsupport_email: support@arcforge.example\nagent_name: Test\nstaff:\n  emails: [test@arcforge.example]\n"):
            with tempfile.TemporaryDirectory() as dest:
                os.makedirs(os.path.join(dest, "scripts", "customers"))
                shutil.copy(os.path.join(ROOT, "scripts", "customers", "forms.py"), os.path.join(dest, "scripts", "customers"))
                with mock.patch.object(pcg, "approved_forms", return_value=os.path.join(ROOT, "scripts/customers/forms.py")):
                    self.assertIn(pcg.check_form(dest, customer_file), (0, 1))

    def test_refused_without_the_backup_key_or_the_tunnel_token(self):
        for backup, outputs in ((None, OUTPUTS), ("r2_access_key_id=id-1\n", OUTPUTS),
                                ("r2_access_key_id=id-1\nr2_secret_access_key=sec-1\n", {"host_secrets": {"value": {}}})):
            rs, work, secrets = self.fake(backup=backup)

            def run(cmd, **kw):
                if cmd[0] != pcg.PLATFORM_TOFU:
                    raise AssertionError("Ansible ran without every secret")
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
                self.assertEqual(pcg.main(["apply", "c0test", SHA]), 1, backup)

    def test_trial_pipe_is_required_before_any_child(self):
        with mock.patch.dict(os.environ, PLATFORM_TARGET2_SCOPE="a"*64), \
                mock.patch.object(pcg.subprocess, "run") as run, mock.patch.object(pcg.sys, "stdin", io.StringIO()):
            self.assertRaises(ValueError,pcg.run_gateway,"restore-test","cmanat",SHA)
            run.assert_not_called()

    def test_trial_lease_uses_only_the_runner_pipe(self):
        import sys
        import time
        scope = "a"*64
        pin = dict(account_id="cmanat", sku="personal", order_id="order", hold="hold", candidate=SHA,
                   start=int(time.time())-1, expires=int(time.time())+600)
        lease = dict(pin=pin, bearer="a"*64, access=dict(client_id="fixture.access", client_secret="fixture"))
        def receive(mode="restore-test", client="cmanat", sha=SHA, credentials=None, expected=scope):
            read, write = os.pipe()
            with os.fdopen(write,"wb") as stream:
                stream.write(json.dumps(dict(scope=expected, lease=lease)).encode())
            with os.fdopen(read,"r") as stream, mock.patch.object(sys,"stdin",stream):
                result = pcg.trial_delivery(mode,client,client,sha,credentials or {})
                if result:
                    self.assertEqual(os.read(stream.fileno(), 1), b"")
                return result
        with mock.patch.dict(os.environ, PLATFORM_TARGET2_SCOPE=scope):
            self.assertEqual(receive(), {"target2":lease})
            for bad in (dict(mode="check"), dict(client="c0test"), dict(sha="b"*40),
                        dict(credentials={"clawrouter_api_key":"fixture"}), dict(expected="f"*64)):
                self.assertRaises(ValueError,receive,**bad)
            pin["expires"]=0
            self.assertRaises(ValueError,receive)
        self.assertRaises(ValueError,receive)
        self.assertEqual(receive(client="c0test"),{})

    def test_the_box_router_key_goes_to_the_secrets_file_only_when_the_router_made_one(self):
        for router, expect in ((None, None), ("CLAWROUTER_API_KEY=cr_synthetic-box-key\n", "cr_synthetic-box-key"),
                               ("CLAWROUTER_API_KEY=\n", "refused"), ("OTHER=x\n", "refused")):
            rs, work, secrets = self.fake()
            if router is not None:
                with open(os.path.join(secrets, "c0test-router.env"), "w") as f:
                    f.write(router)
            seen = {}

            def run(cmd, **kw):
                if cmd[0] == pcg.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
                with open(json.loads(cmd[3])["openclaw_gateway_controller_secrets"]) as f:
                    seen["secrets"] = json.load(f)
                self.assertNotIn("cr_synthetic", " ".join(cmd))
                return types.SimpleNamespace(returncode=0)

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
                code = pcg.main(["check", "c0test", SHA])
            if expect == "refused":
                self.assertEqual(code, 1, router)
                self.assertNotIn("secrets", seen)
            else:
                self.assertEqual(code, 0, router)
                self.assertEqual(seen["secrets"].get("clawrouter_api_key"), expect)

    def test_the_box_twilio_token_goes_to_the_secrets_file_only_when_twilio_box_made_one(self):
        sid, token = "AC" + "1" * 32, "f" * 32
        for env, expect in ((None, None), (f"TWILIO_ACCOUNT_SID={sid}\nTWILIO_AUTH_TOKEN={token}\n", token),
                            (f"TWILIO_ACCOUNT_SID={sid}\n", "refused"), ("TWILIO_AUTH_TOKEN=x\n", "refused")):
            rs, work, secrets = self.fake()
            if env is not None:
                with open(os.path.join(secrets, "c0test-twilio.env"), "w") as f:
                    f.write(env)
            seen = {}

            def run(cmd, **kw):
                if cmd[0] == pcg.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
                with open(json.loads(cmd[3])["openclaw_gateway_controller_secrets"]) as f:
                    seen["secrets"] = json.load(f)
                self.assertNotIn(token, " ".join(cmd))
                return types.SimpleNamespace(returncode=0)

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
                code = pcg.main(["check", "c0test", SHA])
            if expect == "refused":
                self.assertEqual(code, 1, env)
                self.assertNotIn("secrets", seen)
            else:
                self.assertEqual(code, 0, env)
                self.assertEqual(seen["secrets"].get("twilio_auth_token"), expect)
                self.assertEqual(seen["secrets"].get("twilio_account_sid"), sid if expect else None)

    def test_runs_the_fixed_playbook_for_one_customer_with_secrets_in_a_file_never_in_argv(self):
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/customers"])
                self.assertTrue(kw["cwd"].startswith(os.path.join(work, "c0test", SHA + ".read-")))
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            extra = json.loads(cmd[3])
            path = extra["openclaw_gateway_controller_secrets"]
            seen.update(cmd=cmd, extra=extra, path=path, cwd=kw["cwd"], mode=os.stat(path).st_mode & 0o777, env=kw["env"])
            with open(path) as f:
                seen["secrets"] = json.load(f)
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["check", "c0test", SHA]), 0)
        self.assertEqual(seen["cmd"][:3], ["ansible-playbook", "playbooks/openclaw-gateway.yml", "--extra-vars"])
        self.assertEqual(seen["cmd"][4:], ["--check", "--diff"])
        self.assertEqual(seen["extra"]["customer"], "c0test")
        self.assertTrue(seen["extra"]["openclaw_gateway_ssh_ca"].startswith("ecdsa-sha2-nistp256 "))
        self.assertEqual(seen["extra"]["openclaw_gateway_support_expiry"], "20271112000000")
        # A check shares the box lock, so it gets its own checkout, removed after the run.
        self.assertEqual(os.path.dirname(os.path.dirname(seen["cwd"])), os.path.join(work, "c0test"))
        self.assertTrue(os.path.basename(os.path.dirname(seen["cwd"])).startswith(SHA + ".read-"))
        self.assertFalse(os.path.exists(os.path.dirname(seen["cwd"])), "the read-only checkout outlived the run")
        self.assertEqual(seen["mode"], 0o600)
        self.assertEqual(seen["secrets"], {"tunnel_token": "tun-1", "r2_access_key_id": "id-1",
                                           "r2_secret_access_key": "sec-1",
                                           "backup_passphrase": "SYNTHETIC-CUSTOMER-RECOVERY"})
        # A check never creates custody; it only reads it.
        self.assertEqual(self.custody_calls, [("c0test", False)])
        self.assertNotIn("sec-1", " ".join(seen["cmd"]))
        self.assertNotIn("tun-1", " ".join(seen["cmd"]))
        # The build service token reaches cloudflared only
        # through the run's environment, never argv or the secrets file.
        self.assertEqual(seen["env"]["TUNNEL_SERVICE_TOKEN_ID"], "svc-id-1.access")
        self.assertEqual(seen["env"]["TUNNEL_SERVICE_TOKEN_SECRET"], "svc-secret-1")
        self.assertNotIn("svc-secret-1", " ".join(seen["cmd"]))
        self.assertNotIn("svc-secret-1", json.dumps(seen["secrets"]))
        self.assertFalse(os.path.exists(seen["path"]), "the secrets file outlived the run")
        self.assertIn(("customer-c0test", True), rs.locks)
        self.assertIn(("gateway-role", True), rs.locks)

    def test_a_box_with_its_own_state_reads_that_state_and_the_shared_build_token(self):
        own = {"gateways": {"value": {"b4x9tz": {"account": "c7k2mq", "ssh_ca_key": None}}},
               "host_secrets": {"value": {"b4x9tz": {"tunnel_token": "tun-own"}}}}
        calls = []

        def run(cmd, **kw):
            calls.append(cmd[1:])
            self.assertEqual((cmd[0], kw["cwd"]), (pcg.PLATFORM_TOFU, "/work"))
            return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS if cmd[2] == "tofu/customers" else own).encode())

        with mock.patch.object(pcg.subprocess, "run", side_effect=run):
            outputs = pcg.customer_outputs("/work", {}, "b4x9tz")
            self.assertEqual(calls, [["output", "tofu/customers"], ["output", "tofu/customers@box-b4x9tz"]])
            self.assertEqual(pcg.tunnel_token(outputs, "b4x9tz"), "tun-own")
            self.assertEqual(outputs["gateways"]["value"]["b4x9tz"]["account"], "c7k2mq")
            # The build token is only in the shared state.
            self.assertEqual(pcg.ssh_env(outputs, {})["TUNNEL_SERVICE_TOKEN_ID"], "svc-id-1.access")
            # A box of the shared state needs one read.
            del calls[:]
            self.assertEqual(pcg.tunnel_token(pcg.customer_outputs("/work", {}, "c0test"), "c0test"), "tun-1")
            self.assertEqual(calls, [["output", "tofu/customers"]])

        def fail_own(cmd, **kw):
            return types.SimpleNamespace(returncode=0 if cmd[2] == "tofu/customers" else 1, stdout=json.dumps(OUTPUTS).encode())

        with mock.patch.object(pcg.subprocess, "run", side_effect=fail_own):
            with self.assertRaisesRegex(ValueError, "tofu/customers@box-b4x9tz"):
                pcg.customer_outputs("/work", {}, "b4x9tz")

    def test_customer_passphrase_custody_is_one_fixed_openbao_path_per_client(self):
        with mock.patch.object(pcg, "backup_custody", return_value={"backup_passphrase": "x"}) as custody:
            self.assertEqual(pcg.customer_backup("c0test", True), {"backup_passphrase": "x"})
        custody.assert_called_once_with(None, "platform/customers/c0test/backup-recovery", True)
        with self.assertRaises(ValueError):
            pcg.customer_backup("../x", True)

    def test_apply_creates_customer_custody_once_if_absent(self):
        rs, work, secrets = self.fake()

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            return types.SimpleNamespace(returncode=0)

        self.custody_calls = []
        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["apply", "c0test", SHA]), 0)
        self.assertEqual(self.custody_calls, [("c0test", True)])

    def test_sandbox_test_is_an_apply_with_the_chat_turns_on(self):
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            seen["cmd"] = cmd
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["sandbox-test", "c0test", SHA]), 0)
        self.assertEqual(len(seen["cmd"]), 4, "sandbox-test must not be a --check run")
        self.assertIs(json.loads(seen["cmd"][3])["openclaw_gateway_sandbox_test"], True)

    def test_restore_test_is_an_apply_with_the_restore_gate_on(self):
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            seen.update(cmd=cmd, cwd=kw["cwd"])
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            # The queue command takes "main", as every gateway script does since #737.
            self.assertEqual(pcg.main(["restore-test", "c0test", "main"]), 0)
        self.assertEqual(len(seen["cmd"]), 4, "restore-test must not be a --check run")
        self.assertEqual(seen["cwd"], os.path.join(work, "c0test", SHA, "ansible"), "main did not resolve to its commit")
        extra = json.loads(seen["cmd"][3])
        self.assertIs(extra["openclaw_gateway_restore_test"], True)
        self.assertNotIn("openclaw_gateway_sandbox_test", extra)

    def test_backup_now_is_an_apply_with_one_fresh_backup(self):
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            seen.update(cmd=cmd)
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["backup-now", "c0test", "main"]), 0)
        # A short job: the config (current storage keys first), the backup and the checks, never a --check run.
        self.assertEqual(seen["cmd"][4:], ["--tags", "preflight,config,backups,checks"])
        extra = json.loads(seen["cmd"][3])
        self.assertNotIn("openclaw_gateway_upgrade_plugins", extra)
        self.assertIs(extra["openclaw_gateway_backup_now"], True)
        self.assertIn(("customer-c0test", False), rs.locks)
        self.assertNotIn("openclaw_gateway_restore_test", extra)

    def test_backup_jobs_run_the_backup_jobs_tag_with_their_own_folder(self):
        # platform#1052: one console ask, one fixed mode; restore takes one listed key.
        for argv, job, tags in ((["backup-on", "c0test", "main"], "on", "preflight,backup-jobs"),
                                (["backup-off", "c0test", "main"], "off", "preflight,backup-jobs"),
                                (["export", "c0test", "main"], "export", "preflight,backup-jobs"),
                                (["backup-list", "c0test", "main"], "list", "preflight,backup-jobs"),
                                (["restore", "c0test", SHA, "20261117T060000Z-a1b2c3d4.tar.gz"], "restore",
                                 "preflight,backup-jobs,config,checks")):
            rs, work, secrets = self.fake()
            seen = {}
            out = os.path.join(work, "backups", "c0test")
            os.makedirs(out)
            with open(os.path.join(out, "export.tar.gz"), "w") as f:
                f.write("an old export")

            def run(cmd, **kw):
                if cmd[0] == pcg.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
                seen.update(cmd=cmd)
                return types.SimpleNamespace(returncode=0)

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
                self.assertEqual(pcg.main(argv), 0, argv)
            self.assertEqual(seen["cmd"][4:], ["--tags", tags])
            extra = json.loads(seen["cmd"][3])
            self.assertEqual((extra["openclaw_gateway_backup_job"], extra["openclaw_gateway_backup_out"]), (job, out))
            self.assertEqual(extra.get("openclaw_gateway_restore_point"),
                             "20261117T060000Z-a1b2c3d4.tar.gz" if job == "restore" else None)
            self.assertEqual(os.listdir(out), [], "a file of the last job is still there")
            self.assertEqual(os.stat(out).st_mode & 0o777, 0o700)

    def test_an_import_moves_the_uploaded_archive_into_its_job_folder(self):
        rs, work, secrets = self.fake()
        seen = {}
        upload = os.path.join(work, "imports", "c0test")
        os.makedirs(upload)
        with open(os.path.join(upload, "import.tar.gz"), "w") as f:
            f.write("a stock archive")

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            seen.update(cmd=cmd, files=os.listdir(os.path.join(work, "backups", "c0test")))
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["import", "c0test", "main"]), 0)
        self.assertEqual(seen["cmd"][4:], ["--tags", "preflight,backup-jobs,config,backups,checks"])
        extra = json.loads(seen["cmd"][3])
        self.assertEqual(extra["openclaw_gateway_backup_job"], "import")
        self.assertNotIn("openclaw_gateway_restore_point", extra)
        self.assertEqual(seen["files"], ["import.tar.gz"])
        self.assertEqual(os.listdir(upload), [])

    def test_an_import_with_no_upload_runs_nothing(self):
        rs, work, secrets = self.fake()
        ran = []

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            ran.append(cmd)
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            with self.assertRaises(SystemExit):
                pcg.main(["import", "c0test", "main"])
        self.assertFalse([c for c in ran if c[0] == "ansible-playbook"])

    def test_a_restore_takes_exactly_one_listed_backup_key(self):
        with mock.patch.object(pcg.os, "geteuid", return_value=0):
            for argv in (["restore", "c0test", "main"], ["restore", "c0test", "main", "latest"],
                         ["restore", "c0test", "main", "../20261117T060000Z-a1b2c3d4.tar.gz"],
                         ["export", "c0test", "main", "20261117T060000Z-a1b2c3d4.tar.gz"],
                         ["import", "c0test", "main", "20261117T060000Z-a1b2c3d4.tar.gz"]):
                with self.assertRaises(SystemExit, msg=argv):
                    pcg.main(argv)
        for target in ("maintenance", "team"):
            with self.assertRaises(SystemExit):
                pcg.run_gateway("export", pcg.MAINTENANCE_HOST if target == "maintenance" else pcg.TEAM_HOST, SHA,
                                maintenance=target == "maintenance", team=target == "team")

    def test_a_successful_write_releases_its_checkout_and_provider_cache(self):
        rs, work, secrets = self.fake()
        # A read-only run killed by a signal runs no finally: its checkout (with secrets) stays.
        left = os.path.join(work, "c0test", SHA + ".read-killed")
        os.makedirs(left)
        backup = Path(work, "backups", "c0test", "export.tar.gz")
        backup.parent.mkdir(parents=True)
        backup.write_bytes(b"retained customer data")
        lock_path = Path(work, "target.lock")
        checkout = Path(work, "c0test", SHA)
        seen = {}
        record_lock = rs.host_lock
        remove_tree = shutil.rmtree

        def take_lock(name, shared=False):
            record_lock(name, shared)
            if name == "customer-c0test":
                fd = os.open(lock_path, os.O_CREAT | os.O_WRONLY, 0o600)
                self.addCleanup(os.close, fd)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd

        def remove(folder, **kwargs):
            if Path(folder) == checkout and not kwargs.get("ignore_errors"):
                with lock_path.open("ab") as competing_writer:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(competing_writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return remove_tree(folder, **kwargs)

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                cache = Path(kw["cwd"], "tofu", "customers", ".terraform", "providers")
                cache.mkdir(parents=True, exist_ok=True)
                (cache / "generated-provider").write_bytes(b"rebuildable cache")
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            seen.update(cwd=kw["cwd"])
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run), \
                mock.patch.object(rs, "host_lock", side_effect=take_lock), \
                mock.patch.object(pcg.shutil, "rmtree", side_effect=remove):
            self.assertEqual(pcg.main(["apply", "c0test", SHA]), 0)
        self.assertEqual(seen["cwd"], os.path.join(work, "c0test", SHA, "ansible"))
        self.assertFalse(os.path.exists(left), "a writer under the exclusive lock removes a left read checkout")
        self.assertFalse(Path(seen["cwd"]).parent.exists())
        self.assertEqual(backup.read_bytes(), b"retained customer data")

    def test_a_failed_write_preserves_its_checkout_for_reconciliation(self):
        rs, work, secrets = self.fake()

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            return types.SimpleNamespace(returncode=1)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["apply", "c0test", SHA]), 1)
        checkout = Path(work, "c0test", SHA)
        self.assertTrue(checkout.is_dir())
        self.assertFalse((checkout / "secrets.json").exists())

    def test_a_failed_check_still_removes_its_checkout(self):
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                seen.update(cwd=kw["cwd"])
                return types.SimpleNamespace(returncode=1, stdout=b"")
            raise AssertionError("Ansible ran without the box outputs")

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertNotEqual(pcg.main(["check", "c0test", SHA]), 0)
        checkout = os.path.join(work, "c0test", os.path.relpath(seen["cwd"], os.path.join(work, "c0test")).split(os.sep)[0])
        self.assertTrue(os.path.basename(checkout).startswith(SHA + ".read-"))
        self.assertFalse(os.path.exists(checkout), "the read-only checkout outlived a failed run")

    def test_model_login_runs_one_fixed_command_through_the_tunnel(self):
        rs, work, secrets = self.fake(backup=None)
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, kw))
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["model-login", "c0test", SHA]), 0)
        self.assertEqual([c[0][0] for c in calls], [pcg.PLATFORM_TOFU, "ssh"], "model-login ran Ansible or more")
        cmd, kw = calls[1]
        self.assertIn("arcforge@c0test-ssh.arcforge.space", cmd)
        self.assertIn(pcg.PROXY, cmd)
        self.assertEqual(cmd[-1], pcg.MODEL_LOGIN)
        self.assertEqual(kw["env"]["TUNNEL_SERVICE_TOKEN_SECRET"], "svc-secret-1")
        self.assertNotIn("svc-secret-1", " ".join(cmd))
        self.assertIn(("customer-c0test", False), rs.locks)

    def test_refused_with_a_malformed_ssh_ca_or_grant_end(self):
        ca = OUTPUTS["gateways"]["value"]["c0test"]["ssh_ca_key"]
        for gateway in ({"ssh_ca_key": "not a key; rm -rf /"},
                        {"ssh_ca_key": ca, "support_expiry": "2027-11-12\" name"},
                        {"ssh_ca_key": ca, "support_expiry": 20271112000000}):
            outputs = {**OUTPUTS, "gateways": {"value": {"c0test": gateway}}}
            rs, work, secrets = self.fake()

            def run(cmd, **kw):
                if cmd[0] != pcg.PLATFORM_TOFU:
                    raise AssertionError("Ansible ran with a malformed CA or grant end")
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
                self.assertEqual(pcg.main(["apply", "c0test", SHA]), 1, gateway)

    def test_no_open_grant_passes_an_empty_grant_end(self):
        ca = OUTPUTS["gateways"]["value"]["c0test"]["ssh_ca_key"]
        outputs = {**OUTPUTS, "gateways": {"value": {"c0test": {"ssh_ca_key": ca, "support_expiry": ""}}}}
        rs, work, secrets = self.fake()
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())
            seen["extra"] = json.loads(cmd[3])
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
            self.assertEqual(pcg.main(["apply", "c0test", SHA]), 0)
        self.assertEqual(seen["extra"]["openclaw_gateway_support_expiry"], "")

    def test_refused_without_the_build_service_token(self):
        outputs = {"host_secrets": OUTPUTS["host_secrets"]}
        for mode in ("apply", "model-login"):
            rs, work, secrets = self.fake()

            def run(cmd, **kw):
                if cmd[0] != pcg.PLATFORM_TOFU:
                    raise AssertionError("ssh or Ansible ran without the build service token")
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())

            with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run):
                self.assertEqual(pcg.main([mode, "c0test", SHA]), 1, mode)

    def test_maintenance_rejects_host_ref_and_argument_injection(self):
        for mode, host, ref in [('apply', 'prod-arc-haven', SHA), ('run', pcg.MAINTENANCE_HOST, SHA),
                                 ('apply', pcg.MAINTENANCE_HOST, '../main'), ('apply', pcg.MAINTENANCE_HOST, 'main --diff')]:
            with mock.patch.object(pcg.subprocess, 'run') as run:
                with self.assertRaises(SystemExit):
                    pcg.run_gateway(mode, host, ref, maintenance=True)
                run.assert_not_called()
        entry = load('platform_maintenance_gateway', os.path.join(FILES, 'platform-maintenance-gateway'))
        for argv in [[], ['apply'], ['apply', 'main', '--tags=all'], ['sh', 'main'],
                     ['dispatch', 'main'], ['repair-public-identity', 'main'], ['approve', 'main']]:
            with self.assertRaises(SystemExit):
                entry.main(argv)
        with mock.patch.object(entry.os, 'geteuid', return_value=1000):
            with self.assertRaises(SystemExit):
                entry.main(['apply', 'main'])

    def test_maintenance_runs_only_its_playbook_with_transient_secrets(self):
        config = {'hostname': 'synthetic-maint.arcforge.au', 'widget_hostname': 'synthetic-maint-widgets.arcforge.au',
                  'staff': {'emails': ['staff@example.com']}, 'support_email': 'staff@example.com'}
        for mutation in [None, 'foreign-option', 'public-origin', 'team-zone', 'missing-staff', 'missing-secret']:
            rs, work, secrets_dir = self.fake()
            unpack = rs.unpack
            def internal_unpack(stream, dest, tops):
                unpack(stream, dest, tops)
                folder = os.path.join(dest, 'hosts', pcg.MAINTENANCE_HOST)
                os.makedirs(folder)
                with open(os.path.join(folder, 'gateway.yml'), 'w') as f:
                    f.write('openclaw_gateway_profile: maintenance\n')
            rs.unpack = internal_unpack
            edge = json.loads(json.dumps(config))
            outputs = {'host_secrets': {'value': {'tunnel_token': 'SYNTHETIC-TUNNEL'}}, 'gateway_config': {'value': edge}}
            if mutation == 'foreign-option': edge['ansible_connection'] = 'local'
            if mutation == 'public-origin': edge['hostname'] = 'https://example.com'
            if mutation == 'team-zone': edge['hostname'] = 'team.arcforge.space'
            if mutation == 'missing-staff': edge['staff']['emails'] = []
            if mutation == 'missing-secret': outputs['host_secrets']['value'] = {}
            seen = {}
            def run(cmd, **kw):
                if cmd[0] == pcg.PLATFORM_TOFU:
                    self.assertEqual(cmd[1:], ['output', 'tofu/maintenance-gateway'])
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())
                self.assertIsNone(mutation, 'Ansible must not run for invalid edge inputs')
                self.assertEqual(cmd[:3], ['ansible-playbook', 'playbooks/maintenance-gateway.yml', '--extra-vars'])
                extra = json.loads(cmd[3]);path = extra['openclaw_gateway_controller_secrets']
                self.assertNotIn('customer', extra)
                self.assertEqual(extra['openclaw_gateway_internal']['agent_id'], 'aegis')
                self.assertEqual(extra['openclaw_gateway_internal']['backup_bucket'], 'arcforge-aegis-backups')
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
                with open(path) as f: secret = json.load(f)
                self.assertEqual(secret['tunnel_token'], 'SYNTHETIC-TUNNEL')
                for value in secret.values(): self.assertNotIn(value, ' '.join(cmd))
                seen['path'] = path
                return types.SimpleNamespace(returncode=0)
            with self.patched(rs, work, secrets_dir), mock.patch.object(pcg, 'internal_backup', return_value=INTERNAL_SECRETS), \
                    mock.patch.object(pcg.subprocess, 'run', side_effect=run):
                result = pcg.run_gateway('check', pcg.MAINTENANCE_HOST, 'main', maintenance=True)
            self.assertEqual(result, 0 if mutation is None else 1)
            if seen: self.assertFalse(os.path.exists(seen['path']))


    def test_team_contract_rejects_wrong_host_ref_mode_and_shell_without_effects(self):
        entry = load('platform_team_gateway', os.path.join(FILES, 'platform-team-gateway'))
        for argv in [[], ['apply'], ['apply', '../main'], ['apply', 'main;id'],
                     ['layout', SHA, '/tmp/probe'], ['sh', SHA], ['apply', SHA, 'prod-arc-haven'],
                     ['model-login', SHA, 'c0test'], ['sandbox-test', 'main', '--tags=all'],
                     ['restore-test', 'main;id']]:
            with mock.patch.object(entry.os, 'geteuid', return_value=0), mock.patch.object(entry.importlib.machinery, 'SourceFileLoader') as loader:
                with self.assertRaises(SystemExit): entry.main(argv)
                loader.assert_not_called()
        for host, ref, mode in [('prod-arc-haven', SHA, 'apply'), (pcg.TEAM_HOST, '../main', 'apply'),
                                (pcg.TEAM_HOST, SHA, 'dispatch'), (pcg.TEAM_HOST, SHA, 'recover'),
                                ('c0test', SHA, 'model-login'), ('prod-arc-haven', SHA, 'sandbox-test'),
                                (pcg.MAINTENANCE_HOST, SHA, 'restore-test')]:
            with mock.patch.object(pcg, 'load_role_self') as owner:
                with self.assertRaises(SystemExit): pcg.run_gateway(mode, host, ref, team=True)
                owner.assert_not_called()

    def test_team_lifecycle_entry_runs_fixed_owner_targets_and_commands(self):
        # Execute the real entry loader and shared owner; fake only external I/O.
        for mode in ('model-login', 'sandbox-test', 'restore-test', 'tunnel-proof', 'tunnel-proof-cleanup'):
            with self.subTest(mode=mode):
                rs, work, secrets_dir = self.fake(backup=None)
                unpack = rs.unpack
                def team_unpack(stream, dest, tops):
                    unpack(stream, dest, tops)
                    os.makedirs(os.path.join(dest, 'hosts', pcg.TEAM_HOST))
                    with open(os.path.join(dest, 'hosts', pcg.TEAM_HOST, 'gateway.yml'), 'w') as f:
                        f.write('openclaw_gateway_profile: team')
                rs.unpack = team_unpack
                config = {'hostname': 'team.arcforge.space', 'widget_hostname': 'widgets.arcforge.space',
                          'staff': {'emails': ['admin@arcforge.au']}, 'support_email': 'admin@arcforge.au'}
                calls, secret_paths = [], []
                def run(cmd, **kw):
                    calls.append(cmd)
                    if cmd[0] == pcg.PLATFORM_TOFU:
                        self.assertEqual(cmd[1:], ['output', 'tofu/work-gateway'])
                        return types.SimpleNamespace(returncode=0, stdout=json.dumps({
                            'host_secrets': {'value': {'tunnel_token': 'SYNTHETIC-TUNNEL'}},
                            'gateway_config': {'value': config}}).encode())
                    if mode.startswith('tunnel-proof'):
                        self.assertEqual(cmd, ['/usr/bin/python3', '-I', 'scripts/cloudflare/team-tunnel-proof.py',
                                               'run' if mode == 'tunnel-proof' else 'cleanup'])
                    elif mode == 'model-login':
                        self.assertEqual(cmd, ['ssh', '-t', '-i', '/root/.ssh/team-deploy',
                            '-p', '2222', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=accept-new',
                            'arcforge@prod-arc-haven-02',
                            "sudo -n -u openclaw -H bash -lc 'export XDG_RUNTIME_DIR=/run/user/$(id -u);"
                            " exec /usr/local/libexec/openclaw-team-cli models auth login --provider openai --method device-code --set-default'"])
                    else:
                        self.assertEqual(cmd[:3], ['ansible-playbook', 'playbooks/team-gateway.yml', '--extra-vars'])
                        self.assertEqual(len(cmd), 4, 'acceptance modes must apply, not --check')
                        extra = json.loads(cmd[3])
                        self.assertNotIn('customer', extra)
                        self.assertEqual(extra['openclaw_gateway_internal']['agent_id'], 'roboforge')
                        for flag in ('sandbox', 'restore'):
                            self.assertEqual(extra.get('openclaw_gateway_' + flag + '_test', False),
                                             mode == flag + '-test')
                        path = extra['openclaw_gateway_controller_secrets']
                        secret_paths.append(path)
                        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
                        with open(path) as f: credentials = json.load(f)
                        self.assertEqual(credentials, {'tunnel_token': 'SYNTHETIC-TUNNEL', **INTERNAL_SECRETS})
                        for value in credentials.values(): self.assertNotIn(value, ' '.join(cmd))
                    return types.SimpleNamespace(returncode=7)
                with self.team_entry(rs, work, secrets_dir, mode=mode) as entry, \
                        mock.patch.object(pcg.subprocess, 'run', side_effect=run):
                    self.assertEqual(entry.main([mode, 'main']), 7)
                self.assertEqual(len(calls), 1 if mode == 'model-login' or mode.startswith('tunnel-proof') else 2)
                self.assertIn(('gateway-role', True), rs.locks)
                self.assertIn(('team-prod-arc-haven-02', False), rs.locks)
                for path in secret_paths: self.assertFalse(os.path.exists(path))

    def test_team_lifecycle_requires_root_main_and_a_host_profile(self):
        for mode in ('model-login', 'sandbox-test', 'restore-test', 'tunnel-proof', 'tunnel-proof-cleanup'):
            for refusal in ('root', 'off-main', 'missing-profile'):
                with self.subTest(mode=mode, refusal=refusal):
                    rs, work, secrets_dir = self.fake('behind' if refusal == 'off-main' else 'identical')
                    with self.team_entry(rs, work, secrets_dir) as entry, \
                            mock.patch.object(pcg.subprocess, 'run') as run:
                        if refusal == 'root':
                            with mock.patch.object(entry.os, 'geteuid', return_value=1000):
                                with self.assertRaisesRegex(SystemExit, 'run as root'):
                                    entry.main([mode, SHA])
                        else:
                            self.assertEqual(entry.main([mode, SHA]), 1)
                    run.assert_not_called()

    def test_team_is_installed_and_admitted_by_existing_operator_owner(self):
        from pathlib import Path
        import jinja2
        import yaml
        role = Path(HERE).parent
        defaults = yaml.safe_load((role / 'defaults/main.yml').read_text())
        team = [item for item in defaults['platform_mint_scripts'] if item['dest'] == 'platform-team-gateway']
        self.assertEqual(len(team), 1, 'the existing install/sudo owner must admit the team entry')
        self.assertTrue((role.parents[2] / team[0]['src']).is_file())
        rendered = jinja2.Environment(loader=jinja2.FileSystemLoader(role / 'templates')).get_template('sudoers-operators.j2').render(
            ansible_managed='synthetic', platform_operators=[{'name': 'synthetic-operator', 'ssh_public_key': 'verify-required sk-ssh-ed25519@openssh.com AAAA synthetic'}],
            platform_mint_scripts=defaults['platform_mint_scripts'])
        self.assertIn(', /usr/local/sbin/platform-team-gateway *', rendered)

    def test_team_requires_verified_edge_outputs_and_keeps_credentials_private(self):
        for mutation in ['missing', None, 'old-ui', 'other-ui', 'old-widget', 'same-origin',
                         'malformed-widget', 'nested-widget', 'overlong-widget']:
            rs, work, secrets_dir = self.fake()
            unpack = rs.unpack
            def team_unpack(stream, dest, tops):
                unpack(stream, dest, tops)
                folder = os.path.join(dest, 'hosts', pcg.TEAM_HOST)
                os.makedirs(folder)
                with open(os.path.join(folder, 'gateway.yml'), 'w') as f: f.write('openclaw_gateway_profile: team')
            rs.unpack = team_unpack
            config = {'hostname': 'team.arcforge.space', 'widget_hostname': 'synthetic-team-widgets.arcforge.space',
                      'staff': {'emails': ['admin@arcforge.au']}, 'support_email': 'admin@arcforge.au'}
            changes = {'old-ui': ('hostname', 'team.arcforge.au'),
                       'other-ui': ('hostname', 'other.arcforge.space'),
                       'old-widget': ('widget_hostname', 'widgets.arcforge.au'),
                       'same-origin': ('widget_hostname', 'team.arcforge.space'),
                       'malformed-widget': ('widget_hostname', '-widgets.arcforge.space'),
                       'nested-widget': ('widget_hostname', 'nested.widgets.arcforge.space'),
                       'overlong-widget': ('widget_hostname', 'a' * 64 + '.arcforge.space')}
            if mutation in changes:
                name, value = changes[mutation]; config[name] = value
            outputs = {'host_secrets': {'value': {'tunnel_token': 'SYNTHETIC-TEAM-TUNNEL'}}, 'gateway_config': {'value': config}} if mutation != 'missing' else {}
            seen = {}
            def run(cmd, **kw):
                if cmd[0] == pcg.PLATFORM_TOFU:
                    self.assertEqual(cmd[1:], ['output', 'tofu/work-gateway'])
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())
                self.assertIsNone(mutation, 'No Ansible before valid shared-edge outputs exist')
                self.assertEqual(cmd[:3], ['ansible-playbook', 'playbooks/team-gateway.yml', '--extra-vars'])
                extra = json.loads(cmd[3]); path = extra['openclaw_gateway_controller_secrets']
                self.assertEqual(extra['openclaw_gateway_internal']['agent_id'], 'roboforge')
                self.assertEqual(extra['openclaw_gateway_internal']['backup_bucket'], 'arcforge-team-backups')
                self.assertNotIn('customer', extra)
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
                with open(path) as f: credentials = json.load(f)
                self.assertEqual(credentials['tunnel_token'], 'SYNTHETIC-TEAM-TUNNEL')
                for value in credentials.values(): self.assertNotIn(value, ' '.join(cmd))
                seen['path'] = path
                return types.SimpleNamespace(returncode=0)
            with self.patched(rs, work, secrets_dir), mock.patch.object(pcg, 'internal_backup', return_value=INTERNAL_SECRETS), mock.patch.object(pcg.subprocess, 'run', side_effect=run):
                self.assertEqual(pcg.run_gateway('check', pcg.TEAM_HOST, 'main', team=True), 0 if mutation is None else 1)
            if seen: self.assertFalse(os.path.exists(seen['path']))

    def test_internal_box_takes_its_staff_list_from_keycloak(self):
        # Console-driven access: with a box, the stack gives no staff list and
        # the box's Keycloak groups are the whole list. Fail closed.
        team_box = {'account': TEAM_BOX, 'id': pcg.TEAM_BOX}
        lists = {'users': ['member@arcforge.au'], 'administrators': ['admin@arcforge.au']}
        cases = [
            (True, team_box, [], lists, None),
            (False, {'account': TEAM_BOX, 'id': pcg.MAINTENANCE_BOX}, [], lists, None),
            (True, {'account': TEAM_BOX, 'id': pcg.MAINTENANCE_BOX}, [], lists, 'another host box'),
            (True, {'account': 'cqrs00', 'id': pcg.TEAM_BOX}, [], lists, 'another account'),
            (True, team_box, ['admin@arcforge.au'], lists, 'a stack list as well'),
            (True, team_box, [], {'users': ['guest@example.com'], 'administrators': ['admin@arcforge.au']}, 'a guest'),
            (True, team_box, [], {'users': ['member@arcforge.au'], 'administrators': []}, 'no administrator'),
            (True, team_box, [], ValueError('the box user list is empty'), 'no Keycloak answer'),
        ]
        for team, box, emails, answer, refused in cases:
            host = 'team.arcforge.space' if team else 'aegis.arcforge.au'
            widget = 'synthetic-team-widgets.arcforge.space' if team else 'aegis-widgets.arcforge.au'
            config = {'hostname': host, 'widget_hostname': widget, 'staff': {'emails': emails},
                      'support_email': 'admin@arcforge.au', 'box': box}
            outputs = {'host_secrets': {'value': {'tunnel_token': 'SYNTHETIC-TUNNEL'}}, 'gateway_config': {'value': config}}
            done = types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs).encode())
            with mock.patch.object(pcg.subprocess, 'run', return_value=done), \
                    mock.patch.object(pcg, 'internal_backup', return_value=INTERNAL_SECRETS), \
                    mock.patch.object(pcg, 'keycloak_box_users', side_effect=[answer]) as kc:
                if refused:
                    with self.assertRaises(ValueError, msg=refused):
                        pcg.maintenance_inputs('/nonexistent', {}, team=team)
                    continue
                _, identity = pcg.maintenance_inputs('/nonexistent', {}, team=team)
            kc.assert_called_once_with(TEAM_BOX, box['id'])
            self.assertEqual(identity['staff'], {'emails': ['admin@arcforge.au', 'member@arcforge.au']})
            self.assertEqual(identity['administrators'], ['admin@arcforge.au'])
            self.assertNotIn('box', identity)

    def test_team_layout_checks_pinned_bytes_and_retains_only_private_evidence(self):
        import hashlib
        for same_bytes in [False, True]:
            rs, work, secrets_dir = self.fake()
            unpack = rs.unpack
            source = b'print("synthetic-layout")\n'
            def team_unpack(stream, dest, tops):
                unpack(stream, dest, tops)
                os.makedirs(os.path.join(dest, 'hosts', pcg.TEAM_HOST))
                with open(os.path.join(dest, 'hosts', pcg.TEAM_HOST, 'gateway.yml'), 'w') as f: f.write('openclaw_gateway_profile: team')
                folder = os.path.join(dest, 'tofu', 'work-gateway'); os.makedirs(folder)
                with open(os.path.join(folder, 'collect-layout.py'), 'wb') as f: f.write(source)
            rs.unpack = team_unpack
            calls = []
            def run(cmd, **kw):
                self.assertEqual(cmd[0], 'ssh')
                self.assertIn('arcforge@prod-arc-haven-02', cmd)
                self.assertIn('StrictHostKeyChecking=yes', cmd)
                calls.append(cmd)
                if len(calls) == 1:
                    digest = hashlib.sha256(source).hexdigest() if same_bytes else '0' * 64
                    return types.SimpleNamespace(returncode=0, stdout=digest + '  ' + pcg.TEAM_LAYOUT + '\n')
                self.assertTrue(same_bytes, 'Changed collector must never execute')
                self.assertEqual(cmd[-1], 'sudo -n /usr/bin/sha256sum --check /etc/arcforge/team-layout.sha256 >/dev/null && sudo -n /usr/local/libexec/platform-team-layout')
                kw['stdout'].write(b'{"synthetic": true}\n')
                return types.SimpleNamespace(returncode=0)
            with self.patched(rs, work, secrets_dir), mock.patch.object(pcg.subprocess, 'run', side_effect=run):
                self.assertEqual(pcg.run_gateway('layout', pcg.TEAM_HOST, 'main', team=True), 0 if same_bytes else 1)
            from pathlib import Path
            evidence_dir = Path(work) / pcg.TEAM_HOST / 'evidence' / SHA
            observations = list(evidence_dir.glob('team-layout-*.json'))
            self.assertEqual(len(observations), 1 if same_bytes else 0)
            if same_bytes:
                evidence = observations[0]
                self.assertEqual(evidence_dir.stat().st_mode & 0o777, 0o700)
                self.assertEqual(os.stat(evidence).st_mode & 0o777, 0o600)
                with open(evidence) as f: self.assertEqual(json.load(f), {'synthetic': True})
                original = evidence.read_bytes()
                def missing_edge(cmd, **kw):
                    self.assertEqual(cmd, [pcg.PLATFORM_TOFU, 'output', 'tofu/work-gateway'])
                    return types.SimpleNamespace(returncode=0, stdout=b'{}')
                with self.patched(rs, work, secrets_dir), mock.patch.object(pcg.subprocess, 'run', side_effect=missing_edge):
                    self.assertEqual(pcg.run_gateway('check', pcg.TEAM_HOST, 'main', team=True), 1)
                self.assertTrue(os.path.exists(evidence), 'A refused check must preserve the original G1 evidence')
                with open(evidence, 'rb') as f: self.assertEqual(f.read(), original)
                calls.clear()
                with self.patched(rs, work, secrets_dir), mock.patch.object(pcg.subprocess, 'run', side_effect=run):
                    self.assertEqual(pcg.run_gateway('layout', pcg.TEAM_HOST, 'main', team=True), 0)
                self.assertEqual(len(list(evidence_dir.glob('team-layout-*.json'))), 2)
                self.assertEqual(evidence.read_bytes(), original, 'Another observation must not overwrite the original')

    def test_internal_delivery_cleans_up_on_failed_process_and_launch(self):
        for outcome in (1, OSError("synthetic launch failure"), "serialization"):
            rs, work, secrets_dir = self.fake()
            unpack = rs.unpack
            def internal_unpack(stream, dest, tops):
                unpack(stream, dest, tops)
                folder = os.path.join(dest, 'hosts', pcg.MAINTENANCE_HOST)
                os.makedirs(folder)
                with open(os.path.join(folder, 'gateway.yml'), 'w') as f: f.write('profile')
            rs.unpack = internal_unpack
            seen = []
            def run(cmd, **kw):
                if cmd[0] == pcg.PLATFORM_TOFU:
                    return types.SimpleNamespace(returncode=0, stdout=json.dumps({
                        'host_secrets': {'value': {'tunnel_token': 'SYNTHETIC-TUNNEL'}},
                        'gateway_config': {'value': {'hostname': 'maint.arcforge.au',
                        'widget_hostname': 'widgets.arcforge.au', 'staff': {'emails': ['a@example.com']},
                        'support_email': 'a@example.com'}}}).encode())
                path = json.loads(cmd[3])['openclaw_gateway_controller_secrets']
                seen.append(path)
                self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
                self.assertEqual(os.stat(path).st_uid, os.getuid())
                with open(path) as f: self.assertEqual(json.load(f)['backup_passphrase'], 'SYNTHETIC-RECOVERY')
                if isinstance(outcome, Exception): raise outcome
                return types.SimpleNamespace(returncode=outcome)
            with self.patched(rs, work, secrets_dir), mock.patch.object(pcg, 'internal_backup', return_value={**INTERNAL_SECRETS, **({'backup_passphrase': object()} if outcome == 'serialization' else {})}), \
                    mock.patch.object(pcg.subprocess, 'run', side_effect=run):
                if outcome == 'serialization':
                    with self.assertRaises(TypeError): pcg.run_gateway('apply', pcg.MAINTENANCE_HOST, SHA, maintenance=True)
                elif isinstance(outcome, Exception):
                    with self.assertRaises(OSError): pcg.run_gateway('apply', pcg.MAINTENANCE_HOST, SHA, maintenance=True)
                else:
                    self.assertEqual(pcg.run_gateway('apply', pcg.MAINTENANCE_HOST, SHA, maintenance=True), 1)
            self.assertEqual(len(seen), 0 if outcome == 'serialization' else 1)
            if seen: self.assertFalse(os.path.exists(seen[0]))
            from pathlib import Path
            self.assertEqual(list(Path(work).glob('platform-gateway-*.json')), [])
            self.assertFalse(os.path.exists(os.path.join(work, pcg.MAINTENANCE_HOST, SHA, 'secrets.json')))

    def test_internal_keys_uses_main_and_target_locks_without_target_or_tofu_calls(self):
        for host, team in ((pcg.MAINTENANCE_HOST, False), (pcg.TEAM_HOST, True)):
            for on_main in ('identical', 'behind'):
                rs, work, secrets_dir = self.fake(on_main)
                unpack = rs.unpack
                def internal_unpack(stream, dest, tops):
                    unpack(stream, dest, tops)
                    folder = os.path.join(dest, 'hosts', host)
                    os.makedirs(folder)
                    with open(os.path.join(folder, 'gateway.yml'), 'w') as f: f.write('profile')
                rs.unpack = internal_unpack
                with self.patched(rs, work, secrets_dir), mock.patch.object(pcg, 'internal_backup', return_value=INTERNAL_SECRETS) as custody, \
                        mock.patch.object(pcg.subprocess, 'run') as run:
                    self.assertEqual(pcg.run_gateway('keys', host, SHA, maintenance=not team, team=team),
                                     0 if on_main == 'identical' else 1)
                run.assert_not_called()
                if on_main == 'identical': custody.assert_called_once_with(host, initialize=True)
                else: custody.assert_not_called()
                self.assertIn(('gateway-role', True), rs.locks)
                self.assertIn((('team-' if team else 'maintenance-') + host, False), rs.locks)

    # Helpers

    # Many boxes per account (customers/README.md, version 2).
    V2 = ("id: cqrs00\nlogin: arcforge\nsupport_email: s@arcforge.example\nboxes:\n"
          "  cqrs00:\n    agent_name: Quarry\n  b4x9tz:  # sales\n    agent_name: Sales\n")
    V2_OUTPUTS = {"host_secrets": {"value": {"b4x9tz": {"tunnel_token": "tun-2"}}},
                  "build_service_token": OUTPUTS["build_service_token"],
                  "gateways": {"value": {"b4x9tz": {"account": "cqrs00", "ssh_ca_key": "", "support_expiry": ""}}}}

    def test_box_file_finds_the_one_version_2_file_that_lists_a_box(self):
        dest = tempfile.mkdtemp()
        os.makedirs(os.path.join(dest, "customers"))
        with open(os.path.join(dest, "customers", "cqrs00.yaml"), "w") as f:
            f.write(self.V2)
        with open(os.path.join(dest, "customers", "cacme0.yaml"), "w") as f:
            f.write("id: cacme0\nlogin: email_code\nagent_name: b4x9tz\n")
        self.assertEqual(pcg.box_file(dest, "b4x9tz")[0], "cqrs00")
        self.assertEqual(pcg.box_file(dest, "cqrs00")[0], "cqrs00")
        self.assertEqual(pcg.file_login(pcg.box_file(dest, "b4x9tz")[1]), "arcforge")
        for box in ("b0none", "cxthr0"):
            with self.assertRaises(ValueError, msg=box):
                pcg.box_file(dest, box)
        # A box listed in two files is refused.
        with open(os.path.join(dest, "customers", "czed00.yaml"), "w") as f:
            f.write(self.V2.replace("cqrs00", "czed00"))
        with self.assertRaises(ValueError):
            pcg.box_file(dest, "b4x9tz")

    def run_v2(self, mode, outputs=None, users=None, box="b4x9tz", account="cqrs00", registered=False):
        rs, work, secrets = self.fake()
        with open(os.path.join(secrets, box + "-backup.env"), "w") as f:
            f.write("r2_access_key_id=id-2\nr2_secret_access_key=sec-2\n")
        unpack = rs.unpack

        def unpack_v2(stream, dest, tops):
            unpack(stream, dest, tops)
            with open(os.path.join(dest, "customers", account + ".yaml"), "w") as f:
                f.write(self.V2.replace("cqrs00", account).replace("b4x9tz", box))
        rs.unpack = unpack_v2
        seen = {}

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(outputs or self.V2_OUTPUTS).encode())
            if registered:
                path = Path(cmd[-1].removeprefix("@"))
                seen.update(private=path, private_mode=path.stat().st_mode & 0o777,
                            payload=json.loads(path.read_text()), env=kw["env"])
            seen["cmd"] = cmd
            if mode == "support":
                controller = json.loads(cmd[3])["openclaw_gateway_controller_secrets"]
                seen["controller_mode"] = os.stat(controller).st_mode & 0o777
                with open(controller) as f:
                    seen["controller"] = json.load(f)
                return types.SimpleNamespace(returncode=0)
            users_file = cmd[5].removeprefix("@")
            seen["mode"] = os.stat(users_file).st_mode & 0o777
            with open(users_file) as f:
                seen["users"] = json.load(f)
            seen["users_file"] = users_file
            return types.SimpleNamespace(returncode=0)

        lists = users if users is not None else {"users": ["ann@quarry.example"], "administrators": ["bob@quarry.example"]}
        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run), \
                mock.patch.object(pcg, "keycloak_box_users", return_value=lists) as kc, \
                mock.patch.object(pcg, "keycloak_support_expiry", return_value="",
                                  side_effect=AssertionError("users read support grants") if mode == "users" else None):
            if registered:
                def start(rs, sha, dest, tool):
                    return types.SimpleNamespace(source=dest, run=run, close=lambda: None)
                make = tempfile.NamedTemporaryFile
                with mock.patch.object(pcg, "start_provider_job", side_effect=start), mock.patch.object(
                        pcg.tempfile, "NamedTemporaryFile", side_effect=lambda **kw: make(dir=work, suffix=kw["suffix"])):
                    code = pcg.main([mode, box, SHA])
            else:
                code = pcg.main([mode, box, SHA])
        return code, seen, kc, rs

    def test_support_is_only_a_principals_job_and_never_initializes_box_secrets(self):
        outputs = json.loads(json.dumps(self.V2_OUTPUTS))
        outputs["gateways"]["value"]["b4x9tz"]["ssh_ca_key"] = "ssh-ed25519 AAAAAAAAAAAAAAAAAAAAAAAA"
        with mock.patch.object(pcg, "router_key", side_effect=AssertionError("router read")), mock.patch.object(pcg, "twilio_box", side_effect=AssertionError("Twilio read")):
            code, seen, kc, rs = self.run_v2("support", outputs=outputs)
        self.assertEqual(code, 0)
        kc.assert_not_called()
        self.assertEqual(seen["cmd"][-4:], ["--tags", "support", "--skip-tags", "base"])
        self.assertEqual(json.loads(seen["cmd"][3])["openclaw_gateway_support_expiry"], "")
        self.assertIn(("customer-b4x9tz", False), rs.locks)

    def test_group_support_enrollment_survives_missing_lookup_credentials(self):
        outputs = json.loads(json.dumps(self.V2_OUTPUTS))
        outputs["gateways"]["value"]["b4x9tz"].update(
            ssh_ca_key="ssh-ed25519 AAAAAAAAAAAAAAAAAAAAAAAA", ssh_group_support=True,
        )
        lookup = {"hostname": "support-ssh-auth.arcforge.space", "token": "a" * 64}
        for entry in ({}, {"b4x9tz": lookup}):
            with self.subTest(has_credential=bool(entry)):
                outputs["support_ssh_lookup"] = {"value": entry}
                code, seen, _, _ = self.run_v2("support", outputs=outputs)
                self.assertEqual(code, 0)
                self.assertIs(json.loads(seen["cmd"][3])["openclaw_gateway_support_ssh_enrolled"], True)
                self.assertEqual(seen["controller"].get("support_ssh_lookup"), entry.get("b4x9tz"))
                self.assertNotIn(lookup["token"], " ".join(seen["cmd"]))

    def test_gateway_build_monitoring_policy(self):
        context = load("build_context", os.path.join(FILES, "platform-job-context"))
        job = types.SimpleNamespace(owner="platform-customer-gateway", sha=SHA, authority={})
        for action, suffix, allowed in [
            ("check", [], True), ("apply", [], True), ("sandbox-test", [], True),
            ("restore-test", ["--data", "b" * 40], True), ("apply", ["--data", "bad"], False),
            ("users", [], False), ("check", ["--data", SHA], False), ("support", [], False),
        ]:
            job.owner_args = [action, "b4x9tz", SHA, *suffix]
            with self.assertRaises(ValueError):
                context.Job._policy(job, ["output", "tofu/grafana"], {}, monitoring_host=f"prod-gw-{REHEARSAL_BOX}-01")
            if allowed:
                context.Job._policy(job, ["output", "tofu/grafana"], {}, monitoring_host="prod-gw-b4x9tz-01")
            job.owner_args[2] = "b" * 40 if allowed else SHA
            with self.assertRaises(ValueError):
                context.Job._policy(job, ["output", "tofu/grafana"], {}, monitoring_host="prod-gw-b4x9tz-01")

    def test_build_monitoring_scopes_input(self):
        host = "prod-gw-b4x9tz-01"
        built = dict(account="cqrs00", host=host, ssh_hostname="b4x9tz-ssh.arcforge.space")
        profile = "id: cqrs00\nboxes:\n  b4x9tz:\n"
        push = ("GRAFANA_PROM_URL=https://example.invalid/write\nGRAFANA_PROM_USER=1\n"
                "GRAFANA_LOKI_URL=https://example.invalid/logs\nGRAFANA_LOKI_USER=2\nGRAFANA_TOKEN=fake\n")
        def read(text=profile, target=built):
            return pcg.box_monitoring_input("/source", {}, "b4x9tz", "cqrs00", text, target)
        with mock.patch.object(pcg, "provider_run") as run:
            self.assertIsNone(read(profile + "    box_status: false\n"))
            for key in built:
                with self.assertRaises(ValueError):
                    read(target={**built, key: "wrong"})
            run.assert_not_called()
            run.return_value.returncode = 0
            run.return_value.stdout = json.dumps({"alloy_env": {"value": {host: push, "other": "private"}}})
            self.assertEqual(read(), {"security_agent_grafana_env": push, "gateway_monitoring_host": host})
            run.return_value.stdout = json.dumps({"alloy_env": {"value": {"other": "private"}}})
            with self.assertRaisesRegex(ValueError, "missing monitoring input"):
                read()

    def test_registered_build_monitoring_private_file(self):
        host = "prod-gw-b4x9tz-01"
        push = ("GRAFANA_PROM_URL=https://example.invalid/write\nGRAFANA_PROM_USER=1\n"
                "GRAFANA_LOKI_URL=https://example.invalid/logs\nGRAFANA_LOKI_USER=2\nGRAFANA_TOKEN=fake\n")
        outputs = json.loads(json.dumps(self.V2_OUTPUTS))
        outputs["gateways"]["value"]["b4x9tz"].update(host=host, ssh_hostname="b4x9tz-ssh.arcforge.space")
        outputs["alloy_env"] = {"value": {host: push, "other": "never copy"}}
        for mode in ("check", "apply", "restore-test", "sandbox-test"):
            code, seen, _, _ = self.run_v2(mode, outputs, registered=True)
            self.assertEqual(code, 0)
            self.assertEqual(seen["private_mode"], 0o600)
            self.assertEqual(seen["payload"], {"gateway_monitoring_host": host, "security_agent_grafana_env": push})
            self.assertNotIn("GRAFANA_TOKEN", str((seen["cmd"], seen["env"])))
            self.assertFalse(seen["private"].exists())

    def test_monitoring_bound_to_installed_rehearsal(self):
        push = ("GRAFANA_PROM_URL=https://example.invalid/write\nGRAFANA_PROM_USER=1\n"
                "GRAFANA_LOKI_URL=https://example.invalid/logs\nGRAFANA_LOKI_USER=2\nGRAFANA_TOKEN=fake\n")
        host = f"prod-gw-{REHEARSAL_BOX}-01"
        built = dict(account=TEAM_BOX, host=host, ssh_hostname=f"{REHEARSAL_BOX}-ssh.arcforge.space")
        outputs = dict(build_service_token=OUTPUTS["build_service_token"],
                       gateways=dict(value={REHEARSAL_BOX: built}),
                       alloy_env=dict(value={host: push, "other": "never copy"}))
        for mode in pcg.MONITORING:
            for argv in ([mode, TEAM_BOX, SHA], [mode, REHEARSAL_BOX, "main"], [mode, REHEARSAL_BOX, SHA, "extra"]):
                with self.assertRaises(SystemExit):
                    pcg.parse(argv)
            with self.assertRaises(SystemExit):
                pcg.split_data([mode, REHEARSAL_BOX, SHA, "--data", SHA])
            with tempfile.TemporaryDirectory() as tmp:
                make = tempfile.NamedTemporaryFile
                with mock.patch.object(pcg.tempfile, "NamedTemporaryFile",
                                       side_effect=lambda **kw: make(dir=tmp, suffix=kw["suffix"])):
                    code, seen, kc, rs = self.run_v2(mode, outputs, box=REHEARSAL_BOX, account=TEAM_BOX)
            self.assertEqual(code, 0)
            self.assertEqual(seen["cmd"][:5], ["ansible-playbook", "playbooks/rehearsal-monitoring.yml",
                             "--limit", "localhost," + host, "--extra-vars"])
            self.assertEqual(seen["cmd"][6:], ["-i", "localhost,"] + (["--check"] if mode == "monitoring-check" else []))
            self.assertEqual(seen["users"], {"security_agent_grafana_env": push})
            self.assertEqual(seen["mode"], 0o600)
            self.assertNotIn("GRAFANA_TOKEN", str(seen["cmd"]))
            self.assertFalse(os.path.exists(seen["users_file"]))
            kc.assert_not_called()
        for bad in ("", push + "EXTRA=yes\n", None):
            outputs["alloy_env"]["value"][host] = bad
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(self.run_v2(mode, outputs, box=REHEARSAL_BOX, account=TEAM_BOX)[0], 1)
            self.assertIn('push credential', error.getvalue())
        built["host"] = "other"
        with contextlib.redirect_stderr(io.StringIO()) as error:
            self.assertEqual(self.run_v2(mode, outputs, box=REHEARSAL_BOX, account=TEAM_BOX)[0], 1)
        self.assertIn('built host', error.getvalue())

    def test_rehearsal_push_diagnostics_do_not_reveal_values(self):
        for output, reason in (
            ({}, "output unavailable"),
            ({"alloy_env": {"value": None}}, "output unavailable"),
            ({"alloy_env": {"value": {"other": "private"}}}, "host absent"),
            ({"alloy_env": {"value": {"host": ["private"]}}}, "invalid type"),
            ({"alloy_env": {"value": {"host": "private"}}}, "invalid format"),
        ):
            with self.assertRaises(ValueError) as exc:
                pcg.rehearsal_push(output, "host")
            self.assertEqual(str(exc.exception), "push credential " + reason)

    def test_monitoring_output_policy(self):
        ctx = load("monitoring_context", os.path.join(FILES, "platform-job-context"))
        job = object.__new__(ctx.Job)
        job.owner, job.sha, job.authority = "platform-customer-gateway", SHA, {"kind": "installed"}
        for mode in pcg.MONITORING:
            job.owner_args = [mode, REHEARSAL_BOX, SHA]
            job._policy(["output", "tofu/grafana"], {})
            for argv in ([mode, TEAM_BOX, SHA], [mode, REHEARSAL_BOX, "b"*40], ["apply", REHEARSAL_BOX, SHA]):
                job.owner_args = argv
                with self.assertRaises(ValueError):
                    job._policy(["output", "tofu/grafana"], {})

    def test_rehearsal_support_uses_the_applied_identity_without_passing_it_in_argv(self):
        address = "operator@example.invalid"
        ca = "ssh-ed25519 AAAAAAAAAAAAAAAAAAAAAAAA"
        for box, account in [(REHEARSAL_BOX, TEAM_BOX), ("b4x9tz", "cqrs00")]:
            with self.subTest(box=box):
                outputs = {
                    "host_secrets": {"value": {box: {"ssh_support_email": address}}},
                    "build_service_token": OUTPUTS["build_service_token"],
                    "gateways": {"value": {box: {"account": account, "ssh_ca_key": ca}}},
                }
                code, seen, _, _ = self.run_v2("support", outputs=outputs, box=box, account=account)
                self.assertEqual(code, 0)
                self.assertEqual(seen["controller_mode"], 0o600)
                self.assertNotIn(address, " ".join(seen["cmd"]))
                expected = {"ssh_support_email": address} if box == REHEARSAL_BOX else {}
                self.assertEqual(seen["controller"], expected)

    def test_users_never_collects_unrelated_customer_secrets_or_support_config(self):
        with contextlib.ExitStack() as stack:
            for name in ('backup_keys', 'customer_backup', 'router_key', 'twilio_box',
                         'tunnel_token', 'ssh_ca_key', 'support_expiry'):
                stack.enter_context(mock.patch.object(pcg, name, side_effect=AssertionError(name)))
            code, seen, _, _ = self.run_v2('users')
        self.assertEqual(code, 0)
        self.assertEqual(seen['cmd'][1], 'playbooks/customer-gateway-users.yml')
        extra = json.loads(seen['cmd'][3])
        self.assertNotIn('openclaw_gateway_ssh_ca', extra)

    def test_team_users_entry_uses_console_identity_without_backup_or_tunnel_keys(self):
        rs, work, secrets = self.fake(backup=None)
        self.addCleanup(shutil.rmtree, work)
        self.addCleanup(shutil.rmtree, secrets)
        unpack = rs.unpack
        def team_unpack(stream, dest, tops):
            unpack(stream, dest, tops)
            folder = Path(dest, 'hosts', pcg.TEAM_HOST)
            folder.mkdir(parents=True)
            (folder / 'gateway.yml').write_text('openclaw_gateway_profile: team')
        rs.unpack = team_unpack
        config = {'hostname': 'team.arcforge.space', 'widget_hostname': 'widgets.arcforge.space',
                  'staff': {'emails': []}, 'support_email': 'admin@arcforge.au',
                  'box': {'account': pcg.STAFF_ACCOUNT, 'id': pcg.TEAM_BOX}}
        commands = []
        def run(cmd, **kwargs):
            commands.append(cmd)
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps({
                    'gateway_config': {'value': config}}).encode())
            self.assertEqual(cmd[1], 'playbooks/team-gateway-users.yml')
            self.assertEqual(len(cmd), 4)
            extra = json.loads(cmd[3])
            self.assertEqual(extra['openclaw_gateway_internal']['staff']['emails'],
                             ['admin@arcforge.au', 'member@arcforge.au'])
            self.assertEqual(json.loads(Path(extra['openclaw_gateway_controller_secrets']).read_text()), {})
            return types.SimpleNamespace(returncode=0)
        with self.team_entry(rs, work, secrets, mode='users') as entry, \
                mock.patch.object(pcg.subprocess, 'run', side_effect=run):
            self.assertEqual(entry.main(['users', SHA]), 0)
        self.assertEqual(len(commands), 2)
        self.assertIn(('team-' + pcg.TEAM_HOST, False), rs.locks)
        with mock.patch.object(pcg, 'load_role_self') as owner:
            with self.assertRaises(SystemExit):
                pcg.run_gateway('users', pcg.MAINTENANCE_HOST, SHA, maintenance=True)
            owner.assert_not_called()

    def test_arcforge_box_gets_its_keycloak_list_in_a_private_file(self):
        for mode in ("apply", "users", "check"):
            code, seen, kc, rs = self.run_v2(mode)
            self.assertEqual(code, 0, mode)
            kc.assert_called_once_with("cqrs00", "b4x9tz")
            self.assertEqual(json.loads(seen["cmd"][3])["customer"], "b4x9tz")
            self.assertEqual(seen["cmd"][4], "--extra-vars")
            self.assertEqual(seen["users"], {"box_users": {"users": ["ann@quarry.example"], "administrators": ["bob@quarry.example"]}})
            self.assertEqual(seen["mode"], 0o600)
            self.assertNotIn("ann@quarry.example", " ".join(seen["cmd"]))
            self.assertFalse(os.path.exists(seen["users_file"]), "the user list outlived the run")
            # A check reads only, so it shares the box lock; a write takes it alone.
            self.assertIn(("customer-b4x9tz", mode == "check"), rs.locks)
            if mode == "users":
                self.assertEqual(seen["cmd"][1], "playbooks/customer-gateway-users.yml")
                self.assertEqual(seen["cmd"][6:], [])
            self.assertEqual(bool(json.loads(seen["cmd"][3]).get("openclaw_gateway_upgrade_plugins")), mode in ("apply", "check"))
            if mode == "apply":
                self.assertEqual(len(seen["cmd"]), 6, "apply runs the whole playbook")
        self.assertEqual(seen["cmd"][6:], ["--check", "--diff"])

    def test_update_runs_stock_update_then_our_box_settings_on_a_customer_box_only(self):
        code, seen, kc, rs = self.run_v2("update")
        self.assertEqual(code, 0)
        self.assertIs(json.loads(seen["cmd"][3])["openclaw_gateway_upgrade_plugins"], True)
        self.assertIs(json.loads(seen["cmd"][3])["openclaw_gateway_update_now"], True)
        self.assertEqual(seen["cmd"][6:], ["--tags", "preflight,update,config,checks"])
        self.assertIn(("customer-b4x9tz", False), rs.locks)
        # A team or maintenance host keeps its reviewed release pin.
        for host, team in ((pcg.TEAM_HOST, True), (pcg.MAINTENANCE_HOST, False)):
            with mock.patch.object(pcg, "load_role_self") as owner:
                with self.assertRaises(SystemExit):
                    pcg.run_gateway("update", host, SHA, team=team, maintenance=not team)
                owner.assert_not_called()

    def test_box_built_for_another_account_is_refused(self):
        outputs = json.loads(json.dumps(self.V2_OUTPUTS))
        outputs["gateways"]["value"]["b4x9tz"]["account"] = "czed00"
        code, seen, kc, _ = self.run_v2("apply", outputs=outputs)
        self.assertEqual(code, 1)
        self.assertNotIn("cmd", seen)
        kc.assert_not_called()

    def test_email_code_box_never_reads_keycloak(self):
        rs, work, secrets = self.fake()

        def run(cmd, **kw):
            if cmd[0] == pcg.PLATFORM_TOFU:
                return types.SimpleNamespace(returncode=0, stdout=json.dumps(OUTPUTS).encode())
            self.assertEqual(len(cmd), 4)
            return types.SimpleNamespace(returncode=0)

        with self.patched(rs, work, secrets), mock.patch.object(pcg.subprocess, "run", side_effect=run), \
                mock.patch.object(pcg, "keycloak_box_users") as kc:
            self.assertEqual(pcg.main(["apply", "c0test", SHA]), 0)
        kc.assert_not_called()

    def keycloak(self, replies):
        """Fake the OpenBao read and the Keycloak HTTPS calls; return the paths asked."""
        asked = []

        class Response:
            def __init__(self, status, body):
                self.status, self.body = status, body

            def read(self):
                return json.dumps(self.body).encode()

        class Connection:
            def __init__(self, host, port, context=None, timeout=None):
                assert host == "prod-keycloak.tail652898.ts.net" and port == 443

            def request(self, method, path, body=None, headers=None):
                asked.append((method, path))
                self.reply = next((r for prefix, r in replies if path.startswith(prefix)), (404, {}))

            def getresponse(self):
                return Response(*self.reply)

            def close(self):
                pass

        @contextlib.contextmanager
        def openbao():
            yield lambda method, path, body=None, missing=False: {"data": {"data": {"client_id": "console-accounts", "client_secret": "kc-secret"}}}

        return asked, mock.patch.object(pcg, "openbao", openbao), mock.patch.object(pcg.http.client, "HTTPSConnection", Connection)

    ORG = "11111111-2222-3333-4444-555555555555"
    OPERATE = "22222222-2222-3333-4444-555555555555"
    ADMIN = "33333333-2222-3333-4444-555555555555"

    def replies(self, orgs=None, operate=None, admins=None, members=None):
        org = f"/admin/realms/arcforge/organizations/{self.ORG}"
        return [
            ("/realms/arcforge/protocol/openid-connect/token", (200, {"access_token": "kc-token"})),
            (f"{org}/members?", (200, members if members is not None else [])),
            ("/admin/realms/arcforge/organizations?", (200, orgs if orgs is not None else [{"id": self.ORG, "alias": "cqrs00", "enabled": True}])),
            (f"{org}/groups/group-by-path/boxes/b4x9tz/operate", (200, {"id": self.OPERATE})),
            (f"{org}/groups/group-by-path/boxes/b4x9tz/administer", (200, {"id": self.ADMIN})),
            (f"{org}/groups/{self.OPERATE}/members", (200, operate if operate is not None else [
                {"email": "Ann@Quarry.example", "enabled": True, "emailVerified": True},
                {"email": "bob@quarry.example", "enabled": True, "emailVerified": True},
                {"email": "off@quarry.example", "enabled": False, "emailVerified": True},
                {"email": "new@quarry.example", "enabled": True, "emailVerified": False}])),
            (f"{org}/groups/{self.ADMIN}/members", (200, admins if admins is not None else [
                {"email": "bob@quarry.example", "enabled": True, "emailVerified": True}])),
        ]

    def test_support_grant_reader_closes_missing_ended_expired_and_corrupt_grants(self):
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        stamp = lambda d: d.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        grant = {"at": stamp(now - timedelta(seconds=1)), "until": stamp(now + timedelta(hours=1)),
                 "granted_by": "11111111-1111-4111-8111-111111111111", "reason": "SSH proof"}
        for change, expected in [({}, (now + timedelta(hours=1, seconds=-1)).strftime("%Y%m%d%H%M%S")),
                                 ({"until": None}, ""), ({"until": stamp(now - timedelta(seconds=1))}, ""),
                                 ({"until": stamp(now + timedelta(days=8))}, ""), ({"granted_by": "bad"}, "")]:
            group = {"attributes": {"support_grant": [json.dumps({**grant, **change})]}}
            call = mock.Mock(return_value=group)
            with self.subTest(change=change), mock.patch.object(pcg, "keycloak_org", return_value=(call, self.ORG)):
                self.assertEqual(pcg.keycloak_support_expiry("cqrs00", "b4x9tz"), expected)
            self.assertIn("briefRepresentation=false", call.call_args.args[1])
        for group in (None, {}, {"attributes": {"support_grant": ["broken"]}}):
            with mock.patch.object(pcg, "keycloak_org", return_value=(mock.Mock(return_value=group), self.ORG)):
                self.assertEqual(pcg.keycloak_support_expiry("cqrs00", "b4x9tz"), "")
        with mock.patch.object(pcg, "keycloak_org", side_effect=ValueError("offline")), self.assertRaises(ValueError):
            pcg.keycloak_support_expiry("cqrs00", "b4x9tz")

    def test_keycloak_box_users_reads_the_two_box_groups(self):
        asked, bao, https = self.keycloak(self.replies())
        with bao, https:
            lists = pcg.keycloak_box_users("cqrs00", "b4x9tz")
        self.assertEqual(lists, {"users": ["ann@quarry.example"], "administrators": ["bob@quarry.example"]})
        self.assertIn(("GET", "/admin/realms/arcforge/organizations?q=alias%3Acqrs00&briefRepresentation=true&max=2"), asked)
        self.assertTrue(all(m == "GET" for m, p in asked if p.startswith("/admin/")), "the sync never writes Keycloak")

    def test_every_member_is_on_every_box_by_default(self):
        org = f"/admin/realms/arcforge/organizations/{self.ORG}"
        owners = "55555555-2222-3333-4444-555555555555"
        blocked = "66666666-2222-3333-4444-555555555555"
        person = lambda e, ok=True: {"email": e, "enabled": ok, "emailVerified": True}
        replies = [
            (f"{org}/groups/group-by-path/owners", (200, {"id": owners})),
            (f"{org}/groups/{owners}/members", (200, [person("Olive@quarry.example")])),
            (f"{org}/groups/group-by-path/boxes/b4x9tz/blocked", (200, {"id": blocked})),
            (f"{org}/groups/{blocked}/members", (200, [person("nope@quarry.example")])),
        ] + self.replies(operate=[], admins=[], members=[
            person("olive@quarry.example"), person("Uma@quarry.example"),
            person("nope@quarry.example"), person("off@quarry.example", ok=False)])
        asked, bao, https = self.keycloak(replies)
        with bao, https:
            lists = pcg.keycloak_box_users("cqrs00", "b4x9tz")
        self.assertEqual(lists, {"users": ["uma@quarry.example"], "administrators": ["olive@quarry.example"]})
        self.assertTrue(all(m == "GET" for m, p in asked if p.startswith("/admin/")), "the sync never writes Keycloak")

    def test_arc_forge_boxes_keep_their_explicit_lists(self):
        staff = [{"id": self.ORG, "alias": pcg.STAFF_ACCOUNT, "enabled": True}]
        asked, bao, https = self.keycloak(self.replies(orgs=staff, members=[
            {"email": "everyone@arcforge.au", "enabled": True, "emailVerified": True}]))
        with bao, https:
            lists = pcg.keycloak_box_users(pcg.STAFF_ACCOUNT, "b4x9tz")
        self.assertEqual(lists, {"users": ["ann@quarry.example"], "administrators": ["bob@quarry.example"]})

    def test_a_person_on_the_no_access_list_is_never_on_the_box(self):
        org = f"/admin/realms/arcforge/organizations/{self.ORG}"
        blocked = "44444444-2222-3333-4444-555555555555"
        replies = [
            (f"{org}/groups/group-by-path/boxes/b4x9tz/blocked", (200, {"id": blocked})),
            # A disabled person on the deny list still counts.
            (f"{org}/groups/{blocked}/members", (200, [
                {"email": "BOB@quarry.example", "enabled": False, "emailVerified": False}])),
        ] + self.replies()
        asked, bao, https = self.keycloak(replies)
        with bao, https:
            lists = pcg.keycloak_box_users("cqrs00", "b4x9tz")
        self.assertEqual(lists, {"users": ["ann@quarry.example"], "administrators": []})
        self.assertTrue(all(m == "GET" for m, p in asked if p.startswith("/admin/")), "the sync never writes Keycloak")

    def test_no_box_users_is_an_empty_list_not_an_error(self):
        asked, bao, https = self.keycloak(self.replies(operate=[], admins=[]))
        with bao, https:
            self.assertEqual(pcg.keycloak_box_users("cqrs00", "b4x9tz"), {"users": [], "administrators": []})

    def test_a_billing_lock_empties_the_lists_without_asking_keycloak(self):
        asked, bao, https = self.keycloak(self.replies())
        with tempfile.TemporaryDirectory() as locks, bao, https, mock.patch.object(pcg, "BILLING_LOCKS", locks):
            marker = os.path.join(locks, "b4x9tz")
            with open(marker, "w") as f:
                f.write('{"since": 1}')
            self.assertEqual(pcg.keycloak_box_users("cqrs00", "b4x9tz"), {"users": [], "administrators": []})
            self.assertEqual(asked, [])
            os.unlink(marker)
            self.assertEqual(pcg.keycloak_box_users("cqrs00", "b4x9tz")["administrators"], ["bob@quarry.example"])

    def test_keycloak_box_users_fails_closed(self):
        for name, replies in [
            ("no organization", self.replies(orgs=[])),
            ("alias differs", self.replies(orgs=[{"id": self.ORG, "alias": "czed00", "enabled": True}])),
            ("disabled organization", self.replies(orgs=[{"id": self.ORG, "alias": "cqrs00", "enabled": False}])),
            ("no box groups", [r for r in self.replies() if "group-by-path" not in r[0]]),
            ("Keycloak refuses", [(p, (403, {})) if "members" in p else (p, r) for p, r in self.replies()]),
        ]:
            asked, bao, https = self.keycloak(replies)
            with self.subTest(name), bao, https, self.assertRaises(ValueError):
                pcg.keycloak_box_users("cqrs00", "b4x9tz")

    BUYER = "44444444-4444-4444-8444-444444444444"

    def org_fake(self, groups=None, member_groups=None):
        """A stateful fake of keycloak_org's call: groups by path."""
        groups = dict(groups or {})
        calls = []
        ids = iter(f"{n:08d}-0000-4000-8000-000000000000" for n in range(1, 99))

        def call(method, path, body=None, missing=False):
            calls.append((method, path, body))
            if path.startswith("/members/"):
                return member_groups
            if method == "GET" and path.startswith("/groups/group-by-path/"):
                key = path.removeprefix("/groups/group-by-path/")
                return groups.get(key)
            if method == "POST":
                parent = None if path == "/groups" else path.split("/")[2]
                base = "" if parent is None else next(k for k, v in groups.items() if v["id"] == parent) + "/"
                groups[base + body["name"]] = {"id": next(ids)}
                return {}
            if method == "PUT":
                return {}
            raise AssertionError(path)

        return calls, groups, mock.patch.object(pcg, "keycloak_org", return_value=(call, self.ORG))

    def test_owner_is_only_the_owners_group(self):
        for groups, want in (([{"path": "/owners"}], True), ([{"path": "/admins"}], False), (None, False)):
            _, _, patch = self.org_fake(member_groups=groups)
            with patch:
                self.assertIs(pcg.keycloak_is_owner("cqrs00", self.BUYER), want)
        self.assertIs(pcg.keycloak_is_owner("cqrs00", "not-a-uid"), False)

    def test_a_new_box_gets_its_two_groups_and_the_buyer_as_administrator(self):
        calls, groups, patch = self.org_fake(groups={"boxes": {"id": "90000000-0000-4000-8000-000000000000"}})
        with patch:
            pcg.keycloak_new_box("cqrs00", "b4x9tz", self.BUYER)
        self.assertEqual(sorted(groups), ["boxes", "boxes/b4x9tz", "boxes/b4x9tz/administer", "boxes/b4x9tz/operate"])
        puts = [p for m, p, b in calls if m == "PUT"]
        self.assertEqual(puts, [f"/groups/{groups['boxes/b4x9tz/administer']['id']}/members/{self.BUYER}"])
        # A replay makes nothing new and puts the buyer in again (idempotent).
        with patch:
            pcg.keycloak_new_box("cqrs00", "b4x9tz", self.BUYER)
        self.assertEqual(len(groups), 4)

    def test_a_new_box_refuses_bad_ids(self):
        for args in (("bad", "b4x9tz", self.BUYER), ("cqrs00", "x", self.BUYER), ("cqrs00", "b4x9tz", "x")):
            with self.assertRaises(ValueError):
                pcg.keycloak_new_box(*args)

    def test_a_box_with_no_buyer_yet_gets_only_its_groups(self):
        # A staff adoption whose Owner has not joined (Samuel, 24 Nov 2026):
        # the console adds the Owner when they join.
        calls, groups, patch = self.org_fake(groups={"boxes": {"id": "90000000-0000-4000-8000-000000000000"}})
        with patch:
            pcg.keycloak_new_box("cqrs00", "b4x9tz", None)
        self.assertEqual(sorted(groups), ["boxes", "boxes/b4x9tz", "boxes/b4x9tz/administer", "boxes/b4x9tz/operate"])
        self.assertEqual([p for m, p, b in calls if m == "PUT"], [])

    def test_a_named_owner_is_one_owner_email_set_by_staff(self):
        for attributes, want in (({"owner_email": ["eli@example.com"]}, True), ({"owner_email": ["E@X.example"]}, True),
                                 ({}, False), ({"owner_email": []}, False), ({"owner_email": ["a@x.example", "b@x.example"]}, False),
                                 ({"owner_email": ["not an email"]}, False), (None, False)):
            def call(method, path, body=None, missing=False, a=attributes):
                self.assertEqual((method, path), ("GET", ""))
                return {"id": self.ORG, "attributes": a}
            with self.subTest(attributes=attributes), mock.patch.object(pcg, "keycloak_org", return_value=(call, self.ORG)):
                self.assertIs(pcg.keycloak_named_owner("cqrs00"), want)

    def fake(self, on_main_status="identical", backup="r2_access_key_id=id-1\nr2_secret_access_key=sec-1\n",
             customer_file="id: c0test\nlogin: email_code\nsupport_email: support@arcforge.example\nagent_name: Test\nstaff:\n  emails: [test@arcforge.example]\n", forms=True, box="c0test", installed=True):
        work = tempfile.mkdtemp()
        secrets = tempfile.mkdtemp()
        if backup is not None:
            with open(os.path.join(secrets, f"{box}-backup.env"), "w") as f:
                f.write(backup)
        config = os.path.join(work, "runner.json")
        with open(config, "w") as f:
            json.dump({"repo": "arcforgelabs/platform"}, f)

        class Refused(Exception):
            pass

        def on_main(github, repo, token, sha):
            if on_main_status not in ("identical", "ahead"):
                raise Refused("not on main")

        def unpack(stream, dest, tops):
            os.makedirs(os.path.join(dest, "ansible"), exist_ok=True)
            os.makedirs(os.path.join(dest, "customers"), exist_ok=True)
            with open(os.path.join(dest, "customers", f"{box}.yaml"), "w") as f:
                f.write(customer_file)
            if forms:  # the code commit's form list, as on main
                os.makedirs(os.path.join(dest, "scripts", "customers"), exist_ok=True)
                shutil.copy(os.path.join(ROOT, "scripts", "customers", "forms.py"),
                            os.path.join(dest, "scripts", "customers", "forms.py"))

        tools = types.SimpleNamespace(
            repos=mock.Mock(return_value={"code": "arcforgelabs/platform", "data": "arcforgelabs/platform"}),
            installation_token=lambda perms: "t",
            github=lambda *a: {},
            tarball=lambda repo, token, sha: contextlib.nullcontext(None),
        )
        rs = types.SimpleNamespace(
            CONFIG=config, LIBEXEC="/nonexistent", PATH=os.environ["PATH"], Refused=Refused,
            require_owner_go=mock.Mock(), operation_requires_go=mock.Mock(return_value=False),
            load=lambda name, path: tools, on_main=on_main,
            resolve=lambda github, repo, token, ref, trains=True: SHA if ref == "main" else (on_main(github, repo, token, ref) or ref), unpack=unpack,
            ROLE_LOCK="gateway-role", locks=[], not_older=mock.Mock(), roboforge_withdrawn=lambda: False,
        )
        rs.host_lock = lambda name, shared=False: rs.locks.append((name, shared))
        # Separate installed shelf; specialized layouts finish before first use.
        source = Path(work, "installed-source")

        def snapshot(sha):
            if not installed or sha != SHA:
                raise ValueError("source is not successfully installed")
            if not source.exists():
                source.mkdir(mode=0o700)
                rs.unpack(None, str(source), ())
            return str(source)

        def approved_checkout(sha, dest):
            shutil.copytree(snapshot(sha), dest, dirs_exist_ok=True)
            Path(dest, ".platform-approved-source").write_text(sha + "\n")
            return dest

        def approved_file(sha, relative):
            return str(Path(snapshot(sha), relative))

        def reader(root, relative):
            return approved_file(Path(root, ".platform-approved-source").read_text().strip(), relative)

        approved = types.SimpleNamespace(snapshot=mock.Mock(side_effect=snapshot),
            checkout=mock.Mock(side_effect=approved_checkout), approved_file=approved_file,
            reader=reader, selected=lambda: SHA)
        rs.installed_source = lambda: approved
        return rs, work, secrets

    @contextlib.contextmanager
    def team_entry(self, rs, work, secrets, mode=None):
        entry = load('platform_team_gateway', os.path.join(FILES, 'platform-team-gateway'))
        owner_path = os.path.join(FILES, 'platform-customer-gateway')
        execute = importlib.machinery.SourceFileLoader.exec_module
        with contextlib.ExitStack() as stack:
            def configure(loader, module):
                execute(loader, module)
                if loader.path == owner_path:
                    stack.enter_context(self.patched(rs, work, secrets, owner=module))
                    if mode == 'users':
                        stack.enter_context(mock.patch.object(module, 'keycloak_box_users', return_value={
                            'users': ['member@arcforge.au'], 'administrators': ['admin@arcforge.au']}))
                    stack.enter_context(mock.patch.object(module, 'internal_backup', return_value=INTERNAL_SECRETS,
                        side_effect=AssertionError('model-login read backup custody') if mode in ('model-login', 'users') else None))
            stack.enter_context(mock.patch.object(entry, 'OWNER', owner_path))
            stack.enter_context(mock.patch.object(importlib.machinery.SourceFileLoader, 'exec_module', configure))
            stack.enter_context(mock.patch.object(entry.os, 'geteuid', return_value=0))
            yield entry

    @contextlib.contextmanager
    def patched(self, rs, work, secrets, owner=pcg):
        mkstemp = tempfile.mkstemp
        with mock.patch.object(owner.tempfile, "mkstemp", side_effect=lambda **kw: mkstemp(prefix=kw["prefix"], suffix=kw["suffix"], dir=work if kw["dir"] == "/run" else kw["dir"])), \
                mock.patch.object(owner, "load_role_self", return_value=rs), \
                mock.patch.object(owner, "start_provider_job", return_value=None), \
                mock.patch.object(owner, "WORK", work), \
                mock.patch.object(owner, "SECRETS", secrets), \
                mock.patch.object(owner.os, "geteuid", return_value=0), \
                mock.patch.object(owner, "customer_backup", side_effect=self.custody):
            yield

    def custody(self, client, initialize):
        self.custody_calls = getattr(self, "custody_calls", []) + [(client, initialize)]
        return {"backup_passphrase": "SYNTHETIC-CUSTOMER-RECOVERY"}


def load_tests(loader, tests, pattern):
    # Include the offline pilot proof in the existing gateway CI entry point.
    pilot_cases = load("support_pilot_cases", os.path.join(HERE, "support-pilot-cases.py"))
    tests.addTests(loader.loadTestsFromModule(pilot_cases))
    groups = load("roboforge_groups_cases", os.path.join(HERE, "roboforge-groups-cases.py"))
    tests.addTests(loader.loadTestsFromModule(groups))
    fixed_git = load("fixed_git_cases", os.path.join(HERE, "fixed-git-cases.py"))
    tests.addTests(loader.loadTestsFromModule(fixed_git))
    return tests


class ReefBuild(unittest.TestCase):
    def test_forward_checks_both_hosts_and_preserves_active_generation(self):
        from unittest.mock import patch
        pair = {"old": {"server_id": "one"}, "new": {"server_id": "two"}}
        for old, new, after, valid in (
                ("fenced", "empty", False, True), ("fenced", "staged", False, True),
                ("fenced", "unmarked", False, True), ("fenced", "unmarked", True, False),
                ("fenced", "generation", False, False), ("fenced", "writer", False, False),
                ("fenced", "active", False, True), ("fenced", "conflict", False, False),
                ("unknown", "verified", True, False), ("fenced", "empty", True, False),
                ("fenced", "active", True, False), ("fenced", "verified", True, True)):
            evidence = [f"prod-gw-{REEF_BOX}-01\none\n{old}\n".encode(), f"prod-gw-{REEF_BOX}-02\ntwo\n{new}\n".encode()]
            with patch.object(pcg, "bounded_observation", side_effect=evidence):
                if valid:
                    pcg.reef_forward_state(pair, {}, "ns", "point", "sha", after=after)
                else:
                    with self.assertRaises(ValueError):
                        pcg.reef_forward_state(pair, {}, "ns", "point", "sha", after=after)
        compile(pcg.REEF_FORWARD_OBSERVE, "probe", "exec")

    def test_private_restore_keeps_service_checks_and_avoids_production_connector_and_telemetry(self):
        hosts = {"new": {"server_id": "replacement"}, "old": {"server_id": "source"}}
        restore = pcg.reef_build_options("archive-restore", hosts)
        self.assertEqual(restore[:3], ["--skip-tags", "tunnel,box-status,backups", "--extra-vars"])
        self.assertEqual(json.loads(restore[-1]), {"reef_build": True, "roboforge_server_id": "replacement"})
        self.assertEqual(pcg.reef_build_options("reef-prepare", hosts)[:2], ["--tags", "preflight,base"])
        with self.assertRaises(ValueError):
            pcg.reef_build_options("archive-capture", hosts)

    def test_reef_home_requires_its_original_managed_sandbox(self):
        ns = {"__name__": "test"}
        exec(pcg.REEF_HOME_PROBE, ns)
        settings = load("reef_home_settings", os.path.join(FILES, "../../openclaw-gateway/filter_plugins/box_settings.py"))
        # This one-use recovery was approved for the old profile. Keep its
        # explicit denials in the fixture even after the Box defaults change.
        cfg = settings.box_isolation({
            "tools": {"deny": ["local_browser"]},
            "agents": {"entries": {"reef": {"tools": {"deny": ["local_browser"]}}}},
            "gateway": {"roles": {"definitions": {"operator": {}}}},
        })
        ns["home_profile"](cfg)
        reef = cfg["agents"]["entries"]["reef"]
        for obj, change in ((cfg["agents"], {"list": [{"id": "reef"}]}),
                            (cfg["agents"], {"entries": {}}),
                            (reef, {"agentDir": "/different"}),
                            (cfg, {"session": {"mainKey": "different"}}),
                            (reef["sandbox"], {"workspaceAccess": "rw"}),
                            (reef["sandbox"]["docker"], {"binds": ["/tmp:/tmp"]}),
                            (cfg["tools"], {"deny": []}),
                            (reef["tools"], {"deny": []}),
                            (reef["tools"]["elevated"], {"enabled": True}),
                            (cfg["gateway"]["roles"]["definitions"]["operator"], {"sandbox": "inherit"})):
            with mock.patch.dict(obj, change), self.assertRaises(SystemExit):
                ns["home_profile"](cfg)

    def test_reef_home_service_entry_and_release_slot(self):
        ns = {"__name__": "test"}
        exec(pcg.REEF_HOME_PROBE, ns)
        def package(path):
            return ns["home_package"]("{ path=/usr/bin/node ; argv[]=/usr/bin/node " + str(path) + " gateway --port 1 ; }")
        with tempfile.TemporaryDirectory() as temp, mock.patch("os.path.samefile", return_value=True):
            prefix = Path(temp).resolve()
            root = prefix/"releases/test/lib/node_modules/openclaw"
            (root/"dist").mkdir(parents=True)
            for name in ("dist/index.js", "dist/entry.js", "openclaw.mjs"):
                (root/name).touch()
                self.assertEqual(package(root/name), root)
            command = "{ path=/usr/bin/node ; argv[]=/usr/bin/node %s " + str(root/"dist/index.js") + " gateway --port 18789 ; }"
            self.assertEqual(ns["home_package"](command % "--max-old-space-size=8192"), root)
            for flag in ("--max-old-space-size=auto", "--max-old-space-size=1 --require=x", "--require=x"):
                with self.assertRaises(SystemExit):
                    ns["home_package"](command % flag)
            launcher = prefix/"openclaw-launcher.mjs"
            launcher.touch()
            slot = prefix/"lib/node_modules/openclaw"
            slot.parent.mkdir(parents=True)
            slot.symlink_to(root, target_is_directory=True)
            self.assertEqual(package(launcher), root)
            (prefix/"openclaw").symlink_to(root, target_is_directory=True)
            with self.assertRaises(SystemExit):
                package(launcher)
            (prefix/"openclaw").unlink()
            slot.unlink()
            slot.symlink_to(prefix, target_is_directory=True)
            with self.assertRaises(SystemExit):
                package(launcher)
            with self.assertRaises(SystemExit):
                ns["home_package"]("argv[]=/usr/bin/node /tmp/x gateway ; argv[]=other")

    def test_reef_home_only_known_outputs_and_fixed_result(self):
        ns = {"__name__": "test"}
        exec(pcg.REEF_HOME_PROBE, ns)
        self.assertNotIn("activate", ns)
        self.assertEqual(ns["HOME_JS"], pcg.REEF_HOME_JS)
        pair = {"old": {"server_id": "11111111-1111-1111-1111-111111111111"},
                "new": {"server_id": "22222222-2222-2222-2222-222222222222", "public_ips": ["192.0.2.1"]}}
        pair["old"]["public_ips"] = ["192.0.2.2"]
        stale = dict(pair["old"], account=REEF_BOX, host=f"prod-gw-{REEF_BOX}-01", ssh_hostname=f"{REEF_BOX}-ssh.arcforge.space")
        target = dict(pair["new"], account=REEF_BOX, host=f"prod-gw-{REEF_BOX}-02", ssh_hostname=f"{REEF_BOX}-02-build.arcforge.space")
        with mock.patch.object(pcg, "bounded_exchange", return_value=(0, b"required\n")) as tx:
            for wrong in (pair["old"], {"public_ips": []}, {"host": f"prod-gw-{REEF_BOX}-01"},
                          {"ssh_hostname": f"{REEF_BOX}-ssh.arcforge.space"}):
                with self.assertRaises(ValueError):
                    pcg.reef_home_02({**target, **wrong}, pair, {})
            for field in (*pair["new"], "host", "ssh_hostname", "account"):
                with self.assertRaises(ValueError):
                    pcg.reef_home_02(dict(stale, **{field: "different"}), pair, {})
            tx.assert_not_called()
            self.assertEqual(pcg.reef_home_02(stale, pair, {}), 0)
            stale_args = tx.call_args.args[0]
            self.assertEqual(pcg.reef_home_02(target, pair, {}), 0)
            args = tx.call_args.args[0]
            self.assertEqual(stale_args, args)
            self.assertEqual(args[-4:-1], ["-l", "arcforge", f"{REEF_BOX}-02-build.arcforge.space"])
            self.assertIn(pair["new"]["server_id"], args[-1])
            self.assertNotIn(pair["old"]["server_id"], args[-1])
            self.assertEqual(tx.call_args.kwargs["input_data"], pcg.REEF_HOME_PROBE.encode())
            tx.return_value = (0, b"changed\n")
            self.assertEqual(pcg.reef_home_02(target, pair, {}), 1)
            tx.return_value = (0, b"required\nunexpected\n")
            with self.assertRaises(ValueError):
                pcg.reef_home_02(target, pair, {})

    def test_reef_engine_missing_host_or_bound_but_never_redirected(self):
        ns = {"__name__": "test"}
        exec(pcg.REEF_ENGINE_PROBE, ns)
        home = Path("/home/openclaw")
        fields = {b"HOME": bytes(home), b"PATH": b"/usr/bin"}
        endpoint = "unix:///run/user/1001/docker.sock"
        with mock.patch("shutil.which", return_value="/usr/bin/docker"), mock.patch("os.path.samefile", return_value=True):
            self.assertEqual(ns["service_binding"](fields, home, endpoint), "missing")
            fields[b"DOCKER_HOST"] = endpoint.encode()
            self.assertEqual(ns["service_binding"](fields, home, endpoint), "bound")
            for key in (b"HOME", b"DOCKER_HOST", b"DOCKER_CONTEXT", b"DOCKER_CONFIG"):
                with mock.patch.dict(fields, {key: b"unexpected"}), self.assertRaises(SystemExit):
                    ns["service_binding"](fields, home, endpoint)
            with mock.patch("shutil.which", return_value=None), self.assertRaises(SystemExit):
                ns["service_binding"](fields, home, endpoint)

    def test_reef_ordinary_target_requires_promoted_build_ssh_and_id(self):
        built = dict(account=REEF_BOX, host=f"prod-gw-{REEF_BOX}-02", server_id="12345678-1234-1234-1234-123456789012",
                     ssh_hostname=f"{REEF_BOX}-02-build.arcforge.space")
        self.assertEqual(pcg.reef_active_target(built), built["server_id"])
        for delta in (dict(host=f"prod-gw-{REEF_BOX}-01"), dict(ssh_hostname=f"{REEF_BOX}-ssh.arcforge.space"),
                      dict(server_id=None), dict(account="other")):
            with self.assertRaises(ValueError):
                pcg.reef_active_target(dict(built, **delta))

    def test_reef_engine_fixed_destination_and_result(self):
        built = dict(server_id="one", host=f"prod-gw-{REEF_BOX}-01")
        server = "12345678-1234-1234-1234-123456789abc"
        pair = dict(old=dict(server_id="one"), new=dict(server_id=server))
        with mock.patch.object(pcg, "bounded_exchange", return_value=(0, b"missing-corrected\n")) as call:
            self.assertEqual(pcg.reef_engine_02(built, pair, {}), 0)
            command = call.call_args.args[0]
            self.assertEqual(command[-2], f"arcforge@{REEF_BOX}-02-build.arcforge.space")
            self.assertTrue(command[-1].endswith(" - " + server))
            self.assertNotIn(f"{REEF_BOX}-01", str(command))
            call.return_value = (0, b"unexpected\n")
            with self.assertRaises(ValueError):
                pcg.reef_engine_02(built, pair, {})
            with self.assertRaises(ValueError):
                pcg.reef_engine_02(dict(built, server_id=server), pair, {})
            self.assertEqual(call.call_count, 2)

    def test_reef_engine_trial_activation_and_rollback(self):
        ns = {"__name__": "test"}
        exec(pcg.REEF_ENGINE_PROBE, ns)
        endpoint = "unix:///run/user/1001/docker.sock"
        def cli(env, *args):
            root = Path(env["DOCKER_CONFIG"])
            name = args[3]
            if args[2] == "create":
                meta = root/"contexts/meta"/hashlib.sha256(name.encode()).hexdigest()/"meta.json"
                meta.parent.mkdir(parents=True)
                meta.write_text(json.dumps({"Endpoints": {"docker": {"Host": endpoint}}}))
            else:
                (root/"config.json").write_text(json.dumps({"currentContext": name}))
            return types.SimpleNamespace(returncode=0)
        ns["run"] = cli
        for success in (True, False):
            with tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                config = home/".docker/config.json"
                ns["engine"] = mock.Mock(side_effect=["rootless", "denied", "rootless" if success else "failed", "denied"])
                if success:
                    self.assertEqual(ns["activate"](home, {}, endpoint, lambda: True), "corrected")
                    self.assertEqual(json.loads(config.read_text())["currentContext"], "reef-2779-rootless")
                else:
                    with self.assertRaises(SystemExit):
                        ns["activate"](home, {}, endpoint, lambda: True)
                    self.assertFalse(config.exists())
                    self.assertFalse(list(home.rglob("meta.json")))
                    config.write_text("keep")
                original = config.read_bytes()
                with self.assertRaises(SystemExit):
                    ns["activate"](home, {}, endpoint, lambda: True)
                self.assertEqual(config.read_bytes(), original)

    def test_reef_preserve_is_atomic_and_refuses_existing_or_customer_state(self):
        scope = {"__name__": "offline"}
        exec(compile(pcg.REEF_ONLINE, "reef-online", "exec"), scope)
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            live, saved, work = home / ".openclaw", home / "held", home / "work"
            scope.update(home=home, live=live, work=work, saved=saved, idle=mock.Mock())
            work.mkdir()
            live.mkdir()
            original = live.stat()
            marker = live / "unknown"
            marker.write_text("untouched")
            for path in (saved, live / "agents", live / ".arcforge-unarchive.json", work / "existing"):
                path.touch()
                with self.assertRaises(ValueError):
                    scope["preserve"]()
                self.assertTrue(path.exists())
                path.unlink()
            scope["preserve"]()
            self.assertFalse(live.exists())
            self.assertTrue(os.path.samestat(original, saved.stat()))
            self.assertEqual((saved / "unknown").read_text(), "untouched")
            live.mkdir()
            (live / "other").touch()
            with self.assertRaises(ValueError):
                scope["preserve"]()
            self.assertTrue((live / "other").is_file())

    def test_reef_private_boot_is_single_point_and_never_on_public_network(self):
        import runpy
        import re
        import socket
        boot = runpy.run_path(str(Path(ROOT) / "ansible/roles/openclaw-gateway/files/reef-private.py"))
        options = pcg.reef_build_options("reef-start", {"new": {"server_id": "02"}})
        self.assertEqual(options[:2], ["--tags", "preflight,reef-start"])
        with mock.patch.object(socket, "if_nameindex", return_value=[(1, "lo"), (2, "eth0")]), self.assertRaises(ValueError):
            boot["serve"]({})
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            saved = home / ".arcforge-reef-2779-before-restore"
            saved.mkdir()
            (saved / "unknown").touch()
            root = home / "private"
            tool = runpy.run_path(str(Path(ROOT) / "ansible/roles/openclaw-gateway/files/restore-test.py"))
            trial = boot["TRIAL"]
            self.assertEqual(trial, "archive-da6ab1ff-055c-4697-942a-32566cda8bae")
            def fetch(namespace, point, cli, target, env):
                self.assertEqual((namespace, point), (trial, "test"))
                state = Path(target) / "state"
                state.mkdir(parents=True)
                (state / "openclaw.json").write_text('{"agents":{"entries":{"main":{}}},"channels":{"test":{}}}')
            tool.update(POINT=re.compile("test"), fetch_point=fetch,
                        inspect_archive=lambda t, portable: (Path(t) / "state", dict(knowledge_stores=1)),
                        sync_filesystem=mock.Mock(),
                        run=mock.Mock(return_value=json.dumps(dict(namespace=trial, backups=[dict(key="test", storedBytes=1)]))))
            with mock.patch.dict(boot["stage"].__globals__, HOME=home, ROOT=root, STATE=root / "state"):
                boot["stage"](tool, "storage")
                with self.assertRaises(ValueError):
                    boot["stage"](tool, "storage")
            config = json.loads((root / "state/openclaw.json").read_text())
            self.assertEqual(config["channels"], {})
            self.assertFalse(config["cron"]["enabled"])
            self.assertEqual(config["gateway"]["bind"], "loopback")
            self.assertTrue((saved / "unknown").exists())

    def test_reef_stopped_inventory_redacts_and_does_not_change_files(self):
        import runpy
        tool = runpy.run_path(str(Path(ROOT) / "ansible/roles/openclaw-gateway/files/restore-test.py"))
        scope = {"__name__": "offline"}
        exec(compile(pcg.REEF_ONLINE, "reef-online", "exec"), scope)
        with tempfile.TemporaryDirectory() as folder:
            live, restored = Path(folder) / "live", Path(folder) / "copy"
            for path in (live, restored):
                (path / "workspace").mkdir(parents=True)
                (path / "openclaw.json").write_text("{}")
                (path / "workspace/private").write_text(path.name)
            import sqlite3
            scope["home"] = Path(folder)
            for path in (live, restored):
                db = sqlite3.connect(path / "state.sqlite")
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("CREATE TABLE example (x INTEGER)")
                db.close()
            (live / "private-name").mkdir()
            (restored / "private-file").touch()
            (restored / "tmp").mkdir()
            self.assertEqual(scope["compare_trees"](tool, restored, live, "test"), {
                ("changed", "workspace", "file"), ("missing", "other", "empty"), ("extra", "other", "file")})
            self.assertEqual((live / "workspace/private").read_text(), "live")
            self.assertEqual(list(live.glob("state.sqlite-*")), [])

    def test_reef_online_backup_uses_only_pinned_hosts_and_fixed_reasons(self):
        pair = {slot: dict(server_id=f"00000000-0000-4000-8000-00000000000{i}")
                for i, slot in enumerate(("old", "new"), 1)}
        with mock.patch.object(pcg, "bounded_exchange") as read, mock.patch("builtins.print") as log:
            read.side_effect = [(0, b"ok\n"), (0, b"ok\n")]
            self.assertEqual(pcg.reef_preserve_online(pair, {}, Path(ROOT), check=True), 0)
            self.assertTrue(all(call.args[0][-1].endswith(" check") for call in read.call_args_list))
            read.side_effect = [(0, b"ok\n"), (0, b"not-ok\n")]
            self.assertEqual(pcg.reef_preserve_online(pair, {}, Path(ROOT), check=True, compare=True), 1)
            read.reset_mock()
            read.side_effect = [(0, b"ok\n"), (0, b"ok\n")]
            self.assertEqual(pcg.reef_preserve_online(pair, {}, Path(ROOT)), 0)
            for call, slot in zip(read.call_args_list, ("new", "old")):
                args = call.args[0]
                self.assertIn("StrictHostKeyChecking=yes", args)
                self.assertIn(pair[slot]["server_id"], args[-1])
                self.assertIn("-u openclaw", args[-1])
                self.assertEqual(call.kwargs["input_data"], pcg.REEF_ONLINE.encode())
            read.reset_mock()
            read.side_effect = [(1, b"private\n")]
            self.assertEqual(pcg.reef_preserve_online(pair, {}, Path(ROOT)), 1)
            self.assertEqual(read.call_count, 1)
            self.assertNotIn("private", str(log.call_args_list))
            read.side_effect = [(0, b"ok\n"), (1, b"manifest\n")]
            self.assertEqual(pcg.reef_preserve_online(pair, {}, Path(ROOT)), 1)
            log.assert_called_with("Reef", "backup", "manifest", flush=True)

    def test_reef_inspection_has_only_bounded_fixed_results(self):
        pair = dict(old=dict(server_id="first"), new=dict(server_id="second"))
        first = f"prod-gw-{REEF_BOX}-01\nfirst\n1\n1\n1\n1\n1\n".encode()
        second = f"prod-gw-{REEF_BOX}-02\nsecond\n1\n1\n1\n1\n1\n".encode()
        first += b"running\nenabled\npopulated\n" + b"absent\n" * 6
        second += b"inactive\ndisabled\nempty\n" + b"absent\n" * 6
        compile(pcg.REEF_OBSERVE, "reef-check", "exec")
        with mock.patch.object(pcg, "bounded_observation") as read, mock.patch("builtins.print") as log:
            read.side_effect = [first, second]
            self.assertEqual(pcg.reef_inspect_hosts(pair, {}), 0)
            self.assertEqual(log.call_count, 28)
            read.side_effect = [first.replace(b"absent", b"unknown", 1), second]
            self.assertEqual(pcg.reef_inspect_hosts(pair, {}), 1)
            read.side_effect = [first, second.replace(b"inactive", b"missing").replace(b"disabled", b"missing")]
            self.assertEqual(pcg.reef_inspect_hosts(pair, {}), 0)
            for bad in (second.replace(b"disabled", b"unknown"), second.replace(b"disabled", b"missing"),
                        second.replace(b"inactive", b"running"), second.replace(b"empty", b"populated"),
                        second.replace(b"absent", b"present"), second.replace(b"disabled", b"enabled")):
                read.side_effect = [first, bad]
                self.assertEqual(pcg.reef_inspect_hosts(pair, {}), 1)
            self.assertIn("StrictHostKeyChecking=yes", read.call_args.args[0])
            read.side_effect = [first, second.replace(b"1", b"0")]
            self.assertEqual(pcg.reef_inspect_hosts(pair, {}), 1)
            for bad in (first, second + b"private", second.replace(b"1", b"private")):
                read.side_effect = [first, bad]
                with self.assertRaises(ValueError):
                    pcg.reef_inspect_hosts(pair, {})
            self.assertNotIn("private", str(log.call_args_list))

    def test_prepare_checks_both_hosts_before_mint_and_uses_only_new_ip(self):
        old = dict(server_id="00000000-0000-4000-8000-000000000001", public_ips=["1.1.1.1"])
        new = dict(server_id="00000000-0000-4000-8000-000000000002", public_ips=["8.8.8.8"])
        built = dict(old, account=REEF_BOX, host=f"prod-gw-{REEF_BOX}-01", backup_bucket=f"{REEF_BOX}-gw-backups",
                     support_open=False)
        binding = dict(old=old, new=new)
        rs = mock.Mock()
        rs.PATH = "/usr/bin:/bin"
        setup = load("reef_order", os.path.join(FILES, "platform-order-setup"))
        rs.load.return_value = setup
        setup.BACKUP_ENV = "/test/{box}.env"
        with mock.patch.object(pcg, "bounded_observation") as read, mock.patch.object(pcg, "backup_keys") as keys, (
                mock.patch.object(os.path, "isfile", return_value=True)), mock.patch.object(
                    os.path, "lexists", return_value=False), mock.patch.object(
                    subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as mint:
            first = (f"prod-gw-{REEF_BOX}-01\n" + old["server_id"] + "\n").encode()
            second = (f"prod-gw-{REEF_BOX}-02\n" + new["server_id"] + "\n").encode()
            with mock.patch.dict(built, support_open=True), self.assertRaises(ValueError):
                pcg.reef_prepare_inputs(built, binding, {}, rs)
            read.assert_not_called()
            read.side_effect = [first, first]
            with self.assertRaises(ValueError):
                pcg.reef_prepare_inputs(built, binding, {}, rs)
            mint.assert_not_called()
            read.side_effect = [first, second]
            pcg.reef_prepare_inputs(built, binding, {}, rs)
            mint.assert_called_once_with([setup.MINT, "backup-key", REEF_BOX, "--server-id", new["server_id"],
                                          "--allow-ip", "8.8.8.8/32"], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                         env={"PATH": rs.PATH, "LANG": "C.UTF-8"})
            keys.assert_called_with(REEF_BOX, server=new["server_id"], required_generation=True)


class ProviderParentWiring(unittest.TestCase):
    def test_own_state_binding_uses_registered_provider_child(self):
        server = "12345678-1234-1234-1234-123456789abc"
        box = dict(account=TEAM_BOX, host=f"prod-gw-{TEAM_BOX}-01", server_id=server,
                   linode_id=None, ssh_hostname=f"{TEAM_BOX}-ssh.arcforge.space")
        job = mock.Mock()
        job.run.return_value = types.SimpleNamespace(returncode=0, stdout=json.dumps({TEAM_BOX: box}))
        with mock.patch.dict(pcg._PROVIDER_JOBS, {"/private/tree": job}), mock.patch.object(
                pcg.subprocess, "run", side_effect=AssertionError("unregistered child")) as raw:
            result = pcg.roboforge_binding("/private/tree", {"PATH": "fixed"})
        self.assertEqual(result, dict(box=TEAM_BOX, account=TEAM_BOX, host=box["host"], server_id=server))
        job.run.assert_called_once_with([pcg.PLATFORM_TOFU, "roboforge-binding-input"],
                                       cwd="/private/tree", env={"PATH": "fixed"},
                                       stdout=pcg.subprocess.PIPE, stderr=pcg.subprocess.DEVNULL, timeout=120)
        raw.assert_not_called()


    def test_installed_reader_uses_explicit_source_context_not_an_environment_grant(self):
        context = mock.Mock()
        rs = types.SimpleNamespace(LIBEXEC="/installed/libexec", load=mock.Mock(return_value=context))
        job = pcg.start_provider_job(rs, SHA, "/private/tree", "platform-customer-gateway")
        context.start.assert_called_once_with(f"{pcg.TOOLS}/sbin/platform-customer-gateway", SHA, source="/private/tree", authority="installed")
        with mock.patch.dict(pcg._PROVIDER_JOBS, {"/private/tree": job}), mock.patch.object(pcg.subprocess, "run") as raw:
            pcg.provider_run([pcg.PLATFORM_TOFU, "c0test-health-inputs"], cwd="/private/tree", env={"PATH": "fixed"})
        job.run.assert_called_once_with([pcg.PLATFORM_TOFU, "c0test-health-inputs"], cwd="/private/tree", env={"PATH": "fixed"})
        raw.assert_not_called()


class DataCommit(unittest.TestCase):
    """The order runner's stage 8: code of the promoted cut, customer files of the merge commit."""

    def test_apply_restore_test_and_users_take_a_data_commit(self):
        code, data = "e" * 40, "c" * 40
        self.assertEqual(pcg.split_data(["apply", "bx4k9t", code, "--data", data]), (["apply", "bx4k9t", code], data))
        self.assertEqual(pcg.split_data(["users", "bx4k9t", code, "--data", data]), (["users", "bx4k9t", code], data))
        self.assertEqual(pcg.split_data(["backup-now", "bx4k9t", code, "--data", data]), (["backup-now", "bx4k9t", code], data))
        with self.assertRaises(SystemExit):
            pcg.split_data(["backup-now", "bx4k9t", code, "--data", "main"])
        self.assertEqual(pcg.split_data(["restore-test", "bx4k9t", code]), (["restore-test", "bx4k9t", code], ""))
        for bad in (["check", "bx4k9t", code, "--data", data], ["apply", "bx4k9t", "main", "--data", data],
                    ["apply", "bx4k9t", code, "--data", "main"], ["apply", "nobox", code, "--data", data]):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                pcg.split_data(bad)

    def test_the_overlay_takes_only_plain_customer_files(self):
        with tempfile.TemporaryDirectory() as d:
            code, data = os.path.join(d, "code"), os.path.join(d, "data")
            os.makedirs(os.path.join(code, "customers"))
            os.makedirs(os.path.join(data, "customers"))
            Path(code, "customers", "old.yaml").write_text("old")
            Path(data, "customers", "c7k2mq.yaml").write_text("new")
            pcg.overlay_customers(code, data)
            self.assertEqual(os.listdir(os.path.join(code, "customers")), ["c7k2mq.yaml"])
            os.symlink("/etc/passwd", os.path.join(data, "customers", "x.yaml"))
            with self.assertRaises(ValueError):
                pcg.overlay_customers(code, data)


if __name__ == "__main__":
    # Keep passing fixture output out of public logs. Show diagnostics on failure.
    unittest.main(buffer=True)
