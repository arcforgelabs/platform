"""Private Linux Console runner. Imported by an installed owner, never a CLI.

Only the trusted composition root supplies the custody, approval and observer
objects. There is deliberately no dispatch, plugin loader or ambient authority.
"""
from contextlib import contextmanager
from dataclasses import replace
import fcntl
import io
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import tarfile
import time

import console_journal as journal
import console_route as route
from console_route import BACKEND, TARGET, Refused, canonical, digest, require


_read = runpy.run_path(str(Path(__file__).with_name("read-confirmation.py")))["confirmation"]
_SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
_REQUIRED = {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "CLOUDFLARE_API_TOKEN",
             "TF_VAR_state_passphrase"}


def _manifest(archive):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tree:
        for member in tree:
            if member.isdir():
                continue
            name = member.name
            require(member.isfile() and not member.issparse() and name not in files
                    and name.startswith(("tofu/console/", "catalogue/", "customers/"))
                    and not {"", ".", ".."}.intersection(name.split("/")), "invalid source")
            files[name] = digest(tree.extractfile(member).read())
    return files


def inputs(source, bundle):
    require(re.fullmatch("[0-9a-f]{40}", source), "bad source")
    files = _manifest(subprocess.check_output(
        ["git", "--no-replace-objects", "-c", "tar.umask=0000", "archive", "--format=tar", source,
         "tofu/console", "catalogue"], cwd=route.ROOT,
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90))
    require({k: v for k, v in files.items() if k.startswith("tofu/console/bundle/")}
            == _manifest(bundle), "workspace bundle mismatch")
    require(files.get("tofu/console/versions.tf") ==
            "138bcac499b60a07a5ac81f146ce353a9e8e156acde043a1924a4f898b65348e" and
            files.get("tofu/console/.terraform.lock.hcl") ==
            "4087d50fb36b4f23124822f6bbb42e28fb4c6e893961398d6516d757b05043e8",
            "unreviewed backend or providers")
    return files


def check_tree(root, files):
    base = root.parents[1]
    actual = {}
    for folder in (root, base / "catalogue", base / "customers"):
        require(folder.resolve(strict=True) == folder and folder.is_dir(), "invalid input root")
        for path in folder.rglob("*"):
            require(not path.is_symlink(), "linked input")
            if not path.is_dir():
                require(path.is_file() and path.stat().st_nlink == 1, "non-private input")
                actual[path.relative_to(base).as_posix()] = digest(path.read_bytes())
    require(actual == files, "workspace changed")


