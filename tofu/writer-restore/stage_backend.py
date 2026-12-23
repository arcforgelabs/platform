"""Single-use backend handoff inside the protected planner. No credential storage."""
from contextlib import contextmanager, ExitStack
import stage_unlock
import time

import stage_native as native
import stage_service as service
import stage_stack
import stage_workspace
from stage_session import Ports

require = native.require


@contextmanager
def _strict(manager):
    # If an inner exit raised and this manager suppressed it, execution jumps
    # past the assignment. Never report successful cleanup in that case.
    returned = False
    with manager as item:
        yield item
        returned = True
    require(returned)


class Execution:
    def __init__(self, pins, peers, receive, stack, authority):
        self.pins, self.peers, self.receive = pins, peers, receive
        self.stack, self.authority = stack, authority
        self.pin = pins.window.check(pins.attempt)
        self.lock = native.locked()
        self.phase = "fresh"
        self.claim = None

    def current(self, attempt):
        require(attempt is self.pins.attempt and self.phase in ("fresh","ready","claimed","verified")
                and self.pins.window.check(attempt) == self.pin
                and time.monotonic_ns() < self.pins.deadline_ns and native.locked() == self.lock)
        service.unit._absent(service._CONTROL / "withdraw")
        require(self.authority.current(self.pin) is True)
        return True

    def profile_once(self, attempt):
        self.current(attempt)
        require(self.phase == "fresh")
        self.stack.enter_context(stage_unlock.unlock(self, self.authority.sops_digest))
        self.phase = "receiving"
        # Close the state channel before remote enrollment retirement can block.
        join = self.stack.enter_context(_strict(self.authority.restore_only(self.pin)))
        require(type(join) is tuple and len(join) == 2 and
                all(type(x) is str and x and x.isascii() and x.isprintable() for x in join))
        state = self.stack.enter_context(_strict(self.receive(self.pins, self.peers.planner)))
        self.phase = "ready"
        self.current(attempt)
        return state, join

    def _proof(self, attempt, approved):
        self.current(attempt)
        link = native.INSTALLATION
        require(link.attempt is attempt and link.consumed is True and link.completed is False
                and link.approved == approved and link.plan is not None and link.lock == self.lock
                and "spend-claimed" in link.journal.records)
        return (self.pin, link.binding, link.plan, approved)

    def claim_execution(self, attempt, approved):
        require(self.phase == "ready")
        self.claim = self._proof(attempt, approved)
        self.phase = "claiming"
        # Independent durable compare-and-set. A missing reply spends the attempt.
        require(self.authority.claim_once(*self.claim) is True)
        self.phase = "claimed"
        return self.current(attempt)

    def reconcile_once(self, attempt, approved):
        require(self.phase == "claimed" and self._proof(attempt, approved) == self.claim)
        self.phase = "checking"
        require(self.authority.reconcile_once(*self.claim) is True)
        self.phase = "verified"
        return self.current(attempt)


@contextmanager
def protected(pins, peers, receive, *, authority, job, source_owner, link_pins, custody, endpoint,
              fence, issuer, retirement):
    """Caller supplies reviewed authorities. Keep the original lock through teardown."""
    require(all(authority is not item for item in (None, custody, fence, issuer, retirement)))
    pin = pins.window.check(pins.attempt)
    done = False
    require(link_pins.source == pins.window.source and link_pins.bundle == pins.window.digest)
    with stage_stack.held() as lock, stage_workspace.workspace(
            job, pins.window.source, source_owner), ExitStack() as stack:
        value = Execution(pins, peers, receive, stack, authority)
        value.current(pins.attempt)
        yield Ports(link_pins, custody, endpoint, fence, issuer, retirement, value)
        require(value.phase == "verified" and native.locked() == lock)
        value.phase = "closed"
        done = True
    require(done)
