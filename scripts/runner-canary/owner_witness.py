"""Disabled #2059 evidence adapter. No login, network, grant, or cleanup.

Only the two pinned installers supply requests. The separately trusted audit
service must bind the exclusive lock, active owner, rollback custody and
expiry to a fresh attempt, persist each stage before acknowledging it, and
independently match each receipt to the actual OpenBao audit trail.
"""
import json
import re
import time
from owner_inventory import _uuid
from reconcile_grant import jobs, control, require, _hash, _expectations
from install_service import record


def _stored(directory, name):
    return json.loads((directory / name).read_bytes())


def _steps(plan, approval):
    stamp = jobs.PREFIX + approval
    yield "sys/mounts/" + jobs.STORE, dict(type="kv", description=stamp,
                                           options={"version": "2"}), "sys/mounts"
    yield jobs.STORE + "/config", dict(cas_required=True, max_versions=1,
                                        delete_version_after="90s"), jobs.STORE + "/config"
    for lane in jobs.LANES:
        path = jobs.mount(lane)
        yield "sys/" + path, dict(type="jwt", description=stamp), "sys/" + path
        yield path + "/config", jobs.config(lane, plan["keys"]), path + "/config"


class _Witness:
    def __init__(self, plan, approval, directory, request, observer, attempt, controls=None):
        _hash(attempt)
        require(jobs.digest(plan) == approval)
        self.plan, self.approval = plan, approval
        self.directory, self.request, self.observer = directory, request, observer
        self.attempt, self.controls = attempt, controls
        self.reservation = approval if controls is None else jobs.digest(controls)
        self.phase = "delegate" if controls is None else "control"
        self.setup = list(_steps(plan, approval)) if controls is None else []
        self.accessors, self.store = {}, None
        self.expected = None
        self.index = 0
        self.busy = False
        self.events = []
        self.pins = {}
        if controls is not None:
            for i, (path, _, readback) in enumerate(_steps(plan, approval)):
                previous = _stored(directory, f"owner-delegate-{i:02d}-observed")
                require(previous["path"] == path and previous["reservation"] == approval)
                self.pins[readback] = previous["verified"]
            for i in range(14, 25):
                previous = _stored(directory, f"owner-delegate-{i:02d}-observed")
                require(previous["reservation"] == approval)
                self.pins[previous["path"]] = previous["verified"]

    def _paths(self):
        if self.expected is None:
            journal = {"delegate-reserved": _stored(self.directory, "delegate-reserved")}
            if self.controls is not None:
                for name in ("delegate-installed", "control-reserved"):
                    journal[name] = _stored(self.directory, name)
                installed = {key: journal["delegate-installed"][key] for key in ("accessors", "store")}
            else:
                installed = dict(accessors=self.accessors, store=self.store)
            expected = _expectations(self.plan, self.approval, installed, self.controls, journal)
            self.expected = list(expected.items())
            if self.controls is not None:
                self.expected = self.expected[len(jobs.LANES) + len(jobs.SERVICES):]
            require(len(self.expected) == (11 if self.controls is None else 4))
        return self.expected

    def _record(self, stage, data):
        name = f"owner-{self.phase}-{self.index:02d}-{stage}"
        record(self.directory, name, data)

    def __call__(self, method, path, body):
        # A missing reply, failed readback or audit mismatch leaves this instance spent.
        require(not self.busy)
        self.busy = True
        if method == "GET":
            require(body is None)
            result = self.request(method, path, body)
            if path in self.pins:
                current = jobs.read(lambda *_: result, path)
                if path == "sys/mounts":
                    current = current[jobs.STORE + "/"]
                require(jobs.digest(current) == self.pins[path])
        else:
            require(method == "POST")
            result = self._write(path, body)
        self.busy = False
        return result

    def _write(self, path, body):
        require(_stored(self.directory, self.phase + "-reserved") == {"approval": self.reservation})
        setup = self.index < len(self.setup)
        if setup:
            wanted, payload, readback = self.setup[self.index]
        else:
            wanted, spec = self._paths()[self.index - len(self.setup)]
            readback = wanted
            if wanted.startswith(jobs.ACL):
                payload = dict(spec, cas=0)
            elif wanted.startswith(control.ROLE + "-"):
                action = wanted.rsplit("-", 1)[1]
                key = "address" if action == "stop" else "restore_address"
                payload = control.role(self.plan["subject"], self.controls[key], action)
            else:
                payload = spec
        require(wanted == path and jobs.canonical(payload) == jobs.canonical(body))
        if not setup:
            jobs.absent(self.request, path)
        intent = dict(path=path, reservation=self.reservation, attempt=self.attempt,
                      phase=self.phase, index=self.index, body=jobs.digest(body))
        self._record("reserved", intent)
        audit = self.observer.reserve(dict(intent))
        _hash(audit)
        # record uses exclusive creation, no following symlinks, file and directory fsync.
        record(self.directory, "owner-audit-" + audit, intent)
        self._record("pending", dict(intent, audit=audit))
        window = self.plan if self.controls is None else self.controls
        require(self.observer.current(audit) is True
                and jobs.digest(window) == self.reservation
                and window["start"] <= time.time() < window["end"])
        reply = self.request("POST", path, body)
        require(reply == (204, None))
        self._record("ack", dict(audit=audit, ack=[204, None]))
        current = jobs.read(self.request, readback)
        if not setup:
            jobs.verify(path, spec, current)
        elif readback == "sys/mounts":
            current = current[jobs.STORE + "/"]
            require(current["description"] == jobs.PREFIX + self.approval
                    and current["type"] == "kv" and current["local"] is False
                    and current["options"]["version"] == "2")
            _uuid(current["uuid"])
            require(current["uuid"] not in {self.plan[k] for k in ("cluster","subject","entity","store")})
            self.store = current["uuid"]
        elif readback.startswith("sys/auth/"):
            lane = jobs.LANES[(self.index - 2) // 2]
            require(current["description"] == jobs.PREFIX + self.approval
                    and current["type"] == "jwt" and current["local"] is False
                    and re.fullmatch("auth_jwt_[0-9a-f]+", current["accessor"])
                    and current["accessor"] not in self.accessors.values())
            self.accessors[lane] = current["accessor"]
        else:
            def captured(method, key, data):
                require(method == "GET" and key == readback and data is None)
                return 200, {"data":current}
            if readback == jobs.STORE + "/config":
                jobs.retention(captured)
            else:
                jobs.check_config(captured, self.plan["keys"], jobs.LANES[(self.index - 3) // 2])
        self.pins[readback] = jobs.digest(current)
        event = dict(audit=audit, path=path, reservation=self.reservation,
                     ack=[204, None], verified=jobs.digest(current))
        if not setup:
            event["before"] = [404, {"errors": []}]
        require(self.observer.confirm(json.loads(jobs.canonical(event))) is True)
        self._record("observed", event)
        if not setup:
            self.events.append(event)
        self.index += 1
        return reply

    def complete(self):
        require(not self.busy and self.index == len(self.setup) + len(self._paths()))
        self.busy = True
        return self.events


def delegate(plan, approval, directory, request, observer, attempt):
    """Return the installer's proof and the 11 reconciliation records."""
    witness = _Witness(plan, approval, directory, request, observer, attempt)
    record(directory, "owner-attempt", dict(attempt=attempt, approval=approval))
    result = jobs.install(plan, approval, directory, witness)
    return result, witness.complete()


def controls(plan, approval, control_plan, control_approval, directory, request, observer, attempt):
    """Require a separate approval bound to the actual delegated accessors."""
    require(jobs.digest(control_plan) == control_approval)
    require(_stored(directory, "owner-attempt") == dict(attempt=attempt, approval=approval))
    witness = _Witness(plan, approval, directory, request, observer, attempt, control_plan)
    control.install(control_plan, control_approval, directory, witness)
    return witness.complete()
