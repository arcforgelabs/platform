"""Select a single Console executor before dispatch. No billing or settings writes."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
import os
import re
import subprocess
import sys
import time

REPO = "arcforgelabs/platform"
WORKFLOW = ".github/workflows/console-executor.yml"
GROUP = "platform-console-production"
LABELS = ("self-hosted", "linux", "x64", "platform-console-production")
HOSTED = "ubuntu-24.04"
BLACKSMITH = "blacksmith-2vcpu-ubuntu-2604"
BLACKSMITH_GROUP = "blacksmith scale sets - " + BLACKSMITH
BLACKSMITH_GROUP_ID = 14
MINUTES = 35
BILLING = "orgs/arcforgelabs/settings/billing"


def require(value):
    if not value:
        raise ValueError("Console compute unavailable")


def read(path):
    result = subprocess.run(["gh", "api", "--hostname", "github.com", path],
                            capture_output=True, check=True, timeout=15)
    return json.loads(result.stdout, parse_float=Decimal)


def amount(value):
    require(type(value) in (int, Decimal) and Decimal(value).is_finite() and value >= 0)
    return Decimal(value)


def capacity(get, now):
    """Conservative estimate in cents. Never authorize from a billing snapshot."""
    budgets = get(BILLING + "/budgets?per_page=100")
    rows = budgets["budgets"]
    require(budgets["has_next_page"] is False and budgets["total_count"] == len(rows))
    matches = [r for r in rows if r["budget_scope"] == "organization"
               and r["budget_entity_name"] == "arcforgelabs" and r["budget_product_sku"] == "actions"]
    require(len(matches) == 1 and matches[0]["prevent_further_usage"] is True)
    selected = matches[0]
    require(re.fullmatch("[0-9a-f-]{36}", selected["id"]))
    detail = get(BILLING + "/budgets/" + selected["id"])
    require(all(detail[k] == selected[k] for k in
                ("id", "budget_amount", "budget_scope", "budget_entity_name", "budget_product_sku"))
            and detail["prevent_further_usage"] is True)
    usage = get(BILLING + "/usage/summary?product=actions")
    date = datetime.fromtimestamp(now, timezone.utc)
    require(usage["timePeriod"] == dict(year=date.year, month=date.month)
            and usage["organization"] == "arcforgelabs" and usage["product"] == "Actions")
    items = usage["usageItems"]
    require(all(item["product"] == "Actions" for item in items))
    prices = [amount(item["pricePerUnit"]) for item in items if item["sku"] == "actions_linux"]
    require(len(prices) == 1 and prices[0] > 0)
    spent = max(amount(detail["consumed_amount"]), sum(amount(item["netAmount"]) for item in items))
    remaining = max(Decimal(0), amount(detail["budget_amount"]) - spent)
    cost = (prices[0] * MINUTES * 100).to_integral_value(rounding=ROUND_CEILING)
    return int(remaining * 100), int(cost)


def choose(get=read, *, reserved_cents, blocked=False, now=None):
    """Return a preference, never a grant. Outstanding shared reservations count."""
    require(type(reserved_cents) is int and reserved_cents >= 0 and type(blocked) is bool)
    if not blocked:
        try:
            remaining, needed = capacity(get, time.time() if now is None else now)
            if remaining >= needed + reserved_cents:
                return "github"
        except (ValueError, KeyError, TypeError, ArithmeticError, OSError, subprocess.SubprocessError):
            pass
    return "local"


@dataclass(frozen=True)
class Ticket:
    """Private scheduler's single-use reservation for an immutable release request."""
    source: str
    request: str
    provider: str
    slot: str
    expires: int

    def validate(self, now):
        require(re.fullmatch("[a-f0-9]{40}", self.source)
                and re.fullmatch("[a-f0-9]{64}", self.request)
                and self.provider in ("github", "blacksmith", "local")
                and type(self.expires) is int and now < self.expires <= now + MINUTES * 60)
        if self.provider == "github":
            require(self.slot == HOSTED)
        elif self.provider == "blacksmith":
            require(self.slot == BLACKSMITH)
        else:
            require(re.fullmatch("console-once-[a-f0-9]{32}", self.slot))

    @property
    def digest(self):
        raw = json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(raw).hexdigest()

    def dispatch(self, now):
        self.validate(now)
        require(self.provider in ("github", "local"))
        return dict(ref="main", inputs=dict(source=self.source, provider=self.provider,
                                            ticket=self.digest))


