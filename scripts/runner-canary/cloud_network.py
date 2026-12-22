"""One private userspace Tailscale node per authenticated Cloud Run signer task."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from cloud_signer import _identity
from install_service import require

TAG = "tag:writer-signers"
CLIENTS = Path("/etc/writer/cloud-network-2059.json")
CLI = "/usr/local/bin/tailscale"
DAEMON = "/usr/local/bin/tailscaled"
ENV = {"LANG": "C.UTF-8", "PATH": "/usr/local/bin:/usr/bin:/bin"}


def client(lane, expected):
    """The reviewed deployment pins the public mapping, never a command-line override."""
    return mapped_client(CLIENTS.read_bytes(), lane, expected)


def mapped_client(raw, lane, expected):
    require(len(raw) <= 2048 and sha256(raw).hexdigest() == expected)
    cfg = json.loads(raw)
    rows = cfg.pop("client")
    require(cfg == dict(project="arcforge-runner-2059", issuer="https://accounts.google.com",
                        scope="auth_keys", tag=TAG))
    require(set(rows) == {"requester", "verifier", "publisher", "cleanup", "inspector"}
            and len(set(rows.values())) == 5 and lane in rows
            and all(re.fullmatch("[A-Za-z0-9]{17}-[A-Za-z0-9]{17}", c) for c in rows.values()))
    return rows[lane]


def _cmd(sock, args, *, timeout=5, output=False):
    result = subprocess.run([CLI, "--socket=" + str(sock), *args], env=ENV, timeout=timeout,
                            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                            stdout=subprocess.PIPE if output else subprocess.DEVNULL)
    require(result.returncode == 0)
    if output:
        require(len(result.stdout) <= 65536)
        return json.loads(result.stdout)


@contextmanager
def connected(lane, pin):
    """Bootstrap network only. Verify signed dispatch before private inputs or work."""
    _identity(lane)
    cid = client(lane, pin)
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        sock = Path(directory) / "tailscaled.sock"
        process = subprocess.Popen([DAEMON, "--state=mem:", "--socket=" + str(sock),
                                    "--tun=userspace-networking",
                                    "--outbound-http-proxy-listen=127.0.0.1:1055"],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, env=ENV)
        attempted = False
        try:
            limit = time.monotonic() + 5
            while not sock.is_socket():
                require(process.poll() is None and time.monotonic() < limit)
                time.sleep(.05)
            attempted = True
            _cmd(sock, ["up", "--timeout=15s", "--hostname=" + os.environ["CLOUD_RUN_EXECUTION"],
                        "--client-id=" + cid + "?ephemeral=true&preauthorized=true",
                        "--audience=api.tailscale.com/" + cid, "--advertise-tags=" + TAG,
                        "--accept-dns=false", "--accept-routes=false", "--shields-up"], timeout=18)
            state = _cmd(sock, ["status", "--json", "--peers=false"], output=True)
            me = state["Self"]
            require(process.poll() is None and state["BackendState"] == "Running"
                    and state["MagicDNSSuffix"] == "tail652898.ts.net" and me["Online"] is True
                    and me["Tags"] == [TAG] and me["HostName"] == os.environ["CLOUD_RUN_EXECUTION"]
                    and re.fullmatch("[a-zA-Z0-9]{10,32}", me["ID"]))
            yield me["ID"]
        finally:
            try:
                if attempted:
                    _cmd(sock, ["logout"])
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                        raise RuntimeError("Reconcile helper termination") from None
