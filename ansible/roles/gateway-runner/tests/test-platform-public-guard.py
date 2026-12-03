#!/usr/bin/env python3
"""Synthetic custody/source boundary proof; no live keys, customer data or APIs."""
import contextlib
import copy
import io
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import types
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parents[1] / "files"
ROOT = FILES.parents[3]


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


pg = load("public_guard_test", FILES / "platform-public-guard")
deny = load("deny_test", ROOT / "scripts/public-guard/denylist.py")
KEY = "01" * 32
SHA = "a" * 40
# Independent known answer: HMAC-SHA256, truncated to 128 bits, synthetic key.
EXPECTED = (
    "# Keyed-hash deny list (scripts/public-guard/denylist.py). No names here:\n"
    "# each line is HMAC-SHA256 of one folded term. Rebuild with `denylist.py build`.\n"
    "key-check fa18761e7bbd48bdb57053d666d238c2\n"
    "329a915278b6d969f3035cb405bbe79d\n"
    "3feb50a7ac89e3a64f038f988874d874\n"
).encode()


def stored(key=KEY):
    return {"data": {"data": {"key": key}, "metadata": {
        "version": 1, "destroyed": False, "deletion_time": ""}}}


class Custody(unittest.TestCase):
    def test_create_once_and_keep_same_key(self):
        value, calls = None, []
        def request(method, path, body=None, missing=False):
            nonlocal value
            calls.append((method, path, body))
            self.assertEqual(path, pg.CUSTODY)
            if method == "POST":
                self.assertIsNone(value)
                self.assertEqual(body["options"], {"cas": 0})
                value = stored(body["data"]["key"])
                return {}
            return value
        with mock.patch.object(pg.secrets, "token_hex", return_value=KEY) as random:
            self.assertEqual(pg.custody(request, True), bytes.fromhex(KEY))
            self.assertEqual(pg.custody(request, True), bytes.fromhex(KEY))
            random.assert_called_once_with(32)
        self.assertEqual(sum(c[0] == "POST" for c in calls), 1)

    def test_missing_read_does_not_initialize(self):
        request = mock.Mock(return_value=None)
        with self.assertRaises(pg.Refused): pg.custody(request)
        request.assert_called_once_with("GET", pg.CUSTODY, missing=True)

    def test_deleted_or_racing_custody_cas_refusal_is_not_retried(self):
        request = mock.Mock(side_effect=[None, ValueError("synthetic CAS refusal")])
        with self.assertRaises(ValueError): pg.custody(request, True)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.args[2]["options"], {"cas": 0})

    def test_malformed_replaced_deleted_and_destroyed_are_not_overwritten(self):
        for mutation in (lambda v: v["data"]["data"].update(key="bad"),
                         lambda v: v["data"]["metadata"].update(version=2),
                         lambda v: v["data"]["metadata"].update(version=True),
                         lambda v: v["data"]["metadata"].update(deletion_time="synthetic-date"),
                         lambda v: v["data"]["metadata"].update(destroyed=True),
                         lambda v: v["data"]["data"].update(extra="unexpected")):
            value = stored(); mutation(value)
            request = mock.Mock(return_value=value)
            with self.assertRaises(pg.Refused): pg.custody(request, True)
            self.assertEqual(request.call_count, 1)