class Plan:
    """One private plan in a sealed anonymous file for show and apply."""

    def __init__(self, owner, files):
        self.files = files
        self.owner = owner
        self.fd = None
        self.used = False
        self.applied = False
        self.guard = None

    def _run(self, *args, capture=False, plan=False, write=False):
        # Pinned immutable install, initialized provider data and read-only
        # workspace are attested by the host on every invocation.
        root, binary, home = self.owner.workspace()
        require(all(isinstance(p, Path) and p.is_absolute() and p.resolve(strict=True) == p
                    for p in (root, binary, home)), "invalid installation")
        require(root.parts[-2:] == ("tofu", "console") and binary.name == "tofu",
                "wrong workspace")
        check_tree(root, self.files)
        with self.owner.credentials("apply" if write else "plan") as values:
            require(_REQUIRED <= values.keys() and all(
                (k in _REQUIRED or k == "AWS_SESSION_TOKEN" or
                 (re.fullmatch("TF_VAR_[a-z0-9_]+", k) and k not in {"TF_VAR_customers_dir", "TF_VAR_catalogue_file"}
                  and k in self.owner.variable_names))
                and type(v) is str and v for k, v in values.items()), "unexpected inputs")
            env = dict(values, HOME=str(home), TF_DATA_DIR=str(home / "data"), PATH="/usr/bin:/bin", TF_WORKSPACE="default",
                       CHECKPOINT_DISABLE="1", TF_IN_AUTOMATION="1", AWS_EC2_METADATA_DISABLED="true")
            if write:
                require(self.guard is not None and self.guard() is True, "expired start")
                self.guard = None
            result = subprocess.run([str(binary), *args], cwd=root, env=env,
                                    pass_fds=(self.fd,) if plan else (), stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=600, umask=0o077)
            require(result.returncode == 0, "private OpenTofu operation incomplete")
            return result.stdout

    def state(self):
        data = json.loads(self._run("state", "pull", capture=True))
        require(type(data.get("serial")) is int and data["serial"] >= 0 and
                type(data.get("lineage")) is str and data["lineage"], "missing state identity")
        return digest(canonical([BACKEND, self.owner.configuration(), self.owner.generation(),
                                 data["lineage"], data["serial"], digest(canonical(data))]))

    @contextmanager
    def create(self):
        require(self.fd is None and not self.used, "already planned")
        self.used = True
        self.fd = os.memfd_create("console-plan", os.MFD_ALLOW_SEALING | os.MFD_CLOEXEC)
        try:
            version = json.loads(self._run("version", "-json", capture=True))
            require(version["terraform_version"] == "1.13.1", "unexpected OpenTofu")
            self.path = f"/proc/self/fd/{self.fd}"
            self._run("plan", "-input=false", "-refresh=true", "-lock=true",
                      "-out=" + self.path, plan=True)
            fcntl.fcntl(self.fd, fcntl.F_ADD_SEALS, _SEALS)
            require(os.fstat(self.fd).st_size > 0, "empty plan")
            yield self
        finally:
            os.close(self.fd)
            self.fd = None

    def read(self):
        require(self.fd is not None and fcntl.fcntl(self.fd, fcntl.F_GET_SEALS) == _SEALS,
                "unsealed plan")
        return Path(self.path).read_bytes()

    def show(self, saved):
        require(saved == self.read(), "plan changed")
        return json.loads(self._run("show", "-json", self.path, capture=True, plan=True))

    def apply(self, saved):
        require(self.guard is not None and not self.applied and saved == self.read(), "invalid apply")
        self.applied = True
        self._run("apply", "-input=false", self.path, plan=True, write=True)
        return 0


class Reader:
    """Restart path has no writer, credentials, approval consumption or plan."""

    def __init__(self, observer, store, approval):
        self.observer, self.journal, self.approval = observer, store, approval

    def exclusive(self, target):
        return self.observer.exclusive(target)

    def identity(self):
        return self.observer.identity()

    def backend(self):
        return self.observer.backend()

    def independent_readback(self, order, key):
        return self.observer.independent_readback(order, key)

    def proof_verified(self, key, kind, probe):
        return self.observer.proof_verified(key, kind, probe)

    def verify_completion(self, key, expected):
        status = lookup(self.journal, key, self.approval)
        return (status["state"] == expected and
                status["receipt"] == self.journal.approval_receipt(key))


class _Engine(Reader):
    def __init__(self, owner, observer, store, plan, lease, order, workflow, approval):
        super().__init__(observer, store, approval)
        self.owner, self.plan, self.lease = owner, plan, lease
        self.order, self.workflow = order, workflow
        self.start = None

    def confirmation(self, run):
        return _read(run, self.workflow, TARGET, "dev", self.order.desired.source)

    def archive(self, source):
        return self.owner.archive(source)

    def state_digest(self):
        return self.plan.state()

    def verified(self, gate, order):
        return self.owner.verify(gate, order)

    def saved_plan(self, order):
        require(self.order == order, "wrong order")
        return self.plan.read()

    def show(self, saved):
        return self.plan.show(saved)

    def consume_and_start(self, order, key):
        require(self.lease.check() and self.start is None and order == self.order and
                key == route.attempt(order), "wrong attempt")
        if self.journal.consume_and_start(order, key):
            self.start = key
            return True
        return False

    def apply_saved(self, key, saved):
        require(self.start is not None and self.start == key, "no current start")
        self.start = None
        require(self.lease.check() and self.journal.started(key) and
                digest(saved) == self.order.plan and self.state_digest() == self.order.state and
                self.owner.verify("unchanged-bindings", self.order) is True and
                self.lease.check(), "start invalidated")
        return self.plan.apply(saved)


