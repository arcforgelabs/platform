#!/usr/bin/env python3
"""Offline audit upload test. Uses synthetic credentials and no network."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from jinja2 import Environment, StrictUndefined
import yaml


ROLE = Path(__file__).resolve().parents[1]


def base_values(env):
    values = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
    values.update(
        playbook_dir="/synthetic/ansible/playbooks",
        inventory_hostname="test-host",
        ansible_managed="synthetic test",
    )
    for key, value in list(values.items()):
        if isinstance(value, str):
            values[key] = env.from_string(value).render(values)
    return values


def synthetic_lookup(args):
    identity = {
        "r2-writer.sops.yaml": "snapshot",
        "audit-writer.sops.yaml": "audit",
    }[Path(args[-1]).name]
    field = {
        '["r2_account_id"]': "account",
        '["r2_access_key_id"]': "id",
        '["r2_secret_access_key"]': "secret",
    }[args[3]]
    return f"synthetic-{identity}-{field}"


def render_backup_files(env, values, *, audit_sops_exists: bool, backup: Path):
    values = dict(values)
    values["openbao_audit_ship_env"] = (
        "/etc/openbao/backup/r2-audit.env"
        if audit_sops_exists
        else "/etc/openbao/backup/r2.env"
    )
    values["openbao_audit_ship_curlrc"] = (
        "/etc/openbao/backup/r2-audit.curlrc"
        if audit_sops_exists
        else "/etc/openbao/backup/r2.curlrc"
    )
    for task in yaml.safe_load((ROLE / "tasks/main.yml").read_text()):
        if task.get("when") == "openbao_audit_r2_sops_stat.stat.exists" and not audit_sops_exists:
            continue
        for module in ("ansible.builtin.copy", "ansible.builtin.template"):
            config = task.get(module, {})
            dest = config.get("dest", "")
            if not dest.startswith("/etc/openbao/backup/r2"):
                continue
            text = config.get("content")
            if text is None:
                text = (ROLE / "templates" / config["src"]).read_text()
            (backup / Path(dest).name).write_text(env.from_string(text).render(values))
    return values


class AuditCredentialsTest(unittest.TestCase):
    def _run_shipper(self, *, audit_sops_exists: bool, expect_audit_creds: bool):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            backup = root / "etc/openbao/backup"
            backup.mkdir(parents=True)
            audit = root / "audit"
            audit.mkdir()
            closed = audit / "audit-20261029T010000Z.log.gz"
            closed.write_bytes(b"synthetic audit data")
            env = Environment(undefined=StrictUndefined)
            env.globals["lookup"] = lambda plugin, command: synthetic_lookup(shlex.split(command))
            env.filters["quote"] = shlex.quote
            values = base_values(env)
            values["openbao_audit_dir"] = str(audit)
            values = render_backup_files(env, values, audit_sops_exists=audit_sops_exists, backup=backup)

            if expect_audit_creds:
                cred = 'user = "synthetic-audit-id:synthetic-audit-secret"'
                endpoint = "https://synthetic-audit-account.r2.cloudflarestorage.com"
            else:
                cred = 'user = "synthetic-snapshot-id:synthetic-snapshot-secret"'
                endpoint = "https://synthetic-snapshot-account.r2.cloudflarestorage.com"

            curl = root / "curl"
            curl.write_text(
                f'''#!/usr/bin/env python3
import pathlib, sys
args = sys.argv[1:]
config = pathlib.Path(args[args.index("-K") + 1]).read_text()
assert {cred!r} in config, "wrong credentials for this mode"
assert args[-1].startswith({endpoint!r}), "wrong endpoint"
assert pathlib.Path(args[args.index("-T") + 1]).read_bytes() == b"synthetic audit data"
'''
            )
            curl.chmod(0o755)
            job = env.from_string((ROLE / "templates/openbao-audit-ship.sh.j2").read_text()).render(values)
            job = job.replace("/etc/openbao/backup/", str(backup) + "/")
            result = subprocess.run(
                ["bash", "-c", job],
                env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}"},
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(closed.exists(), "successful upload must remove the closed file")
            return values

    def test_audit_upload_uses_its_own_credentials_when_audit_sops_exists(self):
        self._run_shipper(audit_sops_exists=True, expect_audit_creds=True)

    def test_playbook_keeps_legacy_shipper_paths_until_audit_sops_exists(self):
        values = self._run_shipper(audit_sops_exists=False, expect_audit_creds=False)
        self.assertEqual(values["openbao_audit_ship_env"], "/etc/openbao/backup/r2.env")
        self.assertEqual(values["openbao_audit_ship_curlrc"], "/etc/openbao/backup/r2.curlrc")


if __name__ == "__main__":
    unittest.main()
