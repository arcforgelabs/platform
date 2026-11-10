#!/usr/bin/env python3
"""Prove selected, encrypted backup versions through the rendered shell job.

Uses native restic and synthetic files only. No cloud account or root is needed.
Only filesystem locations and the native restic backup clock are isolated.
Set RESTIC_TEST_BINARY to a verified local binary when restic is not on PATH.
Set BACKUP_TEMPLATE_REV to run the same contract against a prior Git revision.
"""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

import jinja2
import yaml

try:
    from ansible.template import trust_as_template
except ImportError:  # ansible-core before 2.19 templates every string.
    trust_as_template = str

ROOT = Path(__file__).resolve().parents[4]
ROLE = ROOT / "ansible/roles/workstation"
TEMPLATE = "ansible/roles/workstation/templates/workstation-backup.sh.j2"
RESTIC = os.environ.get("RESTIC_TEST_BINARY") or shutil.which("restic")


class BackupFlow(unittest.TestCase):
    def test_configuration_versions_restore_without_unselected_data(self):
        self.assertIsNotNone(RESTIC, "Install restic or set RESTIC_TEST_BINARY")
        with tempfile.TemporaryDirectory(prefix="workstation-backup-") as folder:
            root = Path(folder)
            home, state, auth = root / "home", root / "state", root / "auth"
            home.mkdir(); auth.mkdir()
            selected = home / ".gitconfig"
            selected.write_text("version one")
            (home / "unselected.bin").write_bytes(b"not configuration" * 1000)
            (auth / "backup.pass").write_text("synthetic-test-password")
            env = os.environ.copy()
            env.update(RESTIC_REPOSITORY=str(root / "repository"),
                       RESTIC_PASSWORD_FILE=str(auth / "backup.pass"))
            def run(*args):
                return subprocess.run([str(RESTIC), *args], env=env, text=True,
                                      capture_output=True, check=True).stdout
            run("init")
            (auth / "backup.env").write_text(
                "RESTIC_REPOSITORY=" + shlex.quote(str(root / "repository")) + chr(10))
            source = (ROOT / TEMPLATE).read_text()
            if os.environ.get("BACKUP_TEMPLATE_REV"):
                source = subprocess.check_output(
                    ["git", "show", os.environ["BACKUP_TEMPLATE_REV"] + ":" + TEMPLATE],
                    cwd=ROOT, text=True)
            renderer = jinja2.Environment(undefined=jinja2.StrictUndefined, trim_blocks=True)
            renderer.filters["quote"] = shlex.quote
            source = renderer.from_string(source).render(
                workstation_home=str(home), inventory_hostname="synthetic-workstation",
                workstation_backup_enabled=True, workstation_backup_scope="configs",
                workstation_backup_roots={"configs": [str(selected)]},
                workstation_backup_excludes=[])
            source = source.replace("/etc/arc-forge", str(auth))
            source = source.replace("/var/lib/arc-forge/backup", str(state))
            script = root / "backup.sh"; script.write_text(source)
            bin_dir = root / "bin"; bin_dir.mkdir()
            # The real CLI clock creates two daily versions without a real wait.
            wrapper = bin_dir / "restic"
            wrapper.write_text("#!/usr/bin/env python3" + chr(10) +
                "import os,sys,pathlib" + chr(10) +
                "a=sys.argv[1:]" + chr(10) +
                "if a[0]=='backup':" + chr(10) +
                " p=pathlib.Path(os.environ['TEST_CLOCK']); n=int(p.read_text()) if p.exists() else 0; p.write_text(str(n+1)); a[1:1]=['--time', '2026-11-%02d 03:15:00' % (n+1)]" + chr(10) +
                "os.execv(os.environ['TEST_REAL_RESTIC'],[os.environ['TEST_REAL_RESTIC'],*a])" + chr(10))
            wrapper.chmod(0o700)
            job_env = env | {"PATH": str(bin_dir) + ":" + env["PATH"],
                             "TEST_REAL_RESTIC": str(RESTIC), "TEST_CLOCK": str(root / "clock")}
            for text in ("version one", "version two"):
                selected.write_text(text)
                completed = subprocess.run(["bash", str(script)], env=job_env, capture_output=True, text=True)
                self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            snapshots = json.loads(run("snapshots", "--json"))
            self.assertEqual(len(snapshots), 2)
            for snapshot, expected in zip(snapshots, ("version one", "version two")):
                target = root / snapshot["short_id"]
                run("restore", snapshot["id"], "--target", str(target))
                self.assertEqual((target / str(selected).lstrip("/")).read_text(), expected)
                self.assertFalse((target / str(home / "unselected.bin").lstrip("/")).exists())
            self.assertEqual((state / "scope").read_text().strip(), "configs")
            self.assertTrue((state / "last-success").exists())
            # Failure must not initialise another repository or claim fresh success.
            marker = (state / "last-success").stat().st_mtime_ns
            missing = root / "missing-repository"
            (auth / "backup.env").write_text("RESTIC_REPOSITORY=" + shlex.quote(str(missing)) + chr(10))
            failed = subprocess.run(["bash", str(script)], env=job_env, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(missing.exists())
            self.assertEqual((state / "last-success").stat().st_mtime_ns, marker)

    def test_default_does_not_approve_an_upload(self):
        defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.assertFalse(defaults["workstation_backup_enabled"])
        self.assertEqual(defaults["workstation_backup_scope"], "configs")
        self.assertEqual(defaults["workstation_backup_roots"]["data"], [])
        renderer = jinja2.Environment(undefined=jinja2.StrictUndefined, trim_blocks=True)
        renderer.filters["quote"] = shlex.quote
        script = renderer.from_string((ROOT / TEMPLATE).read_text()).render(
            **(defaults | {"workstation_home": "/home/synthetic", "inventory_hostname": "synthetic-workstation"}))
        refused = subprocess.run(["bash"], input=script, capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Backups are disabled", refused.stderr)

    def test_selected_roots_reject_scalar_mapping_and_nonabsolute_paths(self):
        from ansible.parsing.dataloader import DataLoader
        from ansible.template import Templar
        tasks = yaml.safe_load((ROLE / "tasks/backup-linux.yml").read_text())
        conditions = tasks[0]["ansible.builtin.assert"]["that"]
        for roots, expected in ((["/etc/fstab"], True), ("/etc/fstab", False),
                                ({"/etc/fstab": True}, False), ([], False),
                                (["relative"], False), ([""], False),
                                (["/etc/fstab", 1], False), (["/"], False),
                                (["/./"], False), (["/etc/.."], False),
                                (["/../"], False), (["//"], False)):
            with self.subTest(roots=roots):
                templar = Templar(loader=DataLoader(), variables={
                    "workstation_backup_enabled": True, "workstation_backup_scope": "configs",
                    "workstation_backup_roots": {"configs": roots}})
                accepted = all(templar.template(trust_as_template("{{ " + condition + " }}")) for condition in conditions)
                self.assertEqual(accepted, expected)

    def test_timer_requires_explicit_activation_and_both_private_files(self):
        from ansible.parsing.dataloader import DataLoader
        from ansible.template import Templar
        tasks = yaml.safe_load((ROLE / "tasks/backup-linux.yml").read_text())
        expression = next(task["ansible.builtin.set_fact"]["workstation_backup_ready"]
                          for task in tasks if "ansible.builtin.set_fact" in task)
        private = {"isreg": True, "pw_name": "root", "mode": "0600"}
        for enabled, files, expected in (
                (False, [private, private], False),
                (True, [private, private], True),
                (True, [private, {}], False),
                (True, [private, private | {"mode": "0644"}], False),
                (True, [private, private | {"pw_name": "other"}], False)):
            with self.subTest(enabled=enabled, files=files):
                templar = Templar(loader=DataLoader(), variables={
                    "workstation_backup_enabled": enabled,
                    "workstation_backup_secrets": {"results": [{"stat": item} for item in files]}})
                self.assertIs(templar.template(trust_as_template(expression)), expected)


if __name__ == "__main__":
    unittest.main()
