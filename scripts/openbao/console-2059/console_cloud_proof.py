"""Controller only. No IO or authority. Supply authenticated observations outside the container."""
from dataclasses import dataclass
from hashlib import sha256
import re
import secrets
import time

from console_journal import Delivery, encoded, require

PATH = ".github/workflows/console-delivery.yml"
REPO = "arcforgelabs/platform"


@dataclass(frozen=True)
class Binding:
    scope: str
    image: str
    instance: str
    workflow_sha: str
    run: int
    job: int
    deadline: int

    def check(self, order, image, instance, run, jobs):
        require(self.scope == order.scope and self.image == image and self.instance == instance
                and re.fullmatch("sha256:[a-f0-9]{64}", image)
                and re.fullmatch("[a-f0-9]{32}", instance)
                and re.fullmatch("[a-f0-9]{40}", self.workflow_sha)
                and type(self.deadline) is int and self.deadline > time.time()
                and type(self.run) is type(self.job) is int and 0 < self.run < 2**63
                and 0 < self.job < 2**63 and self.run != order.run
                and run["repository"]["full_name"] == REPO
                and run["repository"]["id"] == 1409878220
                and run["repository"]["owner"]["id"] == 283047083
                and run["path"] == PATH and run["event"] == "workflow_dispatch"
                and run["head_branch"] == "main" and run["id"] == self.run
                and run["head_sha"] == self.workflow_sha
                and type(run["run_attempt"]) is int and run["run_attempt"] == 1
                and jobs["total_count"] == len(jobs["jobs"]) == 1)
        job, = jobs["jobs"]
        require(job["id"] == self.job and job["run_id"] == self.run
                and type(job["run_attempt"]) is int and job["run_attempt"] == 1
                and job["head_sha"] == self.workflow_sha and job["name"] == "authorize"
                and job["labels"] == ["ubuntu-24.04"])

    def prepare(self, order, image, instance, run, jobs):
        self.check(order, image, instance, run, jobs)
        require(run["status"] == "waiting" and jobs["jobs"][0]["status"] in ("waiting", "queued"))
        return self

    def issue(self, order, image, instance, run, jobs):
        # Only called by the authenticated publisher after environment approval.
        self.check(order, image, instance, run, jobs)
        job, = jobs["jobs"]
        require(run["status"] == job["status"] == "in_progress"
                and job["runner_group_name"] == "GitHub Actions"
                and job["runner_group_id"] == 0)
        now = time.time()
        expiry = min(int(now) + 60, self.deadline)
        require(expiry > now)
        return Pending(self, secrets.token_hex(32), expiry, time.monotonic() + expiry - now)


@dataclass(frozen=True)
class Pending:
    binding: Binding
    challenge: str
    expiry: int
    until: float

    def record(self):
        expiry = self.expiry
        require(time.monotonic() < self.until)
        b = self.binding
        require(type(expiry) is int and time.time() < expiry <= min(time.time()+60, b.deadline))
        return dict(scope_sha256=b.scope, workflow_sha=b.workflow_sha, run_id=str(b.run),
                    challenge_sha256=self.challenge, expires_at=str(expiry))

    def finish(self, order, image, instance, run, jobs, printed):
        expiry = self.expiry
        b = self.binding
        b.check(order, image, instance, run, jobs)
        j = jobs["jobs"][0]
        require(all(r["status"] == "completed" and r["conclusion"] == "success"
                    for r in (run, j)) and j["runner_group_name"] == "GitHub Actions"
                and j["runner_group_id"] == 0)
        digest = sha256(encoded(self.record())).hexdigest()
        require(printed == "Console proof SHA-256 " + digest)
        result = Delivery(b.run, b.job, b.workflow_sha, self.challenge, expiry, digest)
        require(result.matches(order, time.time(), b.deadline))
        return result
