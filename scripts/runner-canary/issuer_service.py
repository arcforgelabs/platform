"""Disabled one-shot entry for the isolated SQL issuer. No listener or fallback.

Installation owns the local loader, independent repository reader and two
independently authenticated attestation sources. No workflow, helper or
dispatcher supplies a callback, path, receipt, credential or key. The
sources sign their own observations, never an issuer-proposed approval.
"""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import secrets
import stat
import sys
from threading import current_thread, main_thread
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

if __name__ == "__main__":
    if not (sys.flags.isolated and sys.flags.dont_write_bytecode and len(sys.argv) == 1):
        raise SystemExit("Isolated issuer required")
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import github_writer_dispatch as gh
import github_evidence
from github_evidence import _deadline
from install_service import require
import issuer_journal as journal
import issuer_release as issuer
import release_snapshot as rs
from supervised_install import canonical, digest
import writer_release as pins


@dataclass(frozen=True)
class Installation:
    delegation: str
    owner_key: bytes
    observer_key: bytes
    load: object
    repository_token: object
    owner: object
    observer: object


@dataclass(frozen=True)
class Order:
    approval: issuer.Approval
    installed: dict
    receipt: dict
    proof: bytes
    inputs: dict


INSTALLATION = None
_OWNER = b"writer-2059/issuer-owner/v1\0"
_OBSERVER = b"writer-2059/issuer-observer/v1\0"


def _authenticate(source, domain, key, challenge, expected):
    with _deadline():
        raw, signature = source(challenge)
    require(type(raw) is bytes and len(raw) <= 2048 and type(signature) is bytes and len(signature) == 64)
    key.verify(signature, domain + raw)
    require(raw == canonical(dict(challenge=challenge, **expected)))


def _reader(config, approval):
    """Reauthenticate Staff custody and live control independently on every check."""
    owner = Ed25519PublicKey.from_public_bytes(config.owner_key)
    observer = Ed25519PublicKey.from_public_bytes(config.observer_key)
    pin = digest(asdict(approval))
    job = approval.dispatch

    def read(run, source):
        require(type(run) is int and run == job.run and source == job.source)
        challenge = secrets.token_hex(32)
        deadline = time.monotonic() + 5
        _authenticate(config.owner, _OWNER, owner, challenge,
                      dict(approval=pin, original_dispatch=True, reviewed=True, staff_verified=True))
        _authenticate(config.observer, _OBSERVER, observer, challenge,
                      dict(approval=pin, current=True, inspected=True, cleanup_ready=True,
                           paused=False, unresolved=False))
        require(time.monotonic() < deadline and INSTALLATION is config
                and pins.DELEGATION_SHA256 == config.delegation and digest(asdict(approval)) == pin)
        return approval

    return read


def _repository(config, order):
    job, review = order.approval.dispatch, order.approval.review
    paths = {"branches/main", "commits/main", "actions/workflows/" + gh.WORKFLOW,
             gh.ENVIRONMENT_PATH, gh.ENVIRONMENT_PATH + "/deployment-branch-policies?per_page=100",
             f"actions/runs/{job.run}", f"actions/runs/{job.run}/pending_deployments",
             f"actions/runs/{review.ci_run}", f"pulls/{review.pull}", f"pulls/{review.pull}/files",
             f"contents/{rs.PATH}?ref={job.source}"}
    if job.inputs.operation == "remove":
        prior = order.inputs["observed"]["run"]
        require(gh.matches(gh.RUN_ID, prior) and prior != str(job.run))
        paths.add("actions/runs/" + prior)

    def get(path):
        require(INSTALLATION is config and type(path) is str and path in paths)
        token = config.repository_token()
        standard = github_evidence.reader(token)
        if path != f"actions/runs/{job.run}/pending_deployments":
            return standard(path)
        # Only the independent issuer reads pending reviewers for this run.
        try:
            with _deadline():
                return github_evidence._read(token, path)
        except Exception:
            pass
        raise RuntimeError("Issuer pending deployment unavailable")

    return get


