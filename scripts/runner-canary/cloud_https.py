"""One accepted raw socket, one pre-bound Stream and one local next step.

No bind, accept, credentials or activation. A trusted dispatcher must
pin the host address, select an already reserved stream from independent device
inventory and supply the next transition. Never choose a stream, callback or
input from request data. Only Stream.finalize may accept retirement.
"""
from ipaddress import ip_address, ip_network
import re
import socket
import ssl
from threading import Lock
import time
from uuid import UUID

from cloud_cleanup import Cleanup
import cloud_jobs
from cloud_relay import Relay
from cloud_jobs import LANES, requests
from cloud_server import Stream
from cloud_transport import HEX, HOST, PORT
from install_service import NODES, require
from supervised_install import digest


def server_context(cert, key):
    def hostname(sock, name, ctx):
        if name != HOST:
            return ssl.ALERT_DESCRIPTION_UNRECOGNIZED_NAME

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.num_tickets = 0
    ctx.sni_callback = hostname
    ctx.load_cert_chain(cert, key)
    return ctx


def _addresses(conn, address):
    net = ip_network("100.64.0.0/10")
    remote, port = conn.getpeername()
    require(conn.family == socket.AF_INET and conn.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
            and ip_address(address) in net and conn.getsockname() == (address, PORT)
            and ip_address(remote) in net and remote != address and 0 < port <= 65535)


def _frame(sock, deadline):
    # cloud_transport._post uses HTTPSConnection with a fixed explicit Host.

    def read(count):
        remaining = deadline - time.monotonic()
        require(remaining > 0)
        sock.settimeout(remaining)
        block = sock.recv(count)
        require(block and time.monotonic() < deadline)
        return block

    packet = bytearray()
    while b"\r\n\r\n" not in packet:
        require(len(packet) < 18432)
        packet.extend(read(4096))
    head, body = bytes(packet).split(b"\r\n\r\n", 1)
    require(len(head) <= 18432)
    first, *lines = head.decode("ascii").split("\r\n")
    match = re.fullmatch(r"POST /v1/pilot/([a-z]{3,12}|proof-owner|proof-github) HTTP/1[.]1", first)
    require(match and len(lines) == 5)
    action = match[1]
    headers = {}
    for line in lines:
        name, value = line.split(": ", 1)
        require(name not in headers)
        headers[name] = value
    require(set(headers) == {"Host", "Accept-Encoding", "Content-Length", "Content-Type", "Authorization"}
            and headers["Host"] == f"{HOST}:{PORT}" and headers["Accept-Encoding"] == "identity"
            and headers["Content-Type"] == "application/json"
            and re.fullmatch("[1-9][0-9]{0,6}", headers["Content-Length"]))
    auth = headers["Authorization"]
    require(len(auth) <= 16391 and re.fullmatch(r"Bearer [A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", auth))
    length = int(headers["Content-Length"])
    require(len(body) <= length <= (4096 if action.startswith("proof-") else 1048576))
    data = bytearray(body)
    while len(data) < length:
        data.extend(read(length - len(data)))
    require(not sock.pending())
    return action, auth[7:], bytes(data)


def _request(sock, action):
    received, token, data = _frame(sock, time.monotonic() + 4)
    require(received == action)
    return token, data


def serve_one(conn, address, ctx, stream, next_step, *, deadline):
    """Take ownership of a socket. next_step(phase, sequence) is local only.

    Returns no job result. A bad frame, uncertain write or interruption
    permanently holds this stream. Never resume after disconnect failure.
    """
    def remaining():
        left = deadline - time.monotonic()
        require(0 < left <= 4)
        return left

    def timed(callback):
        def bounded():
            remaining()
            value = callback()
            remaining()
            return value
        return bounded

    with conn, stream.lock:
        try:
            require(type(stream) is Stream and stream.phase not in ("held", "pending", "retired"))
            _addresses(conn, address)
            relay = stream.relay
            require(type(relay) is Relay and relay.stream is stream and not relay.held)
            conn.settimeout(remaining())
            with ctx.wrap_socket(conn, server_side=True) as sock:
                require(sock.server_side and sock.version() == "TLSv1.3" and not sock.session_reused)
                _addresses(sock, address)
                received, token, raw = _frame(sock, deadline)
                remaining()
                if received in ("proof-owner", "proof-github"):
                    encoded = relay.receive(sock, token, received, raw)
                else:
                    require(not relay.paths)
                    action, expected, local = next_step(stream.phase, stream.seq)
                    remaining()
                    require(re.fullmatch("[a-z]{3,12}", action) and action == received)
                    if local is not None:
                        local = timed(local)
                    encoded = stream.receive(sock, token, "/v1/pilot/" + action, raw,
                                             action=action, expected=expected, local=local)
                response = (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n"
                             b"Content-Length: " + str(len(encoded)).encode("ascii") + b"\r\n\r\n" + encoded)
                sock.settimeout(remaining())
                remaining()
                sock.sendall(response)
                remaining()
            return
        except BaseException:
            if stream.phase != "retired":
                stream.phase = "held"
    raise RuntimeError("Private exchange held. Reconcile before continuing.")


# Host only. Review after all five registry reads, outside the worker build.
# digest([inventory, image pins]) prevents reuse across service account changes.
REGISTRY = None


