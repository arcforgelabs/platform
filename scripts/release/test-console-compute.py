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
               runner_group_id=int(bool(local)), runner_group_name=c.GROUP if local else "GitHub Actions",
               labels=list(c.LABELS) if local else [c.HOSTED])
    if local == "blacksmith":
        ticket = c.Ticket(SOURCE, REQUEST, "blacksmith", c.BLACKSMITH, ticket.expires)
        name = c.BLACKSMITH + "-" + "a"*16
        env.update(CONSOLE_PROVIDER=ticket.provider, CONSOLE_TICKET=ticket.digest, RUNNER_NAME=name)
        job.update(runner_name=name, runner_group_name=c.BLACKSMITH_GROUP,
                   runner_group_id=c.BLACKSMITH_GROUP_ID, labels=[c.BLACKSMITH])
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

    def test_v0_never_dispatches_blacksmith(self):
        ticket, _, _ = assignment("blacksmith")
        with self.assertRaises(ValueError):
            ticket.dispatch(time.time())
        s = self.scheduler()
        s.github_blocked.return_value = True
        self.assertEqual(c.dispatch(s, SOURCE, REQUEST).provider, "local")
        s.reserve_isolated.assert_called_once_with(REQUEST, c.GROUP, c.LABELS)
        s.reserve_blacksmith.assert_not_called()

    def test_blacksmith_wrong_group(self):
        t, env, job = assignment("blacksmith")
        for change in [dict(runner_group_id=13), dict(runner_id=0), dict(runner_id=True)]:
            with self.assertRaises(ValueError):
                c.verify_job(t, env, job | change, time.time())

    def test_provider_machine_requires_live_assignment(self):
        import console_blacksmith as b
        t, env, job = assignment("blacksmith")
        stats = dict(job_id=str(job["id"]), installation=b.INSTALLATION, vm_id="fixture")
        digest = b.live_machine(t, job, lambda _: job, lambda *args: stats)
        self.assertEqual(len(digest), 64)
        for bad in (dict(job_id="2"), dict(installation={}), dict(vm_id="")):
            with self.assertRaises(ValueError):
                b.live_machine(t, job, lambda _: job, lambda *args: stats | bad)
        for bad in (dict(status="completed"), dict(runner_id=456), dict(run_attempt=2)):
            with self.assertRaises(ValueError):
                b.live_machine(t, job, lambda _: job | bad, lambda *args: stats)

    def test_completed_compute_only(self):
        import console_blacksmith as b
        t, env, job = assignment("blacksmith")
        run = dict(id=101, repository=dict(id=1409878220), path=b.FLOW, head_sha=SOURCE,
                   run_attempt=1, head_branch="main", event="workflow_dispatch",
                   status="completed", conclusion="success")
        step = dict(name=b.STEP, conclusion="success")
        job.update(name=b.NAME, steps=[step], status="completed", conclusion="success")
        jobs = dict(total_count=1, jobs=[job])
        row = dict(job_id="201", run_id="101", repository_name=c.REPO, job_name=b.NAME,
                   workflow_name="Runner canary compute", runner_label=c.BLACKSMITH, conclusion="success")
        data = dict(list=dict(installation=b.INSTALLATION, jobs=[row]),
                    stats=dict(job_id="201", vm_id="fixture", installation=b.INSTALLATION),
                    catalog=dict(skus=[dict(label=c.BLACKSMITH, arch="amd64", os="ubuntu-26.04",
                                            vcpus=2, cost_per_minute_usd=Decimal(".004"))]))

        def result():
            return b.qualify("101", SOURCE, lambda path: jobs if path.endswith("/jobs") else run,
                             lambda cmd, op, *args: data[op])

        self.assertEqual(result()["estimate_cents"], 14)
        for obj, key, bad in [(step, "conclusion", "skipped"), (row, "run_id", "999"),
                              (run, "event", "pull_request"), (run, "run_attempt", 2),
                              (job, "runner_group_id", 13), (data["stats"], "vm_id", "")]:
            with patch.dict(obj, {key: bad}), self.assertRaises(ValueError):
                result()

    def test_assignment(self):
        for local in (True, False, "blacksmith"):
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
