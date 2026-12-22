"""One accepted raw socket, one pre-bound Stream and one local next step.

No bind, accept, registry, credentials or activation. A trusted dispatcher must
pin the host address, select an already reserved stream from independent device
inventory and supply the next transition. Never choose a stream, callback or
input from request data. Only Stream.finalize may accept retirement.
"""
from ipaddress import ip_address, ip_network
import re
import socket
import ssl
import time

from cloud_server import Stream
from cloud_transport import HOST, PORT
from install_service import require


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


def _request(sock, action):
    # cloud_transport._post uses HTTPSConnection with a fixed explicit Host.
    deadline = time.monotonic() + 4

    def read(count):
        remaining = deadline - time.monotonic()
        require(remaining > 0)
        sock.settimeout(remaining)
        block = sock.recv(count)
        require(block)
        return block

    packet = bytearray()
    while b"\r\n\r\n" not in packet:
        require(len(packet) < 18432)
        packet.extend(read(4096))
    head, body = bytes(packet).split(b"\r\n\r\n", 1)
    require(len(head) <= 18432)
    first, *lines = head.decode("ascii").split("\r\n")
    require(first == "POST /v1/pilot/" + action + " HTTP/1.1" and len(lines) == 5)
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
    require(len(body) <= length <= 1048576)
    data = bytearray(body)
    while len(data) < length:
        data.extend(read(length - len(data)))
    require(not sock.pending())
    return auth[7:], bytes(data)


def serve_one(conn, address, ctx, stream, next_step):
    """Take ownership of a socket. next_step(phase, sequence) is local only.

    Returns no job result. A bad frame, uncertain write or interruption
    permanently holds this stream. Never resume after disconnect failure.
    """
    with conn, stream.lock:
        try:
            require(type(stream) is Stream and stream.phase not in ("held", "pending", "retired"))
            _addresses(conn, address)
            action, expected, local = next_step(stream.phase, stream.seq)
            require(re.fullmatch("[a-z]{3,12}", action))
            conn.settimeout(4)
            with ctx.wrap_socket(conn, server_side=True) as sock:
                require(sock.server_side and sock.version() == "TLSv1.3" and not sock.session_reused)
                _addresses(sock, address)
                token, raw = _request(sock, action)
                encoded = stream.receive(sock, token, "/v1/pilot/" + action, raw,
                                         action=action, expected=expected, local=local)
                sock.settimeout(4)
                sock.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n"
                             b"Content-Length: " + str(len(encoded)).encode("ascii") + b"\r\n\r\n" + encoded)
            return
        except BaseException:
            if stream.phase != "retired":
                stream.phase = "held"
    raise RuntimeError("Private exchange held. Reconcile before continuing.")
