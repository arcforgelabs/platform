"""Read-only release evidence for one protected, single-threaded Ubuntu job.

No environment, credential store, CLI, proxies, redirects, logging or retries.
The installation supplies the ephemeral token and keeps the reader in process.
"""
from contextlib import contextmanager
from http.client import HTTPSConnection
import json
import math
import re
import signal
import ssl


_ROOT = "/repos/arcforgelabs/platform/"
_LIMIT = 2 * 1024 * 1024
_SECONDS = 10
_PATH = re.compile(
    r"branches/main|commits/main|pulls/[1-9][0-9]{0,19}(?:/files)?"
    r"|actions/runs/[1-9][0-9]{0,19}|actions/workflows/runner-canary-write\.yml"
    r"|environments/runner-canary-writer-production(?:/deployment-branch-policies\?per_page=100)?"
    r"|contents/scripts/runner-canary/pilot-release\.json\?ref=[0-9a-f]{40}"
)


class Refused(RuntimeError):
    """No usable evidence. Never include a path, credential or reply."""


def _deny(*_):
    raise Refused("GitHub release evidence unavailable")


@contextmanager
def _deadline():
    # Socket timeouts alone do not bound DNS or a peer trickling bytes.
    if signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0):
        _deny()
    previous = signal.signal(signal.SIGALRM, _deny)
    try:
        signal.setitimer(signal.ITIMER_REAL, _SECONDS)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        _deny()
    return row


def _number(text):
    value = float(text)
    if not math.isfinite(value):
        _deny()
    return value


def _read(token, path):
    # Use the runner's system roots. Never enable TLS key logging from the environment.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile="/etc/ssl/certs/ca-certificates.crt")
    connection = HTTPSConnection("api.github.com", port=443, timeout=_SECONDS, context=context)
    try:
        connection.set_debuglevel(0)
        connection.request("GET", _ROOT + path, headers={
            "Authorization": "Bearer " + token,
            "User-Agent": "arcforge-writer-evidence",
            "Accept": "application/vnd.github+json",
            "Accept-Encoding": "identity",
            "Cache-Control": "no-cache",
        })
        with connection.getresponse() as response:
            if (response.status != 200 or response.headers.get_content_type() not in
                    ("application/json", "application/vnd.github+json")
                    or response.getheader("Content-Encoding", "identity").lower() != "identity"):
                _deny()
            size = response.getheader("Content-Length")
            if size is not None and (not re.fullmatch("[0-9]{1,7}", size) or int(size) > _LIMIT):
                _deny()
            data = response.read(_LIMIT + 1)
            if len(data) > _LIMIT or (size is not None and len(data) != int(size)):
                _deny()
            result = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                                parse_constant=_deny, parse_float=_number)
            # The issuer also uses this decoder. The job's path allowlist
            # intentionally excludes pending deployments.
            if type(result) is not (list if path.endswith(("/files", "/pending_deployments")) else dict):
                _deny()
            return result
    finally:
        connection.close()


def reader(token):
    """Return GET(repository_relative_path) for exactly the release read set."""
    if type(token) is not str or not re.fullmatch(r"[A-Za-z0-9._~+/-]{1,4096}={0,2}", token):
        _deny()

    def get(path):
        if type(path) is not str or not _PATH.fullmatch(path):
            _deny()
        try:
            with _deadline():
                return _read(token, path)
        except Exception:
            # Drop the original exception context, including any echoed headers.
            pass
        _deny()

    return get
