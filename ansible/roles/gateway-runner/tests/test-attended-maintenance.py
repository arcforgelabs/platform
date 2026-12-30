"""Offline controller checks using the real direct approval and durable journal."""
import os
import runpy
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

FILES = Path(__file__).resolve().parents[1] / "files"
module = runpy.run_path(str(FILES / "attended_maintenance.py"))
direct = runpy.run_path(str(FILES / "platform-role-direct"))
Session, Status = module["Session"], module["Status"]
report, attend, close_job = module["report"], module["attend"], module["close_job"]
job = Session("maintenance-100000000001", "b6c82748-6611-4e04-aaaa-aaaaaaaaaaaa",
              "a"*40, "Check service health")


class Maintenance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.journals = SimpleNamespace(**runpy.run_path(str(FILES / "platform-operator-command")))
        self.journals.journal_file.__globals__["JOURNAL"] = self.root
        self.argv = ["attended-maintenance", job.source, job.job]
        self.role = Mock()
        self.role.host_lock.side_effect = lambda name: os.open(os.devnull, os.O_RDONLY)
        self.role.installed_source.return_value.selected.return_value = job.source
        self.approval = direct["Approval"](self.role, lambda path: path, self.root, self.argv)
        self.approval.session = "device"
        self.approval.admitted_session = Mock(return_value="device")
        self.approval.journal_owner = Mock(return_value=self.journals)
        self.approval.check_maintenance_history = Mock()
        self.staff = Mock()
        self.staff.login.return_value = dict(approval_id="decision", proof_sha256="f"*64,
                                             staff_subject="fixture", deadline=time.monotonic()+60)
        self.approval.load = Mock(return_value=self.staff)
        self.stage = "samuel-direct-stage-2835"
        for account in (self.stage, self.approval.account):
            (self.root / account).mkdir()
        for i in range(18):
            self.journals.journal_append(self.stage, dict(job=str(i),staff_subject="fixture"))
        self.receipt = dict(journal="stage-2835-relink", job="repair", source="b"*40,
                            target="prod-forge-gateway", operation="stage-relink",
                            staff_subject="fixture", proof_sha256="c"*64)
        self.journals.journal_append(self.stage, dict(self.receipt, event="start", command="stage-relink " + "b"*40))
        self.host = Mock()
        self.host.eligible_instance.return_value = job.instance
        self.host.open.return_value = Status(job, True, True)
        self.host.status.return_value = Status(job, False, False)

    def start(self, completed=True):
        if completed:
            self.journals.journal_append(self.stage, dict(self.receipt, event="end", result="done", exit=0))
        with open(os.devnull, "w") as terminal, patch("builtins.open", return_value=terminal):
            attend(self.approval, object(), self.host, job)

    def records(self):
        return report(self.journals)

    def close(self):
        close_job(self.role, self.journals, job.job, self.host)

    def test_one_decision_one_row_and_status_only(self):
        def connected(session):
            row, = self.records()
            self.assertEqual(row[:3], (job.job, job.instance, job.reason))
            self.assertTrue(row[3])
            self.assertIsNone(row[4])
        self.host.attach.side_effect = connected
        self.start()
        self.assertTrue(self.records()[0][4])
        self.staff.login.assert_called_once()
        self.assertEqual(self.host.method_calls[-3:],
                         [call.revoke(job), call.terminate(job), call.status(job)])
        with self.assertRaises(ValueError):
            self.approval.qualify(None, None, None)
        self.host.open.assert_called_once_with(job)

    def test_disabled_dispatch_and_invalid_job(self):
        self.assertEqual(direct["main"](self.argv), 2)
        with self.assertRaises(ValueError):
            direct["parse_request"](self.argv[:2]+["other-job"])

    def test_interrupted_repair_blocks_approval(self):
        with self.assertRaises(ValueError):
            self.start(False)
        self.staff.login.assert_not_called()

    def test_expired_decision(self):
        self.staff.login.return_value["deadline"] = 0
        with self.assertRaises(ValueError):
            self.start()
        self.host.open.assert_not_called()
        self.assertFalse(self.records())

    def test_target_changes_during_approval(self):
        self.host.eligible_instance.side_effect = [job.instance, None]
        with self.assertRaises(ValueError):
            self.start()
        self.host.open.assert_not_called()
        self.assertTrue(self.records()[0][4])

    def test_device_lost_before_attach(self):
        self.approval.admitted_session.side_effect = ["device"]*4 + ["changed"]
        with self.assertRaises(ValueError):
            self.start()
        self.host.attach.assert_not_called()
        self.host.terminate.assert_called_once_with(job)

    def test_failed_close_survives_restart(self):
        self.host.status.return_value = None
        with self.assertRaises(RuntimeError):
            self.start()
        self.assertIsNone(self.records()[0][4])
        for state in (Status(job, True, False), Status(job, False, True),
                      Status(replace(job, job="maintenance-100000000002"), False, False)):
            self.host.status.return_value = state
            with self.assertRaises(RuntimeError):
                self.close()
        self.host.status.return_value = Status(job, False, False)
        self.close()
        self.assertTrue(self.records()[0][4])
        self.host.open.assert_called_once_with(job)

    def test_launch_failure_closes_decision(self):
        self.host.open.side_effect = OSError("lost")
        with self.assertRaises(OSError):
            self.start()
        self.host.terminate.assert_called_once_with(job)
        self.assertTrue(self.records()[0][4])

    def test_revoke_failure_still_attempts_termination(self):
        self.host.revoke.side_effect = OSError("unreachable")
        with self.assertRaises(OSError):
            self.start()
        self.host.terminate.assert_called_once_with(job)
        self.assertIsNone(self.records()[0][4])

    def test_separate_close_is_idempotent(self):
        self.host.attach.side_effect = lambda session: self.close()
        self.start()
        self.host.revoke.assert_called_once_with(job)
        self.assertTrue(self.records()[0][4])


if __name__ == "__main__":
    unittest.main()
