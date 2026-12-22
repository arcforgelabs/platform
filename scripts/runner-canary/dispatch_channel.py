"""Two signed reads over one private TLS connection. No listener or live pins.

After service pinning, one connection-specific GitHub identity proof
precedes two challenges. Never forward the GitHub API or OIDC request token.
"""
from dataclasses import asdict, dataclass
from http.client import HTTPSConnection
from hashlib import sha256
from ipaddress import IPv4Address, IPv4Network
import json
from queue import Queue, Empty
import re
import secrets
import shutil
import socket
import ssl
import subprocess
from threading import BoundedSemaphore, Thread
import time

from install_service import require
from supervised_install import digest

HOST = "prod-writer-restore.tail652898.ts.net"
PORT = 9444
PROTOCOL = "writer-proof-2059/2"
ISSUER = "https://token.actions.githubusercontent.com"
JWKS = ISSUER + "/.well-known/jwks"
NET = IPv4Network("100.64.0.0/10")


@dataclass(frozen=True)
class Pins:
    address: str
    certificate: str
    dispatch: bytes
    owner: bytes
    delegation: str


# A reviewed installation change must bind all five values together.
INSTALLATION = None


def _private(address):
    return type(address) is str and IPv4Address(address) in NET


def _addresses(sock, host, server):
    local, remote = sock.getsockname(), sock.getpeername()
    service, client = (local, remote) if server else (remote, local)
    require(sock.family == socket.AF_INET and sock.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
            and _private(host) and service == (host, PORT)
            and _private(client[0]) and client[0] != host and 0 < client[1] <= 65535)
    return client


def _timeout(sock, end):
    remaining = end - time.monotonic()
    require(remaining > 0)
    sock.settimeout(remaining)


def _get(sock, end, size):
    result = bytearray()
    while len(result) < size:
        _timeout(sock, end)
        part = sock.recv(size - len(result))
        require(part)
        result.extend(part)
    return bytes(result)


def _tls(sock, server):
    require(sock.server_side is server and sock.version() == "TLSv1.3"
            and sock.selected_alpn_protocol() == PROTOCOL and not sock.session_reused)


def _context():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    ctx.set_alpn_protocols([PROTOCOL])
    return ctx


def _request(sock, end, nonce):
    require(re.fullmatch("[a-f0-9]{64}", nonce))
    _timeout(sock, end)
    sock.sendall(bytes.fromhex(nonce))
    length = int.from_bytes(_get(sock, end, 2), "big")
    require(0 < length <= 4096)
    raw, signature = _get(sock, end, length), _get(sock, end, 64)
    require(not sock.pending())
    return raw, signature


def _connect(sock, address):
    sock.connect((address, PORT))
    _addresses(sock, address, False)


def _audience(nonce, device, run, job, source, scope):
    require(type(nonce) is bytes and len(nonce) == 32 and re.fullmatch("[A-Za-z0-9_-]{1,128}", device)
            and job in ("release", "writer") and re.fullmatch("[1-9][0-9]{0,19}", run)
            and re.fullmatch("[0-9a-f]{40}", source) and re.fullmatch("[0-9a-f]{64}", scope))
    return "urn:arcforge:writer-proof:2059:v2:" + digest(dict(
        service=HOST, port=PORT, nonce=nonce.hex(), device=device, run=run, phase=job,
        source=source, scope=scope))


def _device():
    from github_evidence import _unique
    binary = shutil.which("tailscale")
    require(binary and binary.startswith("/"))
    result = subprocess.run([binary, "status", "--json"], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2,
                            env={"PATH": "/usr/bin:/bin"}, check=True)
    require(0 < len(result.stdout) <= 1048576)
    state = json.loads(result.stdout, object_pairs_hook=_unique)
    require(state["BackendState"] == "Running" and state["Self"]["Online"] is True)
    return state["Self"]["ID"]


def _metadata(url, authorization=None):
    from urllib.parse import urlsplit
    from github_evidence import _unique
    target = urlsplit(url)
    require(target.scheme == "https" and target.netloc == target.hostname and not target.fragment)
    headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
    if authorization is None:
        require(url == JWKS)
    else:
        require(target.hostname.endswith(".actions.githubusercontent.com")
                and re.fullmatch("[!-~]{1,16384}", authorization))
        headers["Authorization"] = "Bearer " + authorization
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    conn = HTTPSConnection(target.hostname, 443, timeout=3, context=context)
    try:
        conn.set_debuglevel(0)
        conn.request("GET", target.path + ("?" + target.query if target.query else ""), headers=headers)
        with conn.getresponse() as response:
            require(response.status == 200 and response.headers.get_content_type() in
                    ("application/json", "application/jwk-set+json"))
            raw = response.read(131073)
            require(0 < len(raw) <= 131072)
            return json.loads(raw, object_pairs_hook=_unique)
    finally:
        conn.close()


