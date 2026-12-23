"""One host-side private Google exchange per supervised dispatch. Disabled.

The installed dispatcher owns the schedule, requests one frame at a time
and separately finalizes each lane. No remote selection or restart.
"""
from contextlib import contextmanager
from dataclasses import asdict
import array
import fcntl
import fence_socket
import json
from hashlib import sha256
import ssl
import signal
from threading import current_thread, main_thread
from pathlib import Path
import re
import secrets
from uuid import UUID
import os
import select
import socket
import struct
from threading import get_ident
import time

import cloud_assignment
import hosted_removal
from cloud_cleanup import Cleanup
from cloud_https import Exchange, PORT, HOST, deployment
import cloud_jobs
import cloud_peer
import cloud_readers
from dispatch_channel import _bounded, _private
from dispatch_fence import private
import dispatch_transport
from dispatch_transport import BoundService
from fence_socket import account
from install_service import record, require
from job_delegation import claim
from pilot_engine import read
from restore_service import authenticated
from supervised_install import canonical, digest

# Fixed by the host owner. No CLI, worker or environment inputs.
INSTALLATION = None
_DEVICE = b"tailscale0\0"


def _interface(sock, address):
    info = fcntl.ioctl(sock, 0x8915, struct.pack("256s", _DEVICE))
    require(_private(address) and socket.inet_ntoa(info[20:24]) == address
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16) == _DEVICE
            and not sock.get_inheritable() and not sock.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT))


def _identity():
    unit = "writer-dispatch.service"
    group = "/system.slice/" + unit
    require(Path("/proc/self/cgroup").read_text().splitlines() == ["0::" + group])
    ticks = int(Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19])
    return dict(unit=unit, cgroup=group, pid=os.getpid(), uid=os.geteuid(), start_ticks=ticks)


def _deadline(owner, phase, pin):
    # Only a phase selector and nonce cross the transport. The independent
    # observer reconstructs the binding and cannot sign a caller-supplied pin.
    require(phase in ("preflight", "exchange"))
    # This read has no authority to arm, renew or cancel the independent timer.
    # A cooperative in-process timeout cannot stop a blocked service callback.
    subject = _identity()
    nonce = secrets.token_hex(32)
    sample = time.monotonic()
    fetch = owner.deadline
    signed = _bounded(lambda: fetch(phase, nonce), sample + 1.5)
    row = authenticated(cloud_jobs.identity().observer, b"cloud-deadline", signed)
    start, duration = row["active_us"], row["runtime_us"]
    require(type(start) is type(duration) is int and 0 < start <= int(sample * 1000000)
            and 0 < duration <= 1800_000_000 and re.fullmatch("[0-9a-f]{32}", owner.invocation)
            and canonical(row) == canonical(dict(subject, invocation=owner.invocation, binding=pin, phase=phase,
                nonce=nonce, active_us=start, runtime_us=duration, service_type="exec",
                restart="no", kill_mode="control-group", send_sigkill=True,
                stop_us=5_000_000, extension_allowed=False)))
    end = (start + duration) / 1000000
    require(end > time.monotonic() + 600)
    return end


def _certificate(context, pin):
    # Exercise the installed TLS configuration privately, without opening a port.
    require(type(context) is ssl.SSLContext and context.protocol == ssl.PROTOCOL_TLS_SERVER
            and context.minimum_version == ssl.TLSVersion.TLSv1_3 and context.num_tickets == 0)
    client = ssl.create_default_context()
    client.minimum_version = ssl.TLSVersion.TLSv1_3
    ci, co, si, so = (ssl.MemoryBIO() for _ in range(4))
    peer = client.wrap_bio(ci, co, server_hostname=HOST)
    host = context.wrap_bio(si, so, server_side=True)
    done = set()
    for _ in range(8):
        for side, outgoing, incoming in ((peer, co, si), (host, so, ci)):
            try:
                side.do_handshake()
                done.add(side)
            except ssl.SSLWantReadError:
                pass
            if outgoing.pending:
                incoming.write(outgoing.read())
        if len(done) == 2:
            require(sha256(peer.getpeercert(binary_form=True)).hexdigest() == pin)
            return
    raise RuntimeError("Incomplete local TLS binding")


def _timer_ready():
    # Dedicated main-thread dispatcher only. Keep the independent, signed
    # process watchdog in addition to this shorter per-frame limit.
    require(current_thread() is main_thread() and signal.getitimer(signal.ITIMER_REAL) == (0, 0)
            and signal.getsignal(signal.SIGALRM) == signal.SIG_DFL
            and signal.SIGALRM not in signal.pthread_sigmask(signal.SIG_BLOCK, []))


