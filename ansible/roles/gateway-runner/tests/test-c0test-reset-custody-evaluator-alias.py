#!/usr/bin/env python3
"""E1 desired refusal, adapted from independent r3 alias reproducer."""
import importlib.util
import json
import os
from pathlib import Path
import unittest

P = Path(os.environ.get("C0TEST_CUSTODY_FIXTURE", str(Path(__file__).with_name("test-c0test-reset-custody.py"))))
spec = importlib.util.spec_from_file_location("alias_fixture", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Alias(unittest.TestCase):
    def fixture(self, direct=False):
        t = m.Custody()
        t.setUp()
        self.addCleanup(t.doCleanups)
        old, new = t.base / "engine-old", t.base / "engine-new"
        t.put(old / "tofu", b"old evaluator bytes")
        t.put(new / "tofu", b"new evaluator bytes")
        link = t.base / "engine-current"
        link.symlink_to(old, target_is_directory=True)
        t.evaluator.unlink()
        t.evaluator.symlink_to(old / "tofu" if direct else link / "tofu")
        return t, old, new, link

    def switched_code(self, t, old, new, link, trigger="read", direct=False):
        header = ('OLD_EVALUATOR = ' + repr(str(old / "tofu")) + '\nNEW_TARGET = '
                  + repr(str(new / "tofu" if direct else new)) + '\nALIAS = '
                  + repr(str(t.evaluator if direct else link)) + '\n')
        hook = '''
_switched = False
def switch_alias():
    global _switched
    if not _switched:
        _switched = True
        os.symlink(NEW_TARGET, ALIAS + '.next')
        os.replace(ALIAS + '.next', ALIAS)
'''
        if trigger == "read":
            hook += '''
_real_read = os.read
def alias_read(fd, size):
    raw = _real_read(fd, size)
    if os.readlink('/proc/self/fd/' + str(fd)) == OLD_EVALUATOR:
        switch_alias()
    return raw
os.read = alias_read
'''
        else:
            hook += '''
_real_rename = os.rename
_published = False
def rename_record(*args, **kwargs):
    global _published
    value = _real_rename(*args, **kwargs)
    if args[0].startswith('.pending-'):
        _published = True
    return value
os.rename = rename_record
_real_fsync = os.fsync
def fsync_record(fd):
    result = _real_fsync(fd)
    if _published:
        switch_alias()
    return result
os.fsync = fsync_record
'''
        return t.code.replace('try:\n    op, sha, shelf', header + hook + '\ntry:\n    op, sha, shelf')

    def test_independent_intermediate_alias_change_refuses_before_claim(self):
        t, old, new, link = self.fixture()
        ident = t.create()
        body = json.loads((t.store / ident / "manifest.json").read_bytes())
        self.assertEqual(body["binding"]["evaluator"]["path"], str(old / "tofu"))
        t.run_op("claim", ident, code=self.switched_code(t, old, new, link), ok=False)
        self.assertEqual(t.evaluator.resolve(), new / "tofu")
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def test_create_verify_and_done_refuse_changed_mapping(self):
        for op in ("create", "verify", "done"):
            with self.subTest(op=op):
                t, old, new, link = self.fixture()
                ident = "" if op == "create" else t.create()
                if op == "done":
                    t.run_op("claim", ident)
                t.run_op(op, ident, code=self.switched_code(t, old, new, link), ok=False)
                self.assertEqual(t.evaluator.resolve(), new / "tofu")
                if op == "done":
                    self.assertEqual((t.store / ident / "status").read_bytes(), b"applying\n")
                if op == "create":
                    self.assertEqual(list(t.store.iterdir()), [])

    def test_post_publication_mapping_change_never_exports_ready_selector(self):
        t, old, new, link = self.fixture()
        t.run_op("create", code=self.switched_code(t, old, new, link, trigger="published"), ok=False)
        self.assertEqual(t.evaluator.resolve(), new / "tofu")
        records = list(t.store.iterdir())
        self.assertEqual(len(records), 1)  # durable record remains, no rollback/eviction
        self.assertEqual((records[0] / "status").read_bytes(), b"ready\n")
        t.run_op("claim", records[0].name, ok=False)

    def test_direct_installer_style_alias_change_still_refuses(self):
        t, old, new, link = self.fixture(direct=True)
        ident = t.create()
        t.run_op("claim", ident, code=self.switched_code(t, old, new, link, direct=True), ok=False)
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def test_unchanged_alias_lifecycle_and_old_consumed_read_without_evaluator(self):
        t, old, new, link = self.fixture()
        ident = t.create()
        t.run_op("verify", ident)
        t.run_op("claim", ident)
        t.run_op("done", ident)
        t.evaluator.unlink()
        old.joinpath("tofu").unlink()
        result = t.run_op("read-consumed", ident)
        self.assertFalse(json.loads(result.stdout)["approved"])

    def test_missing_loop_refuse_and_preoperation_identical_bytes_remain_valid(self):
        for layout in ("missing", "loop", "same-bytes-new-inode"):
            with self.subTest(layout=layout):
                t, old, new, link = self.fixture()
                ident = t.create()
                if layout == "missing":
                    link.unlink()
                elif layout == "loop":
                    link.unlink()
                    link.symlink_to(link)
                else:
                    next_file = old / "next-tofu"
                    t.put(next_file, (old / "tofu").read_bytes())
                    os.replace(next_file, old / "tofu")
                    # A change before this operation is still byte-equivalent;
                    # the manifest binds bytes/path, not inode across invocations.
                    t.run_op("verify", ident)
                    continue
                t.run_op("claim", ident, ok=False)
                self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")


if __name__ == "__main__":
    unittest.main()
