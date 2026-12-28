"""Workstation component of #2847. No credential discovery, file output or login.

The attended owner supplies the original Google inputs in memory. Only write to
the private pipe of the owner's already verified, non-PTY gateway launcher.
The owner retains the separate ceremony input. This module never accepts it.
"""
import hashlib
import hmac
import json
import os
import re
import stat
import subprocess
from pathlib import Path
import time

import workspace_pilot as pilot

PROJECT = "arcforge-openbao-identity"
ACCOUNT = "openbao-directory-reader@" + PROJECT + ".iam.gserviceaccount.com"
CALLBACK = "http://localhost:8250/oidc/callback"


def require(test):
    if not test:
        raise ValueError("Private order rejected. Reconcile #2847.")


def raw(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(b"arcforge/2847/workspace/v1\n" + raw(value)).hexdigest()


def install(*, web, account, approved_client, approved_key, subject, reader, group, group_id,
            source, cluster, node, review, start, end):
    pilot.plan(approved_client, subject, reader, group)
    require(reader.partition("@")[0] == "openbao-reader")
    require(group.partition("@")[0] == "openbao-pilot")
    require(web["project_id"] == account["project_id"] == PROJECT)
    require(web["client_id"] == approved_client and web["redirect_uris"] == [CALLBACK])
    require(re.fullmatch(r"[0-9]+-[a-z0-9]+\.apps\.googleusercontent\.com", approved_client))
    require(re.fullmatch(r"[0-9]{10,32}", subject) and re.fullmatch("[a-zA-Z0-9_-]{8,64}", group_id))
    require(account["type"] == "service_account" and account["client_email"] == ACCOUNT)
    require(account["private_key_id"] == approved_key and re.fullmatch("[0-9a-f]{40}", approved_key))
    require(account["token_uri"] == "https://oauth2.googleapis.com/token")
    require(account["private_key"] and web["client_secret"])
    require(type(node) is int and 1 <= node <= 5 and re.fullmatch("[0-9a-f]{40}", source))
    require(re.fullmatch("[0-9a-f]{64}", review) and cluster)
    require(type(start) is type(end) is int and start <= time.time() < end <= start + 300)
    inputs = dict(client=approved_client, subject=subject, reader=reader, group=group,
                  account_email=ACCOUNT, account=account, secret=web["client_secret"])
    pins = ["oidc-workspace", approved_client, subject, reader, group, ACCOUNT, approved_key]
    order = dict(issue=2847, action="install", source=source, start=start, end=end,
                 cluster=digest(cluster), node=node, group_record=digest([group_id, group]),
                 review=review, pins=digest(pins), package=digest(inputs))
    return Packet(order, inputs)


class Packet:
    def __init__(self, order, inputs):
        self.approval = digest(order)
        self.source = order["source"]
        self.deadline = order["end"]
        self._body = bytearray(raw(dict(order=order, inputs=inputs)))
        require(len(self._body) <= 32768)
        self._body.append(10)
        self._seal = hashlib.sha256(self._body).digest()

    def close(self):
        self._body[:] = bytes(len(self._body))
        self._body.clear()

    def deliver(self, pipe, *, approved, release):
        try:
            require(self._body and time.time() < self.deadline and release == self.source)
            require(hmac.compare_digest(approved, self.approval))
            require(hmac.compare_digest(hashlib.sha256(self._body).digest(), self._seal))
            obj = json.loads(self._body)
            require(digest(obj["order"]) == approved and obj["order"]["source"] == release)
            require(obj["order"]["start"] <= time.time() < obj["order"]["end"])
            require(stat.S_ISFIFO(os.fstat(pipe.fileno()).st_mode) and not pipe.isatty())
            require(pipe.write(self._body) == len(self._body))
            pipe.flush()
        finally:
            self.close()


def operation(packet, action, approved, release):
    """Match a sealed order to the independently approved action before SSH."""
    require(action in ("install", "withdraw"))
    require(re.fullmatch("[0-9a-f]{40}", release) and packet.source == release)
    require(re.fullmatch("[0-9a-f]{64}", approved) and packet.approval == approved)
    require(packet._body and time.time() < packet.deadline)
    require(hmac.compare_digest(hashlib.sha256(packet._body).digest(), packet._seal))
    envelope = json.loads(packet._body)
    order = envelope["order"]
    require(digest(order) == approved and order["source"] == release)
    require(order["issue"] == 2847 and order["action"] == action)
    require(order["start"] <= time.time() < order["end"] <= order["start"] + 300)
    if action == "withdraw":
        require(envelope["inputs"] is None)
        require(set(order) == {"issue", "action", "source", "start", "end", "node",
                               "cluster", "group_record", "review", "installation", "identity"})
        require(all(re.fullmatch("[a-f0-9]{64}", order[k]) for k in ("installation", "identity")))
        return "workspace-withdraw", "#2847 Withdraw Workspace"
    require(type(envelope["inputs"]) is dict and digest(envelope["inputs"]) == order["package"])
    return "workspace-install", "#2847 Install Workspace login"


def send_once(packet, *, approved, release, owner_continuation, action="install"):
    """Attended Windows process only. No default provider and no retries.

    The original owner must already have verified the independent approval.
    The continuation writes its own existing ceremony frame directly to the
    same private pipe. Never put it in the order, command or return value.
    """
    try:
        require(os.name == "nt" and callable(owner_continuation))
        step, purpose = operation(packet, action, approved, release)
        launcher = Path.home() / ".ssh" / "gateway-ssh.ps1"
        shell = Path("C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe")
        require(launcher.is_file() and shell.is_file())
        command = ["sudo", "-n", "/usr/local/sbin/platform-openbao",
                   step, release, approved]
        with subprocess.Popen([str(shell), "-NoProfile", "-File", str(launcher),
                               "-Purpose", purpose,
                               "-Data", "Private OpenBao setup",
                               "-Profile", "gateway-samuel", "-NoTty",
                               "-RemoteCommand", " ".join(command)],
                              stdin=subprocess.PIPE, close_fds=True) as session:
            try:
                with session.stdin as pipe:
                    packet.deliver(pipe, approved=approved, release=release)
                    owner_continuation(pipe)
                require(session.wait(timeout=360) == 0)
            except BaseException:
                session.kill()
                raise
    finally:
        packet.close()