class EntryPoint(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.config = self.base / "runner.json"
        self.config.write_text('{"repo":"arcforgelabs/platform"}')
        self.value = None
        self.calls = []
        self.fail_revoke = False
        self.bad_source = False
        self.public = False
        self.branch_refused = False
        self.committed = EXPECTED
        self.stdout_bytes = io.BytesIO()
        self.out = io.TextIOWrapper(self.stdout_bytes, encoding="utf-8", write_through=True)
        self.stderr = io.StringIO()
        self.rs = types.SimpleNamespace(CONFIG=str(self.config), LIBEXEC="/synthetic/libexec",
                                       LOCK_DIR=str(self.base), ROLE_LOCK="gateway-role")
        self.rs.host_lock = mock.Mock(side_effect=[31, 32] * 20)
        self.rs.resolve = mock.Mock(side_effect=self.resolve)
        self.rs.unpack = mock.Mock(side_effect=self.unpack)
        self.rs.installed_source = lambda: types.SimpleNamespace(checkout=lambda sha, dest: self.unpack(None, dest, ("arcforgelabs-platform-" + sha,)))
        self.tokens = types.SimpleNamespace(
            repos=mock.Mock(return_value={"code": pg.REPO, "data": pg.REPO}),
            installation_token=mock.Mock(return_value="synthetic-token"),
            github=mock.Mock(side_effect=self.github))
        self.source = types.SimpleNamespace(tarball=mock.Mock(side_effect=lambda *args: io.BytesIO()))
        self.gateway = types.SimpleNamespace(openbao=self.openbao)
        self.rs.load = mock.Mock(side_effect=self.installed)
        real_directory = pg.private_directory
        actual_uid = pg.os.getuid()
        def fixture_directory(path):
            with mock.patch.object(pg.os, "geteuid", return_value=actual_uid):
                return real_directory(path)
        for patch in (mock.patch.object(pg, "WORK", self.base / "artifacts"),
                      mock.patch.object(pg, "load", return_value=self.rs),
                      mock.patch.object(pg, "private_directory", side_effect=fixture_directory),
                      mock.patch.object(pg.os, "geteuid", return_value=0),
                      mock.patch.object(pg.os, "close"),
                      mock.patch.object(pg.os, "umask"),
                      mock.patch.object(pg.secrets, "token_hex", return_value=KEY)):
            patch.start(); self.addCleanup(patch.stop)

    def resolve(self, github, repo, token, sha, trains):
        self.assertFalse(trains)
        self.assertEqual((repo, sha), (pg.REPO, SHA))
        if self.branch_refused: raise ValueError("synthetic private branch")
        return sha

    def github(self, method, path, token):
        self.assertEqual((method, path), ("GET", "/repos/arcforgelabs/platform"))
        return {"full_name": pg.REPO, "private": not self.public, "default_branch": "main"}

    def installed(self, name, path):
        if name == "platform_github_token": return self.tokens
        if name == "platform_plan_source": return self.source
        if name == "platform_customer_gateway": return self.gateway
        if name == "platform_public_denylist": return deny
        self.fail("unexpected installed module")

    def unpack(self, stream, dest, tops):
        root = Path(dest)
        for folder in (root / "customers", root / "scripts/public-guard", (root / pg.RELATIVE).parent):
            folder.mkdir(parents=True, exist_ok=True)
        (root / "customers/deny-terms.txt").write_text("Synthetic Orchard\n")
        (root / "customers/synthetic.yaml").write_text("display_name: Synthetic Company\n")
        shutil.copyfile(ROOT / "scripts/public-guard/denylist.py", root / "scripts/public-guard/denylist.py")
        (root / "scripts/public-guard/deny-hashes.txt").write_bytes(self.committed)
        (root / pg.RELATIVE).write_bytes(b"mismatch" if self.bad_source else (FILES / "platform-public-guard").read_bytes())

    @contextlib.contextmanager
    def openbao(self):
        yield self.request
        if self.fail_revoke: raise ValueError("synthetic-private-error")

    def request(self, method, path, body=None, missing=False):
        self.calls.append((method, path, copy.deepcopy(body)))
        self.assertEqual(path, pg.CUSTODY)
        if method == "POST":
            self.assertIsNone(self.value)
            self.value = stored(body["data"]["key"])
            return {}
        return self.value

    def invoke(self, mode, sha=SHA):
        self.stdout_bytes.seek(0); self.stdout_bytes.truncate()
        self.stderr.seek(0); self.stderr.truncate()
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.stderr):
            code = pg.main([mode, sha])
        return code, self.stdout_bytes.getvalue(), self.stderr.getvalue()

    def test_prepare_repeat_list_and_verify_real_entrypoint(self):
        code, data, error = self.invoke("prepare")
        self.assertEqual(code, 0, error)
        receipt = json.loads(data)
        self.assertEqual(receipt["operation"], "prepare")
        self.assertNotIn(KEY, data.decode())
        self.assertNotIn("Synthetic", data.decode())
        artifact = pg.artifact_path(SHA)
        self.assertEqual(artifact.read_bytes(), self.committed)
        self.assertEqual(artifact.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.invoke("prepare")[0], 0)
        self.assertEqual(sum(c[0] == "POST" for c in self.calls), 1)
        calls = len(self.calls)
        self.assertEqual(self.invoke("list")[:2], (0, self.committed))
        self.assertEqual(len(self.calls), calls)  # Retrieval never reads a key.
        self.assertEqual(self.invoke("verify")[0], 0)
        self.assertEqual(self.tokens.installation_token.call_args, mock.call({"contents": "read"}, repo="platform"))

    def test_wrong_key_or_incomplete_committed_list_refuses(self):
        self.value = stored()
        for committed in (deny.build(bytes.fromhex("02" * 32), ["Synthetic Orchard"]).encode(),
                          deny.build(bytes.fromhex(KEY), ["Synthetic Orchard"]).encode()):
            self.committed = committed
            code, data, error = self.invoke("verify")
            self.assertEqual(code, 1); self.assertEqual(data, b"")
            self.assertIn("does not match", error)
            self.assertFalse(any(c[0] == "POST" for c in self.calls))

    def test_revocation_failure_exposes_no_output_or_artifact(self):
        self.fail_revoke = True
        code, data, error = self.invoke("prepare")
        self.assertEqual((code, data), (1, b""))
        self.assertNotIn("synthetic-private-error", error)
        self.assertFalse(pg.artifact_path(SHA).exists())
        self.assertIsNotNone(self.value)  # Partial custody retained, not rotated.
        self.fail_revoke = False
        self.assertEqual(self.invoke("prepare")[0], 0)
        self.assertEqual(sum(c[0] == "POST" for c in self.calls), 1)

    def test_source_mismatch_nonmain_and_public_refuse_before_key(self):
        for field in ("bad_source", "branch_refused", "public"):
            setattr(self, field, True)
            self.assertEqual(self.invoke("prepare")[0], 1)
            self.assertEqual(self.calls, [])
            setattr(self, field, False)

    def test_secret_and_activate_are_blocked_without_tokens_or_custody(self):
        for mode, permission in (("secret", "Environments:write"), ("activate", "Variables:write")):
            code, data, error = self.invoke(mode)
            self.assertEqual((code, data), (1, b""))
            self.assertIn(permission, error)
        self.tokens.installation_token.assert_not_called()
        self.assertEqual(self.calls, [])
        self.rs.host_lock.assert_not_called()

    def test_cli_rejects_paths_aliases_flags_and_nonroot(self):
        for mode, sha in (("prepare", "main"), ("list", "../" + SHA), ("unknown", SHA), ("prepare", "A" * 40)):
            self.assertEqual(self.invoke(mode, sha)[0], 1)
        with mock.patch.object(pg.os, "geteuid", return_value=1000):
            self.assertEqual(self.invoke("prepare")[0], 1)
        self.rs.host_lock.assert_not_called()


class Artifact(unittest.TestCase):
    def test_plain_digest_format_and_no_overwrite(self):
        good = deny.build(bytes.fromhex(KEY), ["Synthetic Orchard"]).encode()
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(pg, "WORK", Path(directory)):
            pg.save_artifact(SHA, good)
            pg.save_artifact(SHA, good)
            other = deny.build(bytes.fromhex(KEY), ["Other Synthetic Orchard"]).encode()
            with self.assertRaises(pg.Refused): pg.save_artifact(SHA, other)
            self.assertEqual(pg.artifact_path(SHA).read_bytes(), good)
            for value in (good + b"Synthetic Orchard\n", good.replace(b"key-check ", b"private "), good[:-1], b"", good + b"\xff"):
                with self.assertRaises(pg.Refused): pg.valid_artifact(value)

    def test_input_symlinks_and_unsafe_artifact_directory_refuse(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory); (base / "source").write_text("synthetic")
            (base / "link").symlink_to(base / "source")
            with self.assertRaises(pg.Refused): pg.plain(base / "link")
            base.chmod(0o755)
            with self.assertRaises(pg.Refused): pg.private_directory(base)


if __name__ == "__main__":
    unittest.main()
