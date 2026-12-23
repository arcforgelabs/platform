"""One approved setup. No CLI, persistent token, shared window or default route."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time
import subprocess
import tempfile
import stat

from stage_ledger import require
import stage_provider as provider

PATH = "kv-admin/data/cloudflare/master"
INSTALLATION = None


def _mint(local):
    mint = local.mint
    require(sha256(Path(mint.__file__).read_bytes()).hexdigest() == provider.MINT_SHA256
            and mint.MASTER_PATH == PATH and mint.ACCOUNT_ID == provider.ACCOUNT
            and mint.TOOLS_BAO == "/opt/platform-tools/bin/bao"
            and os.access(mint.TOOLS_BAO, os.X_OK)
            and not {"GATEWAY_CERT", "GATEWAY_KEY"}.intersection(os.environ)
            and not any(k.startswith(("BAO_", "VAULT_")) or k == "SSLKEYLOGFILE" for k in os.environ))
    return mint


def _once(mint, args, token):
    # Same installed CLI and token delivery as mint-token. No inherited
    # home/configuration, retries, redirects or diagnostic forwarding.
    env = dict(PATH="/usr/bin:/bin", HOME="/nonexistent", BAO_ADDR=os.environ["BAO_ADDR"],
               BAO_TOKEN=token, BAO_MAX_RETRIES="0", VAULT_MAX_RETRIES="0",
               BAO_DISABLE_REDIRECTS="true", VAULT_DISABLE_REDIRECTS="true")
    return subprocess.run([mint.TOOLS_BAO, *args], env=env, timeout=6,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=False)


def _json(mint, args, token):
    reply = _once(mint, [args[0], "-format=json", *args[1:]], token)
    require(reply.returncode == 0)
    return json.loads(reply.stdout)


def _drop(mint, token):
    return not token or _once(mint, ["token", "revoke", "-self"], token).returncode == 0


def _approve(mint, staff, accessor):
    require(type(accessor) is str and re.fullmatch("[A-Za-z0-9._-]{8,512}", accessor))
    data = _json(mint, ["write", "sys/control-group/request", "accessor="+accessor], staff)["data"]
    require(data["request_path"] == PATH and data["approved"] is False)
    result = _once(mint, ["write", "sys/control-group/authorize", "accessor="+accessor], staff)
    require(result.returncode == 0)


def _wrapped(mint, local):
    # The existing restricted client owns its private device-link pickup.
    # Complete the human step before starting the short provider deadline.
    staff = gateway = wrap = None
    accepted = False
    try:
        try:
            staff = mint.job_staff_login(PATH)
            require(staff and local.current() is True)
            gateway = mint.gateway_login()
            require(gateway and local.claim_read() is True)
            result = _json(mint, ["read", PATH], gateway)
            info = result["wrap_info"]
            wrap = info["token"]
            require(wrap and info["accessor"] and not result.get("data"))
            _approve(mint, staff, info["accessor"])
            require(local.current() is True)
        finally:
            try:
                require(_drop(mint, gateway))
            finally:
                require(_drop(mint, staff))
        accepted = True
        return wrap
    finally:
        if wrap and not accepted:
            require(_drop(mint, wrap))


def approve():
    """Private attended helper. The sole destination is the prebound broker."""
    try:
        local = INSTALLATION
        require(local is not None and os.getresuid() == (0, 0, 0)
                and local.admitted() is True and local.claim_login() is True)
        mint = _mint(local)
        wrap = _wrapped(mint, local)
        consumed = complete = False
        try:
            # start verifies the exact unit, signed attempt, process identities
            # and armed deadline. Never start again after an uncertain reply.
            with local.start_once() as channel:
                require(local.current() is True and channel.ready() is True)
                consumed = channel.consume_once(wrap) is True
                require(consumed and local.current() is True)
                complete = channel.accept_once() is True
            require(complete and consumed)
        finally:
            revoked = _drop(mint, wrap)
            require(consumed or revoked)
        return True
    except BaseException:
        pass
    return False


def _client(mint, connection, pins):
    """Only the confined broker unwraps. No error text crosses this boundary."""
    pin = pins.window.check(pins.attempt)
    require(time.monotonic_ns() < pins.deadline_ns and connection.current(pin) is True)
    wrapped = connection.receive_once(pin)
    require(type(wrapped) is str and wrapped and pins.window.check(pins.attempt) == pin)
    # The broker has no gateway certificate or Staff login. Use the installed
    # voter selection and CLI with one wrapper. No retry loop on uncertainty.
    os.environ["BAO_ADDR"] = mint.openbao_addr()
    require(connection.current(pin) is True and time.monotonic_ns() < pins.deadline_ns)
    reply = _once(mint, ["unwrap", "-format=json"], wrapped)
    require(reply.returncode == 0)
    body = json.loads(reply.stdout)
    value = body["data"]["data"]["token"]
    require(type(value) is str and re.fullmatch("[A-Za-z0-9_-]{20,200}", value)
            and time.monotonic_ns() < pins.deadline_ns and pins.window.check(pins.attempt) == pin)
    require(connection.current(pin) is True)
    return mint.Api(value)


@contextmanager
def account(pins):
    """Only for an installed dedicated service. Never yield a raw token."""
    from stage_launch import accounts
    local = INSTALLATION
    provider._quiet()
    uid, gid = accounts()["broker"]
    require(local is not None and pins.broker.pid == os.getpid() and os.getresuid() == (uid,)*3
            and os.getresgid() == (gid,)*3 and not os.getgroups()
            and local.isolated(pins) is True and local.volatile_scratch() is True)
    pins.broker.alive()
    mint = _mint(local)
    scratch = Path("/run/writerstage-broker")
    info = scratch.lstat()
    require(scratch.resolve(strict=True) == scratch and stat.S_ISDIR(info.st_mode)
            and info.st_uid == uid and stat.S_IMODE(info.st_mode) == 0o700
            and not os.listdir(scratch) and local.cleanup_armed(pins, scratch) is True)
    tempfile.tempdir = str(scratch)
    require(mint.Api._tmp_root() == str(scratch))
    with local.staff_channel(pins) as conn:
        api = _client(mint, conn, pins)
        try:
            require(local.private_config(api.config) is True and local.isolated(pins) is True)
            provider._verified(api, provider._id(provider.PRINCIPAL))
            require(local.isolated(pins) is True and conn.current(pins.window.check(pins.attempt)) is True)
            require(conn.acknowledge(pins.window.check(pins.attempt)) is True)
            yield api
        finally:
            api.close()
            require(not os.path.lexists(api.dir))
