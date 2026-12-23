"""Bind one post-arm planner child to the original Staff start and watchdog."""
import hashlib
import json
import os
import time

import stage_service as service
import stage_start
import stage_unit as unit

require = service._need


def _approval(pin, launcher, peers):
    unit._trusted(service._CONTROL)
    unit._trusted(unit.HOLD)
    unit._absent(service._CONTROL / "withdraw")
    start = service._record(service._CONTROL / "start")
    issued = json.loads(start)["issued"]
    require(start == stage_start.record(peers.window, peers.attempt, issued)
            and issued <= time.monotonic_ns() < peers.deadline_ns <= issued + 1200_000_000_000)
    require(service._record(service._CONTROL / "launcher") == service._line(
        dict(pid=launcher.pid, start=hashlib.sha256(start).hexdigest())))
    hold = service._line(dict(pin=pin, end=peers.window.end, deadline_ns=peers.deadline_ns))
    require(service._record(unit.HOLD / "hold") == hold)
    return hashlib.sha256(hold).hexdigest()


class Binding:
    """The launcher supplies the reviewed session. Never installed by import."""
    def __init__(self, session):
        self.session = session
        self.account = session.account
        self.bound = None
        self.phase = "new"

    def armed(self, pin, launcher, watchdog, peers):
        require(self.phase in ("new", "listening", "waiting")
                and peers.window.check(peers.attempt) == pin
                and os.getpid() == peers.planner.pid and os.getppid() == launcher.pid)
        launcher.alive()
        watchdog.alive()
        digest = _approval(pin, launcher, peers)
        original = (pin, launcher, watchdog, peers, digest)
        if self.bound is None:
            self.bound = original
        require(self.bound == original)
        unit._absent(service._CONTROL / "withdraw")
        return True

    def listening_once(self, pin, planner):
        require(self.phase == "new" and self.bound is not None
                and self.bound[0] == pin and self.bound[3].planner == planner)
        self.phase = "listening"
        return True

    def run_once(self, pins, peers, receive, accept):
        require(self.phase == "listening")
        self.phase = "waiting"
        pin, launcher, watchdog, expected, digest = self.bound
        require(expected is peers and pins.window == peers.window
                and pins.attempt == peers.attempt and pins.deadline_ns == peers.deadline_ns
                and pins.watch == peers.watch)
        # Launcher publishes only after our ready pipe. Staff then records the
        # exact hold before it sends credentials. Never wait during readiness.
        until = time.monotonic() + 45
        while True:
            require(time.monotonic() < until)
            self.armed(pin, launcher, watchdog, peers)
            try:
                (service._CONTROL / "observed").lstat()
            except FileNotFoundError:
                time.sleep(.02)
                continue
            # Staff acquires the directory non-blocking. Only join the lock
            # after the entry exists, so we cannot starve the first writer.
            with service._locked(withdrawing=True):
                self.armed(pin, launcher, watchdog, peers)
                observed = service._record(service._CONTROL / "observed")
                require(time.monotonic() < until)
            break
        require(observed == service._line(dict(hold=digest, pin=pin)))
        roles = {name: getattr(pins, name) for name in ("owner", "watch", "issuer", "broker")}
        roles.update(linode=peers.linode, launcher=launcher, watchdog=watchdog, planner=peers.planner)
        for party in roles.values():
            party.alive()
        ids = {name: party.pid for name, party in roles.items()}
        require(len(set(ids.values())) == 8 and service._record(unit.HOLD / "armed") ==
                service._line(dict(pin=pin, end=pins.window.end, deadline_ns=pins.deadline_ns, **ids)))
        self.armed(pin, launcher, watchdog, peers)
        self.phase = "spent"
        require(self.session.run_once(pins, peers, receive, accept) is True)
        self.phase = "returned"
        return True

    def completed(self, pin, planner):
        require(self.phase == "returned")
        self.phase = "closed"
        require(self.bound[0] == pin and self.bound[3].planner == planner)
        unit._absent(service._CONTROL / "withdraw")
        return True
