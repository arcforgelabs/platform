#!/usr/bin/python3 -I
"""Offline tests for platform-order-setup (#1166). No credentials, sudo or provider.

The job takes one fixed mode and one full main SHA, runs only as root, takes
its locks, resolves the commit on main and then runs vultr-place-keys for the
two tofu/customers identities only: a dry run of both before any write. Arc's
sudo rules admit the fixed console and set-up jobs at a full SHA only.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import types
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("order_setup", str(FILES / "platform-order-setup"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
SHA = "b" * 40


class Job(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["vultr-keys"], ["vultr-keys", "main"], ["vultr-keys", SHA, "--only"], ["vultr-keys", SHA[:-1]],
                         ["vultr-keys", "B" * 40], ["vultr-keys", SHA + ";id"], ["place-key", SHA], ["apply", SHA],
                         ["--dry-run", SHA], ["vultr-keys", SHA + "\n"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["vultr-keys", SHA])
            load.assert_not_called()

    def test_locks_and_main_ancestry_precede_the_fixed_dispatch(self):
        with tempfile.TemporaryDirectory() as work:
            config = Path(work) / "config.json"
            config.write_text(json.dumps({"repo": "arcforgelabs/platform"}))
            seen, ran = [], []
            rs = types.SimpleNamespace(CONFIG=str(config), LIBEXEC="/installed", PATH="/fixed/bin", ROLE_LOCK="gateway-role")
            rs.host_lock = lambda name, shared=False: (seen.append((name, shared)) or 9)
            tt = types.SimpleNamespace(installation_token=lambda permissions: "private-token", github=object())
            ps = types.SimpleNamespace(tarball=lambda *args: contextlib.nullcontext(io.BytesIO()))
            rs.load = lambda name, path: tt if name == "platform_github_token" else ps
            rs.resolve = lambda github, repo, token, ref: ref
            rs.unpack = lambda stream, dest, tops: Path(dest, "SOURCE").write_text(tops[0])
            fake_loader = types.SimpleNamespace(name="test_owner", exec_module=lambda module: module.__dict__.update(rs.__dict__))
            fake_spec = importlib.util.spec_from_loader("test_owner", loader=None)
            temporary_directory = tempfile.TemporaryDirectory

            def run(cmd, **kwargs):
                self.assertEqual(seen, [("order-setup", False), ("gateway-role", True)])
                self.assertEqual(cmd[0], m.VULTR_PLACE_KEYS)
                self.assertIn("arcforgelabs-platform-" + SHA, Path(kwargs["cwd"], "SOURCE").read_text())
                self.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "HOME": "/root", "LANG": "C.UTF-8"})
                self.assertNotIn("private-token", str(kwargs))
                ran.append(cmd[1:])
                return types.SimpleNamespace(returncode=0)
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), \
                 patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), \
                 patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), \
                 patch.object(m.subprocess, "run", side_effect=run), contextlib.redirect_stdout(io.StringIO()) as out, \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(m.main(["vultr-keys", SHA]), 0)
                # Both dry runs come before the first write; no other identity and no --to.
                self.assertEqual(ran, [["--dry-run", "--only", "customers-read"], ["--dry-run", "--only", "customers"],
                                       ["--only", "customers-read"], ["--only", "customers"]])
                self.assertIn("plan and apply keys are placed", out.getvalue())
                rs.resolve = lambda *args: (_ for _ in ()).throw(ValueError("off-main"))
                ran.clear()
                with self.assertRaisesRegex(ValueError, "off-main"):
                    m.main(["vultr-keys", "c" * 40])
                self.assertEqual(ran, [])

    def test_a_refused_dry_run_stops_before_any_write(self):
        ran = []

        def run(cmd, **kwargs):
            ran.append(cmd[1:])
            return types.SimpleNamespace(returncode=1 if cmd[1:] == ["--dry-run", "--only", "customers"] else 0)
        with patch.object(m.subprocess, "run", side_effect=run), self.assertRaises(ValueError):
            m.vultr_keys("/trusted", {})
        self.assertEqual(ran, [["--dry-run", "--only", "customers-read"], ["--dry-run", "--only", "customers"]])

    def test_the_identities_are_the_customers_keys_of_the_stack(self):
        text = (FILES.parents[3] / "tofu/vultr-identities/variables.tf").read_text()
        for identity, env_file in (("customers-read", "plan/customers.env"), ("customers", "apply/customers.env")):
            block = re.search(r"\n    " + re.escape(identity) + r" = \{(.*?)\n    \}", text, re.DOTALL)
            self.assertIsNotNone(block, identity)
            self.assertIn('"' + env_file + '"', block[1])
        self.assertEqual(m.VULTR_IDENTITIES, ("customers-read", "customers"))


class Install(unittest.TestCase):
    def test_the_role_installs_the_job_and_only_arc_gets_fixed_modes_at_a_full_sha(self):
        defaults = (FILES.parent / "defaults/main.yml").read_text()
        self.assertIn("  - src: ansible/roles/gateway-runner/files/platform-order-setup\n    dest: platform-order-setup\n", defaults)
        from jinja2 import Template
        template = Template((FILES.parent / "templates/openclaw-operator-sudoers.j2").read_text())
        good = {"platform-console": ("migrate " + SHA, "stripe-values " + SHA, "runner-token " + SHA),
                "platform-order-setup": ("vultr-keys " + SHA,)}
        bad = ("migrate main", "migrate " + SHA + " --sql", "apply " + SHA, "state-key " + SHA, "vultr-keys main",
               "vultr-keys " + SHA + " --only customers", "vultr-keys " + SHA[:-1], "runner-token " + "B" * 40)
        for account in ("arc-operator", "aegis-operator"):
            text = template.render(ansible_managed="fixture", platform_cert_operator={"account": account})
            for owner, admitted in good.items():
                rules = [line.split(owner + " ", 1)[1] for line in text.splitlines() if "NOPASSWD: /usr/local/sbin/" + owner + " " in line]
                self.assertEqual(len(rules), 1 if account == "arc-operator" else 0)
                for args in (*good["platform-console"], *good["platform-order-setup"], *bad):
                    got = any(re.fullmatch(rule.strip("^$"), args) for rule in rules)
                    with self.subTest(account=account, owner=owner, args=args):
                        self.assertEqual(got, account == "arc-operator" and args in admitted)
            # Never the general tools: no platform-tofu, place-key or mint script for this account.
            for general in ("platform-tofu", "place-key", "vultr-place-keys", "mint-token", "platform-order-runner"):
                self.assertNotIn("/usr/local/sbin/" + general + " ", text)
                self.assertFalse(text.rstrip().endswith("/usr/local/sbin/" + general))


if __name__ == "__main__":
    unittest.main()
