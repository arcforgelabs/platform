"""Disabled single-use recovery handoff. No CLI, upload menu, reset or unlock.

The installed owner must pin the reviewed source and payload and isolate
the authority from the plan consumer. The authority verifies independent
continuous custody. Qualify deletion on the single authorized file only.
A local directory lock cannot establish exclusive provider access.
"""
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time

import stage_bundle as delivery

ROOT = Path("/var/lib/platform-writer-stage")
# Provision separately under review. Never load any of these from argv,
# the environment, an uploaded payload or caller-controlled configuration.
SOURCE = DIGEST = AUTHORITY = RETIREMENT = PRIVATE_PLAN = PLAN_LINK = None
require = delivery.require
PURCHASE = {"plan-claimed", "plan-bound", "spend-claimed", "post-verified"}


@dataclass(frozen=True)
class Attempt:
    source: str
    digest: str
    host: str
    path: str
    nonce: str


def _directory(fd):
    info = os.fstat(fd)
    require(os.getuid() == os.geteuid() == info.st_uid == 0
            and stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700
            and ROOT.is_absolute() and ROOT.resolve(strict=True) == ROOT
            and os.path.samestat(info, ROOT.lstat()))
    for parent in ROOT.parents:
        st = parent.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022)


def route():
    from stage_link import Link, SPEND
    if SPEND is not None:
        require(PRIVATE_PLAN is None and type(PLAN_LINK) is Link and PLAN_LINK.policy is SPEND)
        if AUTHORITY is not None:
            PLAN_LINK.separate(AUTHORITY, RETIREMENT)
    require((callable(PRIVATE_PLAN) and PLAN_LINK is None)
            or (PRIVATE_PLAN is None and callable(PLAN_LINK)))
    return PRIVATE_PLAN, PLAN_LINK


