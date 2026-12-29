import json
import sqlite3
import time
import unittest
import uuid
from unittest.mock import Mock
import target2_pair as t


def uid():
    return str(uuid.uuid4())


class Trial(unittest.TestCase):
    def setUp(self):
        self.p = dict(account_id="cmanat", order_id=uid(), hold=uid(), candidate="a"*40, sku="personal", hold_e8=10000, hourly_e8=200,
                      start=int(time.time())-1, expires=int(time.time())+3500, ai_project=t.PROJECT, ai_key_id="key_fixture")
        self.creds = dict(client_id="fixtureclient123", client_secret="fixturesecret123")
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        t.prepare(self.db)
        self.runtime = Mock(pin=self.p, db=self.db, digest="b"*64)
        self.runtime.wallet._row.return_value = (json.dumps([uid()]),"cmanat",None,None)
        self.runtime.wallet._funds.return_value = self.runtime.wallet._row.return_value[0]
        self.reserve, self.custody = Mock(return_value=uid()), Mock(return_value="test-only")
        self.reply = dict(object="response",status="completed",error=None,model=t.MODEL,id="resp_fixture",
                          output=[dict(type="message",role="assistant",status="completed",
                                       content=[dict(type="output_text",text="fixture answer")])],
                          usage=dict(input_tokens=31,output_tokens=10,total_tokens=41,input_tokens_details=dict(cached_tokens=3)))
        self.post = Mock(return_value=("req_fixture",self.reply))
        self.id = uid()
        self.ready = dict(order=self.p["order_id"], op="ready",hold=self.p["hold"],candidate="a"*40,expires=self.p["expires"]*1000)
        self.ask = dict(op="respond",id=self.id,text="fixture question")
        self.socket = Mock()
        self.socket.getstatus.return_value=101
        self.socket.getsubprotocol.return_value=None
        self.dial = Mock(return_value=self.socket)

    def dispatch(self):
        self.socket.recv.side_effect = [json.dumps(self.ready),json.dumps(self.ask)]
        t.gateway(self.runtime,self.creds,self.reserve,self.custody,dial=self.dial,post=self.post)

    def test_bound_receipt_before_delivery(self):
        def check(wire):
            self.assertFalse(self.db.in_transaction)
            row = self.db.execute("SELECT provider_request,generation,input_tokens,output_tokens,cached FROM target2_call").fetchone()
            self.assertEqual(row, ("req_fixture","resp_fixture",31,10,3))
            self.assertEqual(json.loads(wire),dict(op="reply",id=self.id,text="fixture answer"))
        self.socket.send.side_effect=check
        self.dispatch()
        self.socket.send.assert_called_once()
        self.assertEqual(self.dial.call_args.args[0],"wss://platform.arcforge.au/api/runner/target2-pair")
        self.assertEqual(self.dial.call_args.kwargs["redirect_limit"],0)
        dumped = " ".join(self.db.iterdump())
        for private in ("fixture answer","fixture question","test-only",self.creds["client_secret"]):
            self.assertNotIn(private,dumped)
        self.assertRaises(t.Closed,self.dispatch)
        self.post.assert_called_once()

    def test_lost_reply_blocks_different_request_after_restart(self):
        self.post.side_effect=TimeoutError("private fixture")
        with self.assertRaises(t.Closed) as issue:
            self.dispatch()
        self.assertIsNone(issue.exception.__context__)
        t.prepare(self.db)
        self.ask["id"]=uid()
        self.assertRaises(t.Closed,self.dispatch)
        self.post.assert_called_once()
        self.socket.send.assert_not_called()
        self.assertEqual(self.db.execute("SELECT generation FROM target2_call").fetchone(),(None,))

    def test_foreign_hold_extra_fields_and_expiry(self):
        self.ready["hold"]=uid()
        self.assertRaises(t.Closed,self.dispatch)
        self.ready["hold"]=self.p["hold"]
        self.ask["url"]="https://example.invalid"
        self.assertRaises(t.Closed,self.dispatch)
        self.ask.pop("url")
        self.p["expires"]=0
        self.assertRaises(t.Closed,self.dispatch)
        self.reserve.assert_not_called()
        self.post.assert_not_called()

    def test_stop_during_custody_and_stale_peer(self):
        self.runtime.wallet.private_route.side_effect=[None,ValueError()]
        self.assertRaises(t.Closed,self.dispatch)
        self.post.assert_not_called()
        self.socket.send.assert_not_called()

    def test_stop_after_provider_records_usage_but_does_not_deliver(self):
        self.runtime.wallet.check_active.side_effect=[None,None,ValueError()]
        self.assertRaises(t.Closed,self.dispatch)
        self.socket.send.assert_not_called()
        self.assertEqual(self.db.execute("SELECT generation FROM target2_call").fetchone(),("resp_fixture",))

    def test_mismatched_usage_remains_pending(self):
        self.reply["usage"]["input_tokens_details"]["cached_tokens"]=32
        self.assertRaises(t.Closed,self.dispatch)
        self.socket.send.assert_not_called()
        self.assertEqual(self.db.execute("SELECT generation FROM target2_call").fetchone(),(None,))

    def test_held_amount_and_refreshed_payment(self):
        self.runtime.wallet._funds.return_value = json.dumps([uid()])
        self.assertRaises(t.Closed, self.dispatch)
        self.reserve.assert_not_called()
        self.runtime.wallet._funds.return_value = self.runtime.wallet._row.return_value[0]
        self.reserve = t.reserve
        self.p["hold_e8"] = 200
        self.assertRaises(t.Closed, self.dispatch)
        self.custody.assert_not_called()
        self.p["hold_e8"] = 10000
        self.dispatch()
        self.assertEqual(self.db.execute("SELECT allocated_e8 FROM target2_call").fetchone(), (9800,))

    def test_box_only_accepts_its_answer(self):
        def recv():
            if not self.socket.send.called:
                return json.dumps(self.ready)
            req=json.loads(self.socket.send.call_args.args[0])
            self.assertEqual(set(req),{"op","id","text"})
            return json.dumps(dict(op="reply",id=req["id"],text="fixture answer"))
        self.socket.recv.side_effect=recv
        self.assertEqual(t.box(self.p,self.creds,"question",dial=self.dial),"fixture answer")
        self.assertEqual(self.dial.call_args.args[0],"wss://platform.arcforge.au/api/target2/box-pair")
        self.socket.recv.side_effect=[json.dumps(self.ready),json.dumps(dict(op="reply",id=uid(),text="wrong"))]
        self.assertRaises(t.Closed,t.box,self.p,self.creds,"question",dial=self.dial)

    def test_reject_redirect_and_denied_reservation(self):
        self.socket.getstatus.return_value=302
        self.assertRaises(t.Closed,self.dispatch)
        self.socket.getstatus.return_value=101
        self.reserve.side_effect=ValueError()
        self.assertRaises(t.Closed,self.dispatch)
        self.custody.assert_not_called()
        self.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
