"""Single Windows registry handoff before the normal dispatch listener exists."""
from dataclasses import dataclass
from contextlib import ExitStack
import fcntl
from hashlib import sha256
from hmac import compare_digest
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import struct
from threading import Lock
import time

from cryptography.x509 import load_der_x509_certificate
from cryptography.hazmat.primitives.serialization import Encoding

import dispatch_windows as windows
from dispatch_transport import require
from fence_socket import account
import host_registry


PROTOCOL = "writer-registry-2059/1"
INSTALLATION = None
_ONCE = Lock()


@dataclass(frozen=True)
class Endpoint:
    address: str
    device_sha256: str
    fingerprint: str
    directory: Path
    client_ca_sha256: str


def _directory(stack, path):
    require(isinstance(path, Path) and path.is_absolute() and ".." not in path.parts
            and path.anchor == "/" and len(path.parts) > 1)
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    fd = os.open("/", flags)
    stack.callback(os.close, fd)
    for name in path.parts[1:]:
        fd = os.open(name, flags, dir_fd=fd)
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        require(info.st_uid == 0 and not info.st_mode & 0o022)
    return fd


def _material(stack, directory, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                 dir_fd=directory)
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 65536)
    if name == "server.key":
        mode = stat.S_IMODE(info.st_mode)
        require((info.st_uid == os.geteuid() and mode in (0o400, 0o600))
                or (info.st_uid == 0 and info.st_gid == os.getegid() and mode == 0o440
                    and "system.posix_acl_access" not in os.listxattr(fd)))
        return fd
    require(info.st_uid == 0 and not info.st_mode & 0o022)
    raw = os.read(fd, 65537)
    require(len(raw) == info.st_size)
    return raw


def _no_password():
    raise PermissionError("Encrypted key prompt refused")


def _context(job, pins):
    # Never load a mutable path after validating the leaf. Only the sealed
    # copy goes to OpenSSL, which also checks that the private key matches.
    with ExitStack() as stack:
        directory = _directory(stack, job.directory)
        leaf = _material(stack, directory, "server.pem")
        der = ssl.PEM_cert_to_DER_cert(leaf.decode("ascii"))
        require(ssl.DER_cert_to_PEM_cert(der).encode("ascii") == leaf
                and compare_digest(sha256(der).hexdigest(), pins.server_certificate_sha256)
                and load_der_x509_certificate(der).public_bytes(Encoding.DER) == der)
        trust = _material(stack, directory, "client-ca.pem")
        require(compare_digest(sha256(trust).hexdigest(), job.client_ca_sha256))
        cert = os.memfd_create("registration-leaf", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        stack.callback(os.close, cert)
        require(os.write(cert, leaf) == len(leaf))
        seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
        fcntl.fcntl(cert, fcntl.F_ADD_SEALS, seals)
        require(fcntl.fcntl(cert, fcntl.F_GET_SEALS) == seals)
        key = _material(stack, directory, "server.key")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
        context.num_tickets = 0
        context.verify_mode = ssl.CERT_REQUIRED
        context.load_verify_locations(cadata=trust.decode("ascii"))
        context.load_cert_chain(f"/proc/self/fd/{cert}", f"/proc/self/fd/{key}", password=_no_password)
        context.set_alpn_protocols([PROTOCOL])
        require(not context.keylog_filename and context.sni_callback is None)
        return context


def _peer(conn, job, until):
    require(time.monotonic() < until and job is INSTALLATION)
    windows._local(conn, job.address)
    endpoint = conn.getpeername()
    require(endpoint[0] == windows._WINDOWS and 0 < endpoint[1] <= 65535)
    cutoff = min(until, time.monotonic()+1)
    node, tags = windows.transport._node(endpoint, cutoff)
    require(re.fullmatch("[A-Za-z0-9_-]{1,128}", node) and tags == windows._TAGS
            and compare_digest(sha256(node.encode("ascii")).hexdigest(), job.device_sha256)
            and conn.getpeername() == endpoint and time.monotonic() < cutoff)


def _read(conn, size, until):
    data = bytearray()
    while len(data) < size:
        left = until-time.monotonic()
        require(left > 0)
        conn.settimeout(left)
        chunk = conn.recv(size-len(data))
        require(chunk)
        data.extend(chunk)
    return bytes(data)


def _frame(conn, job, until, context):
    require(conn.context is context and conn.server_side and not conn.suppress_ragged_eofs
            and not conn.session_reused and conn.version() == "TLSv1.3"
            and conn.context.verify_mode == ssl.CERT_REQUIRED
            and conn.selected_alpn_protocol() == PROTOCOL)
    cert = conn.getpeercert(binary_form=True)
    require(cert and compare_digest(sha256(cert).hexdigest(), job.fingerprint))
    size, = struct.unpack("!I", _read(conn, 4, until))
    require(0 < size <= 16384)
    body = _read(conn, size, until)
    signature = _read(conn, 64, until)
    conn.settimeout(until-time.monotonic())
    require(conn.recv(1) == b"" and time.monotonic() < until)
    return body, signature


def serve():
    job = INSTALLATION
    require(type(job) is Endpoint and windows.INSTALLATION is None
            and os.getuid() == os.geteuid() == account("writer-dispatch")
            and windows._private(job.address) and job.address != windows._WINDOWS
            and all(re.fullmatch("[a-f0-9]{64}", h) and h != "0"*64
                    for h in (job.fingerprint, job.device_sha256, job.client_ca_sha256))
            and _ONCE.acquire(blocking=False))
    pins = host_registry.validate()
    require(job.device_sha256 == pins.device_sha256 and job.fingerprint == pins.client_certificate_sha256)
    context = _context(job, pins)
    with host_registry.reserve() as attempt:
        require(job is INSTALLATION and attempt.pins is pins and windows.INSTALLATION is None)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, windows._INTERFACE)
            listener.bind((job.address, windows._PORT))
            windows._local(listener, job.address)
            listener.listen(1)
            listener.settimeout(60)
            sock, _ = listener.accept()
        with sock:
            until = time.monotonic()+8
            _peer(sock, job, until)
            sock.settimeout(until-time.monotonic())
            with context.wrap_socket(sock, server_side=True, suppress_ragged_eofs=False) as conn:
                _peer(conn, job, until)
                body, signature = _frame(conn, job, until, context)
                _peer(conn, job, until)
                require(host_registry.validate() is pins and windows.INSTALLATION is None)
                receipt = attempt.install_once(body, signature)
                require(receipt == sha256(body).hexdigest() and time.monotonic() < until)
                conn.settimeout(until-time.monotonic())
                conn.unwrap().close()
                require(time.monotonic() < until and job is INSTALLATION
                        and windows.INSTALLATION is None and host_registry.validate() is pins
                        and time.monotonic() < until)
        require(time.monotonic() < until and job is INSTALLATION and windows.INSTALLATION is None)
    committed = host_registry.load()
    require(host_registry.validate() is pins and host_registry.INSTALLATION is attempt.local
            and host_registry._canonical(committed) == body and sha256(body).hexdigest() == receipt)
    return receipt