def lookup(store, key, approval):
    """Report independent status by durable binding. No write or replay path."""
    ref = store.approval_binding(key)
    query = secrets.token_hex(32)
    reply = approval.client.lookup(ref, query)
    return approval.service.read_lookup(approval.public, ref, query, reply)


def _run(owner, observer, approval, authority, pin, request, runner):
    # The outer owner must also exclude the legacy writer before any plan.
    with owner.session(request):
        receipt = _read(request.run, request.workflow, TARGET, "dev", request.source)
        if hasattr(type(owner), "check_confirmation"):
            owner.check_confirmation(receipt)
        archive = owner.archive(request.source)
        desired = route.artifacts(archive, receipt)
        require(observer.backend() == BACKEND and owner.preflight(request, desired) is True,
                "installation not admitted")
        require(callable(getattr(owner, "staged_inputs", None)), "private inventory required")
        files = owner.staged_inputs()
        code = inputs(request.source, archive)
        require({k: v for k, v in files.items() if not k.startswith("customers/")} == code,
                "unapproved deployment code")
        require(any(re.fullmatch(r"customers/c[0-9a-hjkmnp-tv-z]{5}\.yaml", k)
                    for k in files), "no private records")
        plan = Plan(owner, files)
        state = plan.state()
        with plan.create():
            draft = route.Order(request.deploy, request.prior, desired, digest(plan.read()),
                                digest(canonical(receipt)), request.run, request.baseline_version,
                                state, observer.identity(), "00000000-0000-0000-0000-000000000000",
                                1, request.recovery_of)
            with authority.exclusive(pin, journal.reservation(draft), target=TARGET) as lease:
                order = replace(draft, generation=lease.generation, pause_id=lease.pause_id)
                store = (journal.Journal(authority, lease.attempt, None, observer.audit, lease=lease)
                         if runner is None else runner.store(order, lease))
                engine = _Engine(owner, observer, store, plan, lease, order, request.workflow, approval)
                route.prepare(engine, order)
                require(observer.review(order, plan.show(plan.read())) is True, "review missing")
                delivery = owner.delivery(order)
                require(type(delivery) is journal.Delivery and
                        delivery.matches(order, time.time(), lease.attempt.deadline),
                        "delivery proof missing")
                if runner is not None:
                    runner.verify_delivery(delivery)
                job = approval.console.Console(order, lease.attempt, delivery, 2059, 1)
                store.bind_approval(route.attempt(order), approval.service.binding(job))
                # The attended service obtains the signature. No portable grant.
                approval.review(job)
                consume = approval.client.consume if runner is None else store.consume
                check = approval.console.verify_start(approval.public, job, consume)

                def verify(current, attempt):
                    require((runner is None or runner.current()) and
                            current == order and attempt == lease.attempt and
                            owner.verify("native-staff", current) is True and
                            owner.verify("current-delivery", current) is True,
                            "fresh authority missing")
                    grant = check(current, attempt)
                    require(grant.delivery == delivery, "delivery changed")
                    expires = min(grant.expires, delivery.expires, attempt.deadline)
                    until = time.monotonic() + (expires - time.time())

                    def final_check():
                        return ((runner is None or runner.current()) and lease.check()
                                and store.started(route.attempt(order))
                                and store.approval_receipt(route.attempt(order)) == grant.receipt
                                and owner.current() is True
                                and time.time() < expires and time.monotonic() < until)

                    plan.guard = final_check
                    return grant

                store.verify_start = verify
                route.start(engine, order)
                require(store.started(route.attempt(order)), "missing committed start")
    # The writer session has retired its temporary access and closed the plan.
    # The durable reservation still prevents competing starts.
    return route.reconcile(Reader(observer, store, approval), order)


def execute(owner, observer, approval, authority, pin, request, *, runner=None):
    """Only categorical errors may cross the private service boundary."""
    try:
        return _run(owner, observer, approval, authority, pin, request, runner)
    except Exception:
        pass
    raise Refused("Console execution incomplete. Reconcile the original order.")
