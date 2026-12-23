"""Synthetic local processes only. No provider API or production activation."""
from contextlib import contextmanager, nullcontext
from dataclasses import replace
import os
import secrets
import signal
from threading import Lock
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import stage_custody as custody
import stage_issuer_channel as ch
import stage_runtime


class Withdrawal(unittest.TestCase):
    def test_loss_after_issuance_still_serves_denial(self):
        source = Mock(_stopped=False, _vault=SimpleNamespace(_parent="synthetic"))
        source._lock = Lock()
        probes = Mock(pair=None, used=False)

        def lost(attempt, current, credentials):
            probes.pair = (object(), object())
            return False

        def denial(sock, p, target):
            self.assertIs(target, probes)
            self.assertIsNotNone(target.pair)
            target.used = True
            return True

        pool = Mock()
        pool.submit.return_value.done.return_value = False
        ports = SimpleNamespace(pins=Mock(), sockets=dict.fromkeys((
            "issuer_ledger", "issuer_cutoff", "watch_parent", "broker_issuer", "watch_probes")))
        ipc = Mock()
        ipc.serve_watch_probes.side_effect = denial
        with patch.multiple(stage_runtime, OwnerPort=Mock(return_value=source),
                            ThreadPoolExecutor=lambda n: nullcontext(pool), ipc=ipc,
                            Issuer=Mock(), Probes=Mock(return_value=probes)):
            with self.assertRaises(RuntimeError):
                stage_runtime._issuer(ports, SimpleNamespace(serve_issuer=lost))
        ipc.serve_watch_probes.assert_called_once()


def run(case):
    signal.alarm(12)
    os.setgroups([])
    now = int(time.time())
    attempt = custody.owner.Attempt("b"*40, "c"*64, ch.bundle.HOST,
                                    ch.bundle.PREFIX+"c"*64+".json", secrets.token_hex(32))
    window = custody.Window(attempt.source, attempt.digest, 52002, now, now+1200)
    end = time.monotonic_ns()+10_000_000_000
    root = os.getpid()
    outer = os.getppid()
    watch_path = b"\0fixture-" + bytes.fromhex(attempt.nonce)
    children = []

    def party(pid, uid):
        return ch.Party(pid, uid, uid, os.pidfd_open(pid))

    def drop(uid):
        os.setgid(uid)
        os.setuid(uid)

    def pins(issuer):
        others = [party(p, 52000+i) for i, p in enumerate(children[:3])]
        return ch.Pins(others[0], others[2], others[1], party(issuer,52003),
                       window, attempt, end)

    def yes(*args):
        return True

    @contextmanager
    def issue(actual):
        nonlocal count
        count += 1
        ch.require(actual == attempt and count == 1)
        def grant(actions, ttl, letter):
            return ch.bundle.Session(actual.path, actions, now+ttl, letter*128,
                                     letter.upper()*256, letter*2048)
        writer = grant(ch.bundle.WRITE,1140,"a")
        reader = grant(ch.bundle.READ,1100,"b")
        yield custody.Grant(actual,writer.expires,writer,reader)

    count = 0
    try:
        r,w = os.pipe()
        for i in range(3):
            pid = os.fork()
            if not pid:
                signal.alarm(10)
                try:
                    drop(52000+i)
                    if i==2:
                        with ch.wire.channel() as sock:
                            sock.bind(watch_path)
                            sock.listen(1)
                            os.write(w,b"w")
                            conn,_ = sock.accept()
                            cutoff=SimpleNamespace(arm=yes,armed=yes,retire=yes)
                            custody.serve(conn,window,cutoff)
                    signal.pause()
                finally:
                    os._exit(2)
            children.append(pid)
        ch.require(os.read(r,1)==b"w")
        pid = os.fork()
        if not pid:
            signal.alarm(10)
            try:
                p = pins(os.getpid())
                planner = party(outer if case=="peer" else root,0)
                drop(52003)
                implementation = ch.issuer_installation(lambda _: planner, yes)
                ch.stage_worker.bind("issuer", implementation)
                with stage_runtime.INSTALLATION("issuer", p) as role:
                    os.write(w,b"i")
                    result = role.serve_issuer(attempt,yes,issue)
                    ch.require(result == (case=="ok") and count == int(case in ("ok","loss")))
                os._exit(0)
            finally:
                os._exit(3)
        children.append(pid)
        os.close(w)
        ch.require(os.read(r,1)==b"i")
        p = pins(pid)
        if case=="deadline":
            p = replace(p,deadline_ns=end-1)
        client = ch.Client(p,party(root,0),yes)
        if case in ("deadline","peer","scope"):
            actual = replace(attempt,nonce=secrets.token_hex(32)) if case=="scope" else attempt
            ch.require(client.current(actual) is False)
        else:
            custody.owner.SOURCE, custody.owner.DIGEST = attempt.source, attempt.digest
            authority = custody.Authority(window,watch_path,
                                          SimpleNamespace(reserve=yes,exclusive=yes),client)
            ch.require(authority.reserve(attempt) is True)
            lost = False
            try:
                with authority.credentials(attempt) as pair:
                    ch.bundle.check_pair(attempt.path,*pair)
                    ch.require(authority.exclusive(attempt))
                    if case=="loss":
                        client.sock.close()
                        ch.require(client.current(attempt) is False)
                        lost = True
            except RuntimeError:
                ch.require(case=="loss" and lost)
            else:
                ch.require(case=="ok")
        ch.require(client.current(attempt) is False)
        try:
            with client.credentials(attempt):
                raise AssertionError
        except RuntimeError:
            pass
        if case == "scope":
            # A mismatched attempt must have failed locally before connect.
            # Close the one waiting listener without sending any request.
            with ch.wire.channel() as sock:
                sock.connect(ch._address(p))
        status=os.waitpid(pid,0)[1]
        children.remove(pid)
        ch.require(status==0)
    finally:
        for pid in children:
            try:
                os.kill(pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid,0)