def reserve(scheduler, source, request):
    """Called under the external shared budget lock before a first dispatch only."""
    require(re.fullmatch("[a-f0-9]{40}", source) and re.fullmatch("[a-f0-9]{64}", request))
    with scheduler.lock(request):
        require(scheduler.unstarted(request) is True)
        provider = choose(scheduler.billing, reserved_cents=scheduler.outstanding_cents(),
                          blocked=scheduler.github_blocked())
        if provider == "github":
            # The owner independently checks current allowance and outstanding jobs.
            decision = scheduler.reserve_hosted(request, MINUTES)
            require(type(decision) is bool)
            if not decision:  # explicit capacity denial, no hosted reservation
                provider = "local"
            slot = HOSTED
        if provider == "local":
            slot = scheduler.reserve_isolated(request, GROUP, LABELS)
        ticket = Ticket(source, request, provider, slot, int(time.time()) + MINUTES * 60)
        ticket.validate(time.time())
        require(scheduler.pin_once(ticket) is True)
        return ticket


def dispatch(scheduler, source, request):
    """The owner pins and sends once. An ambiguous response leaves the hold intact."""
    ticket = reserve(scheduler, source, request)
    require(scheduler.dispatch_once(REPO, WORKFLOW, ticket.dispatch(time.time())) is True)
    return ticket


def verify_job(ticket, env, job, now):
    """The independent owner supplies the actual Jobs API row and attested slot."""
    ticket.validate(now)
    run = env["GITHUB_RUN_ID"]
    require(re.fullmatch("[1-9][0-9]*", run) and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REPOSITORY_ID"] == "1409878220"
            and env["GITHUB_REPOSITORY_OWNER_ID"] == "283047083"
            and env["GITHUB_JOB"] == "execute" and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_REF_PROTECTED"] == "true"
            and env["GITHUB_WORKFLOW_REF"] == f"{REPO}/{WORKFLOW}@refs/heads/main"
            and env["GITHUB_WORKFLOW_SHA"] == env["GITHUB_SHA"] == ticket.source
            and env["RUNNER_OS"] == "Linux" and env["RUNNER_ARCH"] == "X64"
            and env["CONSOLE_TICKET"] == ticket.digest and env["CONSOLE_PROVIDER"] == ticket.provider
            and job["run_id"] == int(run) and job["run_attempt"] == 1
            and job["head_sha"] == ticket.source and job["status"] == "in_progress"
            and type(job["id"]) is int and job["id"] > 0 and job["name"] == "execute"
            and job["runner_name"] == env["RUNNER_NAME"])
    if ticket.provider == "github":
        require(env["CONSOLE_RUNNER_ENVIRONMENT"] == "github-hosted" and job["labels"] == [HOSTED]
                and job["runner_group_name"] == "GitHub Actions" and job["runner_group_id"] == 0)
    elif ticket.provider == "blacksmith":
        require(env["CONSOLE_RUNNER_ENVIRONMENT"] == "self-hosted"
                and job["labels"] == [BLACKSMITH] and job["runner_group_name"] == BLACKSMITH_GROUP
                and type(job["runner_group_id"]) is int and job["runner_group_id"] == BLACKSMITH_GROUP_ID
                and type(job["runner_id"]) is int and job["runner_id"] > 0
                and re.fullmatch(BLACKSMITH + "-[a-z0-9]{16}", job["runner_name"]))
    else:
        require(env["CONSOLE_RUNNER_ENVIRONMENT"] == "self-hosted" and job["runner_name"] == ticket.slot
                and job["runner_group_name"] == GROUP and job["runner_group_id"] > 0
                and job["runner_id"] > 0 and sorted(job["labels"]) == sorted(LABELS))


