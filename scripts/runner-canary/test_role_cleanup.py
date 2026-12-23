"""Memory-only signed fixtures. No owner, host, provisioner or provider calls."""
from uuid import uuid4
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import role_cleanup as worker
from role_cleanup import jobs, control, ROLES
from test_reconcile_grant import sample, owner


def signed(key, label, row):
    raw = jobs.canonical(row)
    return raw, key.sign(b"writer-2059/grant-cleanup-" + label + b"\0" + raw)


class Fixture:
    def __init__(self, fault="", ambiguous=False):
        self.fault = fault
        packet = sample()
        if ambiguous:
            packet["writes"][-1]["ack"] = None
            del packet["journal"]["control-ready"]
        self.scope = worker.candidate(packet, audit_pin=jobs.digest(packet), nonce=packet["nonce"],
                                      fence="a"*64, attempt=str(uuid4()))
        self.pin = jobs.digest(self.scope)
        self.rows = packet["observations"]
        self.s = Ed25519PrivateKey.generate()
        self.o = Ed25519PrivateKey.generate()
        self.deleted = []
        self.attempts = []
        self.revoked = 0
        self.pending = None
        self.success = False
        self.probes = []
        self.challenge = jobs.digest(str(uuid4()))
        self.checked = False

    def invoke(self):
        return worker.execute(self.scope, approved=self.pin, supervisor_key=self.s.public_key().public_bytes_raw(),
            observer_key=self.o.public_key().public_bytes_raw(), supervisor=self, observer=self, channel=self.channel,
            retirement_nonce=self.challenge)

    def common(self, phase, path, nonce):
        return dict(scope=self.pin, phase=phase, path=path, nonce=nonce, completed=jobs.digest(self.deleted),
                    retirement_pin=jobs.digest(self.challenge))

    def reserve(self, phase, path, nonce):
        if phase == "open" and self.fault == "replay":
            raise RuntimeError("already reserved")
        return signed(self.s, b"reservation", dict(self.common(phase, path, nonce),
                      locked=True, sole_owner=True, isolated=True, armed=True, single_use=True, acl=self.scope["acl"]))

    def verify(self, phase, path, nonce):
        if phase == "closed":
            self.success = True
        key = self.s if self.fault == "impersonation" else self.o
        return signed(key, b"observation", dict(self.common(phase, path, nonce), exclusive=True,
                      account_locked=True, exact_grants=True, installer_stopped=True,
                      unchanged=not (self.fault == "changed" and phase == "delete"),
                      unrelated_intact=True, shutdown_armed=True, issuance_paused=True))

    def channel(self, method, path, body):
        assert path in self.scope["paths"] and body is None
        if self.revoked:
            assert method == "GET"
            self.probes.append(path)
            return (404 if self.fault == "weak-denial" else 403), {}
        if method == "GET":
            if self.fault == "drift":
                return 200, {"data": {}}
            return tuple(self.rows[path])
        assert method == "DELETE" and path not in self.attempts
        self.attempts.append(path)
        self.rows[path] = [404, {"errors": []}]
        if self.fault == "lost":
            self.pending = path
            raise TimeoutError()
        self.deleted.append(path)
        return 204, None

    def end(self, nonce):
        return dict(scope=self.pin, nonce=nonce, account=worker.ACCOUNT, revoked=True,
                    completed=jobs.digest(self.deleted), unresolved=self.pending, success=self.success)

    def retire(self, nonce):
        self.revoked += 1
        assert nonce == self.challenge
        if self.fault == "retirement-lost":
            raise TimeoutError()
        return signed(self.s, b"retirement", self.end(nonce))

    def denial(self, nonce):
        assert nonce == self.challenge
        self.checked = True
        return signed(self.o, b"denial", dict(self.end(nonce), account_disabled=True,
                      reissue_blocked=True, unrelated_intact=True, all_access_denied=True,
                      audit_complete=self.fault != "missing-audit"))


def main():
    for path in [owner.ROLE, *owner.policies(), control.TARGET, jobs.STORE + "/config", "auth/*"]:
        try:
            worker.policy([path])
        except RuntimeError:
            continue
        raise AssertionError("scope expansion")
    try:
        Fixture(ambiguous=True)
    except RuntimeError:
        pass
    else:
        raise AssertionError("lost restore-role acknowledgement admitted a partial cleanup")
    f = Fixture()
    expected = list(ROLES)
    assert f.invoke()["roles_removed"] == len(expected)
    assert f.revoked == 1 and f.attempts == f.deleted == f.probes == expected
    for fault in ("replay", "impersonation", "changed", "drift", "lost", "weak-denial", "missing-audit"):
        f = Fixture(fault)
        try:
            f.invoke()
        except Exception as exc:
            assert isinstance(exc, worker.RetirementUnproven) == (fault in ("weak-denial", "missing-audit"))
            assert f.revoked == 1
            if fault == "lost":
                assert f.attempts == [ROLES[0]] and f.pending == ROLES[0]
            elif fault not in ("weak-denial", "missing-audit"):
                assert not f.attempts
            continue
        raise AssertionError("unexpected success")
    for fault in ("rng", "retirement-lost", "weak-denial"):
        f = Fixture(fault)
        effects = [OSError("entropy unavailable")] if fault == "rng" else [jobs.digest(i) for i in range(10)]
        with patch.object(worker.secrets, "token_hex", side_effect=effects):
            try:
                f.invoke()
            except (OSError, worker.RetirementUnproven) as exc:
                assert isinstance(exc, OSError) == (fault == "rng")
                assert f.revoked == 1 and f.checked
            else:
                raise AssertionError(fault)
    print("Synthetic role-only cleanup passed. No live grants or operations.")


if __name__ == "__main__":
    main()