@contextmanager
def _frame_limit(until):
    _timer_ready()

    def expire(*_):
        raise TimeoutError("Exchange deadline reached")

    previous = signal.signal(signal.SIGALRM, expire)
    try:
        remaining = until - time.monotonic()
        require(remaining > 0)
        signal.setitimer(signal.ITIMER_REAL, remaining)
        yield
        require(time.monotonic() < until)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _binding(owner, dispatcher, key):
    _timer_ready()
    local = owner.authority
    require(type(dispatcher) is BoundService and owner is INSTALLATION
            and owner.dispatcher is dispatcher.local and dispatcher._host is dispatch_transport.PROOF_HOST
            and dispatcher.scope == key["scope"] and dispatcher.current_attempt(dict(key)) is True
            and owner.address == dispatcher._host.address and _private(owner.address)
            and os.getuid() == os.geteuid() == account("writer-dispatch") and PORT == 9443
            and local is cloud_assignment.AUTHORITY and cloud_assignment.READER is None
            and local.journal == dispatcher.journal and local.current_attempt(dict(key)) is True
            and all(callable(fn) for fn in (local.current, local.read_token, local.run_token,
                local.retired, local.reviewed_release, local.previous_verified, owner.current,
                owner.prepare, owner.deadline, owner.stopped, owner.owner_ready, owner.github_ready)))
    private(local.journal)
    private(local.directory)
    trust = cloud_readers._pins()
    deployment(owner.project_number, owner.subjects, local.pins)
    registry = digest([trust.inventory, local.pins, local.jobs, trust.delegation])
    require(trust.delegation == dispatcher.pin == digest(local.installed)
            and digest([trust.inventory, local.pins]) == cloud_readers.cloud_responder.REGISTRY
            and registry == cloud_assignment.cloud_invoke.REGISTRY
            and type(local.jobs) is dict and set(local.jobs) == set(_SEQUENCE)
            and all(type(uid) is str and re.fullmatch("[a-zA-Z0-9_-]{1,128}", uid)
                    for uid in local.jobs.values()) and len(set(local.jobs.values())) == len(_SEQUENCE))
    return digest(dict(key=key, registry=registry, address=owner.address, port=PORT, host=HOST,
                       network=trust.network, certificate=trust.certificate, invocation=owner.invocation,
                       observer=trust.observer.hex(), dispatch=trust.dispatch.hex(),
                       owner=cloud_readers.cloud_proof.OWNER_KEY.hex(),
                       github=cloud_readers.cloud_proof.GITHUB_KEY.hex()))


def _inventory(local, operation):
    # No invoker credential or pre-launch writes. The invoker separately
    # re-reads the exact job and its concurrency token immediately before run.
    require(operation in ("create", "remove"))
    api = cloud_assignment.cloud_invoke
    for lane in _SEQUENCE:
        name = cloud_jobs.PARENT + "/jobs/writer-" + lane
        row = cloud_peer._get(api.HOST, "/v2/" + name, local.read_token())
        count = row.get("executionCount", 0)
        require(row["uid"] == local.jobs[lane] and type(count) is int and count == int(operation == "remove")
                and type(row["etag"]) is str and 0 < len(row["etag"]) < 512)
        if operation == "create":
            require(cloud_jobs.verify_job(lane, local.pins, row) is True)
        else:
            require(cloud_jobs.verify_template(lane, local.pins, row) is True)
            prior = read(local.directory, "cloud-create-" + lane + "-accepted")
            last = row["latestCreatedExecution"]
            require(prior["registry"] == api.REGISTRY and prior["lane"] == lane
                    and prior["operation"] == "create" and last["name"] == prior["name"]
                    and last["completionStatus"] == "EXECUTION_SUCCEEDED"
                    and last["completionTime"] and not last.get("deleteTime"))


def _ready(owner, pin, operation):
    # Fixed reader health transports. Each independent reader reconstructs
    # the installed binding and checks its own credentials before signing.
    keys = cloud_readers.cloud_proof
    require(owner.owner_ready != owner.github_ready)
    end = time.monotonic() + 4
    for kind, key, fetch in (("owner", keys.OWNER_KEY, owner.owner_ready),
                             ("github", keys.GITHUB_KEY, owner.github_ready)):
        nonce = secrets.token_hex(32)
        signed = _bounded(lambda reader=fetch, n=nonce: reader(n), end)
        value = authenticated(key, b"cloud-ready-" + kind.encode("ascii"), signed)
        require(canonical(value) == canonical(dict(binding=pin, nonce=nonce, kind=kind,
                operation=operation, reader_ready=True, credentials_checked=True))
                and time.monotonic() < end)


