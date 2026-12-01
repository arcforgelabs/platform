#!/usr/bin/env python3
"""Offline source-to-plan boundary proof; no credentials, sudo or provider.

Gate: protect fixed source/argv, isolation and locks; regressions include using
caller cwd, accepting non-main or reusing dirty source. Existing source tests
cover redirect/token custody, not this new composition. Only installed-path and
external GitHub/plan boundaries are substituted; no production test hook.
"""
import contextlib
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
import types
import unittest
from unittest.mock import patch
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
        self.fetches = []
        self.permissions = []
        self.rs = None
        owner = self

        class InstalledRole(LOADER):
            def exec_module(self, module):
                super().exec_module(module)
                module.CONFIG, module.LOCK_DIR = str(owner.config), str(owner.locks)
                module.LOCK_WAIT = 0  # a held lock stops at once here; waiting is tested in test-role-self
                def github(method, path, token):
                    owner.api.append(path)
                    return {"status": owner.status}
                def installation_token(permissions):
                    owner.permissions.append(permissions)
                    return "synthetic-source-token"
                def tarball(repo, token, sha):
                    owner.fetches.append((repo, sha))
                    return owner.source()
                module.load = lambda name, path: (types.SimpleNamespace(github=github, installation_token=installation_token)
                    if name == "platform_github_token" else types.SimpleNamespace(tarball=tarball))
                owner.rs = module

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
        self.assertEqual(self.fetches, [(REPO, SHA)] * 4)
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
        self.assertEqual(self.fetches, [])

    def test_non_main_or_wrong_repo_never_fetches_or_plans(self):
        with patch.object(plan.subprocess, "run") as run:
            for status in ("behind", "diverged", None):
                self.status = status
                self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            self.config.write_text(json.dumps({"repo": "other/platform"}))
            self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            run.assert_not_called()
        self.assertEqual(self.fetches, [])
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

    def test_source_error_is_private_and_never_retried(self):
        def unavailable():
            raise OSError("synthetic-secret-url-must-not-escape")
        self.source = unavailable
        output = io.StringIO()
        with patch.object(plan.subprocess, "run") as run, contextlib.redirect_stderr(output):
            self.assertEqual(plan.main(["tofu/console", SHA]), 1)
            run.assert_not_called()
        self.assertNotIn("synthetic-secret", output.getvalue())
        self.assertEqual(len(self.fetches), 1)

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