def deployment(project_number, subjects, pins):
    """Host-side admission before rendering any of the five create requests."""
    require(type(subjects) is dict and type(pins) is dict)
    subjects, pins = subjects.copy(), pins.copy()
    trusted = cloud_jobs.identity()
    require(cloud_jobs.inventory(project_number, subjects) == trusted.inventory
            and trusted.inventory == cloud_jobs.APPROVED_INVENTORY
            and digest([trusted.inventory, pins]) == REGISTRY)
    return requests(pins)


def readback(project_number, subjects, pins, jobs):
    """Verify five authenticated, unused job GETs before invoker approval."""
    require(type(pins) is dict and type(jobs) is dict and set(jobs) == set(LANES))
    pins = pins.copy()
    deployment(project_number, subjects, pins)
    uids = set()
    for lane in LANES:
        job = jobs[lane]
        require(cloud_jobs.verify_job(lane, pins, job) is True)
        uid = job["uid"]
        require(type(uid) is str and uid and uid not in uids)
        uids.add(uid)
    return True


class Exchange:
    """One private dispatch, with up to five separately reserved executions.

    The installed owner supplies the public subject/image pins. Only its
    independently verified Cloud Run and Tailscale inventory may call bind.
    Never infer a lane from a header, hostname, request body or bearer token.
    IP selects a candidate only. Stream rechecks Google credentials, execution
    and actual device ownership on every request. No rebinding or restart.
    """

    def __init__(self, directory, address, context, subjects, pins, dispatch_key, observer_key,
                 *, project_number, network, delegation, dispatch, receipt, key):
        trusted = cloud_jobs.identity()
        require(type(subjects) is dict and type(pins) is dict)
        subjects, pins = subjects.copy(), pins.copy()
        deployment(project_number, subjects, pins)
        require(dispatch_key == trusted.dispatch and observer_key == trusted.observer
                and network == trusted.network and delegation == trusted.delegation)
        require(type(address) is str and ip_address(address) in ip_network("100.64.0.0/10")
                and type(context) is ssl.SSLContext and context.protocol == ssl.PROTOCOL_TLS_SERVER
                and context.minimum_version == ssl.TLSVersion.TLSv1_3 and context.num_tickets == 0)
        require(type(subjects) is dict and set(subjects) == set(LANES)
                and all(re.fullmatch("[1-9][0-9]{9,24}", s) for s in subjects.values())
                and len(set(subjects.values())) == len(LANES))
        require(type(dispatch_key) is type(observer_key) is bytes and dispatch_key != observer_key
                and all(len(k) == 32 and any(k) for k in (dispatch_key, observer_key)))
        require(set(key) == {"scope", "fence", "generation", "pause_id"}
                and type(key["generation"]) is int and key["generation"] > 0
                and str(UUID(key["pause_id"])) == key["pause_id"] and UUID(key["pause_id"]).int
                and all(HEX.fullmatch(v) for v in (network, delegation, dispatch, receipt,
                                                  key["scope"], key["fence"])))
        self._common = dict(network=network, delegation=delegation, dispatch=dispatch,
                            receipt=receipt, key=dict(key))
        self._directory, self._address, self._context = directory, address, context
        self._subjects, self._pins = dict(subjects), dict(pins)
        self._keys = dispatch_key, observer_key
        self._lock = Lock()
        self._routes, self._workers = {}, {}

    def bind(self, lane, order, address, device, uid, services, next_step):
        require(type(address) is str and ip_address(address) in ip_network("100.64.0.0/10")
                and address != self._address and callable(next_step)
                and type(uid) is str and re.fullmatch("[A-Za-z0-9_-]{1,128}", uid))
        require(lane in LANES and order["lane"] == lane
                and set(order) == self._common.keys() | {"lane", "identity", "execution", "voter", "payload"}
                and type(order["voter"]) is int and order["voter"] in NODES
                and digest({k: order[k] for k in self._common}) == digest(self._common))
        with self._lock:
            require(lane not in self._workers and address not in self._routes
                    and all(device != old.peer["device"] and uid != old.uid for old in self._workers.values()))
            if lane == "cleanup":
                require(type(next_step) is Cleanup and next_step.order == digest(order))
                self._cleanup = next_step
            stream = Stream(self._directory, order, device, self._subjects[lane], uid,
                            self._pins, *self._keys, services)
            stream.relay = services.proof(stream)
            require(type(stream.relay) is Relay and stream.relay.stream is stream
                    and stream.relay.dispatch == order["dispatch"] and stream.relay.count == 0
                    and len(stream.relay.paths) == 9 and not stream.relay.held)
            self._workers[lane] = stream
            self._routes[address] = stream, next_step

    def handle(self, conn, *, deadline):
        with conn:
            require(0 < deadline - time.monotonic() <= 4)
            _addresses(conn, self._address)
            address, _ = conn.getpeername()
            with self._lock:
                require(address in self._routes)
                stream, step = self._routes[address]
            serve_one(conn, self._address, self._context, stream, step, deadline=deadline)

    def finalize(self, lane):
        """Local owner only. Preserve independent execution and retirement checks."""
        with self._lock:
            require(lane in self._workers)
            stream = self._workers[lane]
        result = stream.finalize()
        if lane == "cleanup":
            self._cleanup.retire(stream)
        return result
