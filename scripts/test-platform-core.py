"""Exercise the real CLI and Git index with two local repositories."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("platform-core.py").resolve()


class ImportTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.private = self.root / "private"
        self.core = self.root / "public"
        self.env = {**os.environ, "XDG_CACHE_HOME": str(self.root / "cache"),
                    "GIT_CONFIG_GLOBAL": str(self.root / "config"),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_ALLOW_PROTOCOL": "file"}
        for repo in (self.private, self.core):
            repo.mkdir()
            self.git(repo, "init", "-q", "-b", "main")
            (repo / "ui").mkdir()
            (repo / "ui/app").write_text("old")
        self.git(self.core, "config", "--global",
                 f"url.{self.core.as_uri()}.insteadOf",
                 "https://github.com/arcforgelabs/platform-core.git")
        self.pin = self.commit(self.core)
        self.lock = self.private / "platform-core.lock"
        self.lock.write_text(f"{self.pin}\nui/app\n")
        (self.private / "ui/config").write_text("private")
        self.base = self.commit(self.private)

    def git(self, repo, *args):
        return subprocess.check_output(["git", *args], cwd=repo, env=self.env, text=True).strip()

    def commit(self, repo):
        self.git(repo, "add", ".")
        self.git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                 "commit", "-qm", "fixture")
        return self.git(repo, "rev-parse", "HEAD")

    def cli(self, *args, error=None):
        result = subprocess.run([sys.executable, "-BI", SCRIPT, *args], cwd=self.private,
                                env=self.env, capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

        return result.stderr

    def add_direct(self):
        self.ui = "ui/src/index.ts"
        self.desktop = "components/openclaw-linux-desktop/build.sh"
        self.plugin = "extensions/flow/package.json"
        self.direct = {self.desktop: b"echo desktop\n", self.plugin: b"{}", self.ui: b"app\0\n"}
        for name, data in self.direct.items():
            path = self.core / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.pin = self.commit(self.core)
        self.lock.write_text("\n".join([self.pin, *sorted(["ui/app", *self.direct]), ""]))
        self.base = self.commit(self.private)

    def test_direct_groups_destination_and_cached_pin(self):
        self.add_direct()
        (self.core / self.ui).write_text("newer upstream")
        self.commit(self.core)
        dest = self.root / "build"
        dest.mkdir()
        self.cli("materialize", "ui", "--dest", dest)
        self.assertEqual((dest / self.ui).read_bytes(), self.direct[self.ui])
        self.assertFalse((dest / self.desktop).exists())
        self.assertFalse((dest / self.plugin).exists())
        self.assertFalse((dest / "ui/app").exists())
        self.assertFalse((self.private / self.ui).exists())
        self.core.rename(self.root / "offline")
        for group, name in [("desktop", self.desktop), ("plugins", self.plugin), ("ui", self.ui)]:
            self.cli("materialize", group)
            self.assertEqual((self.private / name).read_bytes(), self.direct[name])
        self.cli("materialize", "all")
        self.cli("check", "--base", self.base)
        self.cli("clean", "all")
        self.assertTrue(all(not (self.private / name).exists() for name in self.direct))
        self.assertEqual((self.private / "ui/config").read_text(), "private")

    def test_deputy_staging_requires_clean_pinned_sources(self):
        path = "extensions/deputy/src/cli.ts"
        repo = SCRIPT.parents[1]
        reviewed = [line for line in (repo / "platform-core.lock").read_text().splitlines()
                    if line.startswith("extensions/deputy/")]
        self.lock.write_text("\n".join([self.pin, *reviewed, "ui/app", ""]))
        (self.private / "platform-core.remaining").write_text("")
        script = self.private / "scripts/platform-core.py"
        script.parent.mkdir()
        script.write_bytes(SCRIPT.read_bytes())
        stage = self.private / "extensions/deputy/scripts/stage-release.py"
        stage.parent.mkdir(parents=True, exist_ok=True)
        stage.write_bytes((SCRIPT.parents[1] / stage.relative_to(self.private)).read_bytes())
        self.commit(self.private)

        def check(ok=False):
            result = subprocess.run([sys.executable, "-BI", "-c",
                                     "import runpy,sys; runpy.run_path(sys.argv[1])['require_clean_source']()",
                                     str(stage)], cwd=self.private, env=self.env, capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)

        check()
        for name in reviewed:
            target = self.private / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((repo / name).read_bytes())
        self.commit(self.private)
        self.cli("materialize", "plugins")
        self.cli("clean", "all")
        check(ok=True)
        (self.private / path).write_text("edited")
        check()
        (self.private / path).write_bytes((repo / path).read_bytes())
        check(ok=True)
        extra = stage.with_name("extra")
        extra.write_text("untracked")
        check()
        extra.unlink()
        self.lock.write_text(self.lock.read_text() + "ui/other\n")
        check()

    def test_console_and_plugin_tests_can_each_assemble_their_own_inputs(self):
        shared = {"ui/src/components/mascots.json", "extensions/connector/src/signed-inventory.ts"}
        console = {"ui/.prettierrc", "ui/.prettierignore"}
        plugins = {"extensions/bitwarden/scripts/augment-manifest.mjs"}
        tracked = {"extensions/bitwarden/package.json", "extensions/bitwarden/src/index.ts"}
        for name in shared | console | plugins | tracked:
            for repo in ([self.core, self.private] if name in tracked else [self.core]):
                path = repo / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
        self.lock.write_text("\n".join([self.commit(self.core), *sorted(shared | console | plugins | tracked), ""]))
        self.commit(self.private)
        for group, expected in (("ui", shared | console), ("plugins", shared | plugins),
                                ("lab", {"ui/src/components/mascots.json"})):
            self.cli("materialize", group)
            for path in shared | console | plugins | tracked:
                self.assertEqual((self.private / path).exists(), path in expected | tracked, (group, path))
            self.cli("clean", group)
            for path in tracked:
                self.assertEqual((self.private / path).read_text(), path)

    def test_lab_exports_select_only_required_inputs(self):
        lab = {"ui/gateway-placement.ts", "ui/index.html", "ui/tsconfig.app.json",
               "ui/vite.config.ts", "ui/worker/data.ts"}
        channel = {"extensions/chatwoot/staff.mjs"}
        other = {"ui/theme/src/login.tsx", "ui/e2e/accounts.ts",
                 "extensions/connector/src/index.ts", "extensions/bitwarden/vitest.config.ts"}
        for name in lab | channel | other:
            path = self.core / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        pin = self.commit(self.core)
        self.lock.write_text("\n".join([pin, *sorted(lab | channel | other), ""]))
        for group, expected in (("lab", lab), ("chatwoot", channel),
                                ("plugins", channel | {p for p in other if p.startswith("extensions/")}),
                                ("ui", lab | {p for p in other if p.startswith("ui/")})):
            dest = self.root / group
            dest.mkdir()
            self.cli("materialize", group, "--dest", dest)
            self.assertEqual({f.relative_to(dest).as_posix() for f in dest.rglob("*") if f.is_file()},
                             expected)

    def test_modified_and_staged_direct_files_are_preserved(self):
        self.add_direct()
        self.cli("materialize", "all")
        app = self.private / self.ui
        app.write_text("mine")
        for command in ("clean", "materialize"):
            self.cli(command, "all", error="local changes")
            self.assertEqual(app.read_text(), "mine")
            self.assertTrue((self.private / self.desktop).is_file())
        app.write_bytes(self.direct[self.ui])
        self.git(self.private, "add", "-f", self.ui)
        self.cli("check", "--base", self.base, error="shadowed")
        self.cli("clean", "all", error="shadowed")
        self.assertTrue(app.is_file())

    def test_direct_pin_upgrade_and_rollback(self):
        self.add_direct()
        (self.core / self.ui).write_bytes(b"updated")
        newer = self.commit(self.core)
        self.cli("materialize", "ui")
        self.cli("update", newer, error="clean all")
        self.cli("clean", "ui")
        for pin, expected in [(newer, b"updated"), (self.pin, self.direct[self.ui])]:
            self.cli("update", pin)
            self.assertEqual(self.git(self.private, "diff", "--cached", "--name-only"), self.lock.name)
            self.commit(self.private)
            self.cli("materialize", "ui")
            self.assertEqual((self.private / self.ui).read_bytes(), expected)
            self.cli("clean", "ui")

    def test_direct_symlink_parent_and_missing_or_executable_source(self):
        self.add_direct()
        parent = self.private / "ui/src"
        parent.symlink_to(self.root, target_is_directory=True)
        self.cli("materialize", "all", error="symlink")
        self.assertFalse((self.root / "index.ts").exists())
        self.assertFalse((self.private / self.desktop).exists())
        parent.unlink()
        source = self.core / self.ui
        source.chmod(0o755)
        self.cli("update", self.commit(self.core), error="unexpected mode")
        source.unlink()
        self.cli("update", self.commit(self.core), error="Missing")
        self.assertEqual(self.lock.read_text().splitlines()[0], self.pin)

    def test_ci_receives_full_pinned_tree_without_staging_direct_files(self):
        self.add_direct()
        checker = self.private / ".github/scripts/core-proof.py"
        checker.parent.mkdir(parents=True)
        expected = {name: ("100644", self.git(self.core, "rev-parse", f"HEAD:{name}"))
                    for name in self.direct}
        checker.write_text(
            "def import_proof(upstream, pin, owned, private):\n"
            f"    assert pin == {self.pin!r}\n"
            f"    for path, entry in {expected!r}.items():\n"
            "        assert path in owned and private[path] == entry\n"
            "    raise SystemExit('fixture: verified direct blobs')\n")
        self.cli("check", "--ci", error="fixture: verified direct blobs")
        self.assertEqual(self.git(self.private, "ls-files", "--", *self.direct), "")
        self.assertTrue(all(not (self.private / name).exists() for name in self.direct))

    def test_private_addition_warns_without_import(self):
        (self.private / "ui/new").write_text("local")
        self.git(self.private, "add", ".")
        output = self.cli("check", "--base", self.base)
        self.assertIn("default to private", output)
        self.assertIn("ui/new", output)
        self.assertNotIn("ui/new", self.lock.read_text())

    def test_partial_restoration_preserves_tracked_sources(self):
        self.add_direct()
        (self.private / "platform-core.remaining").write_text(self.ui + "\n")
        for name in (self.desktop, self.plugin):
            target = self.private / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.direct[name])
        self.commit(self.private)
        self.cli("check", "--base", self.base)
        self.cli("materialize", "desktop")
        self.cli("materialize", "all")
        self.assertEqual((self.private / self.ui).read_bytes(), self.direct[self.ui])
        self.cli("clean", "all")
        self.assertFalse((self.private / self.ui).exists())
        for name in (self.desktop, self.plugin):
            self.assertEqual((self.private / name).read_bytes(), self.direct[name])
        (self.private / self.plugin).write_bytes(b"changed")
        self.git(self.private, "add", self.plugin)
        self.cli("check", "--base", self.base, error="Core mismatch")

    def test_update_only_listed_paths_and_verify_new_pin(self):
        (self.core / "ui/app").write_text("new")
        (self.core / "ui/config").write_text("example")
        pin = self.commit(self.core)
        self.cli("update", pin)
        self.assertEqual(self.git(self.private, "show", ":ui/app"), "new")
        self.assertEqual((self.private / "ui/app").read_text(), "new")
        self.assertEqual((self.private / "ui/config").read_text(), "private")
        self.assertEqual(self.lock.read_text(), f"{pin}\nui/app\n")
        self.cli("check", "--base", self.base)
        self.lock.write_text(f"{self.pin}\nui/app\n")
        self.cli("check", error="Core mismatch")

    def test_rollback_restores_pin_and_shared_code_together(self):
        (self.core / "ui/app").write_text("fixed")
        self.cli("update", self.commit(self.core))
        self.commit(self.private)
        self.cli("update", self.pin)
        self.assertEqual(self.git(self.private, "show", ":ui/app"), "old")
        self.assertEqual(self.lock.read_text().splitlines()[0], self.pin)
        self.cli("check")

    def test_live_proof_is_required_even_for_unchanged_lock(self):
        (self.private / ".github/scripts").mkdir(parents=True)
        (self.private / ".github/scripts/core-proof.py").write_text(
            "def import_proof(*args): raise SystemExit('fixture: no public pass')\n")
        self.cli("check", "--base", self.base, "--ci", error="fixture: no public pass")

    def test_offline_guard_and_dirty_update(self):
        self.core.rename(self.root / "offline")
        self.cli("check", "--base", self.base)
        (self.private / "ui/app").write_text("local")
        self.cli("update", self.pin, error="clean tracked")
        self.git(self.private, "add", ".")
        self.cli("check", "--base", self.base, error="Core mismatch")
        self.git(self.private, "rm", "-qf", "ui/app")
        self.cli("check", "--base", self.base, error="Core mismatch")

    def test_removal_and_escape(self):
        self.git(self.core, "rm", "-q", "ui/app")
        self.cli("update", self.commit(self.core), error="missing path")
        self.lock.write_text(f"{self.pin}\nui/../outside\n")
        self.cli("check", error="Invalid Core path")


if __name__ == "__main__":
    unittest.main()
