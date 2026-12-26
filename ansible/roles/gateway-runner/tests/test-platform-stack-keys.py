#!/usr/bin/python3 -I
"""Offline tests for the stack key reader (docs/stack-keys.md, platform#756).

Owns: which stacks read OpenBao, the exact read, admission of the whole key
object, and that a switched stack never falls back to its old key file (the
real credentials() of platform-tofu runs here, with a stand-in helper). The
real server, policy and TLS proof is in scripts/openbao/test-local.sh.
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROLE = Path(__file__).resolve().parents[1]
REPO = ROLE.parents[2]
loader = importlib.machinery.SourceFileLoader("stack_keys", str(ROLE / "files/platform-stack-keys"))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(k)
ALLOWED = r"^(AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|TF_VAR_[a-z0-9_]+)$"
VOTERS = ["https://bao.example:8200", "https://bao-2.example:8200"]
MAP = json.dumps({"addresses": VOTERS, "stacks": {"logging": "openbao"}})


class Admission(unittest.TestCase):
    def test_the_whole_object_or_nothing_and_no_value_in_a_message(self):
        for data, mode in [({"PATH": "do-not-echo"}, "plan"),
                           ({"GITHUB_APP_PERMISSIONS": "do-not-echo"}, "plan"),
                           ({"TF_VAR_x": "do-not-echo\nPATH=bad"}, "plan"),
                           ({"TF_VAR_x": "do-not-echo\0"}, "plan"),
                           ({"TF_VAR_x": "ok", "TF_VAR_y": ""}, "apply"),
                           ({"PLAN_REFRESH": "false"}, "apply"),
                           ({"PLAN_REFRESH": "true"}, "plan"),
                           ({"TF_VAR_x": 2}, "plan"), ({}, "plan"), ([], "plan"), (None, "plan")]:
            with self.subTest(data=data), self.assertRaises(k.Refused) as refused:
                k.admit(data, mode, ALLOWED)
            self.assertNotIn("do-not-echo", str(refused.exception))
        good = {"TF_VAR_x": "ordinary0=a=b", "PLAN_REFRESH": "false"}
        self.assertEqual(k.admit(good, "plan", ALLOWED), good)

    def test_a_map_of_another_shape_is_refused(self):
        for text in ("", "[]", '{"stacks": {}}', '{"addresses": 1, "stacks": {}}',
                     '{"addresses": [], "stacks": {}}', '{"addresses": "https://bao.example", "stacks": {}}',
                     '{"addresses": ["https://bao.example", 2], "stacks": {}}',
                     '{"addresses": ["https://bao.example"], "stacks": []}',
                     '{"addresses": ["https://bao.example"], "stacks": {"logging": "file"}}',
                     '{"addresses": ["https://bao.example"], "stacks": {"../x": "openbao"}}'):
            with self.subTest(text=text), self.assertRaises(k.Refused):
                k.sources(text)
        self.assertEqual(k.sources(MAP), (VOTERS, {"logging": "openbao"}))


class Reader(unittest.TestCase):
    def read(self, path, owner, mode=None):
        self.opened.append(path)
        return MAP if path == k.CONFIG else "agent-token\n"

    def setUp(self):
        self.opened, self.asked = [], []
        for patcher in (patch.object(k, "trusted_file", side_effect=self.read),
                        patch.object(k.pwd, "getpwnam")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_only_a_switched_stack_reads_openbao_and_reads_its_exact_path(self):
        def answer(address, token, mode, stack):
            self.asked.append((address, token, mode, stack))
            return {"TF_VAR_x": "value"}
        with patch.object(k, "read_keys", side_effect=answer):
            self.assertIsNone(k.keys("plan", "unswitched", ALLOWED))
            self.assertEqual(self.opened, [k.CONFIG])  # no token read, no request
            self.assertEqual(k.keys("apply", "logging", ALLOWED), {"TF_VAR_x": "value"})
        self.assertEqual(self.asked, [(VOTERS, "agent-token", "apply", "logging")])
        for mode, stack in (("plan", "../logging/apply"), ("write", "logging"), ("plan", "Logging")):
            with self.subTest(stack=stack), self.assertRaises(k.Refused):
                k.keys(mode, stack, ALLOWED)

    def test_a_refused_read_or_a_bad_object_gives_no_keys(self):
        with patch.object(k, "read_keys", side_effect=k.Refused("sealed")), self.assertRaises(k.Refused):
            k.keys("plan", "logging", ALLOWED)
        with patch.object(k, "read_keys", return_value={"PATH": "x"}), self.assertRaises(k.Refused):
            k.keys("plan", "logging", ALLOWED)

    def test_main_prints_lines_only_to_a_file_and_names_an_unswitched_stack(self):
        out = io.StringIO()
        with patch.object(k.os, "geteuid", return_value=0), redirect_stdout(out), \
                patch.object(k, "read_keys", return_value={"TF_VAR_a": "1", "PLAN_REFRESH": "false"}):
            self.assertEqual(k.main(["plan", "unswitched", ALLOWED]), k.NOT_SWITCHED)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(k.main(["plan", "logging", ALLOWED]), 0)
        self.assertEqual(out.getvalue(), "TF_VAR_a=1\nPLAN_REFRESH=false\n")
        terminal = io.StringIO()
        terminal.isatty = lambda: True
        with patch.object(k.os, "geteuid", return_value=0), redirect_stdout(terminal), \
                patch.object(k, "read_keys", return_value={"TF_VAR_a": "1"}), self.assertRaises(k.Refused):
            k.main(["plan", "logging", ALLOWED])
        self.assertEqual(terminal.getvalue(), "")
        with patch.object(k.os, "geteuid", return_value=1000), self.assertRaises(k.Refused):
            k.main(["plan", "logging", ALLOWED])


class StaffProfiles(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(k.os, "geteuid", return_value=0))
        self.enterContext(patch.object(k.pwd, "getpwnam"))
        self.maps = {s: "openbao" for s in k.STAFF_PLAN}
        self.public = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + "a"*43
        def read(path, owner, mode=None):
            if path == k.CONFIG:
                return json.dumps({"addresses": VOTERS, "stacks": self.maps})
            if path == "/root/.ssh/customers-deploy.pub":
                return self.public + "\n"
            self.assertEqual(path, k.TOKEN)
            return "private-fixture"
        self.enterContext(patch.object(k, "trusted_file", side_effect=read))
        self.data = {s: dict.fromkeys(names, "synthetic") for s,names in k.STAFF_PLAN.items()}
        self.data["staff-cloud-preview"]["TF_VAR_gateway_ssh_public_key"] = self.public
        self.read = self.enterContext(patch.object(k, "read_keys", side_effect=lambda a,t,m,s:self.data[s]))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))

    def test_gateway_key_drift(self):
        self.public = self.public[:-1] + "b"
        with self.assertRaises(k.Refused):
            k.main(["--check-staff-preview"])
        self.assertEqual(self.out.getvalue(), "")

    def test_plan_contract(self):
        self.assertEqual(k.STAFF_PLAN, {
            "staff-runner": {"RUNNER_CLIENT_ID", "RUNNER_CLIENT_SECRET"},
            "staff-cloud-preview": {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                "CLOUDFLARE_API_TOKEN", "TF_VAR_gateway_ssh_public_key", "TF_VAR_linode_token",
                "TF_VAR_tailscale_oauth_client", "TF_VAR_vultr_api_key"},
        })

    def test_check_prints_no_values(self):
        self.assertEqual(k.main(["--check-staff-preview"]), 0)
        self.assertEqual(self.out.getvalue(), "Staff plan key sets readable\n")
        self.assertEqual([call.args[2:] for call in self.read.call_args_list],
                         [("plan", "staff-runner"), ("plan", "staff-cloud-preview")])

    def test_no_apply_even_before_enrollment(self):
        for stack in self.maps:
            with self.assertRaises(k.Refused):
                k.keys("apply", stack, ".*")
        self.read.assert_not_called()

    def test_each_missing_unexpected_or_placeholder_input_stops_both_paths(self):
        for stack, values in self.data.items():
            for key in values:
                for bad in (None, " ", "unset"):
                    obj = dict(values)
                    if bad is None:
                        del obj[key]
                    else:
                        obj[key] = bad
                    with self.subTest(stack=stack, key=key, bad=bad), patch.dict(self.data, {stack:obj}):
                        with self.assertRaises(k.Refused):
                            k.main(["--check-staff-preview"])
                        with self.assertRaises(k.Refused):
                            k.keys("plan", stack, ".*")
            for extra in ("TF_VAR_customers_dir", "PLAN_REFRESH", "GITHUB_TOKEN", "TF_VAR_state_passphrase"):
                with patch.dict(values, {extra:"false"}), self.assertRaises(k.Refused):
                    k.keys("plan", stack, ".*")
        self.assertEqual(self.out.getvalue(), "")

    def test_missing_mapping_or_refusal_has_no_fallback(self):
        for stack in list(self.maps):
            with patch.dict(self.maps):
                del self.maps[stack]
                with self.assertRaisesRegex(k.Refused, stack):
                    k.main(["--check-staff-preview"])
        self.read.side_effect = ValueError("private-fixture")
        with self.assertRaisesRegex(k.Refused, "^staff-runner plan inputs unavailable$"):
            k.main(["--check-staff-preview"])
        self.assertEqual(self.out.getvalue(), "")

    def test_root_only(self):
        with patch.object(k.os, "geteuid", return_value=1), self.assertRaises(k.Refused):
            k.main(["--check-staff-preview"])
        self.read.assert_not_called()


class Files(unittest.TestCase):
    def test_a_file_that_another_user_can_change_is_refused(self):
        me = os.getuid()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "token"
            path.write_text("synthetic")
            path.chmod(0o640)
            self.assertEqual(k.trusted_file(str(path), me, 0o640), "synthetic")
            with self.assertRaises(k.Refused):
                k.trusted_file(str(path), me, 0o600)  # not the mode the role sets
            if me != 0:
                with self.assertRaises(k.Refused):
                    k.trusted_file(str(path), me + 1)  # another owner
            path.chmod(0o660)
            with self.assertRaises(k.Refused):
                k.trusted_file(str(path), me)
            path.chmod(0o640)
            link = Path(folder) / "link"
            link.symlink_to(path)
            with self.assertRaises(k.Refused):
                k.trusted_file(str(link), me)
            os.chmod(folder, 0o777)
            with self.assertRaises(k.Refused):
                k.trusted_file(str(path), me)


class Transport(unittest.TestCase):
    def test_the_token_goes_only_to_an_https_origin(self):
        for address in ("http://bao.example", "https://user:pass@bao.example", "https://bao.example/path",
                        "https://bao.example?x=1", "bao.example"):
            with self.subTest(address=address), self.assertRaises(k.Refused), \
                    patch.object(k.urllib.request, "build_opener") as opener:
                k.read_keys(["https://bao.example", address], "token", "plan", "logging")
            opener.return_value.open.assert_not_called()  # no voter is asked while one address is wrong
        with self.assertRaises(k.Refused):
            k.read_keys([], "token", "plan", "logging")

    def test_a_refusal_is_final_and_a_fault_is_tried_again_with_no_server_text(self):
        def http(code):
            return urllib.error.HTTPError("https://bao.example/secret-url", code, "secret-reason", {}, None)
        with patch.object(k.urllib.request, "build_opener") as opener, patch.object(k.time, "sleep") as sleep:
            opener.return_value.open.side_effect = http(403)
            with self.assertRaises(k.Refused) as refused:
                k.read_keys(["https://bao.example"], "token", "plan", "logging")
            self.assertEqual(opener.return_value.open.call_count, 1)
            self.assertNotIn("secret", str(refused.exception))
            for fault in (http(503), OSError("secret-server-body"), k.http.client.IncompleteRead(b"secret-part")):
                opener.return_value.open.reset_mock()
                opener.return_value.open.side_effect = fault
                with self.assertRaises(k.Refused) as refused:
                    k.read_keys(["https://bao.example"], "token", "plan", "logging")
                self.assertEqual(opener.return_value.open.call_count, k.TRIES)
                self.assertNotIn("secret", str(refused.exception))
            self.assertEqual(sleep.call_count, 3 * (k.TRIES - 1))
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.full_url, "https://bao.example/v1/kv-platform/data/stacks/logging/plan")
            self.assertEqual(request.get_method(), "GET")

    def test_a_voter_that_is_down_or_sealed_is_passed_and_a_refusal_is_not(self):
        class Answer:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, limit):
                return json.dumps({"data": {"data": {"TF_VAR_x": "ok"}}}).encode()

        def http(code):
            return urllib.error.HTTPError("https://bao.example/secret-url", code, "secret-reason", {}, None)
        with patch.object(k.urllib.request, "build_opener") as opener, patch.object(k.time, "sleep") as sleep:
            for first in (http(503), http(307), OSError("down")):
                opener.return_value.open.reset_mock()
                opener.return_value.open.side_effect = [first, Answer()]
                self.assertEqual(k.read_keys(VOTERS, "token", "plan", "logging"), {"TF_VAR_x": "ok"})
                asked = [call.args[0].full_url for call in opener.return_value.open.call_args_list]
                self.assertEqual(asked, [f"{voter}/v1/kv-platform/data/stacks/logging/plan" for voter in VOTERS])
            sleep.assert_not_called()
            # The cluster's "no" from one voter is the answer: the next voter is not asked.
            opener.return_value.open.reset_mock()
            opener.return_value.open.side_effect = [http(403), Answer()]
            with self.assertRaises(k.Refused):
                k.read_keys(VOTERS, "token", "plan", "logging")
            self.assertEqual(opener.return_value.open.call_count, 1)


class PlatformTofu(unittest.TestCase):
    """The real credentials() of platform-tofu, with a stand-in helper."""

    def setUp(self):
        text = (ROLE / "files/platform-tofu").read_text()
        self.function = re.search(r"^credentials\(\) \{.*?^\}\n", text, re.S | re.M).group(0)
        self.allowed = re.search(r"^ALLOWED='[^']+'$", text, re.M).group(0)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for folder in ("secrets/plan", "secrets/gateway-widgets-job", "secrets/order-setup-job", "config", "libexec"):
            (root / folder).mkdir(parents=True)
        (root / "secrets/plan/logging.env").write_text("TF_VAR_from=file\n")
        (root / "secrets/plan/bootstrap.env").write_text("TF_VAR_from=file\n")
        for job in ("gateway-widgets-job", "order-setup-job"):
            (root / f"secrets/{job}/bootstrap.env").write_text(f"TF_VAR_from={job}\n")
        self.root = root

    def helper(self, code, output=""):
        path = self.root / "libexec/platform-stack-keys"
        path.write_text(f"#!/bin/bash\necho \"$*\" >>{self.root}/called\nprintf '{output}'\nexit {code}\n")
        path.chmod(0o755)

    def credentials(self, stack="logging", mode="plan", **env):
        script = f"""set -euo pipefail
