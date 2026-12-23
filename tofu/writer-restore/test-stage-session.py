"""Planner wiring with synthetic capabilities. No credentials, provider or service."""
from contextlib import contextmanager
from dataclasses import replace
import os
from threading import Lock
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import stage_session as s


class Test(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        window = s.custody.Window("a"*40,"b"*64,82,now,now+1199)
        attempt = s.owner.Attempt(window.source,window.digest,s.owner.delivery.HOST,
                                  s.owner.delivery.PREFIX+window.digest+".json","c"*64)
        def party(n):
            return s.ipc.Party(os.getpid() if not n else os.getpid()+n,n,n,90+n)
        self.p = p = s.ipc.Pins(party(1),party(2),party(3),party(4),window,attempt,
                                time.monotonic_ns()+1199*10**9)
        self.q = q = s.transport.Pins(party(0),party(5),p.watch,window,attempt,p.deadline_ns,"d"*64)
        self.peer = peer = object.__new__(s.transport.Planner)
        peer.phase, peer.account, peer.pins, peer.seq, peer.busy = "plan", q.account, q, 0, False
        self.ports = s.Ports(s.link.Pins(window.source,window.digest,"/core","e"*64,"f"*64,
                              "1"*64,window.end),object(),b"socket",object(),object(),
                              NS(verified=lambda:True),object())
        self.session = s.Session(q.account,NS(quote=lambda:None),NS(sign_exact=lambda:None),self.execution)
        self.events = []
        self.receive = object()
        for ctx in (patch.object(s,"_ONCE",Lock()), patch.object(s.transport,"validate",return_value=window.check(attempt)),
                    patch.object(s.transport.Planner,"_check"), patch.object(s.ipc.Party,"alive"),
                    patch.object(s.os,"getresuid",return_value=(0,)*3),patch.object(s.os,"getresgid",return_value=(0,)*3),
                    patch.object(s.os,"getgroups",return_value=[]),patch.object(s.native,"locked",return_value=(7,8)),
                    patch.object(s.owner,"deliver",self.deliver)):
            ctx.start()
            self.addCleanup(ctx.stop)

    @contextmanager
    def execution(self,pins,peers,receive):
        self.assertIs(receive,self.receive)
        self.events.append("enter")
        try:
            yield self.ports
        finally:
            self.events.append("exit")

    @contextmanager
    def accept(self):
        self.events.append("accept")
        yield self.peer
        self.events.append("close")

    def deliver(self):
        self.events.append("deliver")
        planner = s.owner.PLAN_LINK
        self.assertIs(s.owner.AUTHORITY.window,self.p.window)
        self.assertIs(planner,s.native.INSTALLATION)
        self.assertIs(s.link.SPEND,planner.policy)
        self.assertIs(s.link.SPEND.executor.linode.site,self.peer)
        self.assertIs(s.link.SPEND.executor.local,self.ports.execution)
        self.assertEqual(s.link.SPEND.public_key,s.purchase.KEY)
        planner.attempt, planner.authority = self.p.attempt, s.owner.AUTHORITY
        planner.completed = planner.consumed = planner.closed = True
        s.link.SPEND.executor.spent = True
        self.peer.phase = None
        return True

    def go(self):
        return self.session.run_once(self.p,self.q,self.receive,self.accept)

    def test_bound_and_one_use(self):
        self.assertIs(self.go(),True)
        self.assertEqual(self.events,["enter","accept","deliver","close","exit"])
        s._clean()
        with self.assertRaises(RuntimeError):
            self.go()

    def test_wrong_account(self):
        self.q = replace(self.q,account="f"*64)
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertFalse(self.events)

    def test_wrong_bundle(self):
        self.ports = replace(self.ports,link_pins=replace(self.ports.link_pins,bundle="e"*64))
        with self.assertRaises(RuntimeError):
            self.go()
        self.assertEqual(self.events,["enter","exit"])

    def test_false_success(self):
        with patch.object(s.owner,"deliver",return_value=True), self.assertRaises(RuntimeError):
            self.go()
        s._clean()

    def test_interruption(self):
        with patch.object(s.owner,"deliver",side_effect=EOFError), self.assertRaises(EOFError):
            self.go()
        s._clean()
        with self.assertRaises(RuntimeError):
            self.go()


if __name__=="__main__":
    unittest.main()
