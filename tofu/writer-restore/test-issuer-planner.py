"""Only local fork and socket fixtures. No provider or service start."""
from contextlib import ExitStack
from dataclasses import replace
import os, resource, signal, socket, time, unittest
from unittest.mock import patch

import stage_launch as launch
import stage_bundle as bundle


def child(sock, attempt, window, deadline, case):
    signal.alarm(5)
    os.setgroups([])
    for i in range(3):
        with open("/dev/null", "rb+") as quiet:
            os.dup2(quiet.fileno(), i)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    launch._isolate(sock.detach())
    os.setgid(52003)
    os.setuid(52003)

    def ports(role, control, received, requested, end):
        launch.require((role, received, requested, end) == ("issuer", window, attempt, deadline))
        others = [launch.Party(9000000+i, 52000+i, 52000+i, -1) for i in range(3)]
        me = launch.Party(os.getpid(), 52003, 52003, -1)
        return launch.channels.Channels(launch.Pins(*others, me, received, requested, end), {}, ExitStack())

    with patch.object(launch.channels, "worker", ports):
        try:
            result = launch.receive_window("issuer")
        except RuntimeError:
            launch.require(case != "valid" and launch._descriptors() == {0,1,2})
            return
        launch.require(case == "valid")
        peer = launch.resolve_planner(result.pins)
        peer.alive()
        with unittest.TestCase().assertRaises(RuntimeError):
            launch.resolve_planner(replace(result.pins))
        result.close()
        with unittest.TestCase().assertRaises(RuntimeError):
            launch.resolve_planner(result.pins)
        launch.require(launch._descriptors() == {0,1,2})


@unittest.skipUnless(os.getuid()==0, "requires isolated Linux UID fixture")
class Peer(unittest.TestCase):
    def test_bound(self):
        now = int(time.time())
        attempt = launch.Attempt("b"*40, "c"*64, bundle.HOST, bundle.PREFIX+"c"*64+".json", "e"*64)
        window = launch.Window(attempt.source, attempt.digest, 52002, now, now+1200)
        planner = os.fork()
        if not planner:
            signal.alarm(15)
            signal.pause()
            os._exit(1)
        try:
            fd = os.pidfd_open(planner)
            identity = launch._birth(launch.Party(planner,0,0,fd))
            for case in ("valid", "wrong-ticks", "launcher", "missing", "boolean", "dead"):
                with self.subTest(case=case):
                    if case == "dead":
                        os.kill(planner, signal.SIGKILL)
                        self.assertTrue(launch.select.select([fd],[],[],1)[0])
                    a,b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
                    with a,b:
                        for s in (a,b):
                            s.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
                        a.settimeout(3)
                        deadline = time.monotonic_ns()+5_000_000_000
                        pid = os.fork()
                        if not pid:
                            try:
                                child(b, attempt, window, deadline, case)
                                os._exit(0)
                            finally:
                                os._exit(2)
                        b.close()
                        try:
                            self.assertEqual(launch.wire.receive(a, (pid,52003,52003)), {"waiting":"issuer"})
                            row = dict(role="issuer",window=vars(window),attempt=vars(attempt),deadline_ns=deadline)
                            if case != "missing":
                                row["planner"] = {"wrong-ticks":[planner, identity[1]+1],
                                                  "launcher":[os.getpid(),identity[1]],
                                                  "boolean":[planner,True]}.get(case, identity)
                            launch.wire.send(a,row)
                        finally:
                            self.assertEqual(os.waitpid(pid,0)[1],0)
        finally:
            os.kill(planner, signal.SIGKILL)
            os.waitpid(planner,0)
            os.close(fd)


if __name__=="__main__":
    unittest.main()
