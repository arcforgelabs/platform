"""Supervise one pre-authorized and externally reserved job.

Internal only. No network entry point or permission issuer. The trusted
owner persists its reservation until finish() atomically records verified
closure and releases it. External operations must be bounded, conditional
on the exact permit, and safe to repeat for cleanup only.
"""
from dataclasses import dataclass
from typing import Protocol

import host_manager as manager


@dataclass(frozen=True)
class Evidence:
    permit: manager.Permit
    grant: bool
    publishing: bool
    connected: bool


class Owner(Protocol):
    def claim_dispatch(self, permit: manager.Permit) -> bool: ...
    def reservation(self, job: str) -> manager.Permit: ...
    def read(self, permit: manager.Permit) -> Evidence: ...
    def withdraw(self, permit: manager.Permit) -> None: ...
    def stop_publisher(self, permit: manager.Permit) -> None: ...
    def disconnect(self, permit: manager.Permit) -> None: ...
    def finish(self, permit: manager.Permit, proof: Evidence) -> None: ...


def ownership(owner, permit):
    actual = owner.reservation(permit.job)
    if type(actual) is not manager.Permit or actual != permit:
        raise RuntimeError("reservation changed")


def snapshot(owner, permit):
    state = owner.read(permit)
    if (type(state) is not Evidence or type(state.permit) is not manager.Permit
            or state.permit != permit or any(type(value) is not bool for value in
                                             (state.grant, state.publishing, state.connected))):
        raise RuntimeError("unverified session state")
    return state


def reconcile(owner, permit, *, after_reboot=False):
    """Cleanup only. Never retry admission. Any uncertain result retains the lock."""
    manager.scope_name(permit.job)
    # Even when the upstream record is unavailable, the locally owned job
    # must stop. No external callback may act on a different reservation.
    try:
        ownership(owner, permit)
        try:
            owner.withdraw(permit)
        finally:
            try:
                owner.stop_publisher(permit)
            finally:
                owner.disconnect(permit)
    finally:
        local = manager.close(permit.job, after_reboot=after_reboot)
    if type(local) is not manager.Observation or local.job != permit.job or not local.stopped:
        raise RuntimeError("local closure unverified")
    proof = snapshot(owner, permit)
    if proof.grant or proof.publishing or proof.connected:
        raise RuntimeError("external closure unverified")
    ownership(owner, permit)
    owner.finish(permit, proof)


def supervise(owner, job, *, sleep, on_connected):
    """Run once inside a trusted supervisor for an already published job.

    on_connected records an observed attachment, never listener readiness.
    The existing guard enforces lease expiry independently of this loop.
    """
    manager.scope_name(job)
    permit = owner.reservation(job)
    if type(permit) is not manager.Permit or permit.job != job:
        raise ValueError("job not owned")
    # Only the first atomic transition may acquire cleanup responsibility.
    # A lost reply is reconciled by the external owner, never by a duplicate.
    if owner.claim_dispatch(permit) is not True:
        raise RuntimeError("dispatch not acquired")
    try:
        state = snapshot(owner, permit)
        if not state.grant or not state.publishing or state.connected:
            raise RuntimeError("unexpected initial state")

        def current(name):
            if name != job:
                raise ValueError("job changed")
            ownership(owner, permit)
            return permit

        manager.start(job, current)
        attached = False
        while True:
            ownership(owner, permit)
            state = snapshot(owner, permit)
            local = manager.observe(job)
            remaining = (permit.hard_stop_ns if attached else permit.admit_before_ns) - manager.now()
            if (remaining <= 0 or not state.grant or not state.publishing or local.sealed
                    or not local.applied or not local.terminal_active or not local.guard_active):
                break
            if state.connected and not attached:
                on_connected(permit)
                attached = True
            elif attached and not state.connected:
                break
            sleep(min(0.5, remaining / 1_000_000_000))
        if not attached:
            raise RuntimeError("no verified operator attachment")
    finally:
        reconcile(owner, permit)
