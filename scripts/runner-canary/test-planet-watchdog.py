"""Local timing and fault checks. No service or credential access."""
import importlib
from dataclasses import asdict, replace
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import planet_watchdog as w
import planet_rotation as p
from planet_observer import LoginProbe, Observer
from planet_cutoff import Target, Inventory, Parent
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from datetime import datetime, timezone


class Guard(importlib.import_module("test-planet-rotation").Rotation):
    def setUp(self):
        super().setUp()
        self.now = self.order.start
        self.pair = w.Pair(self.order.installation,"2"*64,"3"*64,self.ref,self.now,self.now+1800)
        self.issuer = Ed25519PrivateKey.generate()
        self.observer = self.signer
        self.orders = {}
        self.sent = []
        self.removed = []
        self.deny = None
        self.stop = False
        self.placements = []

    def proof(self, key, event, pin, slot, nonce):
        order = self.orders.get(slot)
        statement = dict(event=event,pair=pin,slot=slot,nonce=nonce,
                         order=None if order is None else w.digest(asdict(order)))
        return key.sign(w.DOMAIN + (b"denied" if self.deny == event else w.canonical(statement)))

    def offer(self, pin, slot):
        op,lane = w.PHASES[slot]
        start = self.orders[slot-1].start if slot in (1,4) else self.now
        order = replace(self.order,operation=op,lane=lane,run="123" if slot<3 else "124",
                        start=start,end=self.now+(8 if lane=="admission" else 30),authorization=str(slot+5)*64)
        self.orders[slot] = order
        return order

    def deliver(self, slot, order, data):
        self.assertEqual(set(data),{k for k,_ in p.SLOTS[order.operation,order.lane]})
        self.sent.append(slot)
        return True

    def service(self):
        pub = lambda key: key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
        service = w.Service(self.pair,replace(self.cfg,token=self.reader,witness=LoginProbe(self.pair,self.cfg)),pub(self.issuer),pub(self.observer),
                            lambda *args:self.proof(self.issuer,*args),lambda *args:self.proof(self.observer,*args),
                            self.offer,self.deliver,lambda *args:self.removed.append(args),lambda:self.stop,
                            lambda *args:self.placements.append(args) is None,self.attest)
        self.enterContext(patch.object(w,"SERVICE",service))
        self.enterContext(patch.object(p,"CONFIG",None))
        self.enterContext(patch.object(w.time,"time",lambda:self.now))
        self.enterContext(patch.object(w.time,"sleep",lambda _:setattr(self,"now",self.now+4)))
        self.enterContext(patch.object(p,"_login"))
        return service

    def test_guard_full_pair(self):
        self.service()
        self.assertTrue(w.serve())
        self.assertEqual(self.sent,list(range(5)))
        self.assertEqual(len(self.posts),14)
        self.assertEqual(len(self.placements),1)
        self.assertEqual(len(self.removed),1)
        self.assertTrue((self.cfg.directory/"parent-denied").exists())
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(len(self.removed),1)
        self.assertEqual(len(self.posts),14)

    def test_guard_lost_response(self):
        self.service()
        def dropped():
            reply = self.response()
            if self.posts == ["approver"] and self.conn.request.call_args.args[0]=="POST":
                raise TimeoutError()
            return reply
        self.conn.getresponse.side_effect = dropped
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,["approver"])
        self.assertEqual(self.sent,[])
        self.assertEqual(len(self.removed),1)
        self.assertFalse((self.cfg.directory/"closed-0").exists())

    def test_guard_recover_crash(self):
        service = self.service()
        guard = w.Watchdog(service)
        w.record(guard.root,"pair",asdict(self.pair))
        w.record(guard.root,"pair-placed",dict(pair=guard.pin))
        guard.armed=True
        with patch.object(p,"CONFIG",guard.provider):
            guard._offer(0,[],self.offer(guard.pin,0))
        self.now += 600
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,["approver","approver"])
        self.assertEqual(self.sent,[0])
        self.assertEqual(len(self.removed),1)
        self.assertFalse((guard.root/"closed-0").exists())

    def test_guard_no_unsettled_write(self):
        self.service()
        self.deny = "reset-settled-approver"
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,["approver"])
        self.assertEqual(len(self.removed),1)
        self.assertEqual(self.sent,[0])

    def test_guard_no_second_create_run(self):
        self.service()
        old = self.offer
        def wrong(pin,slot):
            row = old(pin,slot)
            return replace(row,run="125") if slot==1 else row
        with patch.object(w,"SERVICE",replace(w.SERVICE,next_order=wrong)),self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.sent,[0])
        self.assertEqual(len(self.removed),1)

    def test_guard_parent_proof_required(self):
        self.service()
        self.deny = "parent-absent-and-token-denied"
        self.stop = True
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,[])
        self.assertEqual(len(self.removed),1)
        self.assertFalse((self.cfg.directory/"parent-denied").exists())

    def test_guard_setup_failure(self):
        self.service()
        self.deny = "parent-cutoff-armed"
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,[])
        self.assertEqual(len(self.removed),1)
        self.assertTrue((self.cfg.directory/"parent-denied").exists())
        self.assertEqual(self.placements,[])

    def test_guard_long_admission_refused(self):
        self.service()
        def late(pin,slot):
            return replace(self.offer(pin,slot),end=self.now+30)
        with patch.object(w,"SERVICE",replace(w.SERVICE,next_order=late)),self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,[])
        self.assertEqual(len(self.removed),1)

    def test_guard_wrong_token_pair(self):
        self.service()
        with patch.object(w,"SERVICE",replace(w.SERVICE,attest_token=lambda _,ref,n:self.attest("0"*64,ref,n))),self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,[])
        self.assertEqual(len(self.removed),1)

    def control(self):
        service = self.service()
        t = Target(self.pair,self.identity,"pilot-2059-pair","db1","grant1",self.now-5,
                   self.pair.end,self.roles[0],self.branch,self.host)
        inventory = Inventory(t,"/example/cli")
        root = Path(self.enterContext(TemporaryDirectory()))
        parent = Parent(inventory,root,self.reader,service.observer_key)
        observer = Observer(inventory=Inventory(t,"/example/observer"),active=parent.active,
                            challenge_armed=parent.challenge_armed,challenge=parent.challenge,denied=parent.denied,
                            status=service.provider.witness.status,load=lambda pin,i:self.orders[i],
                            sign=self.observer.sign)
        self.deletions = []
        self.lookup_id = self.identity
        self.scope = "connect_production_branch"
        self.truncated = False
        def cli(path,args):
            if args[0]=="service-token":
                self.assertEqual(args[1:],["delete",self.identity])
                self.deletions.append(args)
                return b""
            if "?" in args[1]:
                return json.dumps(dict(type="list",current_page=1,total_count=int(self.truncated),data=[],
                                       next_page=None,prev_page=None,next_page_url=None,prev_page_url=None))
            iso = lambda epoch:datetime.fromtimestamp(epoch,timezone.utc).isoformat()
            return json.dumps(dict(id=self.lookup_id,name=t.token_name,created_at=iso(t.issued),expires_at=iso(t.expires),
                  service_token_accesses=[dict(id="grant1",access=self.scope,resource_name="arcforge-runner-jobs",
                    resource_id="db1",resource_type="Database",resource=dict(id="db1",name="arcforge-runner-jobs",deleted_at=None))]))
        self.enterContext(patch("planet_cutoff._command",side_effect=cli))
        def request():
            row = self.response()
            if self.deletions:
                row.status = 401
                row.read = lambda _:b'{"error":"unauthorized"}'
            return row
        self.conn.getresponse.side_effect = request
        self.enterContext(patch.object(w,"SERVICE",replace(service,observer=observer.prove,attest_token=observer.token,
                                                          provider=replace(service.provider,token=parent.reader),place=parent.place,
                                                          remove_parent=parent.remove)))
        return parent

    def test_exact_owner_observer_pair(self):
        parent = self.control()
        parent.arm()
        with self.assertRaises(RuntimeError):
            parent.reader(parent.pin,self.ref)
        self.assertTrue(w.serve())
        self.assertEqual(len(self.deletions),1)
        self.assertEqual(self.sent,[0,1,2,3,4])
        self.assertTrue(parent.denied())
        self.truncated=True
        with self.assertRaises(RuntimeError):
            parent.denied()

    def test_owner_scope_changed(self):
        parent = self.control()
        self.scope = "read_database"
        with self.assertRaises(RuntimeError):
            parent.run(lambda _:False)
        self.assertEqual(self.posts,[])
        self.assertEqual(len(self.deletions),1)
        self.assertFalse((parent.root/"placed").exists())

    def test_owner_finally_on_drift_still_confirms_denial(self):
        parent = self.control()
        def drift(_):
            self.scope = "read_database"
            return False
        parent.run(drift)
        self.assertEqual(len(self.deletions),1)
        self.assertTrue(parent.denied())
        self.assertTrue(parent.remove(parent.pin,self.ref))
        self.assertEqual(len(self.deletions),1)

    def test_owner_wrong_identity_never_deleted(self):
        parent = self.control()
        self.lookup_id = "unrelated"
        with self.assertRaises(RuntimeError):
            parent.run(lambda _:False)
        self.assertFalse(self.deletions)

    def test_owner_withdrawn_scope_stops_place(self):
        parent = self.control()
        parent.arm()
        nonce = "3"*64
        parent.challenge_armed(parent.pin,nonce)
        sig = self.proof(self.observer,"parent-cutoff-armed",parent.pin,-1,nonce)
        self.scope = "read_database"
        with self.assertRaises(RuntimeError):
            parent.place(parent.pin,self.ref,nonce,sig)
        self.assertFalse((parent.root/"placed").exists())
        self.assertTrue(parent.remove(parent.pin,self.ref))

    def test_acknowledged_post_sql_failure_still_resets_once(self):
        parent = self.control()
        parent.arm()
        p._login.side_effect=TimeoutError()
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,["approver","approver"])
        self.assertEqual(len(self.deletions),1)
        self.assertTrue(parent.denied())
        self.assertEqual(self.sent,[])
        root = self.cfg.directory
        self.assertTrue((root/"rotate-123-admission-approver-issue-returned").exists())
        self.assertTrue((root/"rotate-123-admission-approver-cleanup-returned").exists())
        self.assertFalse((root/"closed-0").exists())
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(len(self.posts),2)
        self.assertEqual(len(self.deletions),1)

    def test_lost_issue_ambiguous_stops_at_parent(self):
        parent = self.control()
        parent.arm()
        original = self.conn.getresponse.side_effect
        def lost():
            reply = original()
            if self.conn.request.call_args.args[0]=="POST":
                raise TimeoutError()
            return reply
        self.conn.getresponse.side_effect=lost
        with self.assertRaises(RuntimeError):
            w.serve()
        self.assertEqual(self.posts,["approver"])
        self.assertEqual(len(self.deletions),1)
        p._login.assert_not_called()
        self.assertFalse((self.cfg.directory/"rotate-123-admission-approver-issue-returned").exists())
        self.assertFalse((self.cfg.directory/"closed-0").exists())
