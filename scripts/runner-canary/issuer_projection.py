"""Read-only issuer phase before Staff. No SQL, generic reads, signing or user-selected files."""
from dataclasses import asdict, dataclass
from types import SimpleNamespace
import time
import socket
import fence_socket

import github_writer_dispatch as gh
import hosted_removal as removal
import issuer_service as issuer
from install_service import require
import release_snapshot as rs
from supervised_install import canonical, digest
import writer_release

# The isolated issuer's trusted loader supplies the current artifacts and lease.
# No requester input, signing keys or admission login belongs in this binding.
PREVIEW = None


@dataclass(frozen=True)
class Scope:
    dispatch: gh.Dispatch
    review: rs.Review
    key: dict
    installed: dict
    receipt: dict
    inputs: dict


def read(nonce, *, expected_scope=None):
    """Installed authenticated issuer IPC only. The challenge selects no job or file."""
    issuer.journal._uid()
    local, config = PREVIEW, issuer.INSTALLATION
    require(local is not None and type(config) is issuer.Installation and gh.matches(gh.SHA256, nonce)
            and writer_release._active.get() is None)
    row = local.load()
    require(type(row) is Scope and type(row.dispatch) is gh.Dispatch and type(row.review) is rs.Review
            and type(row.dispatch.inputs) is gh.WriterInputs and gh.positive_int(row.dispatch.run)
            and digest(row.installed) == config.delegation == writer_release.DELEGATION_SHA256)
    job, installed, key, receipt = row.dispatch, row.installed, row.key, row.receipt
    require(expected_scope is None or (gh.matches(gh.SHA256, expected_scope)
                                       and expected_scope == key["scope"] == row.review.scope))
    binding = digest([asdict(job), installed, key, receipt])
    review = digest(asdict(row.review))

    def current():
        require(local is PREVIEW and config is issuer.INSTALLATION and local.current(binding, review) is True
                and binding == digest([asdict(job), installed, key, receipt])
                and review == digest(asdict(row.review)) and row.review.scope == key["scope"]
                and row.review.deploy == receipt["window"]["deploy"]
                and receipt["start"] <= time.time() < receipt["start"] + 45)
        return row.review

    def reviewed(scope):
        require(scope == key["scope"])
        return current()

    current()
    inputs = row.inputs
    create = job.inputs.operation == "create"
    require(job.inputs.operation in ("create", "remove") and type(inputs) is dict)
    if create:
        require(set(inputs) == {"manifest", "plan_receipt", "checkout", "plan_path", "settings"})
    else:
        require(set(inputs) == {"created", "observed", "journal", "state", "plan",
                                "saved", "inspect_saved", "expires"})
        prior = inputs["observed"]["run"]
        require(gh.matches(gh.RUN_ID, prior) and prior != str(job.run))
    get = issuer._repository(config, SimpleNamespace(approval=row, inputs=inputs))
    service = SimpleNamespace(reviewed_release=reviewed, api=SimpleNamespace(get=get))
    terms = job.inputs
    with rs.owner(service, installed, job.source, terms, key["scope"], inputs) as release:
        release.check(terms.grant, terms.plan_sha256, terms.operation, terms.compute, time.time())
        if create:
            staff = gh.hosted_create_terms(job, get, inputs["manifest"], inputs["plan_receipt"],
                                           inputs["plan_path"], installed["entity"], checkout=inputs["checkout"])
            previous = None
        else:
            expires = inputs["expires"]
            require(type(expires) is int and time.time() < expires <= min(time.time() + 300, release.release.end))
            require(inputs["observed"]["run"] == prior
                    and digest(inputs["observed"]) == release.REMOVAL_OBSERVATION_SHA256
                    and not inputs["journal"].samefile(issuer.journal.ROOT))
            issuer._creation(prior, config.delegation, inputs["journal"])
            original, request = removal._inspected(job, get, installed=installed, **inputs)
            previous = dict(run=prior, source=original["source"], receipt=digest(original))
            staff = dict(operation="runner-canary-remove", staff_entity_id=installed["entity"],
                         deploy=row.review.deploy, expires_at=expires, removal=request)
            issuer._creation(prior, config.delegation, inputs["journal"])
        result = removal.projected(job, installed, key, receipt, dict(binding=binding, terms=staff, previous=previous))
        release.check(terms.grant, terms.plan_sha256, terms.operation, terms.compute, time.time())
        current()
        return canonical(dict(nonce=nonce, inputs=result))

def serve(conn, *, expected_scope):
    """One already connected private socket. No endpoint or retry operation."""
    with conn:
        uid = issuer.journal._uid()
        expected = fence_socket.peer(conn)
        require(type(conn) is socket.socket and conn.family == socket.AF_UNIX and conn.type == socket.SOCK_SEQPACKET
                and conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
                and not conn.get_inheritable() and expected[0] > 0
                and expected[1] == fence_socket.account("writer-dispatch") != uid)
        conn.settimeout(10)
        row = fence_socket.receive(conn, expected)
        require(set(row) == {"nonce"})
        require(gh.matches(gh.SHA256, expected_scope))
        raw = read(row["nonce"], expected_scope=expected_scope)
        require(len(raw) <= 32768 and conn.send(raw) == len(raw))
