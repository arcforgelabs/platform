"""Offline frames and state. No process launch, account change, or provider."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
import os
import socket
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import stage_linode_ipc as ipc
import stage_owner as owner


class Test(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        w = ipc.Window("a"*40, "b"*64, 82, now, now+1199)
        a = owner.Attempt(w.source, w.digest, owner.delivery.HOST,
                          owner.delivery.PREFIX+w.digest+".json","c"*64)
        self.p = ipc.Pins(ipc.Party(42,0,0,10),ipc.Party(43,81,81,11),ipc.Party(44,82,82,12),
                          w,a,time.monotonic_ns()+1199*10**9,"e"*64)

    def test_pin(self):
        def user(name):
            uid = 81+["linode","watch","owner","broker","issuer"].index(name.removeprefix("writer-stage-"))
            return NS(pw_uid=uid,pw_gid=uid,pw_dir="/nonexistent",pw_shell="/bin/false")
        p = self.p
        with patch.object(ipc.pwd,"getpwnam",side_effect=user), patch.object(ipc.Party,"alive"):
            self.assertEqual(ipc.validate(p),p.window.check(p.attempt))
            for bad in (replace(p,watch=p.planner),replace(p,deadline_ns=0),
                        replace(p,linode=replace(p.linode,uid=83)),replace(p,account="wrong"),
                        replace(p,watch=replace(p.watch,pidfd=p.linode.pidfd))):
                with self.assertRaises(RuntimeError):
                    ipc.validate(bad)

    def connect(self):
        # Only fixture identities are shared. Exercise real SO_PASSCRED,
        # seqpacket framing, peer credentials and watch-readiness checks.
        def party():
            fd = os.pidfd_open(os.getpid())
            self.addCleanup(os.close,fd)
            return ipc.Party(os.getpid(),os.getuid(),os.getgid(),fd)
        p = self.p = replace(self.p,planner=party(),linode=party(),watch=party(),
                             deadline_ns=time.monotonic_ns()+3*10**9)
        pin = p.window.check(p.attempt)
        validate = patch.object(ipc,"validate",return_value=pin)
        validate.start()
        self.addCleanup(validate.stop)
        groups = patch.object(ipc.os,"getgroups",return_value=[])
        groups.start()
        self.addCleanup(groups.stop)
        a,b = socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        for s in (a,b):
            self.addCleanup(s.close)
            s.setsockopt(socket.SOL_SOCKET,socket.SO_PASSCRED,1)
        self.client,self.server = ipc.Planner(a,p),ipc.Supervisor(b,p)

    def test_phases(self):
        self.connect()
        c,s = self.client,self.server
        waiting = Event()
        receive = s._receive
        final = Event()
        reply = s._reply
        def observe_reply(value):
            if type(value) is list:
                final.set()
            reply(value)
        s._reply = observe_reply
        def observed(end):
            if final.is_set():
                waiting.set()
            return receive(end)
        s._receive = observed
        def serve():
            for phase in ("plan","apply"):
                reservation = s.receive_reservation(s.pin,phase,2)
                recipe = ipc._recipe(phase,s.binding,s.pins.window.end)
                self.assertEqual(reservation[4],ipc.canonical(recipe))
                rows = [dict(id=34,label="private-other",scopes="other",expiry=None)]
                def dispatch(op,args):
                    if op=="inventory":
                        return dict(results=len(rows),pages=1,page=1,data=rows)
                    if op=="issue_once":
                        rows.append(dict(id=65,**recipe))
                        return dict(rows[-1],token="S"*48)
                    if op=="status_once":
                        return 200 if args[1]=="before" else 401
                    if op=="delete_once":
                        rows.pop()
                    return True
                s.serve_once(s.pin,phase,dispatch,2)
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(serve)
            send = c._send
            receipts = []
            def acknowledge(data,end):
                if data[0] == "received":
                    receipts.append(c.phase)
                    self.assertTrue(waiting.wait(1))
                    self.assertFalse(result.done())
                send(data,end)
            c._send = acknowledge
            for phase in ("plan","apply"):
                r = c.reserve(*c._reservation(None if phase=="plan" else "b"*64))
                initial = r.inventory(1)
                self.assertNotIn("private-other",str(initial))
                self.assertNotEqual(initial["data"][0]["id"],34)
                self.assertTrue(r.armed())
                self.assertEqual(r.issue_once()["id"],65)
                self.assertEqual(r.inventory(1)["results"],2)
                self.assertEqual(r.status_once(65,"before"),200)
                self.assertTrue(r.armed())
                self.assertTrue(r.delete_once(65))
                self.assertEqual(initial,r.inventory(1))
                self.assertEqual(r.status_once(65,"after"),401)
                self.assertTrue(r.retired(65))
                self.assertIs(c.final_ack,phase=='apply')
            result.result()
            self.assertEqual(receipts, ["apply"])
            self.assertEqual(c.seq, s.seq)
            with self.assertRaises(RuntimeError):
                r.issue_once()

    def test_wrong_or_missing_final_receipt(self):
        for drop in (False,True):
            self.connect()
            c,s = self.client,self.server
            s.phase = c.phase = "apply"
            s.end = s.pins.deadline_ns
            with ThreadPoolExecutor(1) as pool:
                result = pool.submit(s._retirement_reply)
                ok,nonce = c._receive(c.pins.deadline_ns)
                self.assertIs(ok,True)
                c.seq += 1
                if drop:
                    c.close()
                else:
                    wrong = ("0" if nonce[0] != "0" else "1")+nonce[1:]
                    c._send(["received",wrong],c.pins.deadline_ns)
                with self.assertRaises(RuntimeError):
                    result.result()

    def test_bare_success_is_not_final_receipt(self):
        self.connect()
        c,s = self.client,self.server
        c.phase = s.phase = "apply"
        c.busy = True
        s._send(True,c.pins.deadline_ns)
        with self.assertRaises(RuntimeError):
            c._call("apply","retired",65)
        self.assertFalse(c.final_ack)
        self.assertEqual(c.sock.fileno(),-1)

    def test_watch_loss(self):
        self.connect()
        with patch.object(ipc.select,"select",side_effect=lambda r,w,x,t:([self.p.watch.pidfd],w,[])):
            with self.assertRaises(RuntimeError):
                self.client.reserve(*self.client._reservation(None))
        self.assertEqual(self.client.sock.fileno(),-1)

    def test_wrong_peer(self):
        self.connect()
        self.server.other = replace(self.server.other,pid=os.getpid()+1)
        with self.assertRaises(RuntimeError):
            self.server.receive_reservation(self.server.pin,"plan",1)
        self.assertEqual(self.server.sock.fileno(),-1)

    def test_wrong_request(self):
        self.connect()
        request = list(self.client._reservation(None))
        request[4] = b"{}"
        with self.assertRaises(RuntimeError):
            self.client.reserve(*request)
        self.assertEqual(self.client.sock.fileno(),-1)

    def test_wrong_scope_and_replay(self):
        for what in ("tag","seq","phase"):
            self.connect()
            c,s = self.client,self.server
            values = dict(tag=c.tag,seq=c.seq,phase=c.phase)
            values[what] = {"tag":"0"*64, "seq":-1, "phase":"apply"}[what]
            c.sock.send(ipc.canonical([values["tag"],values["phase"],values["seq"],["reserve",[None]]]))
            with self.assertRaises(RuntimeError):
                s.receive_reservation(s.pin,"plan",1)
            self.assertEqual(s.sock.fileno(),-1)

    def test_no_early_issue(self):
        self.connect()
        c,s = self.client,self.server
        c._send(["reserve",[None]],c.pins.deadline_ns)
        s.receive_reservation(s.pin,"plan",2)
        c.seq += 1
        c._send(["issue_once",[]],c.pins.deadline_ns)
        called=[]
        with self.assertRaises(RuntimeError):
            s.serve_once(s.pin,"plan",lambda *args:called.append(args),2)
        self.assertFalse(called)
        self.assertEqual(s.sock.fileno(),-1)


if __name__=="__main__":
    unittest.main()
