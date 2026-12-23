"""Issuer side only. Same trusted local pilot journal as job_delegation.stage.

The local scheduler returns ("checkpoint", None, None) once, after the
cleanup worker's final pre-consumption approval check. Subsequent journal
steps are derived here. Supply the usual ready and independent evidence
callbacks, then consumed and pending. Never derive the schedule from HTTP.
"""
import json
import time

from dispatch_fence import private
from install_service import record, require
from job_delegation import paths
from supervised_install import canonical, digest


class Cleanup:
    def __init__(self, root, receipt, order, schedule):
        private(root)
        self.row = json.loads(canonical(receipt))
        self.run = self.row["run"]
        self.keys = [p.replace("/data/", "/metadata/") for p in reversed(paths(self.run, self.row["source"]))]
        self.pin = digest(self.row)
        require(order["lane"] == "cleanup" and order["receipt"] == self.pin and callable(schedule))
        self.order, self.schedule, self.root = digest(order), schedule, root
        self.steps = ["reserved", "watching", "ready", "proof"] + ["check", "deleting"] * len(self.keys) + ["complete"]
        self.index = self.removing = 0
        self.binding = dict(order=self.order, receipt=self.pin)
        self._check(initial=True)
        record(root, "cleanup-bound-" + self.run, self.binding)

    def _check(self, *, staged=False, initial=False):
        private(self.root)
        require(digest(self.row) == self.pin)
        names = {p.name for p in self.root.iterdir()}
        require(not any(prefix + self.run in names for prefix in ("uncertain-", "reconcile-", "retired-")))
        expected = {"reserved-" + self.run: self.row}
        if not initial:
            expected["cleanup-bound-" + self.run] = self.binding
        if self.index >= 2:
            expected["watching-" + self.run] = self.row
        if staged:
            expected["staged-" + self.run] = self.row
        for path in self.keys[:self.removing]:
            expected["deleting-" + digest(path)] = self.row
        for name, row in expected.items():
            path = self.root / name
            require(path.is_file() and not path.is_symlink()
                    and canonical(json.loads(path.read_bytes())) == canonical(row))

    def __call__(self, phase, sequence):
        require(self.index >= 0)
        if phase != "reserved":
            require((self.index == 0 and phase not in ("held", "consumed", "pending"))
                    or (phase == "consumed" and self.index == len(self.steps)))
            action, expected, local = self.schedule(phase, sequence)
            require(action != "checkpoint" and (phase != "consumed" or expected == self.pin))
            return action, expected, local
        if self.index == len(self.steps):
            action, expected, local = self.schedule(phase, sequence)
            require(action == "record" and expected[:3] == ["cleanup", self.run, "consumed"])
            return action, expected, local
        step = self.steps[self.index]
        local = None
        if not self.index or step in ("ready", "proof"):
            action, expected, local = self.schedule(phase, sequence)
            if not self.index:
                if action != "checkpoint":
                    require(action in ("current", "get") and type(expected) is str)
                    return action, expected, local
                require(expected is None and local is None)
            elif step == "ready":
                require(action == "ready" and expected == [self.pin] and callable(local))
            else:
                require(action == "get" and expected == {"cleanup_evidence": self.pin} and callable(local))
        if local is None:
            action, expected = "checkpoint", dict(receipt=self.pin, step=step)
        index = self.index

        def apply():
            require(self.index == index)
            try:
                self._check(staged=index >= 3)
                now = time.time()
                start, end = self.row["start"], self.row["end"]
                require(290 <= end - start <= 300)
                if index < 3:
                    require(start <= now < start + 60)
                else:
                    require(max(end, start + 300) + 10 <= now < start + 460)
                result = True
                if step == "watching":
                    record(self.root, "watching-" + self.run, self.row)
                elif step == "deleting":
                    record(self.root, "deleting-" + digest(self.keys[self.removing]), self.row)
                    self.removing += 1
                elif step == "complete":
                    record(self.root, "cleanup-observed-" + self.run, self.binding)
                elif step == "proof":
                    result = local()
                    require(result["receipt"] == self.pin and result["providers_revoked"] is True
                            and result["closed"] is True and result["store"] == self.row["store"]
                            and set(result["metadata"]) == set(self.keys))
                elif step == "ready":
                    require(local() is True)
                self.index += 1
                return result
            except BaseException:
                self.index = -1
                raise
        return action, expected, apply

    def retire(self, stream):
        # Exclusively after Stream.finalize independently verifies the exact
        # execution succeeded and the device disappeared. Never on a worker POST.
        from cloud_server import Stream
        require(type(stream) is Stream and self.index == len(self.steps) and stream.pin == self.order
                and stream.phase == "retired" and stream.pending["result"] == self.pin)
        self._check(staged=True)
        retirement = json.loads((stream.root / (stream.prefix + "retired")).read_bytes())
        require(retirement["pending"] == digest(stream.pending))
        require(json.loads((self.root / ("cleanup-observed-" + self.run)).read_bytes()) == self.binding)
        record(self.root, "retired-" + self.run, self.row)