def _retired(retained, previous, expected):
    require(gh.matches(gh.SHA256, expected))
    directory = os.open(retained, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        def certain():
            require(os.path.samestat(os.fstat(directory), retained.lstat()))
            names = set(os.listdir(directory))
            require(not names.intersection({"uncertain-" + previous, "reconcile-" + previous}))

        certain()
        for prefix in ("reserved-", "watching-", "staged-", "retired-"):
            name = prefix + previous
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            try:
                st = os.fstat(fd)
                require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and 0 < st.st_size <= 16384)
                raw = os.read(fd, 16385)
                require(len(raw) == st.st_size and os.path.samestat(
                    st, os.stat(name, dir_fd=directory, follow_symlinks=False)))
                receipt = json.loads(raw, object_pairs_hook=github_evidence._unique)
                require(receipt["operation"] == "create" and receipt["run"] == previous
                        and digest(receipt) == expected)
            finally:
                os.close(fd)
        certain()
    finally:
        os.close(directory)


def _creation(previous, delegation, retained):
    """Confirm this issuer completed the original create on the same delegation."""
    uid = journal._uid()
    directory = os.open(journal.ROOT, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
    try:
        journal._private(directory, uid)
        copies = set()
        for name in ("confirmed-create", "operation-create", "run-" + previous):
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            try:
                info = os.fstat(fd)
                require(stat.S_ISREG(info.st_mode) and info.st_uid == uid and info.st_nlink == 1
                        and stat.S_IMODE(info.st_mode) == 0o600 and 0 < info.st_size <= 2048)
                raw = os.read(fd, 2049)
                require(len(raw) == info.st_size)
                copies.add(raw)
            finally:
                os.close(fd)
        journal._private(directory, uid)
        require(len(copies) == 1)
        row = json.loads(raw)
        require(raw == canonical(row) and row["operation"] == "create" and type(row["run"]) is int
                and str(row["run"]) == previous and row["evidence"]["delegation"] == delegation)
        _retired(retained, previous, row["evidence"]["receipt"])
    finally:
        os.close(directory)


def _issue():
    config = INSTALLATION
    require(current_thread() is main_thread() and type(config) is Installation and pins._active.get() is None
            and issuer.READ is issuer.GET is None and not pins.RELEASES and not pins.VERIFY_LOGINS
            and gh.matches(gh.SHA256, config.delegation) and config.delegation == pins.DELEGATION_SHA256
            and type(config.owner_key) is type(config.observer_key) is bytes
            and config.owner_key != config.observer_key
            and all(callable(x) for x in (config.load, config.repository_token, config.owner, config.observer)))
    journal._uid()
    order = config.load()
    require(type(order) is Order and type(order.approval) is issuer.Approval
            and type(order.approval.review) is rs.Review and type(order.approval.dispatch) is gh.Dispatch)
    job = order.approval.dispatch
    require(gh.positive_int(job.run) and gh.matches(gh.SOURCE, job.source)
            and type(job.inputs) is gh.WriterInputs and job.inputs.operation in ("create", "remove")
            and gh.positive_int(order.approval.review.pull) and gh.positive_int(order.approval.review.ci_run)
            and type(order.inputs) is dict and digest(order.installed) == config.delegation)
    if job.inputs.operation == "create":
        require(set(order.inputs) == {"manifest", "plan_receipt", "plan_path", "checkout", "settings"})
        action = issuer.admit_create
    else:
        require(set(order.inputs) == {"created", "observed", "journal", "state", "plan",
                                      "saved", "inspect_saved", "expires"})
        prior = order.inputs["observed"]["run"]
        require(gh.matches(gh.RUN_ID, prior) and prior != str(job.run)
                and not order.inputs["journal"].samefile(journal.ROOT))
        action = issuer.admit_removal
    authenticate, get = _reader(config, order.approval), _repository(config, order)

    def read(run, source):
        if job.inputs.operation == "remove":
            _creation(prior, config.delegation, order.inputs["journal"])
        return authenticate(run, source)

    issuer.READ, issuer.GET = read, get
    try:
        result = action(job, order.installed, order.receipt, order.proof, **order.inputs)
        require(result == order.approval.admission_sha256 and issuer.READ is read and issuer.GET is get)
        return result
    finally:
        issuer.READ = issuer.GET = None


def main():
    try:
        _issue()
    except Exception:
        raise SystemExit("Admission incomplete. Reconcile before continuing.") from None


if __name__ == "__main__":
    main()
