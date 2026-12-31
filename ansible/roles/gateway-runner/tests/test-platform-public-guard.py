#!/usr/bin/env python3
"""Synthetic custody/source boundary proof; no live keys, customer data or APIs."""
import contextlib
import base64
import copy
import ctypes
import hashlib
import io
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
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
reader = load("environment_test", FILES / "platform-reviewed-plan")
KEY = "01" * 32
SHA = "a" * 40
SECRET_BASE = "/repositories/23/environments/leak-guard/secrets"
SECRET_PATH = SECRET_BASE + "/PLATFORM_DENY_KEY"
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


class ReleaseSource(unittest.TestCase):
    def test_only_the_approved_platform_workflow_can_publish(self):
        self.assertFalse((ROOT / 'extensions/artifact-review').exists())
        self.assertFalse((ROOT / pg.PROOF_PATH).exists())
        publishers = []
        for workflow in (ROOT / '.github/workflows').glob('*.y*ml'):
            source = workflow.read_text()
            for marker in ('clawhub/.github/workflows/package-publish.yml',
                           'CLAWHUB_RELEASE_TOKEN', 'CLAWHUB_TOKEN', '--manual-override-reason'):
                self.assertNotIn(marker, source, workflow.name)
            publishers.extend([workflow.name] * source.count('clawhub package publish'))
        self.assertEqual(publishers, ['clawhub.yml'])
        workflow = (ROOT / '.github/workflows/clawhub.yml').read_text()
        self.assertIn("if: inputs.publish && github.ref == 'refs/heads/main' && "
                      "github.repository == 'arcforgelabs/platform'", workflow)
        self.assertIn('environment: clawhub-release', workflow)
        self.assertIn('id-token: write', workflow)
        self.assertIn('vars.CLAWHUB_TRUSTED_PUBLISHING', workflow)

    def test_plugin_sources_identify_platform(self):
        for name in ('fergus', 'hubspot', 'local-browser', 'maintenance', 'model-instructions', 'xero'):
            folder = 'extensions/' + name
            package = json.loads((ROOT / folder / 'package.json').read_text())
            self.assertEqual(package['repository']['url'], 'https://github.com/arcforgelabs/platform.git')
            self.assertEqual(package['repository']['directory'], folder)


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
        self.proof_installed = True
        self.remote_secret = None
        self.remote_variable = None
        self.release_calls = []
        self.secret_failure = None
        self.variable_failure = None
        self.env = dict(id=17, name="leak-guard", can_admins_bypass=False, protection_rules=[],
                        deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True))
        self.policies = [dict(type="branch", name="main")]
        self.runs = []
        self.jobs = []
        self.sodium = ctypes.CDLL("libsodium.so.23")
        self.sodium.sodium_init()
        self.pk = ctypes.create_string_buffer(32)
        self.sk = ctypes.create_string_buffer(32)
        self.assertEqual(self.sodium.crypto_box_keypair(self.pk, self.sk), 0)
        self.public_key = dict(key_id="synthetic-id", key=base64.b64encode(self.pk.raw).decode())
        shelf = self.base / "shelf/sbin"
        shelf.mkdir(parents=True)
        shutil.copyfile(FILES / "platform-reviewed-plan", shelf / "platform-reviewed-plan")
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
        self.api_request = lambda *args: self.release_api(*args)
        self.api_request.secrets_path = SECRET_BASE
        real_directory = pg.private_directory
        real_receipt = pg.receipt
        actual_uid = pg.os.getuid()
        def fixture_directory(path):
            with mock.patch.object(pg.os, "geteuid", return_value=actual_uid):
                return real_directory(path)
        def fixture_receipt(name, value=None):
            with mock.patch.object(pg.os, "geteuid", return_value=actual_uid):
                return real_receipt(name, value)
        # Exercise the historical receipt checks with a synthetic retired source.
        sources = {name: hashlib.sha256(b"historical fixture").hexdigest() for name in pg.PROOF_SOURCES}
        for patch in (mock.patch.object(pg, "PROOF_SOURCES", sources),
                      mock.patch.object(pg, "WORK", self.base / "artifacts"),
                      mock.patch.object(pg, "TOOLS", str(shelf.parent)),
                      mock.patch.object(pg, "api", return_value=self.api_request),
                      mock.patch.object(pg, "load", return_value=self.rs),
                      mock.patch.object(pg, "private_directory", side_effect=fixture_directory),
                      mock.patch.object(pg, "receipt", side_effect=fixture_receipt),
                      mock.patch.object(pg.os, "geteuid", return_value=0),
                      mock.patch.object(pg.os, "close"),
                      mock.patch.object(pg.os, "umask"),
                      mock.patch.object(pg.secrets, "token_hex", side_effect=lambda n: KEY if n == 32 else "03" * n)):
            patch.start(); self.addCleanup(patch.stop)

    def resolve(self, github, repo, token, sha, trains):
        self.assertFalse(trains)
        self.assertEqual((repo, sha), (pg.REPO, SHA))
        if self.branch_refused: raise ValueError("synthetic private branch")
        return sha

    def github(self, method, path, token):
        self.assertEqual((method, path), ("GET", "/repos/arcforgelabs/platform"))
        return {"id": 23, "full_name": pg.REPO, "private": not self.public, "default_branch": "main"}

    def installed(self, name, path):
        if name == "platform_github_token": return self.tokens
        if name == "platform_plan_source": return self.source
        if name == "platform_customer_gateway": return self.gateway
        if name == "platform_public_denylist": return deny
        if name == "platform_public_environment": return reader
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
        shutil.copyfile(FILES / "platform-reviewed-plan", root / "ansible/roles/gateway-runner/files/platform-reviewed-plan")
        if self.proof_installed:
            for relative in pg.PROOF_SOURCES:
                proof = root / relative
                proof.parent.mkdir(parents=True, exist_ok=True)
                proof.write_bytes(b"historical fixture")

    def release_api(self, method, path, body=None):
        self.release_calls.append((method, path, copy.deepcopy(body)))
        if method == "PUT":
            self.assertEqual(path, SECRET_PATH)
            self.assertIsNotNone(pg.receipt("placement-intent"))  # before effect
            self.assertEqual(set(body), {"encrypted_value", "key_id"})
            cipher = base64.b64decode(body["encrypted_value"])
            plaintext = ctypes.create_string_buffer(len(cipher) - 48)
            self.sodium.crypto_box_seal_open.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_ulonglong, ctypes.c_void_p, ctypes.c_void_p]
            self.assertEqual(self.sodium.crypto_box_seal_open(plaintext, cipher, len(cipher), self.pk, self.sk), 0)
            self.assertEqual(plaintext.raw, KEY.encode())
            if self.secret_failure == "before": raise OSError("synthetic-private-error")
            self.remote_secret = dict(name="PLATFORM_DENY_KEY", created_at="2026-12-03T00:00:00Z", updated_at="2026-12-03T00:00:00Z")
            if self.secret_failure == "after": raise OSError("synthetic-private-error")
            return None
        if method in ("POST", "PATCH"):
            self.assertIsNotNone(pg.receipt("activation-intent"))
            self.assertEqual(path, f"/repos/{pg.REPO}/actions/variables" if method == "POST" else pg.VARIABLE_PATH)
            self.assertEqual(body, {"name": "LEAK_GUARD", "value": "on"})
            if self.variable_failure == "before": raise OSError("synthetic-private-error")
            self.remote_variable = dict(body, created_at="2026-12-03T00:00:02Z", updated_at="2026-12-03T00:00:02Z")
            if self.variable_failure == "after": raise OSError("synthetic-private-error")
            return None
        self.assertEqual(method, "GET")
        if path == reader.BASE.removeprefix(pg.API) + "?per_page=100&page=1":
            return dict(total_count=1, environments=[dict(name="leak-guard")])
        if path == pg.ENV_PATH: return copy.deepcopy(self.env)
        if path == reader.POLICIES.removeprefix(pg.API) + "?per_page=100&page=1":
            return dict(total_count=len(self.policies), branch_policies=copy.deepcopy(self.policies))
        if path == SECRET_BASE + "?per_page=100&page=1":
            return dict(total_count=int(self.remote_secret is not None), secrets=[copy.deepcopy(self.remote_secret)] if self.remote_secret else [])
        if path == SECRET_PATH: return copy.deepcopy(self.remote_secret)
        if path == SECRET_BASE + "/public-key": return self.public_key
        if path == f"/repos/{pg.REPO}/actions/variables?per_page=100&page=1":
            return dict(total_count=int(self.remote_variable is not None), variables=[copy.deepcopy(self.remote_variable)] if self.remote_variable else [])
        if path == pg.VARIABLE_PATH: return copy.deepcopy(self.remote_variable)
        if path.startswith(f"/repos/{pg.REPO}/actions/workflows/plugin-clawhub-release.yml/runs?"):
            return dict(total_count=len(self.runs), workflow_runs=copy.deepcopy(self.runs))
        if path == f"/repos/{pg.REPO}/actions/runs/27": return copy.deepcopy(self.runs[0])
        if path == f"/repos/{pg.REPO}/actions/runs/27/jobs?filter=all&per_page=100&page=1":
            return dict(total_count=len(self.jobs), jobs=copy.deepcopy(self.jobs))
        self.fail("unexpected release endpoint: " + path)

    def successful_proof(self):
        self.runs = [dict(id=27, workflow_id=9, display_title=pg.PROOF_TITLE, head_sha=SHA,
            head_branch="main", path=pg.PROOF_PATH, event="workflow_dispatch", status="completed",
            conclusion="success", run_attempt=1, repository=dict(full_name=pg.REPO),
            head_repository=dict(full_name=pg.REPO), created_at="2026-12-03T00:00:01Z")]
        self.jobs = [dict(id=37, run_id=27, name="pack", head_sha=SHA, conclusion="success", status="completed",
            steps=[dict(name=pg.PROOF_STEP, conclusion="success", status="completed")])]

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

    def test_secret_and_activate_never_initialize_missing_custody(self):
        for mode in ("secret", "activate"):
            code, data, error = self.invoke(mode)
            self.assertEqual((code, data), (1, b""))
            self.assertIn("prepare first", error)
        self.assertFalse(any(c[0] == "POST" for c in self.calls))
        self.assertEqual(self.release_calls, [])

    def test_release_refuses_changed_helper_reader_and_split_source(self):
        self.value = stored()
        self.bad_source = True
        for mode in ("secret", "activate"):
            self.assertEqual(self.invoke(mode)[0], 1)
        self.assertEqual(self.calls, [])
        self.bad_source = False
        installed_reader = Path(pg.TOOLS) / "sbin/platform-reviewed-plan"
        installed_reader.write_text("synthetic mismatch")
        self.assertIn("installed environment reader differs", self.invoke("secret")[2])
        self.assertEqual(self.release_calls, [])
        self.tokens.repos.return_value = {"code": pg.REPO, "data": "other/repo"}
        self.assertIn("fixed Platform private merged source", self.invoke("secret")[2])
        self.assertEqual(self.release_calls, [])

    def test_bad_public_key_refuses_before_reservation_or_effect(self):
        self.value = stored()
        self.public_key["key"] = base64.b64encode(b"short").decode()
        self.assertEqual(self.invoke("secret")[0], 1)
        self.assertIsNone(pg.receipt("placement-intent"))
        self.assertFalse(any(c[0] == "PUT" for c in self.release_calls))

    def test_place_sealed_environment_key_once_then_activate_with_real_entrypoint(self):
        self.value = stored()
        code, data, error = self.invoke("secret")
        self.assertEqual(code, 0, error)
        placed = json.loads(data)
        self.assertEqual(placed["placement_state"], "metadata-observed-key-unverified")
        self.assertEqual(self.tokens.installation_token.call_args,
            mock.call({"actions": "read", "environments": "write", "actions_variables": "read"}, repo="platform"))
        self.assertEqual(self.invoke("secret")[0], 0)
        self.assertEqual(sum(c[0] == "PUT" for c in self.release_calls), 1)
        self.assertIsNone(self.remote_variable)
        self.successful_proof()
        code, data, error = self.invoke("activate")
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(data)["activation_state"], "verified-on")
        self.assertEqual(self.tokens.installation_token.call_args,
            mock.call({"actions": "read", "environments": "read", "actions_variables": "write"}, repo="platform"))
        self.assertEqual(self.invoke("activate")[0], 0)
        self.assertEqual(sum(c[0] in ("POST", "PATCH") for c in self.release_calls), 1)
        for path in pg.WORK.iterdir():
            self.assertNotIn(KEY.encode(), path.read_bytes())
            self.assertNotIn(b"Synthetic", path.read_bytes())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_ambiguous_secret_effect_observes_without_replay(self):
        self.value = stored()
        self.secret_failure = "after"
        code, data, error = self.invoke("secret")
        self.assertEqual((code, data), (1, b""))
        self.assertNotIn("synthetic-private-error", error)
        self.assertIsNotNone(pg.receipt("placement-intent"))
        self.assertIsNone(pg.receipt("placement-observed"))
        self.secret_failure = None
        self.assertEqual(self.invoke("secret")[0], 0)
        self.assertEqual(sum(c[0] == "PUT" for c in self.release_calls), 1)
        self.assertEqual(self.invoke("activate")[0], 1)  # metadata is not key proof
        self.successful_proof()
        self.assertEqual(self.invoke("activate")[0], 0)

    def test_absent_secret_after_uncertain_put_never_retries(self):
        self.value = stored()
        self.secret_failure = "before"
        self.assertEqual(self.invoke("secret")[0], 1)
        self.secret_failure = None
        self.assertEqual(self.invoke("secret")[0], 1)
        self.assertEqual(sum(c[0] == "PUT" for c in self.release_calls), 1)

    def test_fsync_failure_stops_before_effect_and_retains_no_replay_latch(self):
        self.value = stored()
        actual = pg.os.fsync
        count = 0
        def fail_directory(fd):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError("synthetic directory fsync failure")
            return actual(fd)
        with mock.patch.object(pg.os, "fsync", side_effect=fail_directory):
            self.assertEqual(self.invoke("secret")[0], 1)
        self.assertIsNotNone(pg.receipt("placement-intent"))
        self.assertEqual(self.invoke("secret")[0], 1)
        self.assertFalse(any(c[0] == "PUT" for c in self.release_calls))

    def test_orphan_receipt_refuses_before_effect(self):
        self.value = stored()
        pg.receipt("placement-observed", {"orphan": True})
        self.assertEqual(self.invoke("secret")[0], 1)
        self.assertIsNone(pg.receipt("placement-intent"))
        self.assertFalse(any(c[0] == "PUT" for c in self.release_calls))

    def test_missing_workflow_or_failed_key_proof_never_activates(self):
        self.value = stored()
        self.assertEqual(self.invoke("secret")[0], 0)
        self.successful_proof()
        self.proof_installed = False
        self.assertIn("metadata cannot verify", self.invoke("activate")[2])
        self.proof_installed = True
        self.jobs[0]["steps"][0]["conclusion"] = "failure"
        self.assertEqual(self.invoke("activate")[0], 1)
        self.assertFalse(any(c[0] in ("POST", "PATCH") for c in self.release_calls))

    def test_unexpected_on_switch_after_placement_is_not_adopted(self):
        self.value = stored()
        self.assertEqual(self.invoke("secret")[0], 0)
        self.successful_proof()
        self.remote_variable = dict(name="LEAK_GUARD", value="on",
            created_at="2026-12-03T00:00:02Z", updated_at="2026-12-03T00:00:02Z")
        self.assertEqual(self.invoke("activate")[0], 1)
        self.assertIsNone(pg.receipt("activation-intent"))
        self.assertFalse(any(c[0] in ("POST", "PATCH") for c in self.release_calls))

    def test_wrong_branch_fork_stale_retried_or_duplicate_proof_refuses(self):
        self.value = stored()
        self.assertEqual(self.invoke("secret")[0], 0)
        mutations = [dict(head_branch="topic"), dict(head_sha="b" * 40), dict(event="pull_request"),
            dict(run_attempt=2), dict(created_at="2026-12-03T00:00:00Z"), dict(conclusion="failure"),
            dict(head_repository=dict(full_name="other/repo")), dict(display_title="other"),
            dict(display_title="plugin-clawhub-release.yml [fergus] publish"), dict(workflow_id=None)]
        for mutation in mutations:
            self.successful_proof(); self.runs[0].update(mutation)
            self.assertEqual(self.invoke("activate")[0], 1, mutation)
        self.successful_proof(); self.runs *= 2
        self.assertEqual(self.invoke("activate")[0], 1)
        self.assertFalse(any(c[0] in ("POST", "PATCH") for c in self.release_calls))

    def test_environment_bypass_tags_and_weak_policies_refuse_before_put(self):
        self.value = stored()
        for change in (dict(can_admins_bypass=True), dict(deployment_branch_policy=None)):
            original = copy.deepcopy(self.env); self.env.update(change)
            self.assertEqual(self.invoke("secret")[0], 1)
            self.env = original
        self.policies.append(dict(type="tag", name="main"))
        self.assertEqual(self.invoke("secret")[0], 1)
        self.assertFalse(any(c[0] == "PUT" for c in self.release_calls))

    def test_unexpected_existing_secret_or_switch_refuses_without_reservation(self):
        self.value = stored()
        self.remote_secret = dict(name="PLATFORM_DENY_KEY", created_at="2026-12-03T00:00:00Z", updated_at="2026-12-03T00:00:00Z")
        self.assertEqual(self.invoke("secret")[0], 1)
        self.remote_secret = None
        for value in ("on", "unexpected"):
            self.remote_variable = dict(name="LEAK_GUARD", value=value)
            self.assertEqual(self.invoke("secret")[0], 1)
        self.assertIsNone(pg.receipt("placement-intent"))
        self.assertFalse(any(c[0] == "PUT" for c in self.release_calls))

    def test_changed_secret_environment_list_or_custody_refuses(self):
        self.value = stored()
        self.assertEqual(self.invoke("secret")[0], 0)
        self.successful_proof()
        self.remote_secret["updated_at"] = "2026-12-03T00:00:01Z"
        self.assertEqual(self.invoke("activate")[0], 1)
        self.remote_secret["updated_at"] = "2026-12-03T00:00:00Z"
        self.env["id"] += 1
        self.assertEqual(self.invoke("activate")[0], 1)
        self.env["id"] -= 1
        self.value = stored("02" * 32)
        self.assertEqual(self.invoke("activate")[0], 1)
        self.value = stored(); self.committed = EXPECTED.replace(b"329a", b"329b")
        self.assertEqual(self.invoke("activate")[0], 1)
        self.assertFalse(any(c[0] in ("POST", "PATCH") for c in self.release_calls))

    def test_activation_uncertainty_reconciles_only_when_switch_is_on(self):
        self.value = stored()
        self.remote_variable = dict(name="LEAK_GUARD", value="off",
            created_at="2026-12-02T00:00:00Z", updated_at="2026-12-02T00:00:00Z")
        self.assertEqual(self.invoke("secret")[0], 0)
        self.successful_proof()
        self.variable_failure = "after"
        self.assertEqual(self.invoke("activate")[0], 1)
        self.variable_failure = None
        self.assertEqual(self.invoke("activate")[0], 0)
        self.assertEqual(sum(c[0] == "PATCH" for c in self.release_calls), 1)

    def test_activation_uncertainty_without_effect_never_retries(self):
        self.value = stored()
        self.assertEqual(self.invoke("secret")[0], 0)
        self.successful_proof()
        self.variable_failure = "before"
        self.assertEqual(self.invoke("activate")[0], 1)
        self.variable_failure = None
        self.assertEqual(self.invoke("activate")[0], 1)
        self.assertEqual(sum(c[0] == "POST" for c in self.release_calls), 1)

    def test_cli_rejects_paths_aliases_flags_and_nonroot(self):
        for mode, sha in (("prepare", "main"), ("list", "../" + SHA), ("unknown", SHA), ("prepare", "A" * 40)):
            self.assertEqual(self.invoke(mode, sha)[0], 1)
        with mock.patch.object(pg.os, "geteuid", return_value=1000):
            self.assertEqual(self.invoke("prepare")[0], 1)
        self.rs.host_lock.assert_not_called()


