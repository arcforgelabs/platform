"""Check exact claim and SSH request handling using disposable replies."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from runner_client import run


class RunnerClient(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        fixture = Path(directory.name)
        self.config = {"grant": "20000000-0000-0000-0000-000000000002", "writer_host": "writer.fixture.invalid"}
        for name in ("pg_service", "pg_pass", "known_hosts", "ssh_key"):
            path = fixture / name
            path.touch()
            self.config[name] = str(path)

    @patch("runner_client.subprocess.run")
    def test_waiting_and_invalid_claims_never_open_ssh(self, process):
        process.return_value.stdout = ""
        self.assertEqual(run(self.config, "create"), {"status": "waiting"})
        process.assert_called_once()
        for bad in ("warning\n1", "-1", str(2**63)):
            process.reset_mock()
            process.return_value.stdout = bad
            with self.assertRaisesRegex(ValueError, "claim"):
                run(self.config, "create")
            process.assert_called_once()

    @patch("runner_client.subprocess.run")
    def test_each_operation_has_its_own_pinned_ssh_login(self, process):
        for operation, generation, user, status in (("create", 1, "a", "reconcile"),
                                                    ("reconcile", 2, "b", "completed")):
            process.reset_mock()
            process.side_effect = [subprocess.CompletedProcess([], 0, str(generation)),
                                   subprocess.CompletedProcess([], 0, json.dumps({"status": status}))]
            self.assertEqual(run(self.config, operation),
                             {"generation": generation, "operation": operation, "status": status})
            claim, remote = process.call_args_list
            self.assertEqual(claim.kwargs["env"]["PGSERVICE"], "canary_runner")
            self.assertEqual(remote.args[0][-1], f"runner-canary-{user}@writer.fixture.invalid")
            self.assertIn("StrictHostKeyChecking=yes", remote.args[0])
            port_flag = remote.args[0].index("-p")
            self.assertEqual(remote.args[0][port_flag + 1], "2222")
            self.assertIn("IdentityAgent=none", remote.args[0])
            self.assertNotIn("PGPASSFILE", remote.kwargs["env"])
            self.assertEqual(json.loads(remote.kwargs["input"]), {"generation": generation, "operation": operation})


if __name__ == "__main__":
    unittest.main()
