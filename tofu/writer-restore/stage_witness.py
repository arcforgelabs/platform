"""The five #2059 observers. Draft for the sealed worker package. No live defaults.

The watcher holds no credential, so it cannot ask a provider anything itself.
Each worker reports a step when it happens, over its own kernel-authenticated
socket. The watcher checks the order, stores each step once, and later answers
from its own stored records. Its own ledgers and the caller's exit are checked
directly. A report is evidence from sealed worker code, not a second provider
read.

A key is never requested until the watcher has stored the reservation. After
that a lost report never stops withdrawal, and one wait is at most _SECONDS to
send and _SECONDS for the reply. The proof stays missing.

The installed roles still require sealed identity and credential providers.
The worker bindings follow these rules.

Workers:
- Hand the installed objects to the wrappers, never one wrapper to another.
- StateGate: in stage_worker._broker, inside "with staff.account(pins) as api",
  before state.lease. The API does not exist earlier. Set state.INSTALLATION to
  the wrapper there.
- Fence: in stage_planner_ports.bind, in the replace() that adds the issuer. The
  issuer does not exist earlier. Pricing and approval belong to stage_session's
  Session, so bind must be given the same two objects.
- Staff: stage_joint.approve wraps the installed root during the handoff.
  The duplicate watcher pidfd stays open through accepted().
- linode(): around the dispatch given to serve_once, once for each phase.
- Each worker closes its report socket when it finishes. Otherwise serve waits
  until the window ends.

Watcher:
- In stage_runtime._watch, call bind_file after Cutoff is made and before
  custody.serve. An earlier file report is refused and spoils the file answer.
- Keep the watcher process, its step folder and both ledger folders open until
  the last question is answered. The worker installation owns that lifetime.

Controller:
- Ask nothing until all four workers have finished. Each question works once.
- Ask about Staff only after the pickup process has ended.

The real state gate's review must confirm that only the lease calls denied.
"""
from contextlib import contextmanager
from hashlib import sha256
import hmac
import os
import re
import secrets
import select
import socket
import stat
from threading import Lock
import time

import fence_socket as wire
from stage_ipc import Party, Pins
from stage_ledger import canonical, require

_LINODE = (("reserved", "inventory"), ("issued", "key"), ("present", "inventory"),
           ("working", "status"), ("deleted", "key"), ("restored", "inventory"),
           ("denied", "status"), ("retired", "key"))
EVENTS = {
    "linode-plan": _LINODE,
    "linode-apply": _LINODE,
    "state": (("reserved", "request"), ("issued", "key"), ("delivering", "key"),
              ("withdrawn", "key")),
    "file": (("absent", "object"),),
    "staff": (("signed-out", "reservation"), ("delivered", "reservation")),
}
REPORTER = {"linode-plan": "linode", "linode-apply": "linode", "state": "broker",
            "file": "planner", "staff": "staff"}
# The state lease has 30 seconds to spare before delivery, and four reports.
_SECONDS = 2


def _ids(party):
    return party.pid, party.uid, party.gid


def _digest(value):
    return sha256(canonical(value)).hexdigest()


def _connected(sock, party):
    party.alive()
    require(type(sock) is socket.socket and not sock.get_inheritable()
            and sock.family == socket.AF_UNIX and sock.type == socket.SOCK_SEQPACKET
            and sock.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1
            and wire.peer(sock) == _ids(party))


class Reporter:
    """Worker end. tell never raises and never retries. One loss is permanent."""
    def __init__(self, sock, pin, watch):
        _connected(sock, watch)
        require(re.fullmatch("[a-f0-9]{64}", pin))
        self.sock, self.pin, self.watch = sock, pin, watch
        self.lock, self.lost = Lock(), False

    def tell(self, subject, event, value):
        with self.lock:
            if self.lost:
                return False
            self.lost = True
            try:
                self.watch.alive()
                row = dict(pin=self.pin, subject=subject, event=event, value=value)
                self.sock.settimeout(_SECONDS)
                wire.send(self.sock, row)
                require(wire.receive(self.sock, _ids(self.watch)) == {"stored": _digest(row)})
                self.lost = False
            except Exception:
                pass
            return not self.lost


@contextmanager
def reporting(factory, pins):
    # A transport that suppresses an exception must never certify retirement.
    completed = False
    with factory(pins) as reporter:
        check_reporter(reporter, pins)
        yield reporter
        completed = True
    require(completed)


