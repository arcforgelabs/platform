"""Two private processes. No CLI, shared Staff session, or installed authority."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time

import stage_staff as staff
import stage_witness as witness
from stage_linode import MINT_SHA256, _exact
from stage_linode_port import Port
from stage_native import canonical, digest, require

PATH = "kv-admin/data/linode/parent"
INSTALLATION = None


class _Window:
    def __init__(self, local):
        self.local = local
        p = self.pins = local.pins
        self.pin = p.window.check(p.attempt)
        self.end, self.limit = p.window.end, p.deadline_ns
        require(type(self.end) is type(self.limit) is int and type(p.window.start) is int
                and 1170 <= self.end - p.window.start <= 1200
                and 0 < self.limit - time.monotonic_ns() <= 1200 * 10**9)
        self.binding = digest(canonical(dict(source=p.attempt.source, bundle=p.attempt.digest,
                                             nonce=p.attempt.nonce)))
        self.account = local.account
        require(re.fullmatch("[0-9a-f]{64}", self.account))
        self.current()

    def remaining(self):
        left = min(self.end * 10**9 - time.time_ns(), self.limit - time.monotonic_ns())
        require(0 < left <= 1200 * 10**9)
        return left / 1e9

    def current(self):
        self.remaining()
        p = self.pins
        require(self.local is INSTALLATION and self.local.pins is p
                and self.local.account == self.account and p.deadline_ns == self.limit
                and p.window.end == self.end and p.window.check(p.attempt) == self.pin
                and self.local.current(self.pin) is True)
        self.remaining()


def _pending(local, reservation):
    require(local is INSTALLATION and local.reservation == reservation
            and local.pending(reservation, PATH) is True)


def _wrapped(local, reservation, mint):
    login = gateway = wrap = None
    ready = False
    try:
        try:
            require(local.claim_login(reservation, PATH) is True)
            _pending(local, reservation)
            login = mint.job_staff_login(PATH)
            _pending(local, reservation)
            require(login)
            gateway = mint.gateway_login()
            require(gateway and local.claim_read(reservation, PATH) is True)
            _pending(local, reservation)
            result = staff._json(mint, ["read", PATH], gateway)
            info = result["wrap_info"]
            wrap = info["token"]
            accessor = info["accessor"]
            require(not result.get("data") and re.fullmatch("[A-Za-z0-9._-]{16,512}", wrap)
                    and re.fullmatch("[A-Za-z0-9._-]{8,512}", accessor))
            _pending(local, reservation)
            data = staff._json(mint, ["write", "sys/control-group/request", "accessor="+accessor], login)["data"]
            require(data["request_path"] == PATH and data["approved"] is False)
            _pending(local, reservation)
            require(staff._once(mint, ["write", "sys/control-group/authorize",
                                      "accessor="+accessor], login).returncode == 0)
        finally:
            try:
                require(staff._drop(mint, gateway))
            finally:
                require(staff._drop(mint, login))
        _pending(local, reservation)
        ready = True
        return wrap
    finally:
        if wrap and not ready:
            require(staff._drop(mint, wrap))


def approve():
    """Attended root pickup. Only the dedicated supervisor receives a wrapper."""
    try:
        local = INSTALLATION
        require(local is not None and os.getresuid() == (0,)*3 and local.admitted(PATH) is True)
        reservation = local.reservation
        require(re.fullmatch("[0-9a-f]{64}", reservation))
        _pending(local, reservation)
        mint = staff._mint(local)
        wrap = _wrapped(local, reservation, mint)
        consumed = False
        try:
            # The human step and both sign-outs precede window creation.
            with local.start_once(reservation) as channel:
                w = _Window(local)
                require(local.bound(reservation, w.pin, PATH) is True)
                w.current()
                require(channel.ready() is True)
                w.current()
                consumed = channel.consume_once(wrap) is True
                require(consumed)
                w.current()
                require(channel.accept_once() is True)
            w.current()
            return True
        finally:
            if not consumed:
                require(staff._drop(mint, wrap))
    except BaseException:
        return False


def _unwrap(w, mint, linode, channel):
    w.current()
    require(w.local.claim_unwrap(w.pin, PATH) is True)
    w.current()
    wrapped = channel.receive_once(w.pin)
    require(re.fullmatch("[A-Za-z0-9._-]{16,512}", wrapped))
    os.environ["BAO_ADDR"] = mint.openbao_addr()
    try:
        w.current()
        require(channel.current(w.pin) is True)
        result = staff._once(mint, ["unwrap", "-format=json"], wrapped)
        require(result.returncode == 0)
        data = json.loads(result.stdout)["data"]
        value, version = data["data"]["token"], data["metadata"]["version"]
        require(type(value) is str and linode.TOKEN_RE.fullmatch(value)
                and type(version) is int and version > 0
                and w.local.account_verified(w.pin, w.account, PATH, version) is True)
        w.current()
        return linode.Api(value)
    finally:
        os.environ.pop("BAO_ADDR", None)


def _serve(w, parent, mint, phase, reporter):
    """Only a local trusted transport sees dispatch. No API or object export."""
    local = w.local
    w.current()
    row = local.receive_reservation(w.pin, phase, w.remaining())
    w.current()
    pin, account, binding, requested, encoded, approval = row
    require(pin == MINT_SHA256 and account == w.account and binding == w.binding
            and requested == phase and type(encoded) is bytes)
    guard = local.guard_once(w.pin, phase, approval)
    require(type(guard.end) is int and guard.end == w.end)
    # Each Port closes its own API view. Retain the only master view locally
    # until both children retire or a failure terminates the entire session.
    api = object.__new__(mint.Api)
    api.config, api.curl = parent.config, parent.curl
    def request(*args):
        if args[0] == "POST":
            w.current()
        w.remaining()
        return mint.Api.request(api, *args)
    api.request = request
    port = None
    complete = positive = deleted = False
    try:
        w.current()
        port = Port(mint, api, guard, binding, phase, encoded, approval)

        def dispatch(op, args):
            nonlocal complete, positive, deleted
            require(type(args) is tuple and not complete)
            w.current()
            if op == "inventory" and len(args) == 1:
                result = port.inventory(args[0])
            elif op == "armed" and not args:
                result = port.armed()
            elif op == "issue_once" and not args:
                result = port.issue_once()
                _exact(result, port.request)
                require(mint.TOKEN_RE.fullmatch(result["token"]))
                result = {k:result[k] for k in ("id","label","expiry","scopes","token")}
            elif op == "status_once" and len(args) == 2:
                result = port.status_once(*args)
                if args[1] == "before":
                    positive = type(result) is int and result == 200
            elif op == "delete_once" and len(args) == 1:
                result = port.delete_once(*args)
                deleted = result is True
            elif op == "retired" and len(args) == 1:
                result = port.retired(*args)
                require(result is True and positive and deleted and port.checked == {"before", "after"})
                complete = True
            else:
                raise RuntimeError("private Linode command refused")
            w.current()
            return result

        observed = witness.linode(dispatch, reporter, phase)
        require(local.serve_once(w.pin, phase, observed, w.remaining()) is True and complete)
        w.current()
    finally:
        try:
            if port is not None and not complete:
                # Do not check planner liveness before independent withdrawal.
                # The hard stop still applies. Never reacquire the parent.
                w.remaining()
                port.hold()
        finally:
            api.close()


def _run(local):
    w = _Window(local)
    staff.provider._quiet()
    require(os.geteuid() != 0 and os.getresuid() == (os.geteuid(),)*3
            and os.getresgid() == (os.getegid(),)*3 and not os.getgroups()
            and local.isolated(w.pin, os.getpid()) is True
            and local.hard_stop_armed(w.pin, w.end, w.limit) is True)
    mint = staff._mint(local)
    linode = local.linode
    require(sha256(Path(linode.__file__).read_bytes()).hexdigest() == MINT_SHA256
            and linode.PARENT_PATH == PATH and linode.API == "https://api.linode.com/v4"
            and linode.CURL == "/usr/bin/curl")
    parent = None
    try:
        with local.staff_channel(w.pin) as channel:
            parent = _unwrap(w, mint, linode, channel)
            w.current()
            require(type(parent) is linode.Api and parent.curl == linode.CURL)
            w.current()
            require(channel.acknowledge(w.pin) is True)
        # Both phases share one channel. A lost report must never interrupt
        # withdrawal, but it prevents acceptance and any subsequent issue.
        with witness.reporting(local.reports, w.pins) as reporter:
            _serve(w, parent, linode, "plan", reporter)
            require(reporter.lost is False)
            _serve(w, parent, linode, "apply", reporter)
            require(reporter.lost is False)
    finally:
        if parent is not None:
            parent.close()
    require(parent.config == b"")
    w.current()
    require(local.finish_once(w.pin) is True)
    w.current()


def run():
    """Private single-use supervisor. Success only after both withdrawals."""
    local = INSTALLATION
    try:
        require(local is not None)
        _run(local)
        return True
    except BaseException:
        try:
            local.hold()
        except BaseException:
            pass
        return False
