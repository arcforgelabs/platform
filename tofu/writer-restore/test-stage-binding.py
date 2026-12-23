"""Exercise the two sides of the readiness barrier with synthetic receipts."""
import hashlib
import os
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import stage_binding as b
import stage_owner as owner

class TestBinding(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        window = b.stage_start.Window("a"*40, "b"*64, 50, now, now+1199)
        attempt = owner.Attempt(window.source, window.digest, owner.delivery.HOST,
                                owner.delivery.PREFIX + window.digest + ".json", "c"*64)
        self.pin = window.check(attempt)
        issued = time.monotonic_ns()
        deadline = issued + 1198*10**9
        roles = {role: NS(pid=i, alive=Mock()) for i,role in enumerate(b.unit.ROLES, 9000000)}
        self.peers = NS(window=window, attempt=attempt, deadline_ns=deadline,
                        planner=NS(pid=os.getpid(), alive=Mock()), watch=roles["watch"],
                        linode=roles.pop("linode"))
        self.pins = NS(window=window, attempt=attempt, deadline_ns=deadline, **roles)
        self.args = (self.pin, NS(pid=os.getppid(), alive=Mock()), NS(pid=8000000, alive=Mock()), self.peers)
        line = b.service._line
        start = b.stage_start.record(window,attempt,issued)
        row = dict(pin=self.pin, deadline_ns=deadline, end=window.end)
        self.records = dict(start=start, launcher=line(dict(pid=os.getppid(), start=hashlib.sha256(start).hexdigest())),
                            hold=line(row))
        self.armed = line(dict(row, launcher=os.getppid(), watchdog=8000000, planner=os.getpid(),
                              linode=self.peers.linode.pid, **{k:v.pid for k,v in roles.items()}))
        self.observed = line(dict(pin=self.pin,hold=hashlib.sha256(line(row)).hexdigest()))
        def read(path):
            return self.records[path.name]
        self.enterContext(patch.object(b.service, "_record", read))
        self.enterContext(patch.object(b.unit, "_trusted"))
        self.absent = self.enterContext(patch.object(b.unit, "_absent"))
        self.session = Mock()
        self.session.run_once.return_value = True
        self.guard = b.Binding(self.session)

    def publish(self):
        self.assertTrue(self.guard.armed(*self.args))
        self.guard.listening_once(self.pin,self.peers.planner)
        self.records.update(armed=self.armed)
        control = self.enterContext(patch.object(b.service, "_CONTROL"))
        path = control.__truediv__.return_value
        control.__truediv__.side_effect = lambda key: NS(name=key, lstat=path.lstat)
        path.lstat.side_effect = [FileNotFoundError(), None]
        lock = self.enterContext(patch.object(b.service, "_locked"))
        # A file may exist before its bytes are written. Publish its contents
        # only once we have acquired the same directory lock as Staff.
        lock.return_value.__enter__.side_effect = lambda: self.records.update(observed=self.observed)

    def invoke(self):
        return self.guard.run_once(self.pins,self.peers,None,None)

    def test_once(self):
        self.publish()
        self.assertTrue(self.invoke())
        self.assertTrue(self.guard.completed(self.pin,self.peers.planner))
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.session.run_once.assert_called_once()

    def test_stale_hold(self):
        self.records["hold"] += b" "
        with self.assertRaises(RuntimeError):
            self.guard.armed(*self.args)
        self.session.run_once.assert_not_called()

    def test_withdrawal(self):
        self.publish()
        self.absent.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.session.run_once.assert_not_called()

    def test_stale_workers(self):
        self.publish()
        self.records["armed"] = self.armed.replace(b"8000000", b"8000001")
        with self.assertRaises(RuntimeError):
            self.invoke()
        self.session.run_once.assert_not_called()

if __name__ == "__main__":
    unittest.main()
