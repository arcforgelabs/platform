"""Disabled, single-process provider owner for one signed create/removal pair.

This is an independent service, never import it into a GitHub job. The provider
token and plaintext credential escrow are confined to this protected process.
"""
from dataclasses import asdict, dataclass, replace
import fcntl
import json
import os
import secrets
import signal
import stat
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

import planet_rotation as p
from github_evidence import _deadline, _unique
from install_service import record, require
from supervised_install import canonical, digest

PHASES = (("create", "admission"), ("create", "writer"), ("create", "completion"),
          ("remove", "admission"), ("remove", "writer"))
DOMAIN = b"writer-2059/planet-pair/v1\0"


@dataclass(frozen=True)
class Pair:
    installation: str
    delegation: str
    reservation: str
    token_ref: str  # immutable service token ID commitment, never its value
    start: int
    end: int


@dataclass(frozen=True)
class Service:
    pair: Pair
    provider: p.Config
    issuer_key: bytes
    observer_key: bytes
    issuer: object
    observer: object
    next_order: object
    deliver: object
    remove_parent: object
    stopped: object
    place: object
    attest_token: object


SERVICE = None


class Watchdog:
    def __init__(self, service):
        require(type(service) is Service and SERVICE is service)
        self.s = service
        pair = self.pair = service.pair
        require(type(pair) is Pair and pair.installation == service.provider.installation
                and all(p.SHA256.fullmatch(v) for v in (pair.installation, pair.delegation,
                                                        pair.reservation, pair.token_ref))
                and type(pair.start) is type(pair.end) is int and pair.start < pair.end
                and type(service.issuer_key) is type(service.observer_key) is bytes
                and len(service.issuer_key) == len(service.observer_key) == 32
                and service.issuer_key != service.observer_key)
        self.pin = digest(asdict(pair))
        self.root = service.provider.directory
        self.armed = False
        reader = p.VerifiedReader(self.pin, pair.token_ref, service.observer_key,
                                  service.provider.token, service.attest_token, self._armed)
        self.provider = replace(service.provider, token=reader, authorize=self._authorize,
                                retain=self._retain, recover=self._recover)
        self.active = None
        self.deadline = 0
        self.escrow = {}
        self.tried = set()
        self.cleaning = None
        self.complete = False
        self.write_by = None
        self.write_deadline = None
        self.acquire_by = 0

    def _armed(self):
        if not self.armed or SERVICE is not self.s or p.CONFIG is not self.provider:
            return False
        if self.cleaning is None:
            return (self.active is not None and time.time() < self.acquire_by
                    and time.monotonic() < self.deadline and self.s.stopped() is False
                    and self._read("pair-stop") is None)
        return self.active is not None and self._read("parent-intent") is None

    def _proof(self, event, slot, order=None, *, issuer=False):
        # The independent service derives its own statement. Never pass a
        # caller-provided order digest or success flag for it to countersign.
        require(SERVICE is self.s)
        callback, key = ((self.s.issuer, self.s.issuer_key) if issuer else
                         (self.s.observer, self.s.observer_key))
        nonce = secrets.token_hex(32)
        started = time.monotonic()
        with _deadline():
            signature = callback(event, self.pin, slot, nonce)
        require(time.monotonic() - started < 5)
        body = dict(event=event, pair=self.pin, slot=slot, nonce=nonce,
                    order=None if order is None else digest(asdict(order)))
        Ed25519PublicKey.from_public_bytes(key).verify(signature, DOMAIN + canonical(body))
        return nonce, signature

    def _read(self, name):
        path = self.root / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size < 4096)
        row = json.loads(path.read_bytes(), object_pairs_hook=_unique)
        require(type(row) is dict)
        return row

    def _authorize(self, run, action, label):
        order = self.active
        require(order and order.run == run and p.CONFIG is self.provider)
        if action == "cleanup":
            require(label is not None and self.cleaning == label)
        else:
            require(action == "issue" and self.cleaning is None and SERVICE is self.s
                    and time.monotonic() < self.deadline and time.time() < self.acquire_by
                    and self._read("pair-stop") is None and self.s.stopped() is False)
        return order

    def _retain(self, order, label, db):
        require(order == self.active and label not in self.escrow)
        self.escrow[label] = dict(db)
        return True

    def _recover(self, order, label):
        require(order == self.active)
        return dict(self.escrow[label])

    def _offer(self, slot, history, order):
        require(type(order) is p.Order and (order.operation,order.lane) == PHASES[slot]
                and self.pair.start <= order.start <= time.time() < min(order.start+45,order.end)
                and order.end + 120 <= self.pair.end
                and all(order.authorization != prior.authorization for prior in history))
        p._binding(self.provider, order)
        if slot in (1,2,4):
            require(order.run == history[-1].run)
        elif slot == 3:
            require(order.run != history[0].run)
        if slot in (0,3):
            require(order.end - order.start <= 10)
            self.write_by = order.start + 45
            self.write_deadline = time.monotonic() + (self.write_by-time.time())
        elif slot in (1,4):
            require(order.start == history[-1].start and time.time() < self.write_by
                    and time.monotonic() < self.write_deadline)
        self.acquire_by = min(order.end, order.start + 45)
        self._proof("approved", slot, order, issuer=True)
        self._proof("parent-armed-and-prior-retired", slot, order)
        self.active = order
        self.deadline = time.monotonic() + (self.acquire_by - time.time())
        if slot in (1,4):
            self.deadline = min(self.deadline,self.write_deadline)
        record(self.root, f"phase-{slot}", dict(pair=self.pin, order=asdict(order)))
        with _deadline():
            bundle = p.acquire(order.run)
        with _deadline():
            require(self._authorize(order.run,"issue",None) == order)
            require(self.s.deliver(slot, order, bundle) is True)
        require(time.monotonic() < self.deadline and time.time() < self.acquire_by)
        # The 45-second issue budget does not shorten a successfully handed
        # off writer's approved execution window.
        self.deadline = time.monotonic() + (order.end - time.time())
        record(self.root, f"delivered-{slot}", dict(order=digest(asdict(order))))

    def _drain(self, slot, order):
        """Attempt every sibling independently. No ambiguous reset is repeated."""
        self.active = order
        self.deadline = 0
        slots = p._binding(self.provider, order)
        delivered = self._read(f"delivered-{slot}") == dict(order=digest(asdict(order)))
        certain = delivered
        for role in slots.values():
            label = self.cleaning = role.label
            prefix = f"rotate-{order.run}-{order.lane}-{label}"
            marker = dict(order=digest(asdict(order)),installation=self.pair.installation)
            try:
                require(self._read(prefix+"-issue") == marker)
                require(self._read(prefix+"-issue-returned") == marker)
                if self._read(prefix+"-cleanup") is not None:
                    require(self._read(prefix+"-cleanup") == marker
                            and self._read(prefix+"-cleanup-returned") == marker
                            and self._read(prefix+"-checked") == marker)
                else:
                    require(prefix not in self.tried)
                    self.tried.add(prefix)
                    # Even if the process died mid-POST, the observer must prove
                    # no late provider mutation is outstanding before cutoff.
                    self._proof("reset-settled-" + label, slot, order)
                    require(p.cleanup(order.run, label) is True)
            except Exception:
                certain = False
            finally:
                self.cleaning = None
        self.escrow.clear()
        require(certain)
        self._proof("old-logins-denied-no-sessions", slot, order)
        record(self.root, f"closed-{slot}", dict(order=digest(asdict(order))))
        self.active = None

    def _stop(self):
        # Parent removal is independent of child cleanup success. The external
        # owner uses its own authority and an already armed durable cutoff.
        marker = dict(pair=self.pin)
        try:
            require(self._read("pair") in (None, asdict(self.pair)))
            if self._read("pair-stop") is None:
                record(self.root, "pair-stop", marker)
            require(self._read("pair-stop") == marker)
            for slot in range(len(PHASES)):
                row = self._read(f"phase-{slot}")
                if row is not None and self._read(f"closed-{slot}") is None:
                    require(row["pair"] == self.pin)
                    order = p.Order(**row["order"])
                    require(PHASES[slot] == (order.operation,order.lane))
                    if not self.armed:
                        # Restart permits read-only recovery of the same private
                        # placement solely for cleanup. Never place a second time.
                        require(self._read("pair-placed") == marker)
                        self._proof("parent-cutoff-armed", -1)
                        self.armed = True
                    self._drain(slot, order)
        finally:
            self.armed = False
            self.escrow.clear()
            if self._read("parent-intent") is None:
                record(self.root,"parent-intent",marker)
                try:
                    with _deadline():
                        self.s.remove_parent(self.pin, self.pair.token_ref)
                except Exception:
                    pass  # A lost reply is reconciled through independent readback.
            require(self._read("parent-intent") == marker)
            self._proof("parent-absent-and-token-denied", len(PHASES))
            if self._read("parent-denied") is None:
                record(self.root,"parent-denied",marker)
            require(self._read("parent-denied") == marker)

    def run(self):
        p.private(self.root)
        require(os.getuid() == os.geteuid() > 0 and p.CONFIG is None)
        fd = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            p.CONFIG = self.provider
            try:
                # A restart always drains and stops. No resumed writer or
                # reconstructed approval even after an apparently clean phase.
                require(not any(self.root.iterdir()))
                record(self.root, "pair", asdict(self.pair))
                from planet_observer import LoginProbe
                require(type(self.provider.witness) is LoginProbe and self.provider.witness.pin==self.pin)
                self._proof("pair-reserved", -1, issuer=True)
                nonce, signature = self._proof("parent-cutoff-armed", -1)
                require(self.pair.start <= time.time() < self.pair.end and self.s.stopped() is False)
                # Owner verifies the signed challenge, original pair and armed
                # state itself, then exposes a single protected reader.
                with _deadline():
                    require(self.s.place(self.pin, self.pair.token_ref, nonce, signature) is True)
                record(self.root,"pair-placed",dict(pair=self.pin))
                self.armed = True
                history = []
                hard = time.monotonic() + (self.pair.end - time.time())
                while len(history) < len(PHASES):
                    slot = len(history)
                    require(time.monotonic() < hard and self.pair.start <= time.time() < self.pair.end)
                    # Local non-blocking supervisor stop flag only.
                    require(self.s.stopped() is False)
                    if self.active is None:
                        require(slot not in (1,4) or (time.time() < self.write_by
                                                    and time.monotonic() < self.write_deadline))
                        with _deadline():
                            order = self.s.next_order(self.pin,slot)
                        if order is not None:
                            self._offer(slot, history, order)
                    elif time.monotonic() >= self.deadline or time.time() >= self.active.end:
                        order = self.active
                        self._drain(slot, order)
                        history.append(order)
                    time.sleep(.2)
                self.complete = True
            finally:
                self._stop()
        finally:
            if p.CONFIG is self.provider:
                p.CONFIG = None
            os.close(fd)
        return self.complete


def serve():
    """Start only from a reviewed owner unit with an independently armed stop."""
    def stop(*_):
        raise SystemExit()
    previous = signal.signal(signal.SIGTERM, stop)
    try:
        return Watchdog(SERVICE).run()
    except BaseException:
        pass
    finally:
        signal.signal(signal.SIGTERM, previous)
    raise RuntimeError("Pilot provider stopped. Verify parent and job retirement.") from None