@unittest.skipUnless(os.getuid()==0,"requires isolated Linux UID fixture")
class Transfer(unittest.TestCase):
    def test_once(self):
        for case in ("ok","scope","peer","deadline","loss"):
            with self.subTest(case=case):
                pid=os.fork()
                if not pid:
                    try:
                        with patch.object(ch,"_placement",lambda *_: None):
                            run(case)
                        os._exit(0)
                    finally:
                        os._exit(1)
                self.assertEqual(os.waitpid(pid,0)[1],0)


class PlannerFinish(unittest.TestCase):
    def test_linode_retirement(self):
        import stage_planner_ports as ports
        live = Mock()
        retired = Mock()
        retired.alive.side_effect=AssertionError("retired process polled")
        pins=SimpleNamespace(owner=live,watch=live,issuer=live,broker=live,attempt=object(),
                             deadline_ns=time.monotonic_ns()+10**9,window=SimpleNamespace(end=time.time()+2))
        peers=SimpleNamespace(linode=retired,planner=Mock(pid=os.getpid()),attempt=pins.attempt,watch=live)
        peer=object.__new__(ports.transport.Planner)
        peer.pins,peer.account,peer.phase,peer.busy,peer.final_ack=peers,"a"*64,None,False,True
        fence=Mock()
        fence.exclusive.return_value=True
        with patch.object(ports.linode,"INSTALLATION",peer),patch.object(ports,"_check",side_effect=RuntimeError):
            self.assertTrue(ports._current(pins,peers,peer.account,fence))
            fence.exclusive.assert_called_once_with(pins.attempt)
            self.assertEqual(live.alive.call_count,4)
            peer.final_ack=False
            with self.assertRaises(RuntimeError):
                ports._current(pins,peers,peer.account,fence)
            self.assertEqual(fence.exclusive.call_count,1)


if __name__=="__main__":
    unittest.main()
