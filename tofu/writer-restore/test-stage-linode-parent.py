"""Only synthetic replies. Block process, provider and OpenBao calls."""
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import stage_linode_parent as parent
import stage_linode_port as port


class Test(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[2]/"scripts/linode/mint-token"
        if not source.is_file():
            source = Path(__file__).resolve().parents[1]/"linode-lease/mint-token"
        self.module = m = ModuleType("offline")
        m.__file__ = str(source)
        exec(compile(source.read_bytes(), str(source), "exec"), m.__dict__)
        self.actions = []
        self.tokens = []
        self.report = object.__new__(parent.witness.Reporter)
        self.report.lost = False
        self.report.sock = Mock()
        self.report.tell = Mock(return_value=True)
        self.enterContext(patch.object(parent.witness, "_connected"))
        self.apis = []
        def login(path):
            self.assertEqual(path,parent.PATH)
            self.actions.append("staff")
            return "fixture"
        self.roles = NS(job_staff_login=login, gateway_login=lambda:"role", openbao_addr=lambda:"fixture")
        l = self.local = Mock(reservation="a"*64, account="b"*64, linode=m)
        for k in ("admitted","pending","claim_login","claim_read","current","bound","isolated",
                  "hard_stop_armed","claim_unwrap","account_verified","finish_once"):
            getattr(l,k).return_value = True
        self.conn = Mock()
        for k in ("ready","consume_once","accept_once","current","acknowledge"):
            getattr(self.conn,k).return_value = True
        self.conn.receive_once.return_value = "w"*24
        l.start_once.side_effect = self.start
        l.staff_channel.side_effect = lambda pin: nullcontext(self.conn)
        self.guard = Mock()
        for k in ("reserve","current","claim_issue","record","claim_delete","verify_absence"):
            getattr(self.guard,k).return_value = True
        l.guard_once.return_value = self.guard
        l.receive_reservation.side_effect = self.receive
        l.serve_once.side_effect = self.serve
        self.expected = parent.PATH
        self.finish = True
        self.status = 200
        for p in (patch.object(parent,"INSTALLATION",l), patch.object(parent.staff,"_mint",return_value=self.roles),
                  patch.object(parent.staff,"_json",side_effect=self.read),
                  patch.object(parent.staff,"_once",side_effect=self.once),
                  patch.object(parent.staff,"_drop",side_effect=self.drop),
                  patch.object(parent.staff.provider,"_quiet"), patch.object(parent.os,"getresuid",return_value=(0,)*3),
                  patch.object(parent.os,"geteuid",return_value=80), patch.object(parent.os,"getresgid",return_value=(81,)*3),
                  patch.object(parent.os,"getegid",return_value=81),patch.object(parent.os,"getgroups",return_value=[]),
                  patch.object(parent.os.path,"samestat",return_value=True),
                  patch.object(m.Api,"request",self.api), patch.object(port,"HTTPSConnection"),
                  patch.object(parent.staff.subprocess,"run",side_effect=AssertionError)):
            p.start()
            self.addCleanup(p.stop)
        port.HTTPSConnection.return_value.getresponse.side_effect=lambda:NS(status=self.status)


    def read(self,mint,args,auth):
        if args[0]=="read":
            self.assertEqual(args[1],parent.PATH)
            self.actions.append("read")
            return dict(wrap_info=dict(token="w"*24,accessor="a"*16))
        return dict(data=dict(request_path=self.expected,approved=False))

    def once(self,mint,args,token):
        if args[0]=="unwrap":
            self.actions.append("unwrap")
            return NS(returncode=0,stdout=json.dumps(dict(data=dict(data=dict(token="t"*48),metadata=dict(version=1)))))
        self.actions.append("authorize")
        return NS(returncode=0)

    def drop(self,mint,t):
        self.actions.append("drop")
        return True

    @contextmanager
    def start(self,reservation):
        self.actions.append("start")
        now = int(time.time())
        self.guard.end = now+1199
        self.local.pins = NS(window=NS(start=now,end=self.guard.end,check=lambda a:"b"*64),
                             attempt=NS(source="4"*40,digest="5"*64,nonce="6"*64),
                             deadline_ns=time.monotonic_ns()+1199*10**9)
        self.local.pins.watch = self.report.watch = Mock()
        self.report.pin = self.local.pins.window.check(self.local.pins.attempt)
        self.local.reports.return_value = nullcontext(self.report)
        yield self.conn

    def receive(self,pin,phase,left):
        mode = "read_only" if phase=="plan" else "read_write"
        binding = parent._Window(self.local).binding
        expiry = datetime.fromtimestamp(self.guard.end,timezone.utc).replace(tzinfo=None).isoformat()
        data = dict(label=f"writer-2059-{phase}-{binding}",expiry=expiry,
                    scopes=f"firewall:{mode} linodes:{mode}")
        return parent.MINT_SHA256,self.local.account,binding,phase,parent.canonical(data),None if phase=="plan" else "1"*64

    def api(self,api,method,path,*args):
        self.apis.append(api)
        if method == "GET":
            return dict(page=1, pages=1, results=len(self.tokens), data=list(self.tokens))
        self.actions.append(method)
        if method=="POST":
            self.status = 200
            self.tokens.append(dict(args[0],id=66))
            return dict(args[0],id=66,token="s"*48)
        if method=="DELETE":
            self.tokens.clear()
            self.status = 401
            return {}
        raise AssertionError

    def serve(self,pin,phase,dispatch,left):
        dispatch("inventory",(1,))
        row=dispatch("issue_once",())
        self.assertEqual(set(row),{"id","token","scopes","expiry","label"})
        if not self.finish:
            raise EOFError
        dispatch("inventory",(1,))
        dispatch("status_once",(66,"before"))
        dispatch("delete_once",(66,))
        dispatch("inventory",(1,))
        dispatch("status_once",(66,"after"))
        return dispatch("retired",(66,))

    def run_private(self):
        with patch.object(parent.os,"getresuid",return_value=(80,)*3):
            return parent.run()

    def test_human_first(self):
        self.assertTrue(parent.approve())
        self.assertEqual(self.actions, ["staff","read","authorize","drop","drop","start"])
        self.assertTrue(self.run_private())
        self.assertEqual(self.actions[6:],["unwrap","POST","DELETE","POST","DELETE"])
        self.assertTrue(all(not x.config for x in self.apis))
        self.local.claim_unwrap.return_value=False
        self.assertFalse(self.run_private())
        self.assertEqual(self.actions.count("unwrap"),1)

    def test_reports_are_ordered_and_redacted(self):
        self.assertTrue(parent.approve())
        self.assertTrue(self.run_private())
        self.assertEqual([c.args[:2] for c in self.report.tell.call_args_list],
                         [(s, event) for s in ("linode-plan", "linode-apply")
                          for event, kind in parent.witness.EVENTS[s]])
        self.assertNotIn("s"*48, repr(self.report.tell.call_args_list))
        self.local.reports.assert_called_once_with(self.local.pins)

    def test_missing_reservation_prevents_issue(self):
        self.assertTrue(parent.approve())
        self.report.tell.return_value = False
        self.assertFalse(self.run_private())
        self.assertNotIn("POST", self.actions)

    def test_report_loss_after_issue_still_deletes(self):
        self.assertTrue(parent.approve())
        def lose(subject, event, value):
            if event == "issued":
                self.report.lost = True
            return not self.report.lost
        self.report.tell.side_effect = lose
        self.assertFalse(self.run_private())
        self.assertEqual(self.actions.count("POST"), 1)
        self.assertEqual(self.actions.count("DELETE"), 1)
        self.assertFalse(self.tokens)

    def test_wrong_authority(self):
        self.expected="kv-admin/data/cloudflare/master"
        self.assertFalse(parent.approve())
        self.assertNotIn("authorize",self.actions)
        self.assertNotIn("start",self.actions)

    def test_disconnected(self):
        self.assertTrue(parent.approve())
        self.finish=False
        self.assertFalse(self.run_private())
        self.assertEqual(self.actions[6:],["unwrap","POST","DELETE"])
        self.guard.verify_absence.assert_called_once_with(66)
        self.local.hold.assert_called_once()

    def test_expired(self):
        self.assertTrue(parent.approve())
        self.local.pins.deadline_ns=0
        self.assertFalse(self.run_private())
        self.assertNotIn("unwrap",self.actions)

    def test_missing_watchdog(self):
        self.assertTrue(parent.approve())
        self.local.hard_stop_armed.return_value=False
        self.assertFalse(self.run_private())
        self.assertNotIn("unwrap",self.actions)

    def test_changed_deadline(self):
        self.assertTrue(parent.approve())
        def drift(*args):
            self.local.pins.deadline_ns += 1000
            return self.receive(*args)
        self.local.receive_reservation.side_effect=drift
        self.assertFalse(self.run_private())
        self.assertNotIn("POST",self.actions)

    def test_unmatched_kv_version(self):
        self.assertTrue(parent.approve())
        self.local.account_verified.return_value=False
        self.assertFalse(self.run_private())
        self.assertNotIn("POST",self.actions)
        self.conn.acknowledge.assert_not_called()

    def test_lost_handoff(self):
        self.conn.consume_once.side_effect=TimeoutError
        self.assertFalse(parent.approve())
        self.assertEqual(self.actions.count("drop"),3)
        self.conn.accept_once.assert_not_called()


if __name__=="__main__":
    unittest.main()