die() {{ echo "platform-tofu: $*" >&2; exit 1; }}
SECRETS={self.root}/secrets CONFIG={self.root}/config LIBEXEC={self.root}/libexec
{self.allowed}
{self.function}
credentials {mode} {stack} {self.root}/out
"""
        done = subprocess.run(["bash", "-c", script], text=True, capture_output=True,
                              env={"PATH": os.environ["PATH"], **env})
        out = self.root / "out"
        return done.returncode, out.read_text() if out.exists() else None, done.stderr

    def test_staff_preview_requires_its_own_openbao_plan_keys(self):
        env = dict(PLATFORM_TOFU_JOB="order-runner", PLATFORM_TOFU_PROFILE="staff-db-preview")
        self.function = "mode=tofu\n" + self.function
        (self.root / "secrets/plan/customers.env").write_text("TF_VAR_from=file\n")
        for code in (3, 1):
            self.helper(code)
            self.assertEqual(self.credentials("customers", **env)[:2], (1, None))
        self.helper(0, "TF_VAR_from=openbao\n")
        self.assertEqual(self.credentials("customers", "apply", **env)[0], 1)
        self.assertEqual(self.credentials("logging", **env)[0], 1)
        self.assertEqual(self.credentials("customers", **env)[:2], (0, "TF_VAR_from=openbao\n"))
        self.assertTrue(all(line.startswith("plan staff-cloud-preview ")
                            for line in (self.root / "called").read_text().splitlines()))

    def test_no_map_means_no_helper_call(self):
        self.helper(1)
        self.assertEqual(self.credentials()[:2], (0, "TF_VAR_from=file\n"))
        self.assertFalse((self.root / "called").exists())

    def test_docs_site_mints_from_each_switched_descriptor_without_a_key_file(self):
        (self.root / "config/stack-key-sources.json").touch()
        mint = self.root / "libexec/platform-github-token"
        mint.write_text('#!/bin/sh\nprintf "synthetic-%s" "$1"\n')
        mint.chmod(0o700)
        for mode, permission in (("plan", "read"), ("apply", "write")):
            value = "docs:secrets=" + permission
            obj = {"GITHUB_APP_PERMISSIONS": value}
            self.assertEqual(k.admit(obj, mode, ALLOWED, "docs-site"), obj)
            self.helper(0, "GITHUB_APP_PERMISSIONS=" + value + "\n")
            self.assertEqual(self.credentials("docs-site", mode)[:2], (0, "GITHUB_TOKEN=synthetic-" + value + "\n"))
        with self.assertRaises(k.Refused):
            k.admit(obj, "plan", ALLOWED, "docs-site")

    def test_docs_site_missing_descriptor_emits_nothing_and_never_mints_or_falls_back(self):
        (self.root / "config/stack-key-sources.json").touch()
        mint = self.root / "libexec/platform-github-token"
        mint.write_text(f"#!/bin/sh\ntouch {self.root}/minted\n")
        mint.chmod(0o700)
        for mode in ("plan", "apply"):
            with self.subTest(mode=mode):
                old = self.root / f"secrets/{mode}/docs-site.env"
                old.parent.mkdir(exist_ok=True)
                old.write_text("TF_VAR_from=retained\n")
                output = io.StringIO()
                obj = {"TF_VAR_from": "synthetic"}
                with patch.object(k.os, "geteuid", return_value=0), redirect_stdout(output), patch.object(
                    k, "keys", side_effect=lambda m, stack, allowed: k.admit(obj, m, allowed, stack)
                ), self.assertRaisesRegex(k.Refused, "requires"):
                    k.main([mode, "docs-site", ALLOWED])
                self.assertEqual(output.getvalue(), "")
                self.helper(1, output.getvalue())
                rc, out, err = self.credentials("docs-site", mode)
                self.assertNotEqual(rc, 0)
                self.assertFalse(out)
                self.assertIn("never reads its old key file", err)
                self.assertFalse((self.root / "minted").exists())

    def test_a_switched_stack_reads_openbao_and_an_unswitched_stack_its_file(self):
        (self.root / "config/stack-key-sources.json").write_text(MAP)
        self.helper(0, "TF_VAR_from=openbao\\n")
        self.assertEqual(self.credentials()[:2], (0, "TF_VAR_from=openbao\n"))
        self.assertEqual((self.root / "called").read_text().split()[:2], ["plan", "logging"])
        self.helper(3)
        self.assertEqual(self.credentials()[:2], (0, "TF_VAR_from=file\n"))

    def test_a_refused_read_stops_the_run_and_never_reads_the_old_file(self):
        (self.root / "config/stack-key-sources.json").write_text(MAP)
        for code in (1, 2, 4, 127):
            self.helper(code)
            rc, out, err = self.credentials()
            with self.subTest(code=code):
                self.assertEqual(rc, 1)
                self.assertNotIn("file", out or "")
                self.assertIn("never reads its old key file", err)
        # A map that is a dangling link is still a map: the helper refuses it.
        (self.root / "config/stack-key-sources.json").unlink()
        (self.root / "config/stack-key-sources.json").symlink_to(self.root / "gone")
        self.assertEqual(self.credentials()[0], 1)

    def test_a_job_with_a_key_file_of_its_own_keeps_it_when_the_stack_is_switched(self):
        switched = json.dumps({"addresses": ["https://bao.example"], "stacks": {"bootstrap": "openbao"}})
        (self.root / "config/stack-key-sources.json").write_text(switched)
        self.helper(0, "TF_VAR_from=openbao\\n")
        for job, folder in (("gateway-widgets", "gateway-widgets-job"), ("order-setup", "order-setup-job")):
            with self.subTest(job=job):
                rc, out, _ = self.credentials("bootstrap", PLATFORM_TOFU_JOB=job)
                self.assertEqual((rc, out), (0, f"TF_VAR_from={folder}\n"))
                self.assertFalse((self.root / "called").exists())
        # Any other job of that stack reads OpenBao.
        self.assertEqual(self.credentials("bootstrap")[:2], (0, "TF_VAR_from=openbao\n"))


class RoleSettings(unittest.TestCase):
    def test_file_only_names_each_stack_whose_key_file_a_tool_names(self):
        """A tool that names plan/<stack>.env or apply/<stack>.env reads or
        writes that file itself, so a switch of that stack would leave it on
        a file that platform-tofu no longer reads. place-key refuses a
        switched stack itself; place-copied goes through it."""
        named = set()
        # Fixed Grafana repair follows platform-stack-keys before its file read.
        # Its focused custody test proves no file fallback after a switched read.
        skip = {"place-key", "place-copied", "platform-grafana-key-dates"}
        for top in (ROLE / "files", REPO / "scripts"):
            for path in top.rglob("*"):
                if (not path.is_file() or path.name in skip or path.name.startswith("test")
                        or path.suffix in (".md", ".pyc") or "__pycache__" in path.parts):
                    continue
                try:
                    text = path.read_text()
                except UnicodeDecodeError:
                    continue
                # The exact OpenBao placement argv names a KV object, not
                # a provider file. Still scan every file reference in this tool.
                if path == ROLE / "files/platform-console":
                    text = text.replace('[PLACE_KEY, "--openbao", "plan/staff-runner.env", "RUNNER_SERVICE"]', '')
                named.update(re.findall(r"\b(?:plan|apply)/([a-z0-9][a-z0-9-]*)\.env\b", text))
                # The same file, with the mode from a loop: root / mode / "<stack>.env".
                named.update(re.findall(r'\b(?:mode|kind) / "([a-z0-9][a-z0-9-]*)\.env"', text))
        defaults = (ROLE / "defaults/main.yml").read_text()
        listed = re.search(r"^platform_stack_keys_file_only: \[([a-z0-9, -]*)\]$", defaults, re.M).group(1)
        self.assertEqual(sorted(named), sorted(listed.replace(" ", "").split(",")))
        # A key file migrates only with names that platform-tofu takes.
        allowed = re.search(r"^ALLOWED='\^\((.+)\)\$'$", (ROLE / "files/platform-tofu").read_text(), re.M).group(1)
        for script in ("scripts/gateway/place-key", "scripts/cloudflare/mint-token"):
            taken = re.search(r'^STACK_NAME_RE = re\.compile\(r"(.+)"\)$', (REPO / script).read_text(), re.M).group(1)
            self.assertEqual(taken, allowed, script)
        # One voter list in two roles.
        voters = r"((?:\n  - [^\n]+)+)\n"
        mine = re.search(r"^platform_stack_keys_addresses:" + voters, defaults, re.M).group(1)
        agent = re.search(r"^openbao_agent_addrs:" + voters,
                          (ROLE.parent / "openbao-agent/defaults/main.yml").read_text(), re.M).group(1)
        first = re.search(r"^openbao_agent_addr: (\S+)$",
                          (ROLE.parent / "openbao-agent/defaults/main.yml").read_text(), re.M).group(1)
        self.assertEqual(mine, agent.replace('"{{ openbao_agent_addr }}"', first))
        # All off in source: a switch is its own reviewed change.
        self.assertRegex(defaults, r"(?m)^platform_stack_key_sources: \{\}$")
        self.assertRegex(defaults, r"(?m)^platform_stack_keys_agent_enabled: false$")


class RoleMap(unittest.TestCase):
    """The role's own tasks for the cutover map, run by ansible-playbook in a
    throwaway folder (no host change)."""

    def setUp(self):
        self.ansible = shutil.which("ansible-playbook")
        if self.ansible is None:
            if os.environ.get("PLATFORM_TEST_NO_SKIP") == "1":
                self.fail("would skip: ansible-playbook is required")
            self.skipTest("ansible-playbook is required")
        text = (ROLE / "tasks/scripts.yml").read_text()
        start = text.index("- name: Refuse a stack key switch that the gateway cannot follow\n")
        self.tasks = text[start:text.index("# The repo and the credentials folder", start)]
        self.assertIn("- name: Keep no cutover map while no stack is switched\n", self.tasks)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "play.yml").write_text(
            "- hosts: localhost\n  connection: local\n  gather_facts: false\n  become: false\n  tasks:\n"
            "    - ansible.builtin.include_tasks: tasks.yml\n")
        self.map = self.root / "stack-key-sources.json"

    def test_preview_only_requires_both_profiles_and_nothing_else(self):
        both = {"staff-runner": "openbao", "staff-cloud-preview": "openbao"}
        self.assertEqual(self.run_role({}, preview=True), 0)
        self.assertNotEqual(self.run_role(both), 0)
        self.assertNotEqual(self.run_role(both, preview=True, agent=False), 0)
        self.assertNotEqual(self.run_role({"staff-runner": "openbao"}, preview=True), 0)
        self.assertNotEqual(self.run_role(dict(both, logging="openbao"), preview=True), 0)
        self.assertEqual(self.run_role(both, preview=True), 0)
        self.assertEqual(json.loads(self.map.read_text())["stacks"], both)

    def run_role(self, sources, agent=True, address=("https://bao.example:8200", "https://bao-2.example:8200"), *, preview=False):
        extra = {"platform_stack_keys_preview_only": preview, "platform_stack_key_sources": sources, "platform_stack_keys_agent_enabled": agent,
                 "platform_stack_keys_addresses": list(address) if isinstance(address, tuple) else address, "platform_config_dir": str(self.root),
                 "platform_stack_keys_file_only": ["console"]}
        # Not root here: the same tasks, without the owner lines.
        (self.root / "tasks.yml").write_text(re.sub(r"(?m)^ +(owner|group): root\n", "", self.tasks))
        return subprocess.run([self.ansible, "-i", "localhost,", str(self.root / "play.yml"), "-e", json.dumps(extra)],
                              capture_output=True, text=True, cwd=self.root,
                              env=dict(os.environ, ANSIBLE_LOCALHOST_WARNING="false", HOME=str(self.root))).returncode

    def test_the_role_writes_only_a_map_that_the_helper_reads(self):
        self.assertEqual(self.run_role({"logging": "openbao"}), 0)
        self.assertEqual(stat_mode(self.map), 0o600)
        self.assertEqual(k.sources(self.map.read_text()), (VOTERS, {"logging": "openbao"}))
        good = ("https://bao.example",)
        for sources, agent, address in (
                ({"logging": "file"}, True, good),
                ({"tofu/logging": "openbao"}, True, good),  # a path, not a stack name
                ({"logging\n": "openbao"}, True, good),
                ({"console": "openbao"}, True, good),  # a file-only stack
                ({"prod-forge-openbao": "openbao"}, True, good),  # OpenBao's own build keys
                ({"logging": "openbao"}, False, good),  # no Agent, no reader
                ({"logging": "openbao"}, True, ("https://bao.example", "http://bao-2.example")),
                ({"logging": "openbao"}, True, ("https://bao.example\n",)),
                ({"logging": "openbao"}, True, "https://bao.example"),  # one text, not a list
                ({"logging": "openbao"}, True, ()),
                (["logging"], True, good)):
            with self.subTest(sources=sources, agent=agent, address=address):
                self.assertNotEqual(self.run_role(sources, agent, address), 0)
                # A refused change leaves the map of the last good run.
                self.assertEqual(json.loads(self.map.read_text())["stacks"], {"logging": "openbao"})
        # No switched stack: no map, so platform-tofu never calls the helper.
        self.assertEqual(self.run_role({}, agent=False), 0)
        self.assertFalse(self.map.exists())


def stat_mode(path):
    return path.stat().st_mode & 0o777


if __name__ == "__main__":
    unittest.main()
