"""Disabled dispatch-side owner and supervisor-only release. No launcher or credentials.

Install Owner as the local service before dispatch_transport wraps it. The
Runner B and supervisor calls are independent authenticated private transports.
Never give the dispatcher a supervisor object, SQLite handle or release RPC.
"""
from dataclasses import asdict
import json
import re
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from dispatch_fence import Attempt, Authority, private
from install_service import record, require
from pilot_engine import SERVICES, WriterInputs, read
from supervised_install import canonical, digest
import writer_release


def _key(attempt):
    return dict(scope=attempt.scope, generation=attempt.generation,
                pause_id=attempt.pause_id, fence=attempt.identity)


def _binding(journal, key, job):
    op, run = job.inputs.operation, str(job.run)
    require(op in ("create", "remove") and re.fullmatch("[1-9][0-9]{0,19}", run))
    order = dict(source=job.source, delegation=writer_release.DELEGATION_SHA256, inputs=asdict(job.inputs))
    sent = read(journal, "dispatch-" + op)
    require(digest(order) == key["scope"] and sent["run"] == run
            and canonical(sent["key"]) == canonical(key) and canonical(sent["order"]) == canonical(order)
            and canonical(sent["environment"]) == canonical(asdict(job.environment)))
    receipt = read(journal, "reserved-" + run)
    require(receipt["run"] == run and receipt["operation"] == op and receipt["source"] == job.source
            and all(canonical(read(journal, p + run)) == canonical(receipt)
                    for p in ("watching-", "staged-", "retired-"))
            and not any((journal / (p + run)).exists() for p in ("uncertain-", "reconcile-")))
    return dict(key=key, run=run, dispatch=digest(asdict(job)), receipt=digest(receipt))


def _validate(row, operation, delegation):
    require(operation in ("create", "remove") and type(row) is dict and set(row) == {
        "operation", "dispatch", "receipt", "observed", "runner", "previous"})
    observed = row["observed"]
    require(type(observed) is dict and set(observed) == {
        "scope","generation","pause_id","fence","run","order","effect","plan","proof",
        "provider_id","credentials","created"})
    order = observed["order"]
    require(set(order) == {"source","delegation","inputs"}
            and canonical(order["inputs"]) == canonical(asdict(WriterInputs(**order["inputs"])))
            and re.fullmatch("[a-f0-9]{40}", order["source"])
            and re.fullmatch("[a-f0-9]{64}", observed["plan"])
            and re.fullmatch("[a-f0-9]{64}", observed["credentials"])
            and str(UUID(observed["effect"])) == observed["effect"] and UUID(observed["effect"]).int)
    key = {k: observed[k] for k in ("scope", "generation", "pause_id", "fence")}
    require(row["operation"] == order["inputs"]["operation"] == operation
            and digest(order) == key["scope"] and order["delegation"] == delegation
            and order["inputs"]["compute"] == "github" and order["inputs"]["grant"] == writer_release.PILOT
            and order["inputs"]["plan_sha256"] == observed["plan"]
            and type(observed["provider_id"]) is int and observed["provider_id"] > 0
            and type(key["generation"]) is int and key["generation"] > 0
            and re.fullmatch("[1-9][0-9]{0,19}", observed["run"])
            and all(re.fullmatch("[a-f0-9]{64}", v) for v in
                    (row["receipt"], row["dispatch"], observed["proof"], observed["created"], key["fence"])))
    expected = dict(key=key, run=observed["run"], receipt=row["receipt"], order=order,
                    provider_id=observed["provider_id"], credentials=observed["credentials"],
                    created=observed["created"], channels=sorted(["github", "issuer", *SERVICES]),
                    gateway_used=False, independent_cleanup=True, all_signed_out=True, cumulative_audit=True,
                    provider_credentials_revoked=True, pending=[], uncertain=[], provider_present=operation == "create",
                    state_verified=True, success=True, effect=observed["effect"])
    require(observed["proof"] == digest(expected))
    if operation == "create":
        proof = row["runner"]
        require(row["previous"] is None and set(proof) == {
            "binding","confirmed","provider_id","lineage","effect","created","generation","evidence","database"}
            and proof["binding"] == digest(dict(key=key, run=observed["run"], dispatch=row["dispatch"],
                                                receipt=row["receipt"]))
            and type(proof["generation"]) is int and proof["generation"] > 1
            and all(re.fullmatch("[a-f0-9]{64}", proof[k]) for k in ("evidence","database"))
            and proof["confirmed"] == digest(dict(run=observed["run"], dispatch=row["dispatch"],
                evidence=proof["evidence"], database=proof["database"], result=dict(
                    provider_id=observed["provider_id"], lineage=proof["lineage"], generation=proof["generation"])))
            and str(UUID(proof["lineage"])) == proof["lineage"] and UUID(proof["lineage"]).int
            and all(canonical(proof[k]) == canonical(observed[k]) for k in ("created","effect","provider_id")))
    else:
        require(row["runner"] is None and re.fullmatch("[a-f0-9]{64}", row["previous"]))
    return key


def _chain(prior, row):
    a, b = prior["observed"], row["observed"]
    require(row["previous"] == digest(prior) and a["generation"] < b["generation"]
            and all(a[k] == b[k] for k in ("provider_id","effect","created","pause_id"))
            and all(a[k] != b[k] for k in ("credentials","plan","run","fence"))
            and a["order"]["source"] != b["order"]["source"])


