#!/usr/bin/env python3
"""Run the fixed checker with synthetic command-line peers; no root/network."""
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class RaftCheckTest(unittest.TestCase):
    def test_voters_and_secret_free_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = {
                "id": '#!/bin/sh\necho 0\n',
                "tailscale": '#!/bin/sh\necho \'{"MagicDNSSuffix":"example.ts.net"}\'\n',
                "bao": '''#!/bin/sh
case "$1" in
 login) echo synthetic-sensitive-token ;;
 operator) cat "$PEERS" ;;
esac
''',
            }
            for name, source in tools.items():
                path = root / name
                path.write_text(source.replace("\\n", "\n"))
                path.chmod(0o755)
            servers = [{"node_id": n, "address": n + ".example.ts.net:8201", "voter": True, "leader": i == 0}
                       for i, n in enumerate(["prod-forge-openbao", "prod-forge-openbao-2", "prod-forge-openbao-3"])]
            for nodes, success in ((servers, True), (servers[:2], False),
                                   ([{**n, "voter": False} for n in servers], False),
                                   ([{**n, "leader": False} for n in servers], False)):
                peers = root / "peers.json"
                peers.write_text(json.dumps({"data": {"config": {"servers": nodes}}}))
                result = subprocess.run(["bash", str(HERE / "raft-check.sh")], text=True, capture_output=True,
                                        env={**os.environ, "PATH": str(root) + ":" + os.environ["PATH"], "PEERS": str(peers)})
                self.assertEqual(result.returncode == 0, success, result.stderr)
                self.assertNotIn("synthetic-sensitive-token", result.stdout + result.stderr)
                if success:
                    self.assertEqual(len(result.stdout.splitlines()), 4)


class CeremonyTest(unittest.TestCase):
    def test_fixed_main_forwarding_and_rejected_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "scripts/openbao/staff-ceremony.sh"
            script.parent.mkdir(parents=True)
            shutil.copyfile(HERE / "staff-ceremony.sh", script)
            kit = root / "secrets/recovery/openbao-init-synthetic.sops.json"
            kit.parent.mkdir(parents=True)
            kit.write_text("{}")
            tools = root / "bin"
            tools.mkdir()
            (tools / "sops").write_text("#!/bin/sh\necho synthetic-recovery-input\n")
            (tools / "ssh").write_text("#!/bin/sh\ncat >/dev/null\nprintf '%s\\n' \"$@\"\n")
            for tool in tools.iterdir():
                tool.chmod(0o755)
            for argv, step, ref in ((["--raft", "main"], "raft-staff", "main"),
                                    (["main"], "staff", "main"),
                                    (["--raft", "a" * 40], "raft-staff", "a" * 40)):
                result = subprocess.run(["bash", str(script), *argv], text=True, capture_output=True,
                                        env={**os.environ, "PATH": str(tools) + ":" + os.environ["PATH"]})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), ["-T", "prod-forge-gateway", "sudo", "-n", "platform-openbao", step, ref])
                self.assertNotIn("synthetic-recovery-input", result.stdout + result.stderr)
            for argv in (["--raft", "branch"], ["--raft", "main", "extra"], ["--bad", "main"], ["--raft", "-e"]):
                result = subprocess.run(["bash", str(script), *argv], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
