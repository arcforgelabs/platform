#!/usr/bin/env python3
"""Offline source-owner proof; no OIDC admission, secrets or sandbox execution."""
import copy
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import tarfile
import tempfile
import sys
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
loader_class = importlib.machinery.SourceFileLoader


def source_loader(name, path):
    if path == "/usr/local/libexec/platform-runner/platform-github-token":
        path = str(FILES / "platform-github-token")
    return loader_class(name, path)


loader = loader_class("plan_source", os.environ.get("PLAN_SOURCE_SOURCE", str(FILES / "platform-plan-source")))
source = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
with mock.patch.object(importlib.machinery, "SourceFileLoader", side_effect=source_loader):
    loader.exec_module(source)

REPO = "arcforgelabs/platform"
HEAD, BASE, MERGE, TREE = (char * 40 for char in "abcd")


class ExactPRSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / "source.tar"
        self.api = {
            f"/repos/{REPO}/pulls/787": {
                "number": 787, "state": "open", "draft": False, "merge_commit_sha": MERGE,
                "head": {"sha": HEAD, "repo": {"full_name": REPO}},
                "base": {"sha": BASE, "ref": "main", "repo": {"full_name": REPO}}},
            f"/repos/{REPO}/branches/main": {"name": "main", "protected": True, "commit": {"sha": BASE}},
            f"/repos/{REPO}/git/ref/pull/787/merge": {"ref": "refs/pull/787/merge", "object": {"type": "commit", "sha": MERGE}},
            f"/repos/{REPO}/git/commits/{MERGE}": {"sha": MERGE, "tree": {"sha": TREE},
                                                       "parents": [{"sha": BASE}, {"sha": HEAD}]},
        }
        self.mutate_on_download = None
        self.archive = io.BytesIO()
        with tarfile.open(fileobj=self.archive, mode="w:gz") as tar:
            body = b'output "candidate" { value = "exact merge source" }\n'
            member = tarfile.TarInfo(f"arcforgelabs-platform-{MERGE[:7]}/tofu/github/main.tf")
            member.size = len(body)
            tar.addfile(member, io.BytesIO(body))

    def build(self):
        def github(method, path, token):
            self.assertEqual(method, "GET")
            return copy.deepcopy(self.api[path])

        def download(repo, token, sha):
            self.assertEqual((repo, sha), (REPO, MERGE))
            if self.mutate_on_download:
                self.mutate_on_download()
            return io.BytesIO(self.archive.getvalue())

        with (mock.patch.object(source.os, "geteuid", return_value=0),
              mock.patch("builtins.open", mock.mock_open(read_data='{"repo":"arcforgelabs/platform"}')),
              mock.patch.object(source.token_tool, "installation_token", return_value="offline"),
              mock.patch.object(source.token_tool, "github", side_effect=github),
              mock.patch.object(source, "tarball", side_effect=download)):
            return source.build_exact_pr_source(787, HEAD, BASE, MERGE, TREE, str(self.out))

    def test_exact_merge_archive_and_source_binding(self):
        result = self.build()
        self.assertEqual(result, {"repository": REPO, "pullRequest": 787, "headSha": HEAD,
                                  "baseSha": BASE, "candidateSha": MERGE, "candidateTree": TREE})
        with tarfile.open(self.out) as tar:
            self.assertEqual(tar.extractfile("./tofu/github/main.tf").read(),
                             b'output "candidate" { value = "exact merge source" }\n')

    def test_changed_or_ineligible_identity_produces_no_archive(self):
        mutations = {
            "head": lambda: self.api[f"/repos/{REPO}/pulls/787"]["head"].update(sha="e" * 40),
            "base": lambda: self.api[f"/repos/{REPO}/branches/main"]["commit"].update(sha="e" * 40),
            "merge": lambda: self.api[f"/repos/{REPO}/git/ref/pull/787/merge"]["object"].update(sha="e" * 40),
            "tree": lambda: self.api[f"/repos/{REPO}/git/commits/{MERGE}"]["tree"].update(sha="e" * 40),
            "parents": lambda: self.api[f"/repos/{REPO}/git/commits/{MERGE}"].update(parents=[{"sha": HEAD}, {"sha": BASE}]),
            "fork": lambda: self.api[f"/repos/{REPO}/pulls/787"]["head"]["repo"].update(full_name="outside/platform"),
            "draft": lambda: self.api[f"/repos/{REPO}/pulls/787"].update(draft=True),
        }
        original = copy.deepcopy(self.api)
        guards = {"head": "same-repository", "base": "protected main", "merge": "merge ref",
                  "tree": "ordered base/head", "parents": "ordered base/head",
                  "fork": "same-repository", "draft": "same-repository"}
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                self.api = copy.deepcopy(original)
                mutate()
                with self.assertRaisesRegex(source.Refused, guards[name]):
                    self.build()
                self.assertFalse(self.out.exists())

    def test_move_during_download_removes_partial_output(self):
        self.mutate_on_download = lambda: self.api[f"/repos/{REPO}/pulls/787"]["head"].update(sha="e" * 40)
        with self.assertRaisesRegex(source.Refused, "same-repository"):
            self.build()
        self.assertFalse(self.out.exists())

    def test_bad_archive_cannot_survive_as_a_source(self):
        self.archive = io.BytesIO()
        with tarfile.open(fileobj=self.archive, mode="w:gz") as tar:
            member = tarfile.TarInfo("different-source/tofu/github/main.tf")
            tar.addfile(member, io.BytesIO(b""))
        with self.assertRaisesRegex(source.Refused, "top directory"):
            self.build()
        self.assertFalse(self.out.exists())

    def test_existing_output_is_never_replaced_or_removed(self):
        self.out.write_bytes(b"existing accepted source")
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual(self.out.read_bytes(), b"existing accepted source")

    def test_no_command_line_activation_or_token_mint(self):
        with (mock.patch.object(source.os, "geteuid", return_value=0),
              mock.patch.object(sys, "argv", ["platform-plan-source", "--exact-pr-source", "787"]),
              mock.patch.object(source.token_tool, "installation_token", side_effect=AssertionError("unexpected mint"))):
            with self.assertRaises(SystemExit) as refused:
                source.main()
        self.assertEqual(refused.exception.code, source.__doc__)
        self.assertFalse(self.out.exists())

    def test_missing_app_permission_fails_before_output(self):
        with mock.patch.object(source.token_tool, "installation_token", side_effect=PermissionError("pull_requests:read unavailable")):
            # Use the owner directly: no credential refresh or fallback belongs here.
            with mock.patch.object(source.os, "geteuid", return_value=0), mock.patch("builtins.open", mock.mock_open(read_data='{"repo":"arcforgelabs/platform"}')):
                with self.assertRaises(PermissionError):
                    source.build_exact_pr_source(787, HEAD, BASE, MERGE, TREE, str(self.out))
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
