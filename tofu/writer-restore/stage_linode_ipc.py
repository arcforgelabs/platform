"""Single connected, supervisor-provisioned private channel. No listener or grants."""
import array
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
import os
import pwd
import re
import secrets
import select
import socket
from threading import Lock
import time

from fence_socket import CREDENTIALS, peer
from stage_ipc import Party, Window
from stage_linode import MINT_SHA256, _exact
from stage_native import canonical, digest, require


@dataclass(frozen=True)
class Pins:
    planner: Party
    linode: Party
    watch: Party
    window: Window
    attempt: object
    deadline_ns: int
    account: str


def validate(pins):
    require(type(pins) is Pins and type(pins.window) is Window
            and type(pins.deadline_ns) is int and 0 < pins.deadline_ns-time.monotonic_ns() <= 1200*10**9
            and 1170 <= pins.window.end-pins.window.start <= 1200
            and type(pins.account) is str and re.fullmatch("[0-9a-f]{64}", pins.account))
    parties = pins.planner, pins.linode, pins.watch
    require(all(type(p) is Party and all(type(v) is int for v in vars(p).values())
                and p.pid > 1 and p.pidfd > 2 for p in parties)
            and len({p.pid for p in parties}) == len({p.pidfd for p in parties}) == 3
            and pins.planner.uid == pins.planner.gid == 0
            and pins.watch.uid == pins.window.uid)
    users = []
    for role in ("linode", "watch", "owner", "broker", "issuer"):
        entry = pwd.getpwnam("writer-stage-" + role)
        require(entry.pw_uid > 0 and entry.pw_gid > 0 and entry.pw_dir == "/nonexistent"
                and entry.pw_shell in ("/usr/sbin/nologin", "/bin/false"))
        users.append((entry.pw_uid, entry.pw_gid))
    require(len({u for u, _ in users}) == len({g for _, g in users}) == 5
            and users[:2] == [(p.uid, p.gid) for p in (pins.linode, pins.watch)])
    for p in parties:
        p.alive()
    return pins.window.check(pins.attempt)


def _ids(p):
    return p.pid, p.uid, p.gid


def _recipe(phase, binding, end):
    mode = "read_only" if phase == "plan" else "read_write"
    return dict(label=f"writer-2059-{phase}-{binding}", scopes=f"firewall:{mode} linodes:{mode}",
                expiry=datetime.fromtimestamp(end, timezone.utc).replace(tzinfo=None).isoformat())


