#!/usr/bin/python3
"""Offline real filesystem snapshot/installed-layout proof, no live root writes.

Only uid metadata is translated to root for this unprivileged fixture. Content,
links, permissions, installs, receipts, reader selection and private copies are
real. This is not root live acceptance.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest import mock

FILES = Path(__file__).resolve().parents[1] / "files"
loader = importlib.machinery.SourceFileLoader("approved", str(FILES / "platform-approved-source"))
a = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(a)
SHA = "a" * 40


class SourceSnapshots(unittest.TestCase):
    def setUp(self):
        previous_umask = os.umask(0o022)
        self.addCleanup(os.umask, previous_umask)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.source = self.base / "candidate"
        self.source.mkdir()
        self.shelf = self.base / "releases" / ("b" * 40)
        self.shelf.mkdir(parents=True)
        self.fixed = self.base / "usr-local"
        self.fixed.mkdir()
        self.sources = self.base / "sources"
        self.current = self.base / "current"
        self.current.symlink_to(self.shelf)
        for name, value in (("SOURCES", str(self.sources)), ("CURRENT", str(self.current)), ("FIXED", str(self.fixed))):
            patcher = mock.patch.object(a, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        original = os.lstat
        self.original_lstat = original
        def root_fixture(path, *args, **kwargs):
            info = original(path, *args, **kwargs)
            values = list(info)
            values[4] = 0  # only uid translation; actual permissions below
            if str(path) == "/tmp":
                values[0] &= ~0o022  # host fixture ancestor, not our store
            return os.stat_result(values)
        patcher = mock.patch.object(a.os, "lstat", side_effect=root_fixture)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(a.os, "geteuid", return_value=0)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.rows = []
        self.plain = ["platform-role-self", "platform-go-claim", "platform-approved-source"]
        for name in ("platform-role-self", "platform-go-claim", "platform-approved-source",
                     "platform-job-context", "platform-tofu-source", "platform-tofu"):
            directory = "libexec" if name in ("platform-approved-source", "platform-job-context", "platform-tofu-source", "platform-operator-command") else "sbin"
            src = "tools/" + name
            path = self.source / src
            path.parent.mkdir(exist_ok=True)
            path.write_text("# fixture " + name + "\n")
            path.chmod(0o644)
            rel = ("sbin/" if directory == "sbin" else "libexec/platform-runner/") + name
            installed = self.shelf / rel
            installed.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, installed)
            installed.chmod(0o644)
            fixed = self.fixed / rel
            fixed.parent.mkdir(parents=True, exist_ok=True)
            if name in self.plain:
                shutil.copyfile(path, fixed)
            else:
                fixed.symlink_to(installed)
            self.rows.append(dict(src=src, dir=directory, dest=name, mode="0644"))
        forced = self.source / "ansible/roles/gateway-runner/files/platform-operator-command"
        forced.parent.mkdir(parents=True)
        forced.write_text("# real fixed selector location\n")
        installed = self.fixed / "libexec/platform-runner/platform-operator-command"
        shutil.copyfile(forced, installed)
        installed.chmod(0o755)
        scripts = self.source / "scripts/customers"
        scripts.mkdir(parents=True)
        (scripts / "forms.py").write_text("ACCEPTED = (1, 0)\ndef check(text): return 1\n")
        (self.source / "customers").mkdir()
        (self.source / "customers/c12345.yaml").write_text("id: c12345\n")
        self.write_manifest()

    def write_manifest(self, sha=SHA):
        (self.shelf / "installed-tools.json").write_text(json.dumps(dict(source=sha, tools=self.rows, plain=self.plain)))
        (self.shelf / "installed-tools.json").chmod(0o600)

    def activate(self):
        return Path(a.activate(str(self.source), SHA))

    def test_pre_snapshot_upgrade_requires_new_owner_same_sha_activation(self):
        """Actual old main then new main, real installer files and activation.

        Only root uid/remote fetch/Ansible and physical claim are boundaries.
        Neither snapshot/activation/source hashing nor either main is mocked.
        """
        import contextlib, re, sys, types
        loader = importlib.machinery.SourceFileLoader("bootstrap_owner", str(FILES / "platform-role-self"))
        owner = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(owner)
        old = (FILES.parent / "tests/fixtures/pre-snapshot-role-self-main.py").read_text()
        exec(compile(old, "pre-snapshot-role-self-main.py", "exec"), owner.__dict__)
        owner.REF = re.compile(r"[0-9a-f]{40}")  # pre-snapshot owner's original selector, full SHA here
        config = self.base / "runner.json"; config.write_text(json.dumps({"repo":"arcforgelabs/platform"}))
        target = self.base / "target"; target.write_text("prod-forge-gateway")
        work = self.base / "role-work"; floor = self.base / "installed"; success = self.base / "last-role-success"
        calls = self.base / "installs"
        installer = self.base / "fixture-ansible.py"
        installer.write_text(f'''import json,os,shutil,sys
from pathlib import Path
source=Path.cwd().parent
manifest=json.loads(Path({str(self.shelf / "installed-tools.json")!r}).read_text())
for row in manifest["tools"]:
    rel=("sbin/" if row["dir"]=="sbin" else "libexec/platform-runner/")+row["dest"]
    path=Path({str(self.shelf)!r},rel); shutil.copyfile(source/row["src"],path); path.chmod(int(row["mode"],8))
    if row["dest"] in manifest["plain"]:
        fixed=Path({str(self.fixed)!r},rel); shutil.copyfile(path,fixed); fixed.chmod(int(row["mode"],8))
with open({str(calls)!r},"a") as stream: stream.write("installed\\n")
sys.exit(int(Path({str(self.base / "installer-exit")!r}).read_text()) if Path({str(self.base / "installer-exit")!r}).exists() else 0)
''')
        token = types.SimpleNamespace(installation_token=lambda p:"fixture", github=lambda *a: {})
        remote = types.SimpleNamespace(tarball=lambda *a:contextlib.nullcontext(None))
        def helper(name, path):
            return token if name == "platform_github_token" else remote
        def unpack(stream, dest, tops):
            shutil.copytree(self.source, dest, dirs_exist_ok=True)
        real_record = owner.record
        patches = dict(record=lambda sha, path=None:real_record(sha, path=str(floor) if path is None else path),
                       CONFIG=str(config), TARGET=str(target), WORK=str(work), INSTALLED=str(floor), SUCCESS=str(success),
                       load=helper, installed_source=lambda:a, resolve=lambda github, repo, token, sha:sha,
                       not_older=lambda *args, **kw:None, host_lock=lambda *args, **kw:None,
                       require_owner_go=lambda *args:None, validate_role_source=lambda *args:None, unpack=unpack,
                       command=lambda target:[sys.executable,"-I",str(installer)])
        # Install the real new owner, not a placeholder, so the second stage
        # loads precisely the file placed by the first stage in a fresh PID.
        (self.source / "tools/platform-role-self").write_text((FILES / "platform-role-self").read_text())
        def run_new_owner_process():
            pid = os.fork()
            if pid == 0:
                import traceback
                try:
                    loader = importlib.machinery.SourceFileLoader("fresh_installed_owner", str(self.fixed / "sbin/platform-role-self"))
                    fresh = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader)); loader.exec_module(fresh)
                    with mock.patch.multiple(fresh, **patches):
                        code = fresh.main([SHA])
                except BaseException:
                    traceback.print_exc(); code = 120
                os._exit(code)
            waited, status = os.waitpid(pid, 0)
            self.assertEqual(waited, pid)
            return os.waitstatus_to_exitcode(status)
        # The pre-snapshot process really installs the updated tool bytes, but
        # its old main returns without any finish_install/activation call.
        (self.shelf / "sbin/platform-tofu").write_text("old installed provider\n")
        with mock.patch.multiple(owner, **patches):
            self.assertEqual(owner.pre_snapshot_main([SHA]), 0)
            self.assertEqual(floor.read_text(), SHA + "\n")
            a.verify_install(str(self.source), SHA)  # new bytes/current really match
            with self.assertRaises(FileNotFoundError): a.snapshot(SHA)
            self.assertFalse(success.exists())
            self.assertEqual(calls.read_text().splitlines(), ["installed"])
            # Failed/interrupted second stage cannot activate; old stores stay.
            (self.base / "installer-exit").write_text("9")
            self.assertEqual(run_new_owner_process(), 9)
            with self.assertRaises(FileNotFoundError): a.snapshot(SHA)
            self.assertFalse(success.exists())
            (self.base / "installer-exit").unlink()
            # Same SHA, newly loaded owner, a NEW exact admitted sitting.
            self.assertEqual(run_new_owner_process(), 0)
            self.assertEqual(a.snapshot(SHA), str(self.sources / SHA))
            self.assertEqual(success.read_text(), SHA + "\n")
            dest = self.base / "automation-job"; a.checkout(SHA, str(dest))
            self.assertEqual(a.source_identity(str(dest)), SHA)
            self.assertEqual(calls.read_text().splitlines(), ["installed"] * 3)

    def test_success_verifies_actual_install_then_retains_whole_tree(self):
        root = self.activate()
        self.assertEqual(root, Path(a.snapshot(SHA)))
        self.assertEqual((root / "customers/c12345.yaml").read_text(), "id: c12345\n")
        self.assertFalse(root.stat().st_mode & 0o222)
        self.assertFalse((root / "scripts/customers/forms.py").stat().st_mode & 0o222)

    def test_floor_pin_and_current_without_success_do_not_approve_source(self):
        self.assertTrue(self.current.exists())
        with self.assertRaises(OSError):
            a.snapshot(SHA)
        (self.base / "installed").write_text(SHA)
        (self.base / "box-users-sync.ref").write_text(SHA)
        with self.assertRaises(OSError):
            a.snapshot(SHA)

    def test_changed_installed_tool_or_fixed_plain_owner_prevents_activation(self):
        for path in (self.shelf / "sbin/platform-tofu", self.fixed / "sbin/platform-role-self"):
            before = path.read_text()
            path.write_text("different")
            with self.assertRaisesRegex(ValueError, "differs"):
                self.activate()
            self.assertFalse(self.sources.joinpath(SHA + ".json").exists())
            path.write_text(before)

    def test_wrong_source_manifest_and_missing_required_owner_refused(self):
        self.write_manifest("c" * 40)
        with self.assertRaisesRegex(ValueError, "wrong source"):
            self.activate()
        self.rows.pop()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "required owners"):
            self.activate()

    def test_private_job_mutation_never_changes_snapshot_and_reader_is_installed(self):
        root = self.activate()
        dest = self.base / "job"
        a.checkout(SHA, str(dest))
        (dest / "scripts/customers/forms.py").write_text("raise RuntimeError('candidate import')")
        self.assertEqual(a.reader(str(dest), "scripts/customers/forms.py"), str(root / "scripts/customers/forms.py"))
        (dest / ".terraform").mkdir()
        (dest / "secret").write_text("fixture only")
        self.assertFalse((root / ".terraform").exists())
        self.assertEqual(a.snapshot(SHA), str(root))
        with self.assertRaisesRegex(ValueError, "private"):
            a.checkout(SHA, str(dest))

    def test_old_snapshot_survives_current_move_and_broken_current(self):
        root = self.activate()
        self.current.unlink()
        self.current.symlink_to(self.base / "missing-new-shelf")
        self.assertEqual(a.snapshot(SHA), str(root))
        a.checkout(SHA, str(self.base / "old-job"))

    def test_tamper_missing_receipt_or_wrong_receipt_is_not_success(self):
        root = self.activate()
        path = root / "scripts/customers/forms.py"
        path.chmod(0o644)
        path.write_text("different")
        path.chmod(0o444)
        with self.assertRaisesRegex(ValueError, "differs"):
            a.snapshot(SHA)
        path.chmod(0o644)
        path.write_text("ACCEPTED = (1, 0)\ndef check(text): return 1\n")
        path.chmod(0o444)
        receipt = root.with_suffix(".json")
        receipt.unlink()
        with self.assertRaises(OSError):
            a.snapshot(SHA)

    def test_source_symlink_escape_and_special_file_are_not_retained(self):
        path = self.source / "escape"
        path.symlink_to("../outside")
        with self.assertRaisesRegex(ValueError, "leaves"):
            self.activate()
        path.unlink()
        os.mkfifo(path)
        with self.assertRaisesRegex(ValueError, "special"):
            self.activate()

    def test_reader_path_escape_and_candidate_marker_are_not_code_authority(self):
        self.activate()
        with self.assertRaisesRegex(ValueError, "outside"):
            a.approved_file(SHA, "../outside.py")
        dest = self.base / "unapproved-job"
        dest.mkdir(mode=0o700)
        (dest / ".platform-approved-source").write_text("d" * 40)
        (dest / ".platform-approved-source").chmod(0o600)
        with self.assertRaises(OSError):
            a.reader(str(dest), "scripts/customers/forms.py")

    def test_customer_overlay_never_admits_code_substitution(self):
        self.activate()
        dest = self.base / "paired-job"
        a.checkout(SHA, str(dest))
        (dest / "customers/c12345.yaml").write_text("id: c12345\n# changed data only\n")
        self.assertEqual(a.verify_job_copy(SHA, str(dest)), str(dest))
        (dest / "new-installer.sh").write_text("echo candidate")
        with self.assertRaisesRegex(ValueError, "executable source differs"):
            a.verify_job_copy(SHA, str(dest))

    def test_activation_requires_both_installed_child_admission_helpers(self):
        manifest = self.shelf / "installed-tools.json"
        original = json.loads(manifest.read_text())
        for missing in ("platform-job-context", "platform-tofu-source"):
            with self.subTest(missing=missing):
                changed = dict(original, tools=[row for row in original["tools"]
                                               if row["dest"] != missing])
                manifest.write_text(json.dumps(changed))
                with self.assertRaisesRegex(ValueError, "lacks required owners"):
                    self.activate()
        manifest.write_text(json.dumps(original))

    def test_interrupted_receipt_write_reconciles_only_identical_verified_source(self):
        root = self.activate()
        root.with_suffix(".json").unlink()
        self.assertEqual(self.activate(), root)
        self.assertEqual(a.snapshot(SHA), str(root))
        with self.assertRaisesRegex(ValueError, "differs"):
            (self.source / "customers/c12345.yaml").write_text("changed data in purported same SHA")
            self.activate()

    def test_writable_snapshot_and_custody_loss_fail_closed(self):
        root = self.activate()
        root.chmod(0o777)
        with self.assertRaisesRegex(ValueError, "custody"):
            a.snapshot(SHA)


if __name__ == "__main__":
    unittest.main()