@contextmanager
def preflight(dispatcher, key, operation):
    """Hold the exact non-listening private socket through both approval and POST."""
    owner = INSTALLATION
    require(owner is not None)
    key = dict(key)
    pin = _binding(owner, dispatcher, key)
    issuer = owner.requester_socket
    peer = _issuer_peer(issuer)
    authority, context = owner.authority, owner.context
    require(vars(owner).get("exchange", False) is None and owner.exchange is None)
    _inventory(authority, operation)
    end = None
    thread = get_ident()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, _DEVICE)
        _interface(listener, owner.address)
        listener.bind((owner.address, PORT))

        def check(exact=None):
            nonlocal end
            require(get_ident() == thread and owner is INSTALLATION and authority is owner.authority
                    and owner.requester_socket is issuer and _issuer_peer(issuer) == peer
                    and context is owner.context and _binding(owner, dispatcher, key) == pin
                    and listener.getsockname() == (owner.address, PORT)
                    and not listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN))
            _interface(listener, owner.address)
            _certificate(context, cloud_jobs.identity().certificate)
            require(owner.exchange is exact)
            if exact is None:
                _ready(owner, pin, operation)
            else:
                require(type(owner.exchange) is Exchange and owner.exchange._common["key"] == key)
            deadline = _deadline(owner, "preflight", pin)
            require((end is None or deadline == end) and _binding(owner, dispatcher, key) == pin)
            end = deadline
            return listener, end
        check()
        yield check


@contextmanager
def serve(admission):
    owner = INSTALLATION
    require(owner is not None and os.getuid() == os.geteuid() == account("writer-dispatch"))
    exchange = owner.exchange
    require(type(exchange) is Exchange and PORT == 9443)
    address, directory = exchange._address, exchange._directory
    private(directory)
    pin = digest(exchange._common)
    listener, end = admission(exchange)
    require(exchange._address == owner.address and exchange._context is owner.context
            and exchange._subjects == owner.subjects and exchange._pins == owner.authority.pins
            and _deadline(owner, "exchange", pin) == end)
    thread = get_ident()
    invocation = owner.invocation
    held = False

    def current():
        require(not held and get_ident() == thread and owner is INSTALLATION
                and owner.invocation == invocation and owner.exchange is exchange and address == exchange._address
                and directory == exchange._directory and digest(exchange._common) == pin
                and owner.current(pin) is True and time.monotonic() < end)

    current()
    # O_EXCL before listening. Never retry an interrupted order.
    record(directory, "listener-" + exchange._common["key"]["scope"], dict(binding=pin, invocation=invocation))
    with listener:
        _interface(listener, address)
        current()
        require(listener.getsockname() == (address, PORT))
        listener.setblocking(False)
        listener.listen(5)

        first = True

        def receive(until):
            nonlocal held, first
            try:
                while True:
                    current()
                    remaining = min(end, until) - time.monotonic()
                    require(remaining > 0)
                    if select.select([listener], [], [], min(remaining, 0.25))[0]:
                        break
                require(time.monotonic() < until)
                with listener.accept()[0] as conn:
                    budget = min(end, until, time.monotonic() + 4)
                    with _frame_limit(budget):
                        _interface(listener, address)
                        current()
                        if first:
                            require(_deadline(owner, "exchange", pin) == end)
                            current()
                            first = False
                        require(time.monotonic() < budget)
                        exchange.handle(conn, deadline=budget)
                current()
                require(time.monotonic() < until)
            except BaseException:
                held = True
                listener.close()
                raise

        try:
            yield receive
            current()
        finally:
            held = True


_SEQUENCE = ("cleanup", "inspector", "requester", "verifier", "publisher")


def _issuer_peer(conn):
    require(type(conn) is socket.socket and conn.family == socket.AF_UNIX and conn.type == socket.SOCK_SEQPACKET
            and conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1 and not conn.get_inheritable()
            and not select.select([conn], [], [], 0)[0])
    expected = fence_socket.peer(conn)
    require(expected[0] > 0 and os.getuid() == os.geteuid() == account("writer-dispatch")
            and expected[1] == account("writer-issuer") != os.geteuid())
    return expected


def _issuer(owner, nonce):
    # One pre-connected session from the installed supervisor. Verify both
    # connection and frame credentials. Refuse ancillary descriptors.
    with owner.requester_socket as conn:
        expected = _issuer_peer(conn)
        conn.settimeout(10)
        fence_socket.send(conn, dict(nonce=nonce))
        credentials = fence_socket.CREDENTIALS
        raw, ancillary, flags, _ = conn.recvmsg(32768, socket.CMSG_SPACE(credentials.size),
                                               socket.MSG_CMSG_CLOEXEC)
        for level, kind, payload in ancillary:
            if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                for fd in array.array("i", payload):
                    os.close(fd)
        require(raw and flags & ~socket.MSG_CMSG_CLOEXEC == 0 and ancillary == [
            (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, credentials.pack(*expected))])
        return raw


