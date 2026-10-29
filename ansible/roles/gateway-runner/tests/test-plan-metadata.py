#!/usr/bin/env python3
"""Offline tests of plan source metadata. All input is synthetic."""
import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parent.parent / "files"
Loader = importlib.machinery.SourceFileLoader
loader = Loader("plan_metadata", str(FILES / "platform-plan-source"))
source = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
with mock.patch.object(importlib.machinery, "SourceFileLoader",
                       side_effect=lambda name, path: Loader(name, str(FILES / Path(path).name))):
    loader.exec_module(source)

MAIN, HEAD, ROOT, SUBTREE, BLOB = (c * 40 for c in "abcde")


class MetadataTests(unittest.TestCase):
    def test_compare_requires_a_complete_file_list(self):
        files = [{"filename": f"records/item-{i}.yaml", "status": "modified", "sha": BLOB}
                 for i in range(299)]
        with mock.patch.object(source.token_tool, "github", return_value={"files": files}):
            self.assertEqual(source.changes("example/platform", "unused", MAIN, HEAD, "records"),
                             {f"records/item-{i}.yaml": BLOB for i in range(299)})
        for reply, reason in (
            ({}, "no file list"),
            ({"files": None}, "no file list"),
            ({"files": {}}, "no file list"),
            ({"files": files + [{"filename": "records/last.yaml", "status": "added", "sha": BLOB}]},
             "300 or more files"),
        ):
            with self.subTest(reply_size=len(reply.get("files") or [])):
                with mock.patch.object(source.token_tool, "github", return_value=reply):
                    with self.assertRaisesRegex(source.Refused, reason):
                        source.changes("example/platform", "unused", MAIN, HEAD, "records")

    def test_rename_checks_both_sides_of_the_data_boundary(self):
        changed = {"filename": "records/kept.yaml", "status": "modified", "sha": BLOB}
        for old, new in (("code/main.tf", "records/new.yaml"),
                         ("records/old.yaml", "code/main.tf")):
            renamed = {"filename": new, "previous_filename": old, "status": "renamed", "sha": BLOB}
            with self.subTest(old=old, new=new):
                with mock.patch.object(source.token_tool, "github", return_value={"files": [changed, renamed]}):
                    with self.assertRaisesRegex(source.Refused, "records/ files and other files"):
                        source.changes("example/platform", "unused", MAIN, HEAD, "records")

    def test_rename_refuses_an_unsafe_previous_name(self):
        renamed = {"filename": "docs/readme.md", "previous_filename": "records/../main.tf",
                   "status": "renamed", "sha": BLOB}
        with mock.patch.object(source.token_tool, "github", return_value={"files": [renamed]}):
            with self.assertRaisesRegex(source.Refused, "unsafe name"):
                source.changes("example/platform", "unused", MAIN, HEAD, "records")

    def test_compare_requires_a_blob_identifier(self):
        for sha in (None, "", "e" * 39, "e" * 41, "z" * 40):
            changed = {"filename": "records/item.yaml", "status": "added", "sha": sha}
            with self.subTest(sha=sha):
                with mock.patch.object(source.token_tool, "github", return_value={"files": [changed]}):
                    with self.assertRaisesRegex(source.Refused, "compare API gave no blob"):
                        source.changes("example/platform", "unused", MAIN, HEAD, "records")

    def test_tree_binds_the_directory_to_the_requested_commit(self):
        commit = {"sha": HEAD, "tree": {"sha": ROOT}}
        directory = {"path": "records", "type": "tree", "mode": "040000", "sha": SUBTREE}
        leaf = {"path": "item.yaml", "type": "blob", "mode": "100644", "sha": BLOB, "size": 7}
        subtree = {"tree": [leaf], "truncated": False}
        with mock.patch.object(source.token_tool, "github",
                               side_effect=[commit, {"tree": [directory]}, subtree]):
            self.assertEqual(source.tree_entries("example/platform", "unused", HEAD, "records"),
                             {"item.yaml": leaf})
        for bad_commit, directories, last, reason in (
            (dict(commit, sha=MAIN), [directory], subtree, "cannot read the tree"),
            ({"sha": HEAD, "tree": {"sha": "invalid"}}, [directory], subtree, "cannot read the tree"),
            (commit, [], subtree, "not a directory"),
            (commit, [directory, directory], subtree, "not a directory"),
            (commit, [dict(directory, type="blob")], subtree, "not a directory"),
            (commit, [dict(directory, mode="120000")], subtree, "not a directory"),
            (commit, [directory], dict(subtree, truncated=True), "tree of records is truncated"),
        ):
            with self.subTest(commit=bad_commit, directories=directories, truncated=last["truncated"]):
                with mock.patch.object(source.token_tool, "github",
                                       side_effect=[bad_commit, {"tree": directories}, last]):
                    with self.assertRaisesRegex(source.Refused, reason):
                        source.tree_entries("example/platform", "unused", HEAD, "records")


if __name__ == "__main__":
    unittest.main()