def check_reporter(reporter, pins):
    require(type(reporter) is Reporter and reporter.watch is pins.watch
            and reporter.pin == pins.window.check(pins.attempt) and reporter.lost is False)
    _connected(reporter.sock, pins.watch)


def linode(dispatch, reporter, phase):
    """Wrap the fixed operations given to serve_once. Same results, same errors."""
    require(phase in ("plan", "apply"))
    subject, key = "linode-" + phase, secrets.token_bytes(32)
    rows, listings, reserved = [], [], False

    def mark(value):
        # Equality only. No label or token ID leaves the Linode worker.
        return hmac.digest(key, canonical(value), "sha256").hex()

    def note(op, args, result):
        if op == "inventory":
            if result["page"] == 1:
                rows.clear()
            rows.extend([r["id"], r["label"]] for r in result["data"])
            if result["page"] == result["pages"]:
                require(len(rows) == result["results"] and len(listings) < 3)
                listings.append(mark(sorted(rows)))
                if len(listings) > 1:
                    reporter.tell(subject, ("present", "restored")[len(listings)-2], listings[-1])
        elif op == "issue_once":
            reporter.tell(subject, "issued", mark(result["id"]))
        elif op == "status_once":
            reporter.tell(subject, {"before": "working", "after": "denied"}[args[1]], result)
        elif op in ("delete_once", "retired"):
            require(result is True)
            reporter.tell(subject, "deleted" if op == "delete_once" else "retired", mark(args[0]))

    def call(op, args):
        nonlocal reserved
        if op == "issue_once":
            require(not reserved and len(listings) == 1)
            reserved = True
            require(reporter.tell(subject, "reserved", listings[0]) is True)
        result = dispatch(op, args)
        try:
            note(op, args, result)
        except Exception:
            reporter.lost = True
        return result
    return call


def _apart(inner, *others):
    # A missing object would silently skip its comparison.
    require(inner is not None and all(x is not None and x is not inner for x in others))


class StateGate:
    """Wrap the installed state gate. Its own answers decide every operation.

    stage_state_lease calls denied only after the restored list and both
    refusals. That one call is the evidence for all four state answers.
    """
    def __init__(self, gate, reporter, mint, api):
        # The lease makes this check too, but there it would only see the wrapper.
        _apart(gate, mint, api)
        # The lease can only see this wrapper. Validate the underlying gate
        # before a provider key can exist, including every retirement method.
        require(not isinstance(gate, StateGate) and all(callable(getattr(gate, name, None))
                for name in ("current", "arm_once", "claim_post", "received", "owned",
                             "claim_delivery", "drained", "claim_delete", "denied")))
        self.gate, self.reporter = gate, reporter

    def _after(self, ok, event, key):
        if ok is True:
            self.reporter.tell("state", event, sha256(key.encode("ascii")).hexdigest())
        return ok

    def current(self, pin):
        return self.gate.current(pin)

    def arm_once(self, binding, request):
        return (self.gate.arm_once(binding, request) is True
                and self.reporter.tell("state", "reserved", binding) is True)

    def claim_post(self, binding):
        return self.gate.claim_post(binding)

    def received(self, binding, key):
        # No report here. The lease's own cleanup starts only after this returns.
        return self.gate.received(binding, key)

    def owned(self, binding, key):
        return self._after(self.gate.owned(binding, key), "issued", key)

    def claim_delivery(self, binding, key):
        return self._after(self.gate.claim_delivery(binding, key), "delivering", key)

    def drained(self, binding, key):
        return self.gate.drained(binding, key)

    def claim_delete(self, binding, key):
        # No report here. An exit while waiting would come before the delete.
        return self.gate.claim_delete(binding, key)

    def denied(self, binding, key):
        return self._after(self.gate.denied(binding, key), "withdrawn", key)


class Fence:
    """Wrap the planner's fence. absent runs only after delete and a 404 read."""
    def __init__(self, fence, reporter, *, issuer, custody, retirement, execution,
                 pricing, approval):
        # The session, custody and link make these checks, but would only see the wrapper.
        _apart(fence, issuer, custody, retirement, execution, pricing, approval)
        require(not isinstance(fence, Fence) and all(callable(getattr(fence, name, None))
                for name in ("reserve", "exclusive", "boot_verified", "absent")))
        self.fence, self.reporter = fence, reporter

    def reserve(self, attempt):
        return self.fence.reserve(attempt)

    def exclusive(self, attempt):
        return self.fence.exclusive(attempt)

    def boot_verified(self, attempt):
        return self.fence.boot_verified(attempt)

    def absent(self, attempt):
        ok = self.fence.absent(attempt)
        if ok is True:
            self.reporter.tell("file", "absent", attempt.digest)
        return ok