class _Run:
    """Fixed installed owner only. Never hand callback selection to the task."""
    def __init__(self, owner, receive, dispatcher):
        self.owner, self.receive = owner, receive
        self.authority = owner.authority
        self.issuer = owner.requester_socket
        self.hub = owner.exchange
        self.thread = get_ident()
        self.invocation = owner.invocation
        self.binding = digest(self.hub._common)
        self.dispatcher = dispatcher
        self.job = self.authority.dispatch
        self.order = digest(asdict(self.job))
        self.held = self.finished = False
        self.accepted = {}
        require(not self.hub._workers and not self.hub._routes and self.order == self.hub._common["dispatch"]
                and self.hub._directory == self.authority.journal
                and self.hub._pins == self.authority.pins and set(_SEQUENCE) == set(cloud_jobs.LANES))
        self.receipt = read(self.authority.journal, "reserved-" + str(self.job.run))
        self.start = time.monotonic() + (self.receipt["start"] - time.time())
        self.limit = self.start + 45
        self.current()

    def current(self):
        common = self.hub._common
        require(not self.held and not self.finished and self.thread == get_ident()
                and self.owner is INSTALLATION and self.owner.invocation == self.invocation
                and self.hub is self.owner.exchange and digest(common) == self.binding
                and self.owner.dispatcher is self.dispatcher.local and self.owner.requester_socket is self.issuer
                and self.dispatcher.current_attempt(dict(common["key"])) is True
                and self.authority is self.owner.authority is cloud_assignment.AUTHORITY
                and cloud_assignment.READER is None and self.authority.dispatch is self.job
                and digest(asdict(self.job)) == self.order and digest(self.receipt) == common["receipt"]
                and self.owner.current(self.binding) is True
                and self.authority.current_attempt(dict(common["key"])) is True)
        require(self.receipt["run"] == str(self.job.run) and self.receipt["operation"] == self.job.inputs.operation
                and self.receipt["source"] == self.job.source and self.receipt["start"] <= time.time()
                < self.receipt["start"] + 600 and time.monotonic() < self.limit)

    def _projection(self):
        # The issuer processes only an opaque nonce. The authenticated local
        # capability has no workflow, file, plan or approval parameters.
        self.current()
        nonce = secrets.token_hex(32)
        until = min(self.start + 45, time.monotonic() + 10)
        raw = _issuer(self.owner, nonce)
        self.current()
        require(type(raw) is bytes and 0 < len(raw) <= 32768 and time.monotonic() < until)
        result = json.loads(raw)
        projection = hosted_removal.projected(self.job, self.authority.installed, self.hub._common["key"],
                                              self.receipt, result["inputs"])
        require(raw == canonical(dict(nonce=nonce, inputs=projection)))
        if projection["previous"] is not None:
            prior = projection["previous"]
            sent = read(self.authority.journal, "dispatch-create")
            require(sent["run"] == prior["run"] and sent["order"]["source"] == prior["source"]
                    and digest(read(self.authority.journal, "retired-" + prior["run"])) == prior["receipt"])
        return projection

    def _projected_schedule(self, order, inputs, schedule):
        payload = canonical(dict(dispatch=asdict(self.job), node=order["voter"], installed=self.authority.installed,
                                 key=self.hub._common["key"], receipt=self.receipt, inputs=inputs))
        require(len(payload) <= 1048000)

        def step(phase, sequence):
            if phase == "input":
                require(sequence == 1)
                return "input", None, lambda: json.loads(payload)
            return schedule(phase, sequence)
        return step

    def _bind(self, lane, claims):
        receipt = self.receipt
        common = self.hub._common
        require(type(claims["iat"]) is int and claims["iat"] <= time.time() < claims["exp"]
                and time.time() < receipt["start"] + 45 and UUID(claims["jti"]).version == 4
                and str(UUID(claims["jti"])) == claims["jti"])
        expected = claim(lane, receipt, claims["iat"])
        expected["jti"] = claims["jti"]
        require(canonical(claims) == canonical(expected))
        projection = self._projection() if lane == "requester" else None
        require(time.time() < claims["exp"])
        accepted = cloud_assignment.launch(lane)
        self.current()
        # Installed inventory supplies the exact device and address. Stream also
        # checks kernel peer, Google issuer and execution on every request.
        extra = {} if projection is None else dict(requester_digest=digest(projection))
        services, schedule, address, device = self.owner.prepare(lane, dict(accepted), dict(claims), dict(receipt), **extra)
        self.current()
        order = services.order
        if lane == "requester":
            # Freeze the projected order before bootstrap signing. The regular
            # schedule cannot provide an alternative input or include raw plans.
            require(set(order) == common.keys() | {"lane", "identity", "execution", "voter", "payload"})
            require(order["payload"] == digest(projection))
            schedule = self._projected_schedule(order, projection, schedule)
        context = cloud_assignment._current(self.authority, lane)
        require(canonical(context["key"]) == canonical(common["key"])
                and canonical(cloud_assignment._accepted(self.authority, self.job, lane, context))
                == canonical(accepted) and services.proof is cloud_readers.proof
                and order["execution"] == accepted["name"].split("/")[-1])
        cloud_peer.execution(dict(lane=lane, identity=order["identity"], execution=order["execution"]),
                             accepted["uid"], self.hub._pins, self.authority.read_token)
        self.current()
        step = Cleanup(self.hub._directory, receipt, order, schedule) if lane == "cleanup" else schedule
        self.hub.bind(lane, order, address, device, accepted["uid"], services, step)
        self.current()
        self.accepted[lane] = digest(accepted)
        return self.hub._workers[lane]

    def exchange(self, key, lane, claims, receipt):
        """pilot_engine.exchange. Cleanup remains connected logically after ready."""
        try:
            self.current()
            index = len(self.accepted)
            require(index < len(_SEQUENCE) and lane == _SEQUENCE[index]
                    and canonical(key) == canonical(self.hub._common["key"])
                    and canonical(receipt) == canonical(self.receipt))
            stream = self._bind(lane, claims)
            result = self.hub._common["receipt"]
            if lane == "inspector":
                result = digest([receipt, self.authority.installed["proof"]])
            while True:
                self.current()
                require(time.time() < self.receipt["start"] + 45)
                if lane == "cleanup":
                    if self.hub._cleanup.index == 3:
                        require(stream.phase == "reserved")
                        return result
                elif stream.phase == "pending":
                    require(stream.pending["result"] == result)
                    return result
                self.receive(self.limit)
        except BaseException:
            self.held = True
            raise

    def await_retirement(self, key, job, receipt):
        """Finish each distinct task, with cleanup and signed retirement last."""
        try:
            self.current()
            require(tuple(self.accepted) == _SEQUENCE and job is self.job
                    and receipt == self.hub._common["receipt"]
                    and canonical(key) == canonical(self.hub._common["key"])
                    and canonical(read(self.authority.journal, "staged-" + str(job.run)))
                    == canonical(self.receipt))
            self.limit = self.start + 600
            while self.hub._workers["cleanup"].phase != "pending":
                self.current()
                self.receive(self.limit)
            for lane in (*_SEQUENCE[1:], "cleanup"):
                self.current()
                stream = self.hub._workers[lane]
                require(stream.phase == "pending" and self.owner.stopped(lane, self.accepted[lane]) is True)
                self.current()
                require(self.hub.finalize(lane) == stream.pending["result"] and stream.phase == "retired")
            self.current()
            self.finished = True
        except BaseException:
            self.held = True
            raise


