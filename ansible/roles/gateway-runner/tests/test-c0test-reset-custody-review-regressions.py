#!/usr/bin/env python3
"""Desired-refusal regressions for independent review R1-R4.

C0TEST_CUSTODY_FIXTURE selects a TEST fixture module only, permitting the exact
same assertions against the preserved old candidate. No production override.
All race hooks preserve the real guards/syscalls and schedule actual mutations.
"""
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest

FIXTURE = Path(os.environ.get("C0TEST_CUSTODY_FIXTURE", str(Path(__file__).with_name("test-c0test-reset-custody.py"))))
spec = importlib.util.spec_from_file_location("custody_review_fixture", FIXTURE)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class ReviewFixes(unittest.TestCase):
    def setup_fixture(self):
        t = fixture.Custody()
        t.setUp()
        self.addCleanup(t.doCleanups)
        return t

    def test_r1_nested_excluded_basenames_are_bound_and_changes_refuse(self):
        for name in ("reviewed.tfplan", ".c0test-reset-custody"):
            with self.subTest(name=name):
                t = self.setup_fixture()
                t.put(t.source / "tofu/customers/main.tf", ('module "nested" { source = "../modules/' + name + '" }').encode())
                relative = "tofu/modules/" + name + "/main.tf"
                p = t.source / relative
                t.put(p, b'output "value" { value = "before" }')
                ident = t.create()
                body = json.loads((t.store / ident / "manifest.json").read_bytes())
                self.assertIn(relative, body["binding"]["source_closure"])
                t.put(p, b'output "value" { value = "after" }')
                t.run_op("claim", ident, ok=False)
                self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def test_r1_only_exact_regular_owner_output_is_excluded(self):
        t = self.setup_fixture()
        output = t.source / "tofu/customers/reviewed.tfplan"
        t.put(output, b"working-output-before")
        t.put(t.source / "tofu/modules/reviewed.tfplan", b"bound-module-data")
        ident = t.create()
        body = json.loads((t.store / ident / "manifest.json").read_bytes())
        self.assertNotIn("tofu/customers/reviewed.tfplan", body["binding"]["source_closure"])
        self.assertIn("tofu/modules/reviewed.tfplan", body["binding"]["source_closure"])
        t.put(output, b"working-output-after")
        t.run_op("verify", ident)
        output.unlink()
        output.mkdir(mode=0o700)
        t.put(output / "main.tf", b"not-a-working-plan")
        t.run_op("claim", ident, ok=False)
        t.run_op("create", ok=False)

    def test_r2_directory_inventory_race_refuses_before_claim(self):
        t = self.setup_fixture()
        ident = t.create()
        hook = '''
_real_listdir, _real_scandir = os.listdir, os.scandir
_race_done = False
def mutate_after_names(fd):
    global _race_done
    if isinstance(fd, int) and os.readlink('/proc/self/fd/' + str(fd)) == SOURCE_RACE and not _race_done:
        _race_done = True
        out = os.open('raced.tf', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
        os.write(out, b'output "raced" { value = 1 }')
        os.close(out)
def raced_listdir(fd):
    names = _real_listdir(fd)
    mutate_after_names(fd)
    return names
class RacedEntries:
    def __init__(self, fd):
        self.fd, self.entries = fd, _real_scandir(fd)
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.entries.close()
    def __iter__(self):
        return self
    def __next__(self):
        try:
            return next(self.entries)
        except StopIteration:
            mutate_after_names(self.fd)
            raise
os.listdir = raced_listdir
os.scandir = RacedEntries
'''
        code = t.code.replace('try:\n    op, sha, shelf', 'SOURCE_RACE = ' + repr(str(t.source / "tofu/customers")) + '\n' + hook + '\ntry:\n    op, sha, shelf')
        t.run_op("claim", ident, code=code, ok=False)
        self.assertTrue((t.source / "tofu/customers/raced.tf").exists())
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")
        t.run_op("verify", ident, ok=False)

    def test_r2_already_walked_directory_mutation_refuses(self):
        t = self.setup_fixture()
        ident = t.create()
        hook = '''
_real_read = os.read
_changed = False
def raced_read(fd, size):
    global _changed
    raw = _real_read(fd, size)
    if os.readlink('/proc/self/fd/' + str(fd)) == EVALUATOR_RACE and not _changed:
        _changed = True
        with open(SOURCE_RACE + '/late.tf', 'wb') as stream:
            stream.write(b'output "late" { value = 1 }')
        os.chmod(SOURCE_RACE + '/late.tf', 0o600)
    return raw
os.read = raced_read
'''
        code = t.code.replace('try:\n    op, sha, shelf', 'SOURCE_RACE = ' + repr(str(t.source / "tofu/customers")) + '\nEVALUATOR_RACE = ' + repr(str(t.evaluator)) + '\n' + hook + '\ntry:\n    op, sha, shelf')
        t.run_op("claim", ident, code=code, ok=False)
        self.assertTrue((t.source / "tofu/customers/late.tf").exists())
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def test_r3_oversized_source_manifest_refuses_before_publication(self):
        t = self.setup_fixture()
        d = t.source / "tofu/modules" / ("a" * 240) / ("b" * 240)
        d.mkdir(parents=True, mode=0o700)
        d.parent.chmod(0o700)
        for n in range(3100):
            t.put(d / ("f" * 120 + str(n)), b"x")
        t.run_op("create", ok=False)
        self.assertEqual(list(t.store.iterdir()), [])

    def test_r3_manifest_bound_and_global_traversal_budgets(self):
        t = self.setup_fixture()
        for original, replacement in (
            ("MANIFEST_LIMIT = 2 << 20", "MANIFEST_LIMIT = 32"),
            ("SOURCE_MANIFEST_BUDGET = 1 << 20", "SOURCE_MANIFEST_BUDGET = 32"),
            ("SOURCE_BYTE_BUDGET = 1 << 30", "SOURCE_BYTE_BUDGET = 1"),
            ("SOURCE_FILE_LIMIT = 4096", "SOURCE_FILE_LIMIT = 1"),
            ("SOURCE_ENTRY_LIMIT = 8192", "SOURCE_ENTRY_LIMIT = 1"),
        ):
            with self.subTest(bound=original):
                code = t.code.replace(original, replacement)
                t.run_op("create", code=code, ok=False)
                self.assertEqual(list(t.store.iterdir()), [])
        for n in range(257):
            (t.source / "tofu/modules" / ("empty" + str(n))).mkdir(mode=0o700)
        t.run_op("create", ok=False)
        self.assertEqual(list(t.store.iterdir()), [])

    def test_r4_wrong_description_handoff_never_acquires(self):
        t = self.setup_fixture()
        ident = t.create()
        wrong = os.open(t.lock_path, os.O_RDWR)
        self.addCleanup(os.close, wrong)
        # On old code the real probe blocks, then this releases its real holder
        # before old code's acquiring flock. New code makes no such probe/flock.
        hook = '''
_real_flock = fcntl.flock
def handoff_flock(fd, operation):
    try:
        return _real_flock(fd, operation)
    except BlockingIOError:
        if os.readlink('/proc/self/fd/' + str(fd)) == LOCK_RACE:
            _real_flock(HOLDER_RACE, fcntl.LOCK_UN)
        raise
fcntl.flock = handoff_flock
'''
        code = t.code.replace('try:\n    op, sha, shelf', 'LOCK_RACE = ' + repr(str(t.lock_path)) + '\nHOLDER_RACE = ' + str(t.lock) + '\n' + hook + '\ntry:\n    op, sha, shelf')
        result = subprocess.run(t.argv("claim", ident, fd=str(wrong)), input=code, text=True,
                    capture_output=True, pass_fds=(t.lock, wrong), timeout=15, env={"PATH": "/usr/bin:/bin"})
        self.assertNotEqual(result.returncode, 0, "unheld inherited description was newly acquired")
        self.assertEqual(result.stdout, "")
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")
        self.assertNotIn("FLOCK", Path('/proc/self/fdinfo/' + str(wrong)).read_text())

    def test_r4_shared_description_never_converts_to_exclusive(self):
        t = self.setup_fixture()
        ident = t.create()
        fcntl.flock(t.lock, fcntl.LOCK_SH)
        t.run_op("claim", ident, ok=False)
        info = Path('/proc/self/fdinfo/' + str(t.lock)).read_text()
        self.assertIn("READ", info)
        self.assertNotIn("WRITE", info)
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def test_r4_qualified_fdinfo_reports_only_own_description_and_fails_closed(self):
        t = self.setup_fixture()
        ident = t.create()
        wrong = os.open(t.lock_path, os.O_RDWR)
        self.addCleanup(os.close, wrong)
        self.assertIn("FLOCK", Path('/proc/self/fdinfo/' + str(t.lock)).read_text())
        self.assertNotIn("FLOCK", Path('/proc/self/fdinfo/' + str(wrong)).read_text())
        t.run_op("verify", ident)
        missing = t.code.replace('raw_info = os.read(info, 16385)', 'raw_info = b""')
        t.run_op("claim", ident, code=missing, ok=False)
        self.assertIn("WRITE", Path('/proc/self/fdinfo/' + str(t.lock)).read_text())


if __name__ == "__main__":
    unittest.main()
