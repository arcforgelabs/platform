"""Synthetic responses and disposable local peers only."""
from contextlib import contextmanager
import os
import time
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

import stage_staff as staff
import stage_staff_channel as ipc
from stage_custody import Window, owner


class Approval(TestCase):
    def setUp(self):
        self.local = Mock()
        for name in ("admitted", "current", "claim_read", "claim_login"):
            getattr(self.local, name).return_value = True
        self.conn = Mock()
        self.conn.accept_once.return_value = self.conn.ready.return_value = self.conn.consume_once.return_value = True
        self.enterContext(patch.object(staff, "INSTALLATION", self.local))
        self.enterContext(patch.object(staff.os, "getresuid", return_value=(0, 0, 0)))
        self.mint = self.enterContext(patch.object(staff, "_mint")).return_value
        self.mint.job_staff_login.return_value = "staff"
        self.mint.gateway_login.return_value = "gateway"
        self.drop = self.enterContext(patch.object(staff, "_drop", return_value=True))
        self.load = self.enterContext(patch.object(staff, "_json", side_effect=[
            dict(wrap_info=dict(token="one", accessor="synthetic")),
            dict(data=dict(request_path=staff.PATH, approved=False))]))
        self.send = self.enterContext(patch.object(staff, "_once", return_value=SimpleNamespace(returncode=0)))
        self.local.start_once = self.start

    @contextmanager
    def start(self):
        try:
            yield self.conn
        except Exception:
            pass  # even a suppressing transport cannot yield success

    def test_success(self):
        self.assertTrue(staff.approve())
        self.conn.consume_once.assert_called_once_with("one")
        self.assertEqual([c.args[1] for c in self.drop.call_args_list], ["gateway", "staff", "one"])
        self.assertEqual(self.load.call_count, 2)

    def test_wrong_path(self):
        self.load.side_effect = [dict(wrap_info=dict(token="one", accessor="synthetic")),
                                 dict(data=dict(request_path="other", approved=False))]
        self.assertFalse(staff.approve())
        self.send.assert_not_called()
        self.conn.consume_once.assert_not_called()

    def test_lost_reply(self):
        self.conn.consume_once.side_effect = TimeoutError
        self.assertFalse(staff.approve())
        self.conn.consume_once.assert_called_once()
        self.assertEqual(self.drop.call_args.args[1], "one")

    def test_missing_final_acceptance(self):
        self.conn.accept_once.side_effect = BrokenPipeError
        self.assertFalse(staff.approve())

    def test_no_replay(self):
        self.local.claim_read.return_value = False
        self.assertFalse(staff.approve())
        self.load.assert_not_called()
        self.conn.consume_once.assert_not_called()


class Channel(TestCase):
    def test_one_handoff(self):
        now = int(time.time())
        w = Window("a"*40, "b"*64, 61002, now-1, now+1199)
        a = owner.Attempt(w.source, w.digest, owner.delivery.HOST,
                          owner.delivery.PREFIX+w.digest+".json", "c"*64)
        pin = w.check(a)
        pid = os.getpid()
        parent = ipc.Party(pid, 0, 0, os.pidfd_open(pid))
        self.addCleanup(os.close, parent.pidfd)

        def pins(child):
            broker = ipc.Party(child, 61003, 61003, os.pidfd_open(child))
            self.addCleanup(os.close, broker.pidfd)
            return ipc.Pins(parent, parent, broker, parent, w, a, time.monotonic_ns()+10**10)

        with ipc.listen(w, a) as accept:
            child = os.fork()
            if not child:
                try:
                    os.setgroups([])
                    os.setgid(61003)
                    os.setuid(61003)
                    with ipc.connect(pins(os.getpid()), parent) as client:
                        self.assertEqual(client.receive_once(pin), "sample"*4)
                        self.assertTrue(client.acknowledge(pin))
                        with self.assertRaises(RuntimeError):
                            client.receive_once(pin)
                        time.sleep(0.1)
                    os._exit(0)
                except BaseException:
                    os._exit(1)
            try:
                with patch.object(ipc, "GROUP", ipc.Path(f"/proc/{child}/cgroup").read_text()):
                    with accept(pins(child), parent) as server:
                        self.assertTrue(server.ready())
                        self.assertTrue(server.consume_once("sample"*4))
                        self.assertTrue(server.accept_once())
                        with self.assertRaises(RuntimeError):
                            server.consume_once("sample"*4)
            finally:
                result = os.waitpid(child, 0)
            self.assertEqual(result, (child, 0))


if __name__ == "__main__":
    main()