class Owner:
    def __init__(self, local, runner, committed):
        private(local.journal)
        require(callable(runner) and callable(committed) and runner != committed)
        self.local, self.runner, self.committed = local, runner, committed
        self.used = self.closed = False
        self.pending = None

    def __getattr__(self, name):
        return getattr(self.local, name)

    def evidence(self, operation):
        row = read(self.journal, "pending-" + operation)
        _validate(row, operation, writer_release.DELEGATION_SHA256)
        run = row["observed"]["run"]
        require(all(canonical(read(self.journal, p + operation)) == canonical(row["observed"])
                    for p in ("observed-", "complete-"))
                and all(digest(read(self.journal, p + run)) == row["receipt"]
                        for p in ("reserved-", "watching-", "staged-", "retired-"))
                and not any((self.journal / (p + run)).exists() for p in ("uncertain-", "reconcile-")))
        return row

    def previous_verified(self, prior):
        row = self.evidence("create")
        require(canonical(row["observed"]) == canonical(prior))
        return self.committed(canonical(row)) is True

    def observation(self, key, job):
        require(not self.used and not self.closed)
        self.used = True
        op = job.inputs.operation
        binding = _binding(self.journal, key, job)
        record(self.journal, "observe-intent-" + op, binding)
        proof = prior = None
        if op == "create":
            proof = self.runner(canonical(binding))
        else:
            prior = self.evidence("create")
            require(self.previous_verified(prior["observed"]))
        result = self.local.observation(key, job)
        require(canonical(_binding(self.journal, key, job)) == canonical(binding)
                and result["receipt"] == binding["receipt"] and result["run"] == binding["run"])
        self.pending = (op, canonical(binding), digest(result), proof, prior)
        return result

    def finish(self, key, completion):
        # Called after proof host sealing, before the executor can stop.
        require(not self.closed and self.pending is not None)
        self.closed = True
        op, raw, proof, runner, prior = self.pending
        binding = json.loads(raw)
        observed = read(self.journal, "observed-" + op)
        require(digest(observed) == completion and observed["proof"] == proof
                and observed["run"] == binding["run"] and canonical(key) == canonical(binding["key"]))
        row = dict(operation=op, observed=observed, receipt=binding["receipt"], dispatch=binding["dispatch"],
                   runner=runner, previous=digest(prior) if prior else None)
        require(canonical(_validate(row, op, writer_release.DELEGATION_SHA256)) == canonical(key))
        if prior:
            _chain(prior, row)
            require(self.previous_verified(prior["observed"]))
        record(self.journal, "pending-" + op, row)
        return True


class Supervisor:
    """Private supervisor only. collect reads an independent immutable archive."""
    def __init__(self, authority, collect, observer):
        require(type(authority) is Authority and callable(collect) and callable(observer)
                and collect != observer)
        self.authority, self.collect, self.observer = authority, collect, observer

    def _snapshot(self, op):
        raw = self.collect(op)
        require(type(raw) is bytes and 0 < len(raw) <= 16384)
        row = json.loads(raw)
        require(raw == canonical(row))
        _validate(row, op, self.authority.delegation)
        return row

    def committed(self, raw):
        """Only read-only authenticated operation exposed to the next dispatcher."""
        require(type(raw) is bytes and 0 < len(raw) <= 16384)
        op = json.loads(raw)["operation"]
        require(op in ("create","remove"))
        row = self._snapshot(op)
        require(raw == canonical(row))
        owner = self.authority
        key = _validate(row, op, owner.delegation)
        if op == "remove":
            prior = self._snapshot("create")
            _chain(prior, row)
            require(self.committed(canonical(prior)))
        with owner.transaction() as (db, pause):
            require(pause == key["pause_id"])
            target, scope, previous, nonce, deadline, released, evidence, signature = db.execute(
                "SELECT target,scope,pause,nonce,deadline,released,evidence,signature "
                "FROM attempts WHERE generation=?", (key["generation"],)).fetchone()
            attempt = Attempt(owner.control, key["generation"], target, scope, previous, nonce, deadline)
            require(target == "pilot" and canonical(_key(attempt)) == canonical(key)
                    and type(evidence) is type(signature) is bytes)
            statement = json.loads(evidence)
            expected = dict(installation=owner.control, delegation=owner.delegation, attempt=asdict(attempt),
                            target="pilot", completion=digest(row), issued=statement["issued"],
                            expires=statement["issued"]+5, nonce=statement["nonce"], cumulative=True,
                            complete=True, signed_out=True, credentials_retired=True, executor_stopped=True,
                            pending=[], uncertain=[], **key)
            owner.continuity(db, attempt, row["previous"])
            if op == "remove":
                expected.update(prior_completion=row["previous"], no_intervening_admin=True,
                                no_intervening_pilot=True)
            require(evidence == canonical(expected) and digest(expected) == released)
            Ed25519PublicKey.from_public_bytes(owner.audit_key).verify(
                signature, b"writer-2059/fence-release\0" + evidence)
        return True

    def release(self, attempt, op):
        """Internal post-shutdown call. Never called from Owner or lease handlers."""
        require(type(attempt) is Attempt and attempt.target == "pilot" and op in ("create","remove"))
        row = self._snapshot(op)
        require(canonical(_validate(row, op, self.authority.delegation)) == canonical(_key(attempt)))
        if op == "remove":
            prior = self._snapshot("create")
            _chain(prior, row)
            require(self.committed(canonical(prior)))
        require(self.authority.release(attempt, digest(row), self.observer, previous=row["previous"]) is True)
        return self.committed(canonical(row))
