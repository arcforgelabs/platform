"""Offline checks for one-at-a-time connector failover and recovery."""

import importlib.util
import subprocess
import unittest
from pathlib import Path
from unittest.mock import mock_open, patch


SOURCE = Path(__file__).resolve().parents[2] / "ansible/roles/keycloak/files/connector-failover.py"
SPEC = importlib.util.spec_from_file_location("connector_failover", SOURCE)
failover = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(failover)


class ConnectorFailoverTests(unittest.TestCase):
    def setUp(self):
        self.commands = []
        lock_file_patch = patch.object(failover, "open", mock_open(), create=True)
        lock_file_patch.start()
        self.addCleanup(lock_file_patch.stop)
        lock_patch = patch.object(failover.fcntl, "flock")
        self.lock = lock_patch.start()
        self.addCleanup(lock_patch.stop)
        self.command_patch = patch.object(failover, "command", side_effect=self.command)
        self.command_patch.start()
        self.addCleanup(self.command_patch.stop)
        monitor_patch = patch.object(failover, "sample_until_stopped", return_value=(6, 0))
        monitor_patch.start()
        self.addCleanup(monitor_patch.stop)

    def command(self, *argv):
        self.commands.append(argv)
        return "inactive" if "--property=ActiveState" in argv else ""

    def test_restore_primary_before_stopping_replica(self):
        with patch.object(failover, "wait_ready"), patch.object(failover, "public_discovery", return_value=True):
            failover.main()
        primary_start = ("/usr/bin/systemctl", "start", failover.PRIMARY)
        replica_stop = ("/usr/bin/systemctl", "stop", failover.REPLICA)
        self.assertLess(self.commands.index(primary_start), self.commands.index(replica_stop))

    def test_failed_discovery_restores_primary_and_preserves_replica(self):
        with patch.object(failover, "wait_ready"), patch.object(failover, "public_discovery", side_effect=[True, False]):
            with self.assertRaisesRegex(RuntimeError, "Public discovery failed with only"):
                failover.main()
        primary_stop = ("/usr/bin/systemctl", "stop", failover.PRIMARY)
        primary_start = ("/usr/bin/systemctl", "start", failover.PRIMARY)
        self.assertEqual(self.commands[0][0], "/usr/bin/systemd-run")
        self.assertEqual(self.commands[0][-1], failover.PRIMARY)
        self.assertLess(self.commands.index(primary_stop), self.commands.index(primary_start))
        self.assertNotIn(("/usr/bin/systemctl", "stop", failover.REPLICA), self.commands)

    def test_failed_restore_leaves_timer_armed_and_preserves_replica(self):
        def command(*argv):
            if argv == ("/usr/bin/systemctl", "start", failover.PRIMARY):
                raise subprocess.CalledProcessError(1, argv)
            return self.command(*argv)

        with patch.object(failover, "command", side_effect=command), patch.object(failover, "wait_ready"):
            with patch.object(failover, "public_discovery", return_value=True):
                with self.assertRaises(subprocess.CalledProcessError):
                    failover.main()
        self.assertEqual(self.commands[0][0], "/usr/bin/systemd-run")
        self.assertFalse(any(argv[-1].endswith(".timer") for argv in self.commands))
        self.assertNotIn(("/usr/bin/systemctl", "stop", failover.REPLICA), self.commands)

    def test_busy_host_refuses_before_touching_either_connector(self):
        self.lock.side_effect = BlockingIOError
        with self.assertRaises(BlockingIOError):
            failover.main()
        self.assertEqual(self.commands, [])


if __name__ == "__main__":
    unittest.main()
