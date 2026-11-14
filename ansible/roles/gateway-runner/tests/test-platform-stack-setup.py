#!/usr/bin/python3 -I
"""Offline tests for platform-stack-setup (#1196). No credentials, sudo or provider.

Gate: the job takes one fixed mode, one stack name of its own table and one
full main SHA, runs only as root, and takes its locks and resolves the commit
on main before its dispatch. The state key is made once. The key job mints
exactly the scopes of the table, only for a missing file, and never adds to a
file. Only the process boundary (subprocess) is replaced.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("stack_setup", str(FILES / "platform-stack-setup"))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)
SHA = "b" * 40
STACK = "clawrouter-access"
CIPHER = b'passphrase: ENC[AES256_GCM,synthetic]\nsops:\n    mac: ENC[AES256_GCM,synthetic]\n'


class Inputs(unittest.TestCase):
    def test_unsafe_inputs_and_nonroot_never_load_owner(self):
        with patch.object(m.importlib.machinery, "SourceFileLoader") as load:
            for argv in ([], ["state-key"], ["state-key", STACK], ["state-key", STACK, "main"], ["state-key", STACK, SHA[:-1]],
                         ["state-key", STACK, "B" * 40], ["state-key", STACK, SHA + "\n"], ["state-key", STACK, SHA, "x"],
                         ["state-key", "tofu/" + STACK, SHA], ["state-key", "stripe", SHA], ["state-key", "../" + STACK, SHA],
                         ["keys", "bootstrap", SHA], ["keys", STACK, SHA, "--any-ip"], ["mint", STACK, SHA],
                         ["apply", STACK, SHA], [STACK, "keys", SHA]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit):
                    m.main(argv)
            with patch.object(m.os, "geteuid", return_value=1000), self.assertRaises(SystemExit):
                m.main(["keys", STACK, SHA])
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

            def run(mode, stack, dest):
                self.assertEqual(seen, [("stack-setup", False), ("gateway-role", True)])
                self.assertIn("arcforgelabs-platform-" + SHA, Path(dest, "SOURCE").read_text())
                ran.append((mode, stack))
            with patch.object(m.os, "geteuid", return_value=0), patch.object(m.importlib.machinery, "SourceFileLoader", return_value=fake_loader), \
                 patch.object(m.importlib.util, "spec_from_loader", return_value=fake_spec), \
                 patch.object(m.tempfile, "TemporaryDirectory", side_effect=lambda **kw: temporary_directory(dir=work)), \
                 patch.object(m, "run", side_effect=run), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(m.main(["keys", STACK, SHA]), 0)
            self.assertEqual(ran, [("keys", STACK)])
            self.assertNotIn("private-token", err.getvalue())

    def test_the_table_holds_only_account_groups_and_the_register_row_exists(self):
        self.assertEqual(sorted(m.STACKS), [STACK])
        for stack, kinds in m.STACKS.items():
            self.assertEqual(sorted(kinds), ["apply", "plan"])
            self.assertTrue(all(p.endswith(" Read") for p in kinds["plan"]))
            self.assertTrue(all(p.endswith(" Write") for p in kinds["apply"]))
            self.assertEqual([p[:-5] for p in kinds["plan"]], [p[:-6] for p in kinds["apply"]])
            self.assertTrue((FILES.parents[3] / "tofu" / stack).is_dir())
            register = (FILES.parents[3] / "docs/secrets/register.toml").read_text()
            self.assertIn(f'id = "{stack}-stack"', register)


class Effects(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("plan", "apply", "keys", "source"):
            (self.root / name).mkdir(mode=0o700)
        for name, value in (("SECRETS", self.root), ("JOB", self.root / "job"), ("STATE_KEYS", self.root / "keys"),
                            ("RS", types.SimpleNamespace(PATH="/fixed/bin"))):
            p = patch.object(m, name, value); p.start(); self.addCleanup(p.stop)

    def test_the_state_key_is_made_once_and_a_second_run_gives_the_same_ciphertext(self):
        calls = []
        def run(cmd, **kwargs):
            calls.append(cmd)
            self.assertEqual(cmd, [m.PLATFORM_TOFU, "new-state-key", "tofu/" + STACK])
            self.assertEqual((kwargs["stdin"], kwargs["stderr"]), (subprocess.DEVNULL, subprocess.DEVNULL))
            self.assertEqual(kwargs["cwd"], str(self.root / "source"))
            return types.SimpleNamespace(returncode=0, stdout=CIPHER)
        with patch.object(m.subprocess, "run", side_effect=run):
            first = m.state_key(STACK, str(self.root / "source"))
            second = m.state_key(STACK, str(self.root / "source"))
        self.assertEqual((first, second, len(calls)), (CIPHER, CIPHER, 1))
        # After the role run installs it, the installed file is the answer.
        m.exclusive(self.root / "keys" / (STACK + ".sops.yaml"), CIPHER)
        with patch.object(m.subprocess, "run") as never:
            self.assertEqual(m.state_key(STACK, str(self.root / "source")), CIPHER)
            never.assert_not_called()

    def test_the_state_key_job_never_makes_a_second_key_or_prints_plain_text(self):
        source = str(self.root / "source")
        for stdout, code in ((b"passphrase: synthetic-plain\n", 0), (b"", 1), (CIPHER + b"other: synthetic-plain\n", 0)):
            with self.subTest(stdout=stdout), tempfile.TemporaryDirectory() as job, patch.object(m, "JOB", Path(job) / "job"):
                with patch.object(m.subprocess, "run", return_value=types.SimpleNamespace(returncode=code, stdout=stdout)) as run:
                    with self.assertRaises(m.Refused):
                        m.state_key(STACK, source)
                    # The reserved file stays, so the next run makes no key.
                    with self.assertRaises(m.Refused):
                        m.state_key(STACK, source)
                    self.assertEqual(run.call_count, 1)
        # Main already holds the key: a role run installs it; this job makes none.
        held = self.root / "source/secrets/tofu-state"; held.mkdir(parents=True)
        (held / (STACK + ".sops.yaml")).write_bytes(CIPHER)
        with patch.object(m.subprocess, "run") as never, self.assertRaises(m.Refused):
            m.state_key(STACK, source)
        never.assert_not_called()

    def test_keys_mints_the_fixed_scopes_only_for_a_missing_file_and_never_adds_to_one(self):
        minted = []
        def popen(argv, **kwargs):
            self.assertEqual(argv[:3], [m.MINT, "--job-approval", "mint"])
            self.assertEqual((kwargs["stdin"], kwargs["stdout"], kwargs["stderr"]), (subprocess.DEVNULL,) * 3)
            self.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "LANG": "C.UTF-8"})
            minted.append(argv[3:])
            return types.SimpleNamespace(pid=77, wait=lambda: 0)
        bucket = "arcforge-platform-tfstate-" + STACK
        want = {
            "plan": ["platform-clawrouter-access-plan", "--perm", "Access: Apps and Policies Read", "--perm", "Access: Service Tokens Read",
                     "--perm", "Workers R2 Storage Bucket Item Read", "--bucket", bucket, "--ttl", "90d",
                     "--allow-ip", "194.195.127.214/32", "--env-file", str(self.root / "plan" / (STACK + ".env")), "--fields", "cf,s3"],
            "apply": ["platform-clawrouter-access-apply", "--perm", "Access: Apps and Policies Write", "--perm", "Access: Service Tokens Write",
                      "--perm", "Workers R2 Storage Bucket Item Write", "--bucket", bucket, "--ttl", "90d",
                      "--allow-ip", "194.195.127.214/32", "--env-file", str(self.root / "apply" / (STACK + ".env")), "--fields", "cf,s3"],
        }
        with patch.object(m.subprocess, "Popen", side_effect=popen), contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()) as err:
            m.keys(STACK)
        self.assertEqual(minted, [want["plan"], want["apply"]])
        self.assertIn("approval process 77", err.getvalue())
        self.assertNotIn("--any-ip", str(minted))
        # A run that stopped after the plan key goes on at the apply key only.
        del minted[:]
        full = b"CLOUDFLARE_API_TOKEN=synthetic-a\nAWS_ACCESS_KEY_ID=synthetic-b\nAWS_SECRET_ACCESS_KEY=synthetic-c\n"
        m.exclusive(self.root / "plan" / (STACK + ".env"), full)
        with patch.object(m.subprocess, "Popen", side_effect=popen), contextlib.redirect_stdout(io.StringIO()) as out, \
             contextlib.redirect_stderr(io.StringIO()):
            m.keys(STACK)
        self.assertEqual(minted, [want["apply"]])
        self.assertNotIn("synthetic-", out.getvalue())
        # A file with other names is never added to, and nothing is minted.
        del minted[:]
        m.exclusive(self.root / "apply" / (STACK + ".env"), b"CLOUDFLARE_API_TOKEN=synthetic-a\n")
        with patch.object(m.subprocess, "Popen", side_effect=popen), self.assertRaises(m.Refused):
            m.keys(STACK)
        self.assertEqual(minted, [])

    def test_a_mint_that_was_not_approved_stops_the_job(self):
        child = types.SimpleNamespace(pid=5, wait=lambda: 1)
        with patch.object(m.subprocess, "Popen", return_value=child) as popen, contextlib.redirect_stderr(io.StringIO()), \
             self.assertRaises(m.Refused):
            m.keys(STACK)
        self.assertEqual(popen.call_count, 1)
        self.assertFalse((self.root / "apply" / (STACK + ".env")).exists())


if __name__ == "__main__":
    unittest.main()
