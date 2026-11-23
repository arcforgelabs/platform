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

    def test_the_table_holds_fixed_groups_and_the_register_row_exists(self):
        self.assertEqual(sorted(m.STACKS), sorted([STACK, "chatwoot-host", "clawrouter-router", "ci-runner", "website"]))
        for stack, kinds in m.STACKS.items():
            self.assertLessEqual({"apply", "plan"}, set(kinds))
            self.assertLessEqual(set(kinds), {"apply", "plan", "zone", "github", "upload"})
            self.assertTrue(all(p.endswith(" Read") for p in kinds["plan"]))
            # The apply token holds the Write form of each plan group. Only
            # the login methods group may stay Read: a stack that looks up
            # "Arc Forge sign-in" must not get the right to change it.
            self.assertEqual(len(kinds["plan"]), len(kinds["apply"]))
            for read, apply in zip(kinds["plan"], kinds["apply"]):
                if apply == read:
                    self.assertEqual(read, "Access: Organizations, Identity Providers, and Groups Read")
                else:
                    self.assertEqual(apply, read[:-5] + " Write")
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

    def batch(self, approve=True, stop_at=None, code=1):
        """A stand-in for `mint-token --job-approval batch`: its protocol, and the file a mint writes."""
        test = self
        class Child:
            pid = 77
            def __init__(self, argv, **kwargs):
                test.assertEqual(argv, [m.MINT, "--job-approval", "batch"])
                test.assertEqual((kwargs["stdin"], kwargs["stdout"], kwargs["stderr"]),
                                 (subprocess.PIPE, subprocess.PIPE, subprocess.DEVNULL))
                test.assertEqual(kwargs["env"], {"PATH": "/fixed/bin", "LANG": "C.UTF-8"})
                test.children.append(self)
                self.steps, self.ran, self.out, self.closed, self.returncode = None, [], [], False, None
                self.stdin = self.stdout = self
            def write(self, data):
                if self.closed:
                    raise ValueError("closed")
                if self.steps is None:
                    self.steps = json.loads(data)
                    self.out.append(json.dumps({"batch_ready": len(self.steps)}) if approve else "")
                    return
                test.assertEqual(data, b"next\n")
                step = self.steps[len(self.ran)]
                if len(self.ran) + 1 == stop_at:
                    self.out.append("")
                    return
                self.ran.append(step)
                if step[0] == "mint":
                    m.exclusive(Path(step[step.index("--env-file") + 1]),
                                b"CLOUDFLARE_API_TOKEN=synthetic-a\nAWS_ACCESS_KEY_ID=synthetic-b\nAWS_SECRET_ACCESS_KEY=synthetic-c\n")
                self.out.append(json.dumps({"batch_step": len(self.ran), "of": len(self.steps), "done": step[0]}))
            def flush(self):
                pass
            def readline(self):
                return (self.out.pop(0) + "\n").encode() if self.out and self.out[0] else b""
            def close(self):
                self.closed = True
            def wait(self):
                self.returncode = 0 if approve and stop_at is None else code
                return self.returncode
        self.children = []
        return Child

    def test_keys_mints_the_fixed_scopes_only_for_a_missing_file_under_one_approval(self):
        bucket = "arcforge-platform-tfstate-" + STACK
        want = {
            "plan": ["mint", "platform-clawrouter-access-plan", "--perm", "Access: Apps and Policies Read", "--perm", "Access: Service Tokens Read",
                     "--perm", "Workers R2 Storage Bucket Item Read", "--bucket", bucket, "--ttl", "90d",
                     "--allow-ip", "194.195.127.214/32", "--env-file", str(self.root / "plan" / (STACK + ".env")), "--fields", "cf,s3"],
            "apply": ["mint", "platform-clawrouter-access-apply", "--perm", "Access: Apps and Policies Write", "--perm", "Access: Service Tokens Write",
                      "--perm", "Workers R2 Storage Bucket Item Write", "--bucket", bucket, "--ttl", "90d",
                      "--allow-ip", "194.195.127.214/32", "--env-file", str(self.root / "apply" / (STACK + ".env")), "--fields", "cf,s3"],
        }
        def revoke(kind):
            return ["revoke", f"platform-clawrouter-access-{kind}", "--only-ip", "194.195.127.214/32", "--missing-ok"]
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()) as err:
            m.keys(STACK)
        self.assertEqual(len(self.children), 1)
        self.assertEqual(self.children[0].ran, [revoke("plan"), want["plan"], revoke("apply"), want["apply"]])
        lines = [l for l in err.getvalue().splitlines() if "approval" in l]
        self.assertEqual(lines[0], "platform-stack-setup: approval process 77")
        self.assertEqual(lines[1:], ["platform-stack-setup: this one approval covers step 1 of 4: revoke platform-clawrouter-access-plan",
                                     "platform-stack-setup: this one approval covers step 2 of 4: mint platform-clawrouter-access-plan",
                                     "platform-stack-setup: this one approval covers step 3 of 4: revoke platform-clawrouter-access-apply",
                                     "platform-stack-setup: this one approval covers step 4 of 4: mint platform-clawrouter-access-apply"])
        self.assertNotIn("--any-ip", str(self.children[0].steps))
        # A run that stopped after the plan key goes on at the apply key only.
        (self.root / "apply" / (STACK + ".env")).unlink()
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()) as out, \
             contextlib.redirect_stderr(io.StringIO()):
            m.keys(STACK)
        self.assertEqual(self.children[0].ran, [revoke("apply"), want["apply"]])
        self.assertNotIn("synthetic-", out.getvalue())
        # Both files there: no approval at all.
        with patch.object(m.subprocess, "Popen", self.batch()), contextlib.redirect_stdout(io.StringIO()):
            m.keys(STACK)
        self.assertEqual(self.children, [])
        # A file with other names is never added to, and nothing asks for an approval.
        (self.root / "apply" / (STACK + ".env")).unlink()
        m.exclusive(self.root / "apply" / (STACK + ".env"), b"CLOUDFLARE_API_TOKEN=synthetic-a\n")
        with patch.object(m.subprocess, "Popen", self.batch()), self.assertRaises(m.Refused):
            m.keys(STACK)
        self.assertEqual(self.children, [])

    def test_website_keys_add_zone_github_and_one_upload_key_to_both_files(self):
        files = {k: self.root / k / "website.env" for k in ("plan", "apply")}
        upload = self.root / "plan" / "website-upload.env"
        Child = self.batch()
        class Upload(Child):
            def write(self, data):
                super().write(data)
                step = self.ran[-1] if self.ran else None
                # The upload mint writes its own file: the S3 pair only.
                if step and step[1] == "arcforge-website-upload" and step[0] == "mint" and upload.exists():
                    upload.unlink()
                    m.exclusive(upload, b"TF_VAR_upload_access_key_id=synthetic-d\nTF_VAR_upload_secret_access_key=synthetic-e\n")
        self.children = []
        with patch.object(m.subprocess, "Popen", Upload), contextlib.redirect_stdout(io.StringIO()) as out, \
             contextlib.redirect_stderr(io.StringIO()):
            m.keys("website")
        steps = self.children[0].ran
        self.assertEqual([s[:2] for s in steps], [["revoke", "platform-website-plan"], ["mint", "platform-website-plan"],
                                                  ["revoke", "platform-website-apply"], ["mint", "platform-website-apply"],
                                                  ["revoke", "arcforge-website-upload"], ["mint", "arcforge-website-upload"]])
        plan, apply, up = steps[1], steps[3], steps[5]
        for step, right in ((plan, "Read"), (apply, "Write")):
            self.assertEqual(step[step.index("--zone-name") + 1], "arcforge.au")
            self.assertIn("Zone Read", step)
            self.assertIn(f"GITHUB_APP_PERMISSIONS=website:secrets={right.lower()}", step)
            self.assertNotIn("--any-ip", step)
        self.assertIn("Workers Routes Write", apply); self.assertNotIn("Workers Routes Write", plan)
        self.assertEqual(up[up.index("--bucket") + 1], "arcforge-website")
        self.assertIn("--any-ip", up); self.assertNotIn("Zone Read", up)
        self.assertEqual(up[up.index("--s3-names") + 1], "TF_VAR_upload_access_key_id,TF_VAR_upload_secret_access_key")
        # Both files end with the same upload pair; the upload file is gone.
        for path in files.values():
            text = path.read_bytes()
            self.assertTrue(text.endswith(b"TF_VAR_upload_access_key_id=synthetic-d\nTF_VAR_upload_secret_access_key=synthetic-e\n"))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(upload.exists())
        self.assertNotIn("synthetic-", out.getvalue())

    def test_website_part_made_files_are_refused_before_any_approval(self):
        m.exclusive(self.root / "plan" / "website.env", b"CLOUDFLARE_API_TOKEN=synthetic-a\n")
        with patch.object(m.subprocess, "Popen", self.batch()), self.assertRaises(m.Refused):
            m.keys("website")
        self.assertEqual(self.children, [])

    def test_a_stop_names_its_step_and_exit_code_and_runs_no_later_step(self):
        for approve, stop_at, code, where, left in (
                (False, None, 1, "at the approval, before step 1", "the token can still exist"),  # step 1 is a revoke
                (True, 2, 3, "at step 2 of 4 (mint)", "a token can exist with no key file"),
                (True, 1, 1, "at step 1 of 4 (revoke)", "the token can still exist")):
            with self.subTest(stop_at=stop_at), patch.object(m.subprocess, "Popen", self.batch(approve, stop_at, code)), \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(m.Stopped) as stopped:
                m.keys(STACK)
            text = str(stopped.exception)
            self.assertIn(where, text); self.assertIn(f"exit {code}", text); self.assertIn(left, text)
            child = self.children[0]
            self.assertTrue(child.closed)
            self.assertFalse(any(step[0] == "mint" for step in child.ran))
            self.assertFalse((self.root / "plan" / (STACK + ".env")).exists())
            self.assertFalse((self.root / "apply" / (STACK + ".env")).exists())
        batch = m.Batch([["revoke", "a"], ["mint", "a"]])
        with self.assertRaises(m.Refused):
            batch.step(["mint", "a"])
        self.assertIsNone(batch.child)


if __name__ == "__main__":
    unittest.main()