@contextmanager
def lifecycle(dispatcher, key, job, receipt, admission):
    """Enter once after reserved-<run>, in one externally timed dispatch process."""
    owner = INSTALLATION
    require(type(dispatcher) is BoundService and dispatcher.current_attempt(key) is True
            and owner is not None and owner.dispatcher is dispatcher.local
            and owner.authority is cloud_assignment.AUTHORITY
            and owner.authority.dispatch is job and owner.authority.journal == dispatcher.journal
            and owner.exchange is None and receipt["run"] == str(job.run))
    authority = owner.authority
    trust = cloud_jobs.identity()
    hub = Exchange(authority.journal, owner.address, owner.context, owner.subjects, authority.pins,
                   trust.dispatch, trust.observer, project_number=owner.project_number, network=trust.network,
                   delegation=trust.delegation, dispatch=digest(asdict(job)), receipt=digest(receipt), key=key)
    owner.exchange = hub
    with serve(admission) as receive:
        require(owner is INSTALLATION and owner.dispatcher is dispatcher.local and owner.authority is authority
                and authority.dispatch is job and owner.exchange is hub and dispatcher.current_attempt(key) is True)
        session = _Run(owner, receive, dispatcher)
        try:
            yield session
            require(session.finished and not session.held)
        finally:
            session.held = True