class _Wire:
    def __init__(self, sock, pins, serving):
        self.pins, self.sock = pins, sock
        self.pin = validate(pins)
        self.me, self.other = (pins.linode, pins.planner) if serving else (pins.planner, pins.linode)
        a = pins.attempt
        self.binding = digest(canonical(dict(source=a.source, bundle=a.digest, nonce=a.nonce)))
        self.account = pins.account
        self.tag = digest(canonical(["writer.linode.v1", self.pin, self.binding, self.account,
                                     pins.deadline_ns, *(_ids(p) for p in (pins.planner, pins.linode, pins.watch))]))
        self.phase, self.seq, self.lock = "plan", 0, Lock()
        self._check()

    def close(self):
        self.phase = None
        self.sock.close()

    def _check(self):
        s, p = self.sock, self.me
        require(validate(self.pins) == self.pin and self.phase in ("plan", "apply")
                and os.getpid() == p.pid and os.getresuid() == (p.uid,)*3
                and os.getresgid() == (p.gid,)*3 and (p.uid == 0 or not os.getgroups())
                and type(s) is socket.socket and not s.get_inheritable()
                and s.family == socket.AF_UNIX and s.type == socket.SOCK_SEQPACKET
                and s.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1 and peer(s) == _ids(self.other))

    def _wait(self, sending, deadline):
        self._check()
        left = min((deadline-time.monotonic_ns())/1e9, self.pins.window.end-time.time())
        require(left > 0)
        dead = [self.pins.watch.pidfd, self.other.pidfd]
        read, write, _ = select.select(dead if sending else dead+[self.sock],
                                       [self.sock] if sending else [], [], left)
        require((not read and write == [self.sock]) if sending else read == [self.sock])
        self._check()
        require(time.monotonic_ns() < deadline)

    def _send(self, data, end):
        packet = canonical([self.tag, self.phase, self.seq, data])
        require(len(packet) <= 128*1024)
        self._wait(True, end)
        require(self.sock.send(packet, socket.MSG_DONTWAIT) == len(packet))

    def _receive(self, end):
        self._wait(False, end)
        packet, aux, flags, _ = self.sock.recvmsg(
            128*1024, socket.CMSG_SPACE(CREDENTIALS.size), socket.MSG_CMSG_CLOEXEC | socket.MSG_DONTWAIT)
        for level, kind, payload in aux:
            if (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                for fd in array.array("i", payload):
                    os.close(fd)
        require(packet and not flags & ~socket.MSG_CMSG_CLOEXEC and aux == [
            (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, CREDENTIALS.pack(*_ids(self.other)))])
        _, _, _, data = json.loads(packet)
        require(packet == canonical([self.tag, self.phase, self.seq, data]))
        self._check()
        require(time.monotonic_ns() < end)
        return data

    def _reservation(self, approval):
        require(self.phase in ("plan","apply"))
        require(approval is None if self.phase == "plan" else
                type(approval) is str and re.fullmatch("[0-9a-f]{64}", approval))
        return (MINT_SHA256, self.account, self.binding, self.phase,
                canonical(_recipe(self.phase, self.binding, self.pins.window.end)), approval)

    def _advance(self):
        self.phase = "apply" if self.phase == "plan" else None


class Planner(_Wire):
    """Only the operator process sets stage_linode.INSTALLATION to this instance."""
    def __init__(self, sock, pins):
        super().__init__(sock, pins, False)
        self.busy = False
        self.final_ack = False

    def _call(self, phase, op, *args):
        try:
            with self.lock:
                require(self.phase == phase and self.busy == (op != "reserve"))
                end = min(self.pins.deadline_ns, time.monotonic_ns()+70*10**9)
                self._send([op, args], end)
                result = self._receive(end)
                self.seq += 1
                if op == "reserve":
                    require(result is True)
                    self.busy = True
                elif op == "retired":
                    if phase == "apply":
                        require(type(result) is list and len(result) == 2 and result[0] is True
                                and type(result[1]) is str and re.fullmatch("[0-9a-f]{64}", result[1]))
                        self._send(["received", result[1]], end)
                        self.seq += 1
                        result = True
                    require(result is True)
                    self.busy = False
                    self._advance()
                    self.final_ack = phase == 'apply'
                return result
        except BaseException:
            self.close()
        raise RuntimeError("Private Linode exchange refused")

    def reserve(self, mint, account, binding, phase, encoded, approval):
        try:
            require(type(encoded) is bytes and
                    (mint,account,binding,phase,encoded,approval) == self._reservation(approval))
            self._call(phase, "reserve", approval)
            return _Remote(self, phase)
        except BaseException:
            self.close()
        raise RuntimeError("Private Linode reservation refused")


class _Remote:
    def __init__(self, wire, phase):
        self.wire, self.phase = wire, phase

    def inventory(self, page):
        return self.wire._call(self.phase, "inventory", page)

    def armed(self):
        return self.wire._call(self.phase, "armed")

    def issue_once(self):
        return self.wire._call(self.phase, "issue_once")

    def status_once(self, ident, when):
        return self.wire._call(self.phase, "status_once", ident, when)

    def delete_once(self, ident):
        return self.wire._call(self.phase, "delete_once", ident)

    def retired(self, ident):
        return self.wire._call(self.phase, "retired", ident)

    def hold(self):
        self.wire.close()


class Supervisor(_Wire):
    """Local transport delegated by the supervisor installation, never the root helper."""
    def __init__(self, sock, pins):
        super().__init__(sock, pins, True)
        self.pending = False

    def _end(self, pin, phase, left):
        require(pin == self.pin and phase == self.phase and 0 < left <= 1200)
        return min(self.pins.deadline_ns, time.monotonic_ns()+int(left*10**9))

    def receive_reservation(self, pin, phase, left):
        try:
            require(not self.pending)
            op, args = self._receive(self._end(pin, phase, left))
            require(op == "reserve" and type(args) is list and len(args) == 1)
            self.pending = True
            return self._reservation(args[0])
        except BaseException:
            self.close()
        raise RuntimeError("Private Linode reservation refused")

    def _reply(self, result):
        self._send(result, self.end)
        self.seq += 1

    def _ask(self, op, *args):
        require(canonical(self._receive(self.end)) == canonical([op,args]))
        return self.dispatch(op, args)

    def _inventory(self, present):
        seen, page, found = set(), 1, False
        while True:
            row = self._ask("inventory", page)
            total = row["results"]
            require(type(total) is int and 0 <= total <= 10000 and type(row["data"]) is list
                    and all(type(row[k]) is int for k in ("page","pages"))
                    and row["page"] == page and row["pages"] == max(1,(total+99)//100)
                    and len(row["data"]) == min(100,total-len(seen)))
            if page == 1:
                expected = total
            require(total == expected)
            safe = []
            for item in row["data"]:
                ident = item["id"]
                require(type(ident) is int and ident > 0 and ident not in seen and type(item["label"]) is str)
                seen.add(ident)
                if item["label"] == self.recipe["label"]:
                    require(present and not found and ident == self.ident)
                    _exact(item, self.recipe)
                    safe.append(dict(id=ident, **self.recipe))
                    found = True
                else:
                    require(ident != self.ident)
                    # Expose only per-phase equality, no unrelated labels or provider IDs.
                    alias = hmac.digest(self.key, canonical([ident,item["label"]]), sha256)
                    safe.append(dict(id=int.from_bytes(alias,"big")+1, label="other"))
            if page == row["pages"]:
                require(found == present)
            self._reply(dict(page=page, pages=row["pages"], results=total, data=safe))
            if page == row["pages"]:
                return seen
            page += 1

    def _retirement_reply(self):
        if self.phase == "plan":
            self._reply(True)
            return
        # Stay alive while the planner verifies our final reply and pidfd.
        nonce = secrets.token_hex(32)
        self.end = min(self.end, time.monotonic_ns()+3*10**9)
        self._reply([True, nonce])
        require(self._receive(self.end) == ["received", nonce])
        self.seq += 1

    def serve_once(self, pin, phase, dispatch, left):
        try:
            require(self.pending)
            self.end = self._end(pin,phase,left)
            self.dispatch, self.ident, self.key = dispatch, None, secrets.token_bytes(32)
            self.recipe = _recipe(phase,self.binding,self.pins.window.end)
            self._reply(True)
            original = self._inventory(False)
            require(self._ask("armed") is True)
            self._reply(True)
            created = self._ask("issue_once")
            self.ident = ident = created["id"]
            require(type(ident) is int and ident > 0 and ident not in original)
            _exact(created,self.recipe)
            require(type(created["token"]) is str and re.fullmatch("[A-Za-z0-9]{32,128}", created["token"]))
            self._reply(dict(id=ident,token=created["token"],**self.recipe))
            del created
            require(self._inventory(True) == original | {ident})
            status = self._ask("status_once",ident,"before")
            require(type(status) is int and status == 200)
            self._reply(200)
            require(self._ask("armed") is True)
            self._reply(True)
            require(self._ask("delete_once",ident) is True)
            self._reply(True)
            require(self._inventory(False) == original)
            status = self._ask("status_once",ident,"after")
            require(type(status) is int and status == 401)
            self._reply(401)
            require(self._ask("retired",ident) is True)
            self._retirement_reply()
            self.pending = False
            self._advance()
            return True
        except BaseException:
            self.close()
        finally:
            self.dispatch = self.key = None
        raise RuntimeError("Private Linode exchange refused")