class RemoteStore:
    """The runner gets a scoped client, never SQLite access or a signing key.

    The remote owner independently authenticates this session and revalidates
    the job. Its consume_and_commit must durably spend AND record the target
    start before returning the fresh signed reply. No retry after lost reply.
    """

    def __init__(self, endpoint, order, lease):
        self.endpoint, self.order, self.lease = endpoint, order, lease
        self.verify_start = None
        self.used = False
        self.receipt = None
        self.prepare_once = endpoint.prepare_once
        self.bind_approval = endpoint.bind_approval
        self.approval_binding = endpoint.approval_binding
        self.approval_receipt = endpoint.approval_receipt
        self.started = endpoint.started
        self.record_exit = endpoint.record_exit
        self.observe = endpoint.observe

    def consume(self, action, query):
        require(not self.used and action.order == self.order and action.fence == self.lease.attempt
                and self.lease.check() is True and re.fullmatch("[a-f0-9]{64}", query))
        self.used = True
        return self.endpoint.consume_and_commit(action, query)

    def consume_and_start(self, order, key):
        import console_journal as journal
        import console_route as route
        require(not self.used and order == self.order and route.attempt(order) == key)
        grant = self.verify_start(order, self.lease.attempt)
        require(self.used and type(grant) is journal.Admission and grant.scope == order.scope
                and grant.state == order.state and grant.fence == self.lease.attempt.identity
                and self.started(key) is True and self.approval_receipt(key) == grant.receipt
                and self.lease.check() is True)
        self.receipt = grant.receipt
        return True


class Runner:
    def __init__(self, session, env):
        self.remote_store = None
        self.session = session
        self.ticket = session.ticket
        self.job = dict(session.job)
        self.env = env
        self.until = time.monotonic() + self.ticket.expires - time.time()

    def current(self):
        verify_job(self.ticket, self.env, self.job, time.time())
        return (self.session.current(self.ticket, self.job) is True
                and (self.ticket.provider != "blacksmith"
                     or self.session.verify_blacksmith(self.ticket, self.job) is True)
                and time.monotonic() < self.until and time.time() < self.ticket.expires)

    def store(self, order, lease):
        require(self.current() and self.remote_store is None)
        self.remote_store = RemoteStore(self.session.journal(order, lease.attempt), order, lease)
        return self.remote_store

    @property
    def start_receipt(self):
        return None if self.remote_store is None else self.remote_store.receipt

    def verify_delivery(self, delivery):
        require(self.current() and delivery.run == self.job["run_id"]
                and delivery.job == self.job["id"] and delivery.workflow_sha == self.ticket.source)


def execute(runtime, env):
    from console_direct import Owner
    return _execute(runtime, env, Owner)


def _execute(runtime, env, owner_factory):
    """The installed owner checks provenance before any private input is released."""
    import console_executor
    with runtime.admit(env["CONSOLE_TICKET"]) as session:
        ticket = session.ticket
        verify_job(ticket, env, session.job, time.time())
        require(session.verify_dispatch(ticket, session.job) is True
                and session.verify_isolation(ticket, session.job) is True
                and session.request_digest() == ticket.request
                and session.durable_external_fence() is True)
        runner = Runner(session, env)
        if ticket.provider == "blacksmith":
            require(session.verify_blacksmith(ticket, session.job) is True)
        require(session.claim_once(ticket, session.job) is True and runner.current())
        owner = session.owner if owner_factory is None else owner_factory(runner)
        return console_executor.execute(owner, session.observer, session.approval,
                                        session.authority, session.pin, session.request, runner=runner)


if __name__ == "__main__":
    if sys.argv[1:] == ["estimate"]:
        print("Preference only without outstanding reservations:", choose(reserved_cents=0))
    elif sys.argv[1:] == ["run"]:
        try:
            from pathlib import Path
            root = Path(__file__).resolve().parent
            sys.path[:0] = [str(root), str(root.parent), str(root.parent / "runner-canary")]
            # Fixed, reviewed installation only. Absent on unqualified runners.
            require(os.environ["CONSOLE_PROVIDER"] in ("github", "local"))
            from approval import transport as console_runtime
            require(execute(console_runtime, os.environ) == "verified")
        except Exception:
            sys.exit("Console execution held. Reconcile this run. Do not retry.")
    else:
        sys.exit("Expected estimate or run")
