"""Real Linux transport with fixture credentials only."""
from contextlib import ExitStack
import os
import socket
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import stage_linode_wire as wire
import stage_linode_ipc as ipc


class Wire(unittest.TestCase):
    def test_single_channel(self):
        with ExitStack() as stack:
            peer = ipc.Party(os.getpid(), os.getuid(), os.getgid(), 40)
            p = SimpleNamespace(linode=peer, planner=peer, watch=peer,
                account="a"*64, attempt=SimpleNamespace(source="b"*40, digest="d"*64, nonce="c"*64),
                deadline_ns=1200)
            address = b"\0writerstage-test-" + os.urandom(16)
            stack.enter_context(patch.object(wire, "_bound", return_value=(address,1)))
            stack.enter_context(patch.object(ipc, "validate", return_value="e"*64))
            stack.enter_context(patch.object(os, "getgroups", return_value=[]))
            accept = stack.enter_context(wire.listen(p))
            service = stack.enter_context(wire.connect(p))
            planner = stack.enter_context(accept())
            self.assertEqual(planner.tag, service.tag)
            with self.assertRaises(OSError):
                with wire.connect(p):
                    self.fail()
            self.assertFalse(planner.sock.getblocking())
        self.assertEqual(service.sock.fileno(), -1)
        self.assertEqual(planner.sock.fileno(), -1)

    def test_missing_authority(self):
        for fn in (wire.listen, wire.connect):
            with self.assertRaises(RuntimeError):
                with fn(None):
                    self.fail()


    def test_post_arm_groups(self):
        from contextlib import nullcontext
        from unittest.mock import Mock
        import time
        launcher, watchdog, planner, linode, watch = [ipc.Party(i,0,0,i+20) for i in range(10,15)]
        p = SimpleNamespace(planner=planner, linode=linode, watch=watch, attempt=None,
            window=SimpleNamespace(end=time.time()+5),deadline_ns=time.monotonic_ns()+10**9)
        b = Mock()
        b.armed.return_value = b.listening_once.return_value = b.completed.return_value = True
        groups = {i:wire.GROUP.replace("/peers","/supervisor") if i<13 else wire.GROUP for i in range(10,15)}
        with ExitStack() as s:
            for name, value in dict(getpid=12,getppid=10,getresuid=(0,)*3,getresgid=(0,)*3).items():
                s.enter_context(patch.object(os,name,return_value=value))
            s.enter_context(patch.object(ipc,"validate",return_value="e"*64))
            s.enter_context(patch.object(ipc.Party,"alive"))
            s.enter_context(patch.object(wire.Path,"read_text",lambda path: groups[int(path.parts[2])]))
            s.enter_context(patch.object(wire.state,"listen",side_effect=lambda *_:nullcontext()))
            s.enter_context(patch.object(wire,"listen",side_effect=lambda *_:nullcontext()))
            groups[12] = "0::/other.service\n"
            with self.assertRaises(RuntimeError), wire.armed_planner(p,launcher,watchdog,b):
                self.fail()
            b.listening_once.assert_not_called()
            groups[12] = groups[10]
            with wire.armed_planner(p,launcher,watchdog,b):
                b.listening_once.assert_called_once()
            b.completed.assert_called_once()


if __name__ == "__main__":
    unittest.main()
