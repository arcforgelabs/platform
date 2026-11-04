#!/usr/bin/env python3
"""Run the fixed checker with synthetic command-line peers; no root/network."""
import json
import os
from pathlib import Path
import subprocess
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


if __name__ == "__main__":
    unittest.main()