class Artifact(unittest.TestCase):
    def test_release_receipt_is_immutable_and_rejects_unsafe_custody(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(pg, "WORK", Path(directory)):
            pg.receipt("placement-intent", {"synthetic": True})
            with self.assertRaises(pg.Refused): pg.receipt("placement-intent", {"other": True})
            path = Path(directory) / "placement-intent.json"
            path.chmod(0o644)
            with self.assertRaises(pg.Refused): pg.receipt("placement-intent")
            (Path(directory) / "placement-observed.json").symlink_to(path)
            with self.assertRaises(pg.Refused): pg.receipt("placement-observed")

    def test_real_process_rejects_alias_paths_extra_flags_and_unknown_modes(self):
        for args in (("secret", "main"), ("activate", "../" + SHA), ("secret", SHA, "--force"),
                     ("rotate", SHA), ("secret", "A" * 40)):
            result = subprocess.run([sys.executable, "-I", str(FILES / "platform-public-guard"), *args],
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            self.assertIn("full main SHA and fixed operation required", result.stderr)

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


class Transport(unittest.TestCase):
    def test_empty_success_bodies_and_exact_write_routes(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.status = 201
        response.read.return_value = b""
        opener = mock.Mock()
        opener.open.return_value = response
        with mock.patch.object(pg.urllib.request, "build_opener", return_value=opener) as build:
            request = pg.api("synthetic-token", 23)
            self.assertIsNone(request("PUT", SECRET_PATH, {"key_id": "test", "encrypted_value": "opaque"}))
            req = opener.open.call_args.args[0]
            self.assertEqual(req.full_url, pg.API + SECRET_PATH)
            self.assertEqual(req.get_method(), "PUT")
            self.assertEqual(req.get_header("Authorization"), "Bearer synthetic-token")
            self.assertEqual(build.call_args.args[0].proxies, {})
            self.assertIs(build.call_args.args[1], pg.NoRedirect)
            self.assertIsNone(build.call_args.args[1]().redirect_request())
            response.status = 204
            self.assertIsNone(request("PATCH", pg.VARIABLE_PATH, {"name": "LEAK_GUARD", "value": "on"}))
            for method, path in (("PUT", f"/repos/{pg.REPO}/actions/secrets/PLATFORM_DENY_KEY"),
                                 ("PATCH", pg.VARIABLE_PATH + "-other"),
                                 ("POST", "/repos/other/repo/actions/variables")):
                with self.assertRaises(pg.Refused): request(method, path, {})
            self.assertEqual(opener.open.call_count, 2)

    def test_ambiguous_status_error_duplicate_json_and_large_response_do_not_retry(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.status = 204  # PUT updated something after our absent read: do not accept.
        response.read.return_value = b""
        opener = mock.Mock()
        opener.open.return_value = response
        with mock.patch.object(pg.urllib.request, "build_opener", return_value=opener):
            request = pg.api("synthetic-token", 23)
            with self.assertRaises(pg.Refused): request("PUT", SECRET_PATH, {})
            self.assertEqual(opener.open.call_count, 1)
            response.status = 200
            for body in (b'{"name":"x","name":"y"}', b'{"value":NaN}', b" " * (pg.MAX_FILE + 1)):
                response.read.return_value = body
                previous = opener.open.call_count
                with self.assertRaises(pg.Refused): request("GET", SECRET_PATH)
                self.assertEqual(opener.open.call_count, previous + 1)
            opener.open.side_effect = OSError("synthetic-error")
            previous = opener.open.call_count
            with self.assertRaises(OSError): request("GET", SECRET_PATH)
            self.assertEqual(opener.open.call_count, previous + 1)


if __name__ == "__main__":
    unittest.main()
