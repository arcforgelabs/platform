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

    def swapped_root(self, t, when):
        hook = '''
_real_flock = fcntl.flock
_real_fsync = os.fsync
_root_swapped = False
def swap_root():
    global _root_swapped
    if not _root_swapped:
        _root_swapped = True
        os.rename(ROOT, ROOT + ".held")
        os.mkdir(ROOT, 0o700)
def flock_then_swap(fd, operation):
    result = _real_flock(fd, operation)
    if operation & fcntl.LOCK_EX:
        swap_root()
    return result
def fsync_then_swap(fd):
    result = _real_fsync(fd)
    if os.readlink("/proc/self/fd/" + str(fd)).endswith("/status.new"):
        swap_root()
    return result
'''
        if when == "after-lock":
            hook += "fcntl.flock = flock_then_swap\n"
        else:
            hook += "os.fsync = fsync_then_swap\n"
        return t.code.replace("try:\n    op, sha, shelf", hook + "\ntry:\n    op, sha, shelf")

    def test_replaced_custody_root_refuses_before_record_open_and_commit(self):
        for when, op in (("after-lock", "claim"), ("status-new", "claim"), ("status-new", "done")):
            with self.subTest(when=when, op=op):
                t = self.setup_fixture()
                ident = t.create()
                phase = b"ready\n"
                if op == "done":
                    t.run_op("claim", ident)
                    phase = b"applying\n"
                decoy = t.store / "decoy-record"
                t.run_op(op, ident, code=self.swapped_root(t, when), ok=False)
                held = Path(str(t.store) + ".held")
                self.assertEqual((held / ident / "status").read_bytes(), phase)
                self.assertFalse((t.store / ident).exists())
                self.assertFalse(decoy.exists())

    def test_shared_lock_unlock_or_rebind_before_replace_refuses(self):
        for kind in ("unlock", "rebind"):
            with self.subTest(kind=kind):
                t = self.setup_fixture()
                ident = t.create()
                hook = '''
_real_fsync = os.fsync
def fsync_then_drop(fd):
    result = _real_fsync(fd)
    if os.readlink("/proc/self/fd/" + str(fd)).endswith("/status.new"):
        if KIND == "unlock":
            fcntl.flock(LOCK_FD, fcntl.LOCK_UN)
        else:
            os.rename(LOCK_PATH, LOCK_PATH + ".old")
            fdnew = os.open(LOCK_PATH, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fdnew)
    return result
os.fsync = fsync_then_drop
'''
                code = t.code.replace(
                    "try:\n    op, sha, shelf",
                    "KIND = " + repr(kind) + "\nLOCK_FD = " + str(t.lock) + "\nLOCK_PATH = "
                    + repr(str(t.lock_path)) + "\n" + hook + "\ntry:\n    op, sha, shelf")
                t.run_op("claim", ident, code=code, ok=False)
                self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def name_swap(self, t, prefix, schedule, call):
        swap = '''
def swap_record_name(root_fd):
    names = os.listdir(root_fd)
    chosen = [name for name in names if name.startswith(PREFIX) and not name.endswith(".held")]
    if len(chosen) != 1:
        return
    name = chosen[0]
    os.rename(name, name + ".held", src_dir_fd=root_fd, dst_dir_fd=root_fd)
    os.mkdir(name, 0o700, dir_fd=root_fd)
    directory = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
    try:
        marker = os.open("DECOY", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
        try:
            os.write(marker, b"decoy")
        finally:
            os.close(marker)
    finally:
        os.close(directory)
'''
        if schedule == "root":
            hook = swap + '''
_same_calls = 0
_real_same = same_locked_root
def same_locked_root(root_fd):
    global _same_calls
    _same_calls += 1
    if _same_calls == TARGET:
        swap_record_name(root_fd)
    return _real_same(root_fd)
'''
        elif schedule == "lock":
            hook = swap + '''
_lock_calls = 0
_real_held = held_customers_lock
def held_customers_lock(lock_fd, lock_dir, lock_meta):
    global _lock_calls
    _lock_calls += 1
    if _lock_calls == TARGET:
        root_fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY)
        try:
            swap_record_name(root_fd)
        finally:
            os.close(root_fd)
    return _real_held(lock_fd, lock_dir, lock_meta)
'''
        else:
            raise ValueError(schedule)
        header = "PREFIX = " + repr(prefix) + "\nTARGET = " + str(call) + "\n" + hook
        return t.code.replace("try:\n    op, sha, shelf", header + "try:\n    op, sha, shelf", 1)

    def test_record_name_swap_after_guards_refuses_before_commit(self):
        # After check_guards, the pre-commit root or lock recheck still sees a
        # swapped pending/id name. Do not rename, replace, export, or evict.
        cases = (
            ("create", "root", 2, b"ready\n"),
            ("claim", "root", 3, b"ready\n"),
            ("done", "root", 3, b"applying\n"),
            ("create", "lock", 2, b"ready\n"),
            ("claim", "lock", 2, b"ready\n"),
            ("done", "lock", 2, b"applying\n"),
        )
        for op, schedule, call, phase in cases:
            with self.subTest(op=op, schedule=schedule):
                t = self.setup_fixture()
                ident = ""
                prefix = ".pending-"
                if op != "create":
                    ident = t.create()
                    prefix = ident
                    if op == "done":
                        t.run_op("claim", ident)
                t.run_op(op, ident, code=self.name_swap(t, prefix, schedule, call), ok=False)
                held_dirs = [p for p in t.store.iterdir() if p.is_dir() and p.name.endswith(".held")]
                decoys = [p for p in t.store.iterdir() if p.is_dir() and not p.name.endswith(".held")]
                self.assertEqual(len(held_dirs), 1)
                self.assertEqual(len(decoys), 1)
                self.assertEqual(decoys[0].name + ".held", held_dirs[0].name)
                self.assertEqual((held_dirs[0] / "status").read_bytes(), phase)
                self.assertTrue((held_dirs[0] / "manifest.json").is_file())
                self.assertEqual(sorted(p.name for p in decoys[0].iterdir()), ["DECOY"])
                if op == "create":
                    self.assertTrue(decoys[0].name.startswith(".pending-"))
                    published = decoys[0].name[len(".pending-"):]
                    self.assertRegex(published, r"^[0-9a-f]{64}$")
                    self.assertFalse((t.store / published).exists())
                else:
                    self.assertEqual(decoys[0].name, ident)
                    self.assertEqual(held_dirs[0].name, ident + ".held")

    def test_stable_record_name_still_publishes_and_advances(self):
        t = self.setup_fixture()
        ident = t.create(code=self.name_swap(t, ".pending-", "root", 0))
        self.assertFalse((t.store / (ident + ".held")).exists())
        self.assertFalse((t.store / ident / "DECOY").exists())
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")
        t.run_op("claim", ident, code=self.name_swap(t, ident, "root", 0))
        self.assertEqual((t.store / ident / "status").read_bytes(), b"applying\n")
        t.run_op("done", ident, code=self.name_swap(t, ident, "lock", 0))
        self.assertEqual((t.store / ident / "status").read_bytes(), b"applied\n")
        self.assertEqual([p.name for p in t.store.iterdir()], [ident])


if __name__ == "__main__":
    unittest.main()
