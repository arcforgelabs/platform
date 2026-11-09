#!/usr/bin/python3 -I
"""Fixed disposable connector proof; invoked only by platform-team-gateway.

No production tunnel, DNS, Access, R2, host provisioning or parent credential.
A durable journal blocks repeat effects after an interrupted/uncertain run.
"""
import base64
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import tempfile
import time
import uuid

ACCOUNT = "fdc03af65091401927c0557d895df743"
NAME = "platform-848-connector-proof"
CREDENTIAL = Path("/etc/arcforge/secrets/platform/apply/work-gateway.env")
WORK = Path("/var/lib/platform-customer-gateway/tunnel-proof")
CLOUDFLARED = "/usr/bin/cloudflared"
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class Refused(Exception):
    pass


def credential():
    # Do not source a shell file or expose unrelated provider credentials.
    try:
        fd = os.open(CREDENTIAL, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        raise Refused("scoped apply credential unavailable; resolve through its existing custody owner") from None
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o600:
            raise Refused("apply credential must be root-owned 0600")
        values = [line.rstrip("\n").split("=", 1)[1] for line in stream
                  if line.startswith("CLOUDFLARE_API_TOKEN=")]
    if len(values) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{20,256}", values[0]):
        raise Refused("scoped apply credential unavailable; no mint or fallback")
    return values[0]


class API:
    def __init__(self, token):
        self.token = token

    def request(self, method, suffix="", body=None, missing=False):
        connection = http.client.HTTPSConnection("api.cloudflare.com", timeout=30)
        try:
            connection.request(method, "/client/v4/accounts/" + ACCOUNT + "/cfd_tunnel" + suffix,
                               body=json.dumps(body) if body is not None else None,
                               headers={"Authorization": "Bearer " + self.token,
                                        "Content-Type": "application/json"})
            response = connection.getresponse()
            raw = response.read(1024 * 1024)
            if missing and response.status == 404:
                return None
            data = json.loads(raw)
            if not 200 <= response.status < 300 or data.get("success") is not True:
                raise Refused("Cloudflare request refused; inspect private journal before retry")
            return data["result"]
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            raise Refused("Cloudflare outcome unknown; reconcile journal, never resubmit blindly") from None
        finally:
            connection.close()


def save(path, data):
    temp = path.with_suffix(".tmp")
    with open(temp, "w") as stream:
        json.dump(data, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def event(line, output_shape=None):
    """Only allowlisted observations survive; raw cloudflared logs never persist."""
    try:
        row = json.loads(line)
    except (ValueError, UnicodeDecodeError):
        if output_shape is not None:
            output_shape["saw_unparseable_line"] = True
        return None
    if not isinstance(row, dict):
        return None
    if output_shape is not None:
        output_shape["saw_json_object"] = True
        if row.get("message") == "Register tunnel error from server side":
            output_shape["saw_server_registration_error"] = True
    if row.get("message") == "Registered tunnel connection" and UUID.fullmatch(str(row.get("connection", ""))):
        return "registered"
    if row.get("message") == "Register tunnel error from server side" and str(row.get("error", "")).lower() in (
            "unauthorized", "unauthorized: failed to verify tunnel token"):
        return "denied"
    return None


class Connector:
    def __init__(self, directory, label, token):
        self.path = directory / (label + ".token")
        self.path.write_text(token)
        self.process = subprocess.Popen([
            CLOUDFLARED, "--no-autoupdate", "tunnel", "--config", str(directory / "config.yml"),
            "--output", "json", "--metrics", "127.0.0.1:0", "--ha-connections", "1",
            "--protocol", "http2", "run", "--token-file", str(self.path)],
            env={"PATH": "/usr/bin:/bin", "HOME": str(directory), "LANG": "C"},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        os.set_blocking(self.process.stdout.fileno(), False)
        self.buffer = b""

    def observe(self, seconds=45):
        self.diagnostics = None
        output_shape = {"saw_json_object": False, "saw_unparseable_line": False,
                        "saw_server_registration_error": False, "has_unterminated_tail": False}
        def inconclusive(reason):
            # Poll before teardown: null means exit not observed, never success.
            output_shape["has_unterminated_tail"] = bool(self.buffer) and not self.buffer.endswith(b"\n")
            self.diagnostics = {"reason": reason, "child_returncode_before_close": self.process.poll(),
                                "output_shape": output_shape}
            return "inconclusive"
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            for key, _ in self.selector.select(min(1, max(0, deadline - time.monotonic()))):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    return inconclusive("eof")
                self.buffer += chunk
                if len(self.buffer) > 1024 * 1024:
                    return inconclusive("buffer-limit")
                while b"\n" in self.buffer:
                    line, self.buffer = self.buffer.split(b"\n", 1)
                    observed = event(line, output_shape)
                    if observed:
                        return observed
        return inconclusive("deadline")

    def close(self):
        try:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=10)
        finally:
            self.selector.close()
            self.process.stdout.close()
            self.path.unlink(missing_ok=True)


def token(account, secret, tunnel):
    return base64.b64encode(json.dumps({"a": account, "s": secret, "t": tunnel}).encode()).decode()


def verify_target(row, tunnel=None):
    if not isinstance(row, dict) or row.get("name") != NAME or row.get("account_tag") != ACCOUNT or row.get("config_src") != "cloudflare" or row.get("deleted_at"):
        raise Refused("disposable target identity mismatch; no mutation")
    value = row.get("id", "")
    if not isinstance(value, str) or not UUID.fullmatch(value) or tunnel is not None and value != tunnel:
        raise Refused("disposable tunnel UUID mismatch; no mutation")
    return value


def run(mode):
    if mode not in ("run", "cleanup") or os.geteuid() != 0:
        raise Refused("fixed root-only proof mode required")
    os.umask(0o077)
    WORK.mkdir(mode=0o700, parents=True, exist_ok=True)
    journal = WORK / "receipt.json"
    if mode == "run":
        try:
            version = subprocess.run([CLOUDFLARED, "--version"], capture_output=True, text=True, timeout=10,
                                     env={"PATH": "/usr/bin:/bin", "LANG": "C"})
        except (OSError, subprocess.SubprocessError):
            raise Refused("cloudflared prerequisite unavailable; use its maintained package owner") from None
        if version.returncode or not version.stdout.startswith("cloudflared version 2026.8.2 "):
            raise Refused("reviewed cloudflared 2026.8.2 required; install through its maintained owner")
    api = API(credential())
    if mode == "cleanup":
        state = json.loads(journal.read_text())
        tunnel = state.get("tunnel_id")
        if not isinstance(tunnel, str) or not UUID.fullmatch(tunnel):
            raise Refused("creation outcome unknown: reconcile fixed name with operator; no automatic adoption")
        row = api.request("GET", "/" + tunnel, missing=True)
        if row is not None and not row.get("deleted_at"):
            verify_target(row, tunnel)
            api.request("DELETE", "/" + tunnel)
        state["cleanup"] = "confirmed"
        save(journal, state)
        return state
    if journal.exists():
        raise Refused("proof journal exists; inspect receipt and reconcile, never repeat automatically")
    # Exact-name clash never permits adoption/deletion of someone else's tunnel.
    rows = api.request("GET", "?name=" + NAME + "&is_deleted=false")
    if not isinstance(rows, list) or rows:
        raise Refused("disposable name already exists or lookup ambiguous; no mutation")
    state = {"account": ACCOUNT, "name": NAME, "creation": "requested", "cleanup": "pending", "observations": {}}
    save(journal, state)  # persisted BEFORE POST: a lost response blocks a new run
    tunnel = None
    connectors = []
    try:
        secret = base64.b64encode(os.urandom(32)).decode()
        row = api.request("POST", body={"name": NAME, "config_src": "cloudflare", "tunnel_secret": secret})
        tunnel = verify_target(row)
        state.update(tunnel_id=tunnel, creation="confirmed")
        save(journal, state)
        with tempfile.TemporaryDirectory(prefix="platform-tunnel-proof-", dir="/run") as temp:
            directory = Path(temp)
            (directory / "config.yml").write_text("ingress:\n  - service: http_status:404\n")
            def start(label, value):
                connector = Connector(directory, label, value)
                connectors.append(connector)
                return connector
            def observe(label, connector):
                result = connector.observe()
                state["observations"][label] = result
                if result == "inconclusive":
                    state.setdefault("diagnostics", {})[label] = connector.diagnostics
                save(journal, state)
                return result
            def attempt(label, value, expected):
                connector = start(label, value)
                try:
                    result = observe(label, connector)
                    if result != expected:
                        raise Refused("connector proof failed or inconclusive; sanitized receipt retained")
                finally:
                    connector.close()
                    connectors.remove(connector)
            valid = token(ACCOUNT, secret, tunnel)
            existing = start("intended", valid)
            result = observe("intended", existing)
            if result != "registered":
                raise Refused("intended registration unproved")
            attempt("wrong-account", token("0" * 32, secret, tunnel), "denied")
            attempt("wrong-tunnel", token(ACCOUNT, secret, str(uuid.uuid4())), "denied")
            verify_target(api.request("GET", "/" + tunnel), tunnel)
            # Rotation is ONLY this run's disposable UUID. Not provider-key revocation.
            replacement = base64.b64encode(os.urandom(32)).decode()
            state["rotation"] = "requested"
            save(journal, state)
            api.request("PATCH", "/" + tunnel, {"tunnel_secret": replacement})
            state["rotation"] = "confirmed"
            # Process survival is not a connection or traffic claim.
            state["observations"]["existing-process-after-rotation"] = "running" if existing.process.poll() is None else "exited"
            save(journal, state)
            attempt("rotated-old-new-process", valid, "denied")
            attempt("rotated-new-positive-control", token(ACCOUNT, replacement, tunnel), "registered")
            state["proof"] = "passed"
    finally:
        # Close every child even if one teardown fails; parent timeout remains a backstop.
        close_failed = False
        for connector in connectors:
            try:
                connector.close()
            except (OSError, subprocess.SubprocessError):
                close_failed = True
        if tunnel is not None:
            # Never clean an uncertain UUID or any pre-existing resource.
            verify_target(api.request("GET", "/" + tunnel), tunnel)
            api.request("DELETE", "/" + tunnel)
            state["cleanup"] = "confirmed"
            save(journal, state)
        if close_failed:
            raise Refused("connector teardown unconfirmed; reconcile before retry")
    return state


def main(argv):
    if len(argv) != 1 or argv[0] not in ("run", "cleanup"):
        raise SystemExit("expected run|cleanup")
    def interrupted(_signum, _frame):
        raise Refused("interrupted; reconcile receipt before another effect")
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        receipt = run(argv[0])
    except Refused as reason:
        # Only locally authored constant messages, never raw transport diagnostics.
        print("team tunnel proof refused: " + str(reason))
        return 1
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        print("team tunnel proof incomplete: local state/process unavailable; check prerequisites and any private receipt; reconcile before retry")
        return 1
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
