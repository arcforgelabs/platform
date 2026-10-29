#!/usr/bin/env python3
"""Run the R2 role tasks and audit job locally, with synthetic inputs only."""
import getpass
import grp
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml


ROLE = Path(__file__).resolve().parents[1]


class AuditCredentialsTest(unittest.TestCase):
    def test_role_and_upload_before_and_after_audit_secret_arrives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            backup = root / "backup"
            backup.mkdir()
            audit = root / "audit"
            audit.mkdir()
            secrets = root / "secrets"
            secrets.mkdir()
            (secrets / "r2-writer.sops.yaml").touch()
            # The stand-in refuses a missing file, as SOPS does.
            sops = root / "sops"
            sops.write_text('''#!/usr/bin/env python3
from pathlib import Path
import sys
path = Path(sys.argv[-1])
if not path.is_file():
    sys.exit("missing synthetic SOPS file")
identity = "audit" if path.name == "audit-writer.sops.yaml" else "snapshot"
field = {'["r2_account_id"]': "account", '["r2_access_key_id"]': "id", '["r2_secret_access_key"]': "secret"}[sys.argv[3]]
print(f"synthetic-{identity}-{field}")
''')
            sops.chmod(0o755)
            tasks = []
            for task in yaml.safe_load((ROLE / "tasks/main.yml").read_text()):
                if "openbao_audit_r2_sops_file" in task.get("ansible.builtin.stat", {}).get("path", ""):
                    tasks.append(task)
                for module in ("ansible.builtin.copy", "ansible.builtin.template"):
                    config = task.get(module, {})
                    if not config.get("dest", "").startswith("/etc/openbao/backup/r2"):
                        continue
                    config.update(dest=str(backup / Path(config["dest"]).name),
                                  owner=getpass.getuser(), group=grp.getgrgid(os.getgid()).gr_name)
                    if "src" in config:
                        config["src"] = str(ROLE / "templates" / config["src"])
                    tasks.append(task)
            tasks.append({"ansible.builtin.template": {
                "src": str(ROLE / "templates/openbao-audit-ship.sh.j2"), "dest": str(root / "ship.sh"),
            }})
            play = root / "play.yml"
            play.write_text(yaml.safe_dump([{
                "hosts": "all", "connection": "local", "gather_facts": False,
                "vars": {**yaml.safe_load((ROLE / "defaults/main.yml").read_text()),
                         "openbao_secrets_dir": str(secrets), "openbao_audit_dir": str(audit),
                         "ansible_python_interpreter": sys.executable}, "tasks": tasks,
            }]))
            curl = root / "curl"
            curl.write_text('''#!/usr/bin/env python3
import os, pathlib, sys
args = sys.argv[1:]
identity = os.environ["EXPECTED_IDENTITY"]
config = pathlib.Path(args[args.index("-K") + 1]).read_text()
assert f'user = "synthetic-{identity}-id:synthetic-{identity}-secret"' in config, "wrong audit credentials"
assert args[-1] == f"https://synthetic-{identity}-account.r2.cloudflarestorage.com/arcforge-platform-deploy-log/openbao-audit/test-host/2026/audit-20261029T010000Z.log.gz", "wrong audit endpoint or object"
assert pathlib.Path(args[args.index("-T") + 1]).read_bytes() == b"synthetic audit data"
''')
            curl.chmod(0o755)
            env = {**os.environ, "PATH": f"{root}:{Path(sys.executable).parent}:{os.environ['PATH']}",
                   "ANSIBLE_LOCAL_TEMP": str(root / "ansible-local"),
                   "ANSIBLE_REMOTE_TEMP": str(root / "ansible-remote")}
            for present, identity in ((False, "snapshot"), (True, "audit")):
                with self.subTest(audit_secret_present=present):
                    if present:
                        (secrets / "audit-writer.sops.yaml").touch()
                    result = subprocess.run(
                        [str(Path(sys.executable).with_name("ansible-playbook")), "-i", "test-host,", str(play)],
                        env=env, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    for name in ("r2-audit.env", "r2-audit.curlrc"):
                        self.assertEqual((backup / name).exists(), present)
                    closed = audit / "audit-20261029T010000Z.log.gz"
                    closed.write_bytes(b"synthetic audit data")
                    job = (root / "ship.sh").read_text().replace("/etc/openbao/backup/", str(backup) + "/")
                    result = subprocess.run(["bash", "-c", job], env={**env, "EXPECTED_IDENTITY": identity},
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertFalse(closed.exists(), "successful upload must remove the closed file")
                    self.assertIn('user = "synthetic-snapshot-id:synthetic-snapshot-secret"',
                                  (backup / "r2.curlrc").read_text())


if __name__ == "__main__":
    unittest.main()
