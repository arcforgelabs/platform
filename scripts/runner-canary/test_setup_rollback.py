"""Offline signed synthetic records. No real session, credentials or requests."""
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from test_reconcile_grant import sample, refused
from setup_rollback import (jobs, STORE, MOUNTS, POLICIES, ORDER, candidate,
                            execute, RetirementUnproven, _steps)


def sign(key, purpose, data):
    raw = jobs.canonical(data)
    return raw, key.sign(b"writer-2059/setup-rollback-" + purpose + b"\0" + raw)


def scope(fault):
    packet = sample()
    records = []
    for i, (path, _, readback) in enumerate(_steps(packet["plan"], packet["approval"])):
        row = packet["observations"][readback][1]["data"]
        if path == STORE:
            row = row[jobs.STORE + "/"]
        records.append(dict(path=path, verified=jobs.digest(row), reservation=packet["approval"],
                            ack=[204, None], audit=jobs.digest(["setup", i])))
    if fault == "missing":
        records.pop()
    if fault == "mutated":
        records[1]["verified"] = "0"*64
    if fault == "reuse":
        records[3]["audit"] = packet["writes"][0]["audit"]
    if fault == "unknown":
        records[2]["ack"] = None
    if fault == "existing":
        packet["writes"][0]["before"] = [200, {}]
    return candidate(packet, records, audit_pin=jobs.digest(packet), fence="f"*64,
                     attempt=str(uuid4()), nonce=packet["nonce"])


class Trial:
    def __init__(self, fault):
        self.scope = scope("")
        self.fault = fault
        if fault == "extra":
            self.scope["paths"].insert(0, "sys/auth/other")
        self.s = Ed25519PrivateKey.generate()
        self.o = Ed25519PrivateKey.generate()
        self.pin = jobs.digest(self.scope)
        self.held = True
        self.retired = self.denied = self.success = False
        self.removed = []
        self.pending = None
        self.calls = []
        self.retirement_nonce = jobs.digest(str(uuid4()))

    def common(self, phase, path, nonce):
        return dict(scope=self.pin, phase=phase, path=path, nonce=nonce,
                    retirement_pin=jobs.digest(self.retirement_nonce), completed=jobs.digest(self.removed))

    def reserve(self, phase, path, nonce):
        self.reserved = nonce
        return sign(self.s, b"reserve", dict(self.common(phase, path, nonce), durable=True,
                    exclusive=True, armed=True, exact_grant=True, single_use=True))

    def verify(self, phase, path, nonce):
        data = dict(self.common(phase, path, nonce), exclusive=True, continuous=True, audit_complete=True,
                    installer_retired=True, issuance_paused=True, roles_absent=True, unrelated_intact=True,
                    shutdown_armed=True, sessions_retired=True, no_dependents=True)
        if phase == "delete":
            data.update(self.scope["resources"][path], absent_before=True, unchanged=True,
                        owned_by_setup=True, no_other_writes=True)
            if path in MOUNTS:
                data.update(no_other_roles=True, no_aliases=True, no_other_children=True)
            if path == STORE:
                data.update(empty=True, metadata_empty=True, versions_empty=True,
                            no_prior_data_writes=True, no_pending_writes=True)
            if self.fault in data and type(data[self.fault]) is bool:
                data[self.fault] = False
            if self.fault == "change":
                data["row"] = "a"*64
            if self.fault == "lost":
                self.held = False
        elif phase == "absent":
            data.update(absent=self.fault != "present", exact_deletion_audited=True)
            if data["absent"]:
                self.removed.append(path)
                self.pending = None
        elif phase == "closed":
            self.success = True
        if self.fault == "replay" and phase == "delete":
            data["nonce"] = "a"*64
        self.proof = sign(self.s if self.fault == "wrong_key" else self.o, b"observe", data)
        return self.proof

    def delete(self, path, nonce, proof):
        assert self.held and nonce == self.reserved and path == ORDER[len(self.calls)] and proof == self.proof
        self.pending = path
        self.calls.append(path)
        return (500, None) if self.fault == "ambiguous" else (204, None)

    def result(self, nonce):
        return dict(scope=self.pin, nonce=nonce, completed=jobs.digest(self.removed), success=self.success,
                    unresolved=self.pending, revoked=True)

    def retire(self, nonce):
        self.retired = True
        assert nonce == self.retirement_nonce
        if self.fault == "retire":
            raise RuntimeError("reply lost")
        return sign(self.s, b"retire", self.result(nonce))

    def denial(self, nonce):
        assert self.retired
        assert nonce == self.retirement_nonce
        self.denied = True
        return sign(self.o, b"denial", dict(self.result(nonce), no_reissue=True, account_disabled=True,
                    all_operations_denied=self.fault != "denial", audit_complete=True, unrelated_intact=True))

    def invoke(self):
        supervisor = SimpleNamespace(current=lambda: self.held, reserve=self.reserve,
                                     delete=self.delete, retire=self.retire)
        observer = SimpleNamespace(verify=self.verify, denial=self.denial)
        return execute(self.scope, approved=self.pin, supervisor=supervisor, observer=observer,
                       retirement_nonce=self.retirement_nonce,
                       supervisor_key=self.s.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw),
                       observer_key=self.o.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))


if __name__ == "__main__":
    assert len(POLICIES) == 7 and len(MOUNTS) == 6 and ORDER[-1] == STORE
    for fault in ("missing", "mutated", "reuse", "unknown", "existing"):
        refused(lambda: scope(fault))
    normal = Trial("")
    assert normal.invoke() == dict(scope=normal.pin, removed=14, retired=True)
    assert normal.removed == list(ORDER) and normal.retired and normal.denied
    for fault, count in (("extra", 0), ("lost", 0), ("change", 0), ("unchanged", 0),
                         ("roles_absent", 0), ("absent_before", 0), ("owned_by_setup", 0), ("replay", 0),
                         ("sessions_retired", 0), ("no_dependents", 0), ("no_aliases", 7),
                         ("no_other_roles", 7), ("metadata_empty", 13), ("empty", 13),
                         ("versions_empty", 13), ("no_pending_writes", 13),
                         ("no_prior_data_writes", 13), ("ambiguous", 1), ("present", 1)):
        trial = Trial(fault)
        try:
            trial.invoke()
        except RetirementUnproven:
            raise
        except RuntimeError:
            assert trial.retired and trial.denied and len(trial.calls) == count, fault
        else:
            raise AssertionError(fault)
    for fault in ("retire", "denial"):
        trial = Trial(fault)
        try:
            trial.invoke()
        except RetirementUnproven:
            assert trial.retired and trial.denied
        else:
            raise AssertionError(fault)
    from cryptography.exceptions import InvalidSignature
    trial = Trial("wrong_key")
    try:
        trial.invoke()
    except InvalidSignature:
        assert trial.retired and trial.denied and not trial.calls
    else:
        raise AssertionError("incorrect signing identity accepted")
    for n in (0, 2):
        trial = Trial("")
        with patch("setup_rollback.token_hex", side_effect=[jobs.digest(i) for i in range(n)] + [OSError("rng")]):
            try:
                trial.invoke()
            except OSError:
                assert trial.retired and trial.denied and len(trial.calls) == n // 2
            else:
                raise AssertionError("failed entropy source accepted")
    trial = Trial("")
    trial.retirement_nonce = ""
    try:
        trial.invoke()
    except RetirementUnproven:
        assert trial.retired and trial.denied and not trial.calls
    else:
        raise AssertionError("missing retirement nonce accepted")
    print("PASS synthetic 14 targets, 5 rejected snapshots, 22 stopped operations, 3 retirement holds")
