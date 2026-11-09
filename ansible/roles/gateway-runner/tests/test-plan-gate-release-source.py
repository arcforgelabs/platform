#!/usr/bin/env python3
"""Offline entrypoint proof: real signed OIDC, synthetic read-only GitHub/policy.

Contract owner for dormant frozen-source resolution: C=Q, independent P,
protected admitted release history/tree, unchanged legacy outputs, no effect.
No privileged fixture, provider, decryptor, sandbox or deployment is exercised.
"""
import base64
import contextlib
import copy
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
# Resolve the existing installed dependency from source, without installing it.
loader_class = importlib.machinery.SourceFileLoader

def source_loader(name, path):
    if path == "/usr/local/libexec/platform-runner/platform-github-token":
        path = str(FILES / "platform-github-token")
    return loader_class(name, path)

loader = loader_class("plan_gate", os.environ.get("PLAN_GATE_SOURCE", str(FILES / "platform-plan-gate")))
gate = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
with mock.patch.object(importlib.machinery, "SourceFileLoader", side_effect=source_loader):
    loader.exec_module(gate)

C, P, TREE, BASE, NEW_MAIN = (char * 40 for char in "abcde")
REPO = "arcforgelabs/platform"
REF = "refs/heads/release/2026.11.10"


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


class ReleaseSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.key = str(Path(cls.tmp.name) / "oidc.pem")
        subprocess.run(["openssl", "genrsa", "-out", cls.key, "2048"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        modulus = subprocess.check_output(["openssl", "rsa", "-in", cls.key, "-noout", "-modulus"])
        n = bytes.fromhex(modulus.decode().strip().split("=", 1)[1])
        cls.jwks = {"keys": [{"kid": "offline", "kty": "RSA", "alg": "RS256", "n": b64(n), "e": "AQAB"}]}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        now = int(time.time())
        self.claims = {"iss": gate.ISSUER, "aud": gate.AUDIENCE, "iat": now, "exp": now + 300,
                       "repository": REPO, "repository_owner": "arcforgelabs", "runner_environment": "self-hosted",
                       "workflow_ref": f"{REPO}/{gate.WORKFLOW}@refs/heads/main", "workflow_sha": P,
                       "sha": P, "ref": gate.MAIN, "ref_type": "branch", "event_name": "push",
                       "run_id": "123", "run_attempt": "1", "check_run_id": "456"}
        self.binding = {"repository": REPO, "releaseRef": REF, "baseSha": BASE,
                        "candidateSha": C, "candidateTree": TREE, "qualificationSha": C, "toolingSha": P}
        self.files = {gate.CONFIG: json.dumps({"repo": REPO}), gate.POLICY: json.dumps({"team": "main"}),
                      gate.APPLY_POLICY: '["team"]', gate.RUNNER_ID: "77"}
        self.api = {
            f"/repos/{REPO}/branches/main": {"name": "main", "protected": True, "commit": {"sha": NEW_MAIN}},
            f"/repos/{REPO}/contents/{gate.WORKFLOW}?ref={P}": {"type": "file", "sha": "f" * 40},
            f"/repos/{REPO}/contents/{gate.WORKFLOW}?ref={NEW_MAIN}": {"type": "file", "sha": "f" * 40},
            f"/repos/{REPO}/actions/jobs/456": {"run_id": 123, "run_attempt": 1, "name": "plan",
                                                       "status": "in_progress", "runner_id": 77},
            f"/repos/{REPO}/compare/{P}...{NEW_MAIN}": {"status": "ahead"},
            f"/repos/{REPO}/branches/release%2F2026.11.10": {
                "name": REF.removeprefix("refs/heads/"), "protected": True, "commit": {"sha": C}},
            f"/repos/{REPO}/compare/{BASE}...{C}": {"status": "ahead"},
            f"/repos/{REPO}/git/commits/{C}": {"sha": C, "tree": {"sha": TREE}},
        }

    def invoke(self, argv=None, missing=False, corrupt_signature=False):
        self.files[gate.RELEASE_SOURCES if hasattr(gate, "RELEASE_SOURCES") else "/etc/arcforge/platform/release-sources"] = json.dumps(
            {"version": 1, "sources": {"team": self.binding}})
        if missing:
            self.files.pop("/etc/arcforge/platform/release-sources")
        wire = b64(json.dumps({"alg": "RS256", "kid": "offline"}).encode()) + "." + b64(json.dumps(self.claims).encode())
        signature = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", self.key], input=wire.encode())
        if corrupt_signature:
            signature = b"x" * len(signature)
        token = wire + "." + b64(signature)

        def root_file(path, *args):
            if path not in self.files:
                raise FileNotFoundError(path)
            return self.files[path]

        def github(method, path, token):
            self.assertEqual(method, "GET")
            # A C...main lookup fails here: release divergence is intentional.
            self.assertIn(path, self.api, "unexpected or non-immutable GitHub request")
            return copy.deepcopy(self.api[path])

        out, err = io.StringIO(), io.StringIO()
        with (
                mock.patch.object(gate.os, "geteuid", return_value=0),
                mock.patch.object(gate, "root_file", side_effect=root_file),
                mock.patch.object(gate, "fetch_json", return_value=self.jwks),
                mock.patch.object(gate.token_tool, "installation_token", return_value="synthetic"),
                mock.patch.object(gate.token_tool, "github", side_effect=github),
                mock.patch.object(sys, "argv", ["platform-plan-gate", *(argv or ["--release-source", "team"])]),
                mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(token.encode()))),
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err),
        ):
            try:
                gate.main()
                code = 0
            except SystemExit as error:
                code = error.code
        return code, out.getvalue(), err.getvalue()

    def test_frozen_divergent_C_and_independent_P_survive_main_progress(self):
        code, out, err = self.invoke()
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual(result, {"kind": "arcforge.release-source/v1", **self.binding,
                                  "stack": "team", "effectAuthorized": False})
        self.assertNotIn(out.strip(), ("checkout", C, P))

    def test_missing_binding_is_closed_and_cannot_emit_a_plan_instruction(self):
        code, out, err = self.invoke(missing=True)
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("release-sources", err)

    def test_mismatched_or_incomplete_tuple_is_refused(self):
        for field, value, reason in (("qualificationSha", P, "C=Q"), ("toolingSha", C, "P does not match"),
                                     ("repository", "other/repo", "repository"), ("candidateSha", "main", "immutable"),
                                     ("releaseRef", "refs/heads/arbitrary", "fixed release")):
            with self.subTest(field=field):
                original = self.binding[field]
                self.binding[field] = value
                code, out, err = self.invoke()
                self.binding[field] = original
                self.assertEqual((code, out), (1, ""))
                self.assertIn(reason, err)
        del self.binding["candidateTree"]
        code, out, err = self.invoke()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("complete", err)

    def test_protected_history_and_exact_tree_cannot_be_asserted_by_policy_alone(self):
        branch = f"/repos/{REPO}/branches/release%2F2026.11.10"
        cases = [(branch, {"name": REF.removeprefix("refs/heads/"), "protected": False, "commit": {"sha": C}}, "unprotected"),
                 (branch, {"name": REF.removeprefix("refs/heads/"), "protected": True, "commit": {"sha": P}}, "moved"),
                 (f"/repos/{REPO}/compare/{BASE}...{C}", {"status": "diverged"}, "release history"),
                 (f"/repos/{REPO}/compare/{P}...{NEW_MAIN}", {"status": "behind"}, "P is not"),
                 (f"/repos/{REPO}/git/commits/{C}", {"sha": C, "tree": {"sha": P}}, "commit/tree")]
        for path, value, reason in cases:
            with self.subTest(reason=reason):
                old = self.api[path]
                self.api[path] = value
                code, out, err = self.invoke()
                self.api[path] = old
                self.assertEqual((code, out), (1, ""))
                self.assertIn(reason, err)

    def test_existing_signed_job_workflow_and_stack_guards_still_apply(self):
        for field, value, reason in (("runner_environment", "github-hosted", "runner_environment"),
                                     ("workflow_sha", C, "not the one on main"),
                                     ("event_name", "pull_request_target", "planned only from main")):
            with self.subTest(field=field):
                old = self.claims[field]
                self.claims[field] = value
                if field == "workflow_sha":
                    self.api[f"/repos/{REPO}/contents/{gate.WORKFLOW}?ref={C}"] = {"type": "file", "sha": C}
                code, out, err = self.invoke()
                self.claims[field] = old
                self.assertEqual((code, out), (1, ""))
                self.assertIn(reason, err)
        code, out, err = self.invoke(corrupt_signature=True)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("signature", err)
        self.api[f"/repos/{REPO}/actions/jobs/456"]["runner_id"] = 78
        self.api[f"/repos/{REPO}/actions/jobs/456"]["status"] = "completed"
        code, out, err = self.invoke()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("running now on this runner", err)

    def test_legacy_plan_and_apply_outputs_are_unchanged(self):
        code, out, err = self.invoke(["team"])
        self.assertEqual((code, out), (0, "checkout\n"), err)
        self.api[f"/repos/{REPO}/branches/main"]["commit"]["sha"] = P
        self.api[f"/repos/{REPO}/actions/jobs/456"]["name"] = "apply"
        code, out, err = self.invoke(["--apply", "team"])
        self.assertEqual((code, out), (0, P + "\n"), err)


if __name__ == "__main__":
    unittest.main()