def _issue(audience):
    import os
    from github_plan import oidc_url
    url = oidc_url(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"], audience)
    return _metadata(url, os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"])["value"].encode("ascii")


def _claims(token, audience, enrollment, source, keys):
    import jwt
    from github_evidence import _unique
    import github_writer_dispatch as gh
    require(0 < len(token) <= 16384 and re.fullmatch(rb"[\w-]+\.[\w-]+\.[\w-]+", token))
    header = jwt.get_unverified_header(token)
    require(header["alg"] == "RS256" and header["typ"] == "JWT" and
            not set(header).intersection(("crit", "jku", "jwk", "x5u", "b64"))
            and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", header["kid"]))
    key, = [k for k in keys if k["kid"] == header["kid"]]
    require(key["kty"] == "RSA" and key.get("alg", "RS256") == "RS256" and key["use"] == "sig")
    public = jwt.PyJWK.from_dict(key, algorithm="RS256").key
    require(public.key_size >= 2048)
    claims = jwt.decode(token, public, algorithms=["RS256"], audience=audience, issuer=ISSUER,
                        options={"strict_aud": True, "require": ["nbf", "iat", "exp", "sub", "aud", "iss"]})
    for segment in token.split(b".")[:2]:
        json.loads(jwt.utils.base64url_decode(segment), object_pairs_hook=_unique)
    expected = dict(aud=audience, iss=ISSUER, sub=enrollment.subject, run_id=enrollment.run,
                    run_attempt="1", repository=gh.REPOSITORY, repository_id=str(gh.REPOSITORY_ID),
                    repository_owner_id=str(gh.OWNER_ID), ref="refs/heads/main", sha=source,
                    workflow_ref=f"{gh.REPOSITORY}/{gh.WORKFLOW_PATH}@refs/heads/main",
                    workflow_sha=source, event_name="workflow_dispatch", runner_environment="github-hosted")
    require(all(claims.get(k) == v for k, v in expected.items())
            and all(type(claims[k]) is int for k in ("nbf", "iat", "exp"))
            and claims["nbf"] <= claims["iat"] < claims["exp"] <= claims["iat"] + 600
            and 0 <= time.time() - claims["iat"] <= 30)
    if enrollment.job == "writer":
        require(claims["environment"] == gh.ENVIRONMENT)
    else:
        require("environment" not in claims)
    return claims["exp"]


def installed_reader(env):
    import dispatch_evidence
    from github_evidence import _deadline
    import writer_release
    import github_release

    pinned = INSTALLATION
    require(type(pinned) is Pins and _private(pinned.address)
            and re.fullmatch("[a-f0-9]{64}", pinned.certificate)
            and type(pinned.dispatch) is type(pinned.owner) is bytes
            and len(pinned.dispatch) == len(pinned.owner) == 32 and pinned.dispatch != pinned.owner
            and re.fullmatch("[a-f0-9]{64}", pinned.delegation)
            and pinned.delegation == writer_release.DELEGATION_SHA256)

    def read(run, source):
        try:
            require(INSTALLATION is pinned and pinned.delegation == writer_release.DELEGATION_SHA256)
            phase = env["GITHUB_JOB"]
            actual, revision, terms = github_release.identity(env, phase)
            require((actual, revision) == (run, source))
            scope = digest(dict(source=source, delegation=pinned.delegation, inputs=asdict(terms)))
            with _deadline(), socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
                end = time.monotonic() + 9
                _timeout(raw, end)
                _connect(raw, pinned.address)
                _timeout(raw, end)
                with _context().wrap_socket(raw, server_hostname=HOST) as sock:
                    _tls(sock, False)
                    require(sha256(sock.getpeercert(binary_form=True)).hexdigest() == pinned.certificate)
                    challenge = _get(sock, end, 32)
                    require(not sock.pending())
                    proof = _issue(_audience(challenge, _device(), str(run), phase, source, scope))
                    require(0 < len(proof) <= 16384 and re.fullmatch(rb"[\w-]+\.[\w-]+\.[\w-]+", proof))
                    _timeout(sock, end)
                    sock.sendall(len(proof).to_bytes(2, "big") + proof)
                    del proof
                    lookup = dispatch_evidence.reader(
                        pinned.dispatch, pinned.owner,
                        lambda nonce: _request(sock, end, nonce),
                        lambda scope, nonce: _request(sock, end, nonce))
                    result = lookup(run, source)
                    require(time.monotonic() < end)
                    return result
        except Exception:
            pass
        raise RuntimeError("Private proof unavailable")

    return read


def server_context(cert, key):
    def sni(sock, name, context):
        if name != HOST:
            return ssl.ALERT_DESCRIPTION_UNRECOGNIZED_NAME

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.num_tickets = 0
    ctx.sni_callback = sni
    ctx.set_alpn_protocols([PROTOCOL])
    ctx.load_cert_chain(cert, key)
    return ctx


@dataclass(frozen=True)
class Enrollment:
    device: str
    tags: tuple
    job: str
    subject: str
    run: str
    operation: str
    scope: str
    fence: str

    def validate(self):
        require(self.job in ("release", "writer") and self.operation in ("create", "remove"))
        writer = self.job == "writer"
        expected = "environment:runner-canary-writer-production" if writer else "ref:refs/heads/main"
        tags = ("tag:runner-canary-plan", "tag:writer-proof") if writer else ("tag:writer-proof",)
        require(self.subject == "repo:arcforgelabs@283047083/platform@1409878220:" + expected
                and self.tags == tags and re.fullmatch("[A-Za-z0-9_-]{1,128}", self.device)
                and re.fullmatch("[1-9][0-9]{0,19}", self.run)
                and all(re.fullmatch("[a-f0-9]{64}", s) for s in (self.scope, self.fence)))


# Only an independent read may run here. Never give this worker the socket,
# signing handlers or authority to admit an attempt. A stall blocks new reads.
_OBSERVER = BoundedSemaphore(1)
_LIMIT = 1.5


def _bounded(read, deadline):
    reply = Queue(maxsize=1)

    def check():
        try:
            result = read()
        except Exception:
            result = None
        finally:
            _OBSERVER.release()
        reply.put_nowait(result)

    require(time.monotonic() < deadline and _OBSERVER.acquire(blocking=False))
    try:
        Thread(target=check, daemon=True).start()
    except BaseException:
        _OBSERVER.release()
        raise
    try:
        result = reply.get(timeout=max(0, deadline - time.monotonic()))
    except Empty:
        raise RuntimeError("Proof observation timed out") from None
    require(time.monotonic() < deadline)
    return result


def _observation(observe, endpoint, end):
    nonce = secrets.token_hex(32)
    deadline = min(end, time.monotonic() + _LIMIT)
    result = _bounded(lambda: observe(endpoint, nonce, deadline), deadline)
    # Exactly one independently authenticated active record for the TCP peer.
    require(time.monotonic() < deadline and type(result) is tuple and len(result) == 3
            and result[:2] == (nonce, endpoint) and type(result[2]) is tuple and len(result[2]) == 1)
    enrollment, = result[2]
    require(type(enrollment) is Enrollment)
    enrollment.validate()
    return enrollment


def _authorize(observe, endpoint, enrollment, end):
    require(_observation(observe, endpoint, end) == enrollment)


def _authenticate(sock, end, enrollment, source):
    # One ephemeral challenge per socket. There is no retry, resume or token cache.
    nonce = secrets.token_bytes(32)
    audience = _audience(nonce, enrollment.device, enrollment.run, enrollment.job, source, enrollment.scope)
    _timeout(sock, end)
    sock.sendall(nonce)
    size = int.from_bytes(_get(sock, end, 2), "big")
    require(0 < size <= 16384)
    proof = _get(sock, end, size)
    try:
        import dispatch_jwks
        deadline = min(end, time.monotonic() + 3)
        keys = _bounded(lambda: dispatch_jwks.read(deadline), deadline)
        return _claims(proof, audience, enrollment, source, keys)
    except Exception:
        pass
    raise PermissionError("Job proof refused")


def serve_one(conn, host, context, enrollment, source, observe, dispatch, owner):
    """One connected private socket and two locally pre-bound challenge handlers.

    observe((ip, port), nonce, deadline) must authenticate the device and list
    all active assignments from trusted enrollment and current supervisor data.
    It returns (nonce, endpoint, tuple_of_enrollments). No caller-selected IDs.
    Signing handlers must enforce their own time bounds.
    The owner handler binds the original approved scope locally, never from wire.
    """
    with conn:
        end = time.monotonic() + 9
        require(type(enrollment) is Enrollment)
        enrollment.validate()
        endpoint = _addresses(conn, host, True)
        _authorize(observe, endpoint, enrollment, end)
        _timeout(conn, end)
        with context.wrap_socket(conn, server_side=True) as sock:
            _tls(sock, True)
            expires = _authenticate(sock, end, enrollment, source)
            for index, answer in enumerate((dispatch, owner)):
                nonce = _get(sock, end, 32).hex()
                require(not sock.pending())
                _authorize(observe, endpoint, enrollment, end)
                require(time.time() < expires)
                raw, signature = answer(nonce)
                require(type(raw) is bytes and 0 < len(raw) <= 4096
                        and type(signature) is bytes and len(signature) == 64)
                data = json.loads(raw)["data"]
                if index == 0:
                    require(data["fence"] == enrollment.fence and data["run"] == enrollment.run
                            and data["order"]["source"] == source
                            and digest(data["order"]) == enrollment.scope
                            and data["order"]["inputs"]["operation"] == enrollment.operation)
                else:
                    require(data["scope"] == enrollment.scope)
                _authorize(observe, endpoint, enrollment, end)
                require(time.time() < expires)
                _timeout(sock, end)
                sock.sendall(len(raw).to_bytes(2, "big") + raw + signature)
