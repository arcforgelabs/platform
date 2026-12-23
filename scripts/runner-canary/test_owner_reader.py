"""Offline synthetic issuer and observer. No networking or production inputs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from test_owner_witness import fixture
from test_reconcile_grant import jobs, refused
import owner_reader as reader


def sign(key, purpose, data):
    raw = jobs.canonical(data)
    return raw, key.sign(b"writer-2059/" + purpose + b"\0" + raw)


class Fixture:
    def __init__(self, fail):
        self.first = Ed25519PrivateKey.generate()
        self.second = Ed25519PrivateKey.generate()
        self.calls, self.closed, self.denied = [], False, False
        self.fail = fail
        self.held = True
        packet, self.request, _ = fixture()
        original = packet["plan"]
        self.plan = dict(attempt=str(UUID(int=90)), node=1, deploy=1, start=packet["observed"]-1,
                         end=packet["observed"]+30, cluster=original["cluster"], subject=original["subject"],
                         expected_entity=original["entity"], expected_store=original["store"],
                         source=original["source"], fence="e"*64, policy=jobs.digest(reader.policy()))

    def arm(self, ctx):
        return sign(self.first, b"inventory-armed", dict(ctx, exclusive=True, expiry_armed=True,
                    reader_only=True, no_inheritance=True))

    def admit(self, ctx):
        return sign(self.second, b"inventory-admitted", dict(ctx, source_verified=True, exact_acl=True,
                    rollback_ready=True, audit=True))

    def current(self, ctx):
        return self.fail != "lost" and self.held

    def get(self, ctx, path):
        assert path == "sys/health" or path in reader.paths()
        status, body = self.request("GET", path, None)
        if path == "sys/auth":
            body["data"]["token/"] = {"type": "token"}
        if path == "sys/mounts":
            body["data"]["sys/"] = {"type": "system"}
        self.calls.append([path, jobs.digest([status, body])])
        if self.fail == "last" and path == "sys/health" and len(self.calls) > 1:
            self.held = False
        return status, body

    def verify(self, ctx):
        status = dict(staff="matched", requester_store="matched", delegation_names="unused", authority="unproven")
        if self.fail == "observe":
            self.held = False
        return sign(self.second, b"inventory-observed", dict(ctx, reads=jobs.digest(self.calls), status=status,
                    continuous_custody=self.fail != "gap"))

    def retire(self, ctx):
        self.closed = True
        return sign(self.first, b"inventory-closed", dict(ctx, reader_closed=self.fail != "close", cannot_reissue=True))

    def denial(self, ctx):
        self.denied = True
        return sign(self.second, b"inventory-denied", dict(ctx, revoked=self.fail != "deny", audit_complete=True,
                    unrelated_unchanged=True, denied=jobs.digest(list(reader.paths()))))


def main():
    for fail in ("lost", "last", "observe", "gap", "close", "deny", None):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            fake = Fixture(fail)
            supervisor = SimpleNamespace(arm=fake.arm, current=fake.current, get=fake.get, retire=fake.retire)
            observer = SimpleNamespace(admit=fake.admit, verify=fake.verify, denial=fake.denial)
            keys = [k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for k in (fake.first, fake.second)]
            def call():
                return reader.run(fake.plan, jobs.digest(fake.plan), root, supervisor, observer, *keys)
            if fail:
                refused(call)
                assert not (root / "inventory-complete").exists()
                if fail in ("last", "observe", "gap"):
                    assert not (root / "inventory-observed").exists()
            else:
                assert call()["authority"] == "unproven"
                assert {p for p, _ in fake.calls} == {"sys/health", *reader.paths()}
                try:
                    call()
                except FileExistsError:
                    pass
                else:
                    raise AssertionError("replay accepted")
            assert fake.closed and fake.denied
    with TemporaryDirectory() as directory, patch.object(reader.secrets, "token_hex",
            side_effect=["b"*64, OSError("entropy unavailable")]):
        fake = Fixture(None)
        supervisor = SimpleNamespace(arm=lambda *_: (_ for _ in ()).throw(AssertionError("armed")))
        keys = [k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw) for k in (fake.first, fake.second)]
        try:
            reader.run(fake.plan, jobs.digest(fake.plan), Path(directory), supervisor, fake, *keys)
        except OSError:
            assert not fake.calls and not list(Path(directory).iterdir())
        else:
            raise AssertionError("missing close challenge")
    print("PASS 21 literal reads + health, pre-arm entropy failure, lost lock, closure, denial, replay")


if __name__ == "__main__":
    main()
