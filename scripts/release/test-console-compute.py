"""Synthetic billing and job rows. No authenticated calls."""
from contextlib import nullcontext
from decimal import Decimal
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import console_compute as c

SOURCE = "e"*40
REQUEST = "f"*64
SLOT = "console-once-" + "1"*32


def assignment(local=False):
    name = SLOT if local else "GitHub Actions 1"
    ticket = c.Ticket(SOURCE, REQUEST, "local" if local else "github",
                      SLOT if local else c.HOSTED, int(time.time()) + 300)
    env = dict(GITHUB_RUN_ID="101", GITHUB_RUN_ATTEMPT="1", GITHUB_JOB="execute",
               GITHUB_REPOSITORY=c.REPO, GITHUB_REPOSITORY_ID="1409878220",
               GITHUB_REPOSITORY_OWNER_ID="283047083", GITHUB_EVENT_NAME="workflow_dispatch",
               GITHUB_REF="refs/heads/main", GITHUB_REF_PROTECTED="true",
               GITHUB_WORKFLOW_REF=f"{c.REPO}/{c.WORKFLOW}@refs/heads/main",
               GITHUB_WORKFLOW_SHA=SOURCE, GITHUB_SHA=SOURCE, RUNNER_OS="Linux",
               RUNNER_ARCH="X64", RUNNER_NAME=name, CONSOLE_PROVIDER=ticket.provider,
               CONSOLE_TICKET=ticket.digest,
               CONSOLE_RUNNER_ENVIRONMENT="self-hosted" if local else "github-hosted")
    job = dict(run_id=101, id=201, run_attempt=1, name="execute", runner_name=name,
               head_sha=SOURCE, status="in_progress", runner_id=123,
               runner_group_id=int(local), runner_group_name=c.GROUP if local else "GitHub Actions",
               labels=list(c.LABELS) if local else [c.HOSTED])
    return ticket, env, job


class Compute(unittest.TestCase):
    def setUp(self):
        self.row = dict(budget_scope="organization", budget_entity_name="arcforgelabs",
                        budget_product_sku="actions", prevent_further_usage=True,
                        budget_amount=10, consumed_amount=0, id="a"*36)
        self.item = dict(product="Actions", sku="actions_linux", pricePerUnit=Decimal(".006"),
                         netAmount=Decimal("9.79"))
        self.usage = dict(timePeriod=dict(year=1970, month=1), organization="arcforgelabs",
                          product="Actions", usageItems=[self.item])
        self.get = {c.BILLING + "/budgets?per_page=100": dict(
            budgets=[self.row], total_count=1, has_next_page=False),
            c.BILLING + "/budgets/" + self.row["id"]: self.row,
            c.BILLING + "/usage/summary?product=actions": self.usage}.__getitem__

    def test_full_timeout_and_outstanding(self):
        self.assertEqual(c.capacity(self.get, 0), (21, 21))
        self.assertEqual(c.choose(self.get, reserved_cents=0, now=0), "github")
        self.assertEqual(c.choose(self.get, reserved_cents=1, now=0), "local")
        self.row["consumed_amount"] = 10
        self.assertEqual(c.choose(self.get, reserved_cents=0, now=0), "local")
        self.row["consumed_amount"] = 0
        self.item["netAmount"] = 13
        self.assertEqual(c.choose(self.get, reserved_cents=0, now=0), "local")

    def test_missing_stale_or_blocked(self):
        self.assertEqual(c.choose(self.get, reserved_cents=0, now=4000000), "local")
        self.assertEqual(c.choose(Mock(side_effect=OSError), reserved_cents=0), "local")
        self.assertEqual(c.choose(self.get, reserved_cents=0, now=0, blocked=True), "local")
        self.row["prevent_further_usage"] = False
        self.assertEqual(c.choose(self.get, reserved_cents=0, now=0), "local")

    def scheduler(self):
        s = Mock()
        s.billing = self.get
        s.lock.return_value = nullcontext()
        s.unstarted.return_value = s.pin_once.return_value = s.dispatch_once.return_value = True
        s.github_blocked.return_value = False
        s.outstanding_cents.return_value = 0
        s.reserve_isolated.return_value = SLOT
        return s

    @patch.object(c.time, "time", return_value=0)
    def test_no_second_provider_after_lost_reply(self, clock):
        s = self.scheduler()
        s.unstarted.side_effect = [True, False]
        s.reserve_hosted.return_value = True
        s.dispatch_once.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            c.dispatch(s, SOURCE, REQUEST)
        with self.assertRaises(ValueError):
            c.dispatch(s, SOURCE, REQUEST)
        s.pin_once.assert_called_once()
        s.dispatch_once.assert_called_once()
        s.reserve_isolated.assert_not_called()

    @patch.object(c.time, "time", return_value=0)
    def test_explicit_denial_only(self, clock):
        s = self.scheduler()
        s.reserve_hosted.return_value = None
        with self.assertRaises(ValueError):
            c.dispatch(s, SOURCE, REQUEST)
        s.reserve_isolated.assert_not_called()
        s.reserve_hosted.return_value = False
        t = c.dispatch(s, SOURCE, REQUEST)
        self.assertEqual(t.provider, "local")
        s.dispatch_once.assert_called_once_with(c.REPO, c.WORKFLOW, t.dispatch(0))

    def test_no_local_slot(self):
        s = self.scheduler()
        s.github_blocked.return_value = True
        s.reserve_isolated.return_value = "platform-workstation-ci"
        with self.assertRaises(ValueError):
            c.dispatch(s, SOURCE, REQUEST)
        s.dispatch_once.assert_not_called()
        s.reserve_hosted.assert_not_called()

    def test_assignment(self):
        for local in (True, False):
            t, env, job = assignment(local)
            c.verify_job(t, env, job, time.time())
            for change in [dict(runner_group_name="platform-workstation-ci"), dict(run_attempt=2),
                           dict(head_sha="a"*40), dict(labels=["ubuntu-latest"]), dict(run_id=99)]:
                with self.assertRaises(ValueError):
                    c.verify_job(t, env, job | change, time.time())
            with self.assertRaises(ValueError):
                c.verify_job(t, env, job, t.expires)


if __name__ == "__main__":
    unittest.main()
