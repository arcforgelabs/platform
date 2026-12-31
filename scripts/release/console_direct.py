"""Trusted Console supervisor helpers. No registration, grants or apply entry point."""
from contextlib import contextmanager
from dataclasses import dataclass
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import time

import console_executor as executor
from console_inventory import Snapshot
import console_route as route
from console_route import require


def archive(source, *paths):
    require(re.fullmatch("[a-f0-9]{40}", source), "invalid release")
    return subprocess.check_output(
        ["git", "--no-replace-objects", "-c", "tar.umask=0000", "archive", "--format=tar",
         source, *paths], cwd=route.ROOT, stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=90)


@dataclass(frozen=True)
class Cut:
    run: int
    workflow: str
    confirmation: str
    desired: route.Artifacts
    snapshot: Snapshot

    def verify(self):
        # The runner's commit and the confirmed deployment are different inputs.
        receipt = executor._read(self.run, self.workflow, route.TARGET, "dev", self.desired.source)
        require(route.digest(route.canonical(receipt)) == self.confirmation,
                "unapproved confirmation")
        bundle = archive(self.desired.source, "tofu/console/bundle")
        require(route.artifacts(bundle, receipt) == self.desired, "wrong approved release")
        return bundle

    @contextmanager
    def stage(self, parent, reader):
        """Inside a private supervisor-owned mount before opening a credential session."""
        require(isinstance(parent, Path) and parent.resolve(strict=True) == parent
                and parent.is_dir() and parent.stat().st_uid == os.geteuid()
                and parent.stat().st_mode & 0o077 == 0, "private staging required")
        bundle = self.verify()
        source = self.desired.source
        expected = executor.inputs(source, bundle)
        data = archive(source, "tofu/console", "catalogue")
        require(executor._manifest(data) == expected, "input manifest changed")
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            base = Path(tmp)
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tree:
                for member in tree:
                    if member.isdir():
                        continue
                    # Only regular files in the validated manifest. Never restore
                    # archive permissions, links, devices or ownership.
                    require(member.name in expected and member.isfile() and not member.issparse(),
                            "invalid member")
                    path = base / member.name
                    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    with path.open("xb") as dest:
                        dest.write(tree.extractfile(member).read())
                    path.chmod(0o400)
            root = base / "tofu/console"
            require(type(self.snapshot) is Snapshot, "unbound inventory")
            with reader.open_verified(self.snapshot) as records:
                inventory = self.snapshot.stage(base / "customers", records)
            expected = {**expected, **inventory}
            executor.check_tree(root, expected)
            yield root, bundle, expected


@dataclass(frozen=True)
class Scope:
    ticket: str
    generation: int
    purpose: str
    start: str | None


class Access:
    """One private session. Issuance, enforced expiry and independent denial are external."""
    def __init__(self, broker, ticket, generation, current):
        require(type(generation) is int and generation > 0, "invalid generation")
        self.broker, self.ticket, self.generation = broker, ticket, generation
        self.current = current
        self.held = False
        self.spent = False

    @contextmanager
    def credentials(self, purpose, receipt):
        require(not self.held and not self.spent and purpose in ("plan", "apply")
                and self.current() is True, "access held")
        self.held = True
        self.ticket.validate(time.time())
        start = None
        if purpose == "apply":
            self.spent = True
            start = self.broker.committed_start(self.ticket.digest, self.generation)
            require(type(start) is str and start == receipt and re.fullmatch("[a-f0-9]{64}", start), "no start")
        scope = Scope(self.ticket.digest, self.generation, purpose, start)
        # Broker must bind the grant to the authenticated session and perform
        # cleanup even if issuance, process execution or response delivery fails.
        finished = False
        grant = None
        try:
            with self.broker.issue(scope) as grant:
                now = time.time()
                require(grant.scope == scope and type(grant.expires) is int
                        and now < grant.expires <= min(self.ticket.expires, now + 600)
                        and self.broker.verify_scope(scope, grant) is True
                        and self.current() is True and time.time() < grant.expires,
                        "invalid access")
                until = time.monotonic() + grant.expires - time.time()
                yield grant.values
                require(self.current() is True and time.time() < grant.expires and time.monotonic() < until,
                        "access expired")
                finished = True
        finally:
            if grant is not None:
                require(self.broker.denied(scope, grant) is True, "retirement unverified")
        require(finished, "access interrupted")
        self.held = False


class Owner:
    """Join a pinned release to the installed private supervisor after admission."""
    def __init__(self, runner):
        self.runner = runner
        self.host = runner.session.owner
        self.cut = runner.session.confirmed_cut
        require(type(self.cut) is Cut and runner.ticket.provider in ("github", "local"),
                "unapproved direct route")
        self.verify = self.host.verify
        self.preflight = self.host.preflight
        self.reader = runner.session.inventory
        self.generation = self.host.generation
        self.delivery = self.host.delivery
        self.variable_names = self.host.variable_names
        self.files = self.root = self.bundle = self.access = None

    @contextmanager
    def session(self, request):
        require((request.run, request.workflow, request.source) ==
                (self.cut.run, self.cut.workflow, self.cut.desired.source), "request changed")
        # Native session excludes every other writer through retirement.
        complete = False
        try:
            with self.host.session(request):
                with self.cut.stage(self.host.private_parent(), self.reader) as (root, bundle, files):
                    with self.host.mount_readonly(root):
                        self.root, self.bundle, self.files = root, bundle, files
                        self.access = Access(self.runner.session.broker, self.runner.ticket,
                                             self.generation(), self.current)
                        try:
                            yield
                            require(self.access.spent and not self.access.held, "access unresolved")
                            complete = True
                        finally:
                            self.files = self.root = self.bundle = self.access = None
        finally:
            require(self.host.retired(self.runner.ticket) is True, "retirement incomplete")
        require(complete, "session interrupted")

    def check_confirmation(self, receipt):
        require(route.digest(route.canonical(receipt)) == self.cut.confirmation,
                "confirmation changed")

    def archive(self, source):
        require(self.bundle is not None and source == self.cut.desired.source, "unbound archive")
        return self.bundle

    def current(self):
        return self.runner.current() and self.reader.current(self.cut.snapshot) is True

    def staged_inputs(self):
        require(self.files is not None, "no private workspace")
        return dict(self.files)

    def configuration(self):
        return self.cut.snapshot.configuration(self.host.configuration())

    def workspace(self):
        paths = self.host.workspace()
        require(self.root is not None and paths[0] == self.root, "workspace substitution")
        return paths

    def credentials(self, purpose):
        require(self.access is not None and self.generation() == self.access.generation,
                "runner changed")
        require(self.reader.current(self.cut.snapshot) is True, "inventory changed")
        return self.access.credentials(purpose, self.runner.start_receipt)