class _Owner:
    def __init__(self, handles):
        self.handles = handles
        self.legacy, self.link = route()
        if self.link is not None:
            self.link.separate(AUTHORITY, RETIREMENT, self)
        self.attempt = None
        self.lost = False
        self.records = {}
        self.etag = None
        self.directory = os.open(ROOT, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        handles.callback(os.close, self.directory)
        _directory(self.directory)
        fcntl.flock(self.directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not os.listdir(self.directory))

    def _record(self, name, **proof):
        # One permanent reservation for the host, even across source changes.
        data = json.dumps(dict(vars(self.attempt), **proof), sort_keys=True).encode("ascii")
        fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=self.directory)
        self.handles.callback(os.close, fd)
        require(os.write(fd, data) == len(data))
        os.fsync(fd)
        os.fsync(self.directory)
        self.records[name] = (fd, data)

    def begin(self):
        require(self.attempt is None)
        # One pre-existing Staff reservation for the supervised path.
        # Never mint a second nonce after the private Linode channel binds.
        from stage_link import SPEND
        if SPEND is None:
            self.attempt = Attempt(SOURCE, DIGEST, delivery.HOST, delivery.PREFIX + DIGEST + ".json",
                                   secrets.token_hex(32))
        else:
            import stage_linode
            from stage_linode_ipc import Planner
            peer = stage_linode.INSTALLATION
            require(type(peer) is Planner and peer.phase == "plan" and peer.seq == 0
                    and peer.account == SPEND.account and peer is SPEND.executor.linode.site
                    and self.link.policy is SPEND and peer.pins.window == AUTHORITY.window)
            peer._check()
            candidate = peer.pins.attempt
            require(type(candidate) is Attempt and candidate.source == SOURCE and candidate.digest == DIGEST
                    and AUTHORITY.window.check(candidate) == peer.pin)
            self.attempt = candidate
        self._record("intent")
        # This is a separate durable fence, never released by this process.
        require(AUTHORITY.reserve(self.attempt) is True)
        require(self.current(self.attempt.nonce))
        return self.attempt

    def reserve(self, digest, nonce):
        require(digest == self.attempt.digest and self.current(nonce))
        self._record("reserved")
        return self.current(nonce)

    def probe(self, nonce, etag, mismatch):
        require(self.current(nonce) and self.records.keys() == {"intent", "reserved"}
                and self.etag is None and mismatch == delivery._different(etag))
        self._record("probe", etag=etag, mismatch=mismatch)
        self.etag = etag
        return self.current(nonce)

    def qualified(self, nonce, etag):
        require(self.current(nonce) and "probe" in self.records and self.etag == etag)
        self._record("qualified", etag=etag, status=412)
        return self.current(nonce)

    def deleting(self, nonce, etag):
        require(self.current(nonce) and "qualified" in self.records and self.etag == etag)
        self._record("deleting", etag=etag)
        return self.current(nonce)

    def confirm_retired(self):
        # A credential context exiting is never proof of provider revocation.
        try:
            retired = RETIREMENT.verified(self.attempt)
        finally:
            require(self.current(self.attempt.nonce))
        require(retired is True)
        self._record("credentials-retired")
        require(self.current(self.attempt.nonce))

    def current(self, nonce):
        if self.lost:
            return False
        try:
            require(self.attempt.nonce == nonce)
            _directory(self.directory)
            require(set(os.listdir(self.directory)) == self.records.keys())
            for name, (fd, data) in self.records.items():
                st = os.fstat(fd)
                require(stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid() and st.st_nlink == 1
                        and stat.S_IMODE(st.st_mode) == 0o600
                        and os.path.samestat(st, os.stat(name, dir_fd=self.directory, follow_symlinks=False))
                        and os.pread(fd, len(data)+1, 0) == data)
            require(AUTHORITY.exclusive(self.attempt) is True)
            return True
        except BaseException:
            self.lost = True
            raise

    def consume(self, ticket):
        original = delivery.freeze(ticket)
        attempt = self.attempt
        require(self.current(attempt.nonce) and set(ticket) == {"issued", "key_id", "session_token", "signature", "digest"}
                and ticket["digest"] == attempt.digest and "qualified" in self.records
                and not {"offered", "deleting"}.intersection(self.records))
        issued = datetime.strptime(ticket["issued"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        self._record("offered")
        require(self.current(attempt.nonce) and 0 <= time.time() - issued.timestamp() < 300)
        # Private plan owner must enforce the saved-plan and purchase gates.
        # A plan or successful apply alone cannot attest a verified first boot.
        legacy, link = route()
        require(legacy is self.legacy and link is self.link and delivery.freeze(ticket) == original)
        if link is not None:
            from stage_link import Link
            if not (type(link) is Link and link(self, ticket, original) is True
                    and link.completed and PURCHASE <= self.records.keys()):
                raise RuntimeError("Private review cannot establish boot")
        else:
            require(legacy(attempt, dict(ticket)) is True)
        require(self.current(attempt.nonce)
                and AUTHORITY.boot_verified(attempt) is True)
        self._record("boot-verified")
        return True

    def cleared(self, nonce):
        # Never report absence from an uncertain or unqualified attempt.
        require(self.current(nonce) and "deleting" in self.records and AUTHORITY.absent(self.attempt) is True)
        self._record("object-absent")
        return self.current(nonce)


def deliver():
    """One installed operation. A failed call never permits a second attempt."""
    try:
        require(type(SOURCE) is str and re.fullmatch("[a-f0-9]{40}", SOURCE)
                and type(DIGEST) is str and re.fullmatch("[a-f0-9]{64}", DIGEST)
                and route() and AUTHORITY is not None
                and RETIREMENT is not None and RETIREMENT is not AUTHORITY)
        with ExitStack() as handles:
            owner = _Owner(handles)
            complete = False
            attempt = owner.begin()
            try:
                legacy, link = route()
                require(legacy is owner.legacy and link is owner.link)
                with AUTHORITY.credentials(attempt) as pair:
                    if owner.link is not None:
                        delivery.check_pair(attempt.path, *pair)
                        owner.reader_end = pair[1].expires
                    complete = delivery.stage(DIGEST, *pair, owner, owner.consume,
                                              nonce=attempt.nonce) is True
            finally:
                owner.confirm_retired()
            require(complete and not owner.lost and
                    set(owner.records) == {"intent", "reserved", "probe", "qualified",
                                           "offered", "boot-verified", "deleting",
                                           "object-absent", "credentials-retired"} |
                                          (PURCHASE if owner.link is not None else set()))
        return True
    except Exception:
        pass
    raise RuntimeError("Staging incomplete. Reconcile custody and host. Never retry.")
