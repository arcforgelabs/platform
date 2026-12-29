"""Target 2 only. Import on an installed, pinned Linux owner, never from a job."""
from contextlib import contextmanager
import hashlib

from console_executor import Plan, inputs as manifest
import payg_switch as switch


class _Workspace:
    """Supply only the reviewed two inputs on top of the private baseline."""

    def __init__(self, custody, variables, scope):
        self.custody = custody
        self.workspace = custody.workspace
        self.extra = {"TF_VAR_" + k: switch.encode(v) for k, v in variables.items()}
        self.variable_names = set(custody.variable_names) | set(self.extra)
        self.placements = scope["placement"] if variables["payg_test"] is not None else {}

    @contextmanager
    def credentials(self, purpose):
        with self.custody.credentials(purpose) as baseline:
            switch.check(not baseline.keys() & self.extra.keys())
            for key in switch.PRIVATE:
                name = "TF_VAR_" + key.lower()
                if key in self.placements:
                    switch.check(switch.digest(baseline[name]) == self.placements[key])
                else:
                    switch.check(name not in baseline)
            yield {**baseline, **self.extra}


class _Sealed:
    def __init__(self, plan, fingerprint, phase, journal):
        self.plan, self.journal = plan, journal
        self.raw = plan.read()
        self.sha256 = hashlib.sha256(self.raw).hexdigest()
        self.receipt = (fingerprint, phase, self.sha256, switch.digest(self.private_show()))

    def private_show(self):
        return self.plan.show(self.raw)

    def apply_exact(self, expected):
        switch.check(expected == self.sha256 == self.receipt[2] and self.plan.guard is None)
        switch.check(switch.digest(self.private_show()) == self.receipt[3])
        self.plan.guard = lambda: self.journal.verify_dispatch(*self.receipt)
        return self.plan.apply(self.raw) == 0


class TrialPlan:
    """One plan per authority lease. The owner supplies the verified baseline bundle."""

    def __init__(self, custody, scope, phase, bundle, journal):
        self.custody, self.scope, self.phase = custody, scope, phase
        self.bundle, self.journal = bundle, journal
        self.fingerprint = switch.digest(scope)
        self.used = False

    @contextmanager
    def saved_plan(self, source, variables):
        switch.check(not self.used and source == self.scope["source"])
        self.used = True
        switch.check(switch.digest(self.scope) == self.fingerprint)
        switch.check(switch.encode(variables) == switch.encode(switch.inputs(self.scope, self.phase)))
        lease = self.journal.lease
        switch.check(lease.attempt.target == switch.TARGET and
                     lease.attempt.scope == switch.reservation(self.fingerprint, self.phase)
                     and lease.check() is True)
        files = manifest(source, self.bundle)
        workspace = _Workspace(self.custody, variables, self.scope)
        with Plan(workspace, files).create() as plan:
            yield _Sealed(plan, self.fingerprint, self.phase, self.journal)