class Staff:
    """Wrap the pickup authority. connect(pins) returns this caller's Reporter.

    approve() asks logins_retired just before delivery, when no watcher exists
    yet. Merged code refuses that question once the deadline is armed. So the
    answer is remembered, then reported before either wrapper is sent.
    """
    def __init__(self, root, connect):
        self._root, self._connect = root, connect
        self._reporter, self._signed = None, False

    def __getattr__(self, name):
        return getattr(self._root, name)

    def logins_retired(self, value):
        self._signed = False
        result = self._root.logins_retired(value)
        self._signed = result is True
        return result

    def peers_once(self, pin, pins):
        require(self._signed and self._reporter is None
                and self._root.peers_once(pin, pins) is True)
        self._reporter = self._connect(pins)
        return (self._reporter.tell("staff", "signed-out", self._root.reservation) is True)

    def accepted(self, pin):
        ok = self._root.accepted(pin)
        if ok is True and self._reporter is not None:
            self._reporter.tell("staff", "delivered", self._root.reservation)
        return ok


class Witness:
    """Watcher end. One private empty directory, one attempt, no reopening."""
    def __init__(self, directory, pins, linode, planner, staff):
        self.parties = dict(broker=pins.broker, linode=linode, planner=planner, staff=staff)
        people = (pins.owner, pins.watch, pins.issuer, *self.parties.values())
        require(type(pins) is Pins and all(type(p) is Party for p in people)
                and len({p.pid for p in people}) == len({p.pidfd for p in people}) == len(people)
                and _ids(planner)[1:] == _ids(staff)[1:] == (0, 0)
                and linode.uid not in (0, *(p.uid for p in people if p is not linode))
                and os.getpid() == pins.watch.pid)
        info = os.fstat(directory)
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() == pins.window.uid
                and stat.S_IMODE(info.st_mode) == 0o700 and not os.listdir(directory))
        self.directory, self.pins = directory, pins
        self.pin = pins.window.check(pins.attempt)
        self.lock = Lock()
        self.stored, self.steps = {}, {s: [] for s in EVENTS}
        self.served, self.broken = set(), set()
        self.monitor = self.cutoff = None

    def bind_file(self, monitor, cutoff):
        """The watcher's own Watch and Cutoff, as soon as both exist."""
        with self.lock:
            require(self.monitor is None and monitor.ledger.pin == self.pin
                    and cutoff.window == self.pins.window and cutoff.parent == monitor.parent)
            self.monitor, self.cutoff = monitor, cutoff

    def _store(self, name, row):
        data = canonical(row)
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=self.directory)
        try:
            require(os.write(fd, data) == len(data))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.fsync(self.directory)
        self.stored[name] = data
        return sha256(data).hexdigest()

    def _step(self, role, row):
        require(set(row) == {"pin", "subject", "event", "value"} and row["pin"] == self.pin
                and REPORTER.get(row["subject"]) == role)
        subject, value = row["subject"], row["value"]
        done, plan = self.steps[subject], EVENTS[subject]
        require(len(done) < len(plan))
        event, kind = plan[len(done)]
        require(row["event"] == event)
        if kind == "status":
            require(type(value) is int and 100 <= value <= 599)
        else:
            require(type(value) is str and re.fullmatch("[a-f0-9]{64}", value))
        if kind in ("key", "reservation"):
            require(all(v == value for (_, k), (_, v) in zip(plan, done) if k == kind))
        if subject == "linode-apply" and not done:
            require(len(self.steps["linode-plan"]) == len(_LINODE))
        if subject == "file":
            # The read used the writer key, so it must come before that key's retirement.
            require(value == self.pins.attempt.digest and self.cutoff is not None
                    and self.cutoff.closed is False)
        self._store(subject + "-" + event, dict(row, at=time.monotonic_ns(),
                                                reporter=list(_ids(self.parties[role]))))
        done.append((event, value))

    def serve(self, role, sock):
        """One connected socket per worker. EOF ends it. Any fault spoils its subjects."""
        with sock:
            try:
                with self.lock:
                    require(role in self.parties and role not in self.served)
                    self.served.add(role)
                party = self.parties[role]
                _connected(sock, party)
                while True:
                    left = min((self.pins.deadline_ns - time.monotonic_ns()) / 1e9,
                               self.pins.window.end - time.time())
                    require(left > 0)
                    sock.settimeout(left)
                    data, _, flags, _ = sock.recvmsg(1, 0, socket.MSG_PEEK)
                    if not data:
                        # An empty packet carries credentials (truncated control
                        # data here). Only a genuine hangup has no flags.
                        require(flags == 0)
                        return True
                    row = wire.receive(sock, _ids(party))
                    party.alive()
                    with self.lock:
                        self._step(role, row)
                    sock.settimeout(_SECONDS)
                    wire.send(sock, {"stored": _digest(row)})
            except Exception:
                with self.lock:
                    self.broken.update(s for s, r in REPORTER.items() if r == role)
                return False

    def _files(self, directory):
        found = {}
        for name in sorted(os.listdir(directory)):
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
            try:
                info = os.fstat(fd)
                require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                        and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o600)
                data = os.read(fd, 65537)
                require(len(data) == info.st_size <= 65536)
                found[name] = data
            finally:
                os.close(fd)
        return found

    def _linode(self, seen):
        listed = [seen.get(k) for k in ("reserved", "present", "restored")]
        return dict(before=seen.get("working"), after=seen.get("denied"),
                    removed="deleted" in seen and "retired" in seen,
                    inventory_restored=None not in listed and listed[0] == listed[2] != listed[1])

    def _state(self, seen):
        done = "withdrawn" in seen
        return dict(account_denied=done, lock_denied=done, removed=done, inventory_restored=done)

    def _ledgers(self):
        # Without self.lock: merged code can hold these during a provider call.
        monitor, cutoff = self.monitor, self.cutoff
        require(monitor is not None)
        ledger = monitor.ledger
        with ledger.lock:
            ledger._check()
            records = {k: sha256(v).hexdigest() for k, v in ledger.records.items()}
            parent = ledger.parent
            # closed is written only after the restored list and the refused parent key.
            closed = ("closed" in records and parent == cutoff.parent
                      and monitor.confirmed == (ledger.binding, parent))
        with cutoff.lock:
            sessions = (cutoff.pin == self.pin
                        and cutoff.closed is True and cutoff.certified is True)
            # Certification is latched only after the final directory fsync.
            # Never delay remote retirement to inspect an unfinished journal.
            expected = dict(cutoff.records) if sessions else {}
        if sessions:
            require(set(expected) == {"intent", "armed", "begin-0", "issued-1",
                    "begin-2", "issued-3", "closing", "cutoff", "retired"}
                    and self._files(cutoff.directory) == expected)
        kept = {k: sha256(v).hexdigest() for k, v in expected.items()}
        return dict(parent_denied=closed, writer_denied=sessions, reader_denied=sessions,
                    removed="deleted" in records, inventory_restored=closed), dict(
                        ledger=records, cutoff=kept)

    def _staff(self, seen):
        # Neither worker can start without opening its own single-use wrapper.
        started = all(self.steps[s] for s in ("linode-plan", "state"))
        signed = "signed-out" in seen
        gone = bool(select.select([self.parties["staff"].pidfd], [], [], 0)[0])
        return dict(linode_retired=signed, cloudflare_retired=signed,
                    wrappers_retired="delivered" in seen and started,
                    caller_closed=signed and gone)

    def _answer(self, name):
        facts = self._ledgers() if name == "file" else None
        with self.lock:
            require(name not in self.broken and name + "-observed" not in self.stored
                    and self._files(self.directory) == self.stored)
            seen = dict(self.steps[name])
            if facts is not None:
                result, own = dict(facts[0], object_absent="absent" in seen), facts[1]
            else:
                check = {"state": self._state, "staff": self._staff}.get(name, self._linode)
                result, own = check(seen), {}
            steps = {k: sha256(v).hexdigest() for k, v in self.stored.items() if k.startswith(name + "-")}
            return result, self._store(name + "-observed", dict(
                pin=self.pin, subject=name, result=result, steps=steps, own=own))

    def observers(self):
        """For stage_observer.serve. A missing step answers false. A spoiled subject refuses."""
        return {name: (lambda name=name: self._answer(name)) for name in EVENTS}
