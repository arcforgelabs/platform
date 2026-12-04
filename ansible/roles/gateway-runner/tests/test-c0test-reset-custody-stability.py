#!/usr/bin/env python3
"""N1-N3 desired-refusal proof on actual local files and descriptors.

C0TEST_CUSTODY_FIXTURE selects only the test fixture, allowing this exact file
against preserved r2 without any changes to its source or evidence.
"""
import importlib.util
import os
from pathlib import Path
import shutil
import unittest

FIXTURE = Path(os.environ.get("C0TEST_CUSTODY_FIXTURE", str(Path(__file__).with_name("test-c0test-reset-custody.py"))))
spec = importlib.util.spec_from_file_location("stability_fixture", FIXTURE)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class Stability(unittest.TestCase):
    def setup_fixture(self):
        t = fixture.Custody()
        t.setUp()
        self.addCleanup(t.doCleanups)
        return t

    def inject(self, t, hook):
        return t.code.replace('try:\n    op, sha, shelf', hook + '\ntry:\n    op, sha, shelf')

    def mutate_on_read(self, t, victim, trigger=None):
        return self.inject(t, 'TRIGGER = ' + repr(str(trigger or t.evaluator)) + '\nVICTIM = ' + repr(str(victim)) + '\n' + '''
_real_read = os.read
_changed = False
def mutate_read(fd, size):
    global _changed
    raw = _real_read(fd, size)
    if os.readlink('/proc/self/fd/' + str(fd)) == TRIGGER and not _changed:
        _changed = True
        with open(VICTIM, 'r+b') as stream:
            before = stream.read()
            stream.seek(0)
            stream.write(b'X' * len(before))
    return raw
os.read = mutate_read
''')

    def test_n1_inplace_prior_source_change_refuses_while_parent_unchanged(self):
        t = self.setup_fixture()
        ident = t.create()
        victim = t.source / "tofu/customers/main.tf"
        before = victim.parent.stat()
        t.run_op("claim", ident, code=self.mutate_on_read(t, victim), ok=False)
        after = victim.parent.stat()
        self.assertEqual((before.st_mtime_ns, before.st_ctime_ns), (after.st_mtime_ns, after.st_ctime_ns))
        self.assertTrue(victim.read_bytes().startswith(b"X"))
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def test_n1_all_binding_file_categories_remain_guarded_to_transition(self):
        categories = ("customer", "template", "provider", "installed-owner", "selected-owner",
                      "caller-binary", "caller-json", "caller-state", "caller-context",
                      "retained-binary", "retained-json", "retained-state", "manifest", "phase")
        for category in categories:
            with self.subTest(category=category):
                t = self.setup_fixture()
                ident = t.create()
                paths = {
                    "customer": t.source / "customers/c0test.yaml",
                    "template": t.source / "tofu/modules/gateway-host/cloud-init.yaml.tftpl",
                    "provider": t.source / "tofu/customers/.terraform/providers/fixture-provider",
                    "installed-owner": t.shelf / "sbin/platform-tofu",
                    "selected-owner": t.source / "ansible/roles/gateway-runner/files/platform-tofu",
                    "caller-binary": t.slots / "host.tfplan", "caller-json": t.slots / "host.json",
                    "caller-state": t.slots / "state.json", "caller-context": t.slots / "context.json",
                    "retained-binary": t.store / ident / "host.tfplan",
                    "retained-json": t.store / ident / "host.json",
                    "retained-state": t.store / ident / "state.json",
                    "manifest": t.store / ident / "manifest.json", "phase": t.store / ident / "status",
                }
                t.run_op("claim", ident, code=self.mutate_on_read(t, paths[category]), ok=False)
                self.assertNotEqual((t.store / ident / "status").read_bytes(), b"applying\n")

    def test_n1_evaluator_self_change_and_consumed_binary_change_refuse(self):
        t = self.setup_fixture()
        ident = t.create()
        original = t.evaluator.read_bytes()
        t.run_op("claim", ident, code=self.mutate_on_read(t, t.evaluator), ok=False)
        t.put(t.evaluator, original)
        t.run_op("claim", ident)
        t.run_op("read-consumed", ident, code=self.mutate_on_read(t, t.store / ident / "host.tfplan",
                      trigger=t.store / ident / "state.json"), ok=False)

    def test_n2_canonical_tofu_ancestor_swap_refuses(self):
        t = self.setup_fixture()
        ident = t.create()
        replacement = t.source / "new-tofu"
        shutil.copytree(t.source / "tofu", replacement)
        (replacement / "customers/main.tf").write_bytes(b"changed source")
        hook = '''
_real_read = os.read
_swapped = False
def swap_read(fd, size):
    global _swapped
    raw = _real_read(fd, size)
    if os.readlink('/proc/self/fd/' + str(fd)) == TRIGGER and not _swapped:
        _swapped = True
        os.rename(SOURCE + '/tofu', SOURCE + '/old-tofu')
        os.rename(SOURCE + '/new-tofu', SOURCE + '/tofu')
    return raw
os.read = swap_read
'''
        code = self.inject(t, 'TRIGGER = ' + repr(str(t.evaluator)) + '\nSOURCE = ' + repr(str(t.source)) + '\n' + hook)
        t.run_op("claim", ident, code=code, ok=False)
        self.assertEqual((t.source / "tofu/customers/main.tf").read_bytes(), b"changed source")
        self.assertEqual((t.store / ident / "status").read_bytes(), b"ready\n")

    def test_n2_canonical_source_anchor_and_owner_parent_swaps_refuse(self):
        for category in ("source-anchor", "owner-parent", "caller-slots", "retained-folder"):
            with self.subTest(category=category):
                t = self.setup_fixture()
                ident = t.create()
                target = {"source-anchor": t.source, "owner-parent": t.shelf / "sbin",
                          "caller-slots": t.slots, "retained-folder": t.store / ident}[category]
                replacement = target.parent / ("replacement-" + target.name)
                shutil.copytree(target, replacement)
                hook = '''
_real_read = os.read
_swapped = False
def swap_read(fd, size):
    global _swapped
    raw = _real_read(fd, size)
    if os.readlink('/proc/self/fd/' + str(fd)) == TRIGGER and not _swapped:
        _swapped = True
        os.rename(TARGET, TARGET + '.old')
        os.rename(REPLACEMENT, TARGET)
    return raw
os.read = swap_read
'''
                code = self.inject(t, 'TRIGGER = ' + repr(str(t.evaluator)) + '\nTARGET = ' + repr(str(target)) + '\nREPLACEMENT = ' + repr(str(replacement)) + '\n' + hook)
                t.run_op("claim", ident, code=code, ok=False)
                self.assertTrue(Path(str(target) + ".old").is_dir())

    def test_n2_create_does_not_rebind_anchor_after_acquisition(self):
        t = self.setup_fixture()
        replacement = t.base / "new-job"
        shutil.copytree(t.source.parent, replacement)
        hook = '''
_real_fsync = os.fsync
_swapped = False
def swap_during_publication(fd):
    global _swapped
    result = _real_fsync(fd)
    path = os.readlink('/proc/self/fd/' + str(fd))
    if '/.pending-' in path and path.endswith('/manifest.json') and not _swapped:
        _swapped = True
        os.rename(JOB, JOB + '.old')
        os.rename(REPLACEMENT, JOB)
    return result
os.fsync = swap_during_publication
'''
        code = self.inject(t, 'JOB = ' + repr(str(t.source.parent)) + '\nREPLACEMENT = ' + repr(str(replacement)) + '\n' + hook)
        t.run_op("create", code=code, ok=False)
        self.assertTrue(Path(str(t.source.parent) + ".old").is_dir())
        self.assertTrue(list(t.store.iterdir()))
        self.assertTrue(all(p.name.startswith(".pending-") for p in t.store.iterdir()))

    def test_n3_grown_preopen_file_refuses_before_any_overbudget_read(self):
        t = self.setup_fixture()
        prefix = t.code.split('try:\n    op, sha, shelf', 1)[0].replace('SOURCE_BYTE_BUDGET = 1 << 30', 'SOURCE_BYTE_BUDGET = 1000')
        ns = {}
        exec(prefix, ns)
        target = t.source / "tofu/customers/main.tf"
        real_stat, real_read = os.stat, os.read
        grown, target_reads = False, 0
        def racing_stat(path, *args, **kwargs):
            nonlocal grown
            result = real_stat(path, *args, **kwargs)
            parent = kwargs.get("dir_fd")
            if path == "main.tf" and parent is not None and os.readlink('/proc/self/fd/' + str(parent)) == str(target.parent) and not grown:
                grown = True
                with target.open("r+b") as stream:
                    stream.write(b"x" * 2000)
            return result
        def counted_read(fd, size):
            nonlocal target_reads
            raw = real_read(fd, size)
            if os.readlink('/proc/self/fd/' + str(fd)) == str(target):
                target_reads += len(raw)
            return raw
        try:
            os.stat, os.read = racing_stat, counted_read
            with self.assertRaises(ValueError):
                ns["current_binding"](str(t.source), str(t.shelf), str(t.shelf / "sbin/platform-tofu"))
        finally:
            os.stat, os.read = real_stat, real_read
        self.assertTrue(grown)
        self.assertEqual(target.stat().st_size, 2000)
        self.assertEqual(target_reads, 0)

    def test_n3_growth_after_open_never_reads_beyond_admitted_size(self):
        t = self.setup_fixture()
        prefix = t.code.split('try:\n    op, sha, shelf', 1)[0].replace('SOURCE_BYTE_BUDGET = 1 << 30', 'SOURCE_BYTE_BUDGET = 1000')
        ns = {}
        exec(prefix, ns)
        target = t.source / "tofu/customers/main.tf"
        before_size = target.stat().st_size
        real_read = os.read
        grown, actual_bytes = False, 0
        def grow_on_read(fd, size):
            nonlocal grown, actual_bytes
            is_target = os.readlink('/proc/self/fd/' + str(fd)) == str(target)
            if is_target and not grown:
                grown = True
                with target.open("r+b") as stream:
                    stream.write(b"x" * 2000)
            raw = real_read(fd, size)
            if is_target:
                actual_bytes += len(raw)
            return raw
        try:
            os.read = grow_on_read
            with self.assertRaises(ValueError):
                ns["current_binding"](str(t.source), str(t.shelf), str(t.shelf / "sbin/platform-tofu"))
        finally:
            os.read = real_read
        self.assertTrue(grown)
        self.assertLessEqual(actual_bytes, before_size)

    def test_retained_descriptor_budget_and_cleanup_success_failure(self):
        t = self.setup_fixture()
        prefix = t.code.split('try:\n    op, sha, shelf', 1)[0]
        ns = {}
        exec(prefix, ns)
        before = len(os.listdir('/proc/self/fd'))
        for _ in range(3):
            ns["current_binding"](str(t.source), str(t.shelf), str(t.shelf / "sbin/platform-tofu"))
        self.assertEqual(before, len(os.listdir('/proc/self/fd')))
        small = {}
        exec(prefix.replace('BINDING_FD_LIMIT = 512', 'BINDING_FD_LIMIT = 8'), small)
        for _ in range(3):
            with self.assertRaises(ValueError):
                small["current_binding"](str(t.source), str(t.shelf), str(t.shelf / "sbin/platform-tofu"))
        self.assertEqual(before, len(os.listdir('/proc/self/fd')))
        (t.source / "tofu/modules/bad-link").symlink_to(t.source / "customers", target_is_directory=True)
        for _ in range(3):
            with self.assertRaises(Exception):
                ns["current_binding"](str(t.source), str(t.shelf), str(t.shelf / "sbin/platform-tofu"))
        self.assertEqual(before, len(os.listdir('/proc/self/fd')))

    def test_short_reads_and_premature_eof_remain_strict(self):
        t = self.setup_fixture()
        hook = '''
_real_read = os.read
def short_read(fd, size):
    if os.readlink('/proc/self/fd/' + str(fd)).endswith('host.tfplan'):
        return _real_read(fd, min(size, 3))
    return _real_read(fd, size)
os.read = short_read
'''
        code = self.inject(t, hook)
        ident = t.create(code)
        t.run_op("verify", ident, code=code)
        truncated = code.replace('return _real_read(fd, min(size, 3))',
            'return b"" if os.lseek(fd, 0, os.SEEK_CUR) > 0 else _real_read(fd, min(size, 3))')
        t.run_op("claim", ident, code=truncated, ok=False)


if __name__ == "__main__":
    unittest.main()
