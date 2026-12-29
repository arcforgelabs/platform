import json
import sqlite3
import unittest
import uuid
from unittest.mock import Mock, patch

import target2_day as d
import target2_pair as pair


def uid():
    return str(uuid.uuid4())


class Day(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.p = dict(account_id="cmanat", ai_project=d.PROJECT, ai_key_id="key_fixture", start=600, expires=4200,
                      hourly_e8=1000000, hold_e8=22000000)
        self.r = Mock(db=db, pin=self.p, digest="a"*64)
        self.authority = Mock()
        self.authority.now_ms.return_value = d.DAY
        self.authority.authoritative_time.return_value = True
        self.authority.exclusive_text_key.return_value = True
        self.grant, self.rid = uid(),uid()
        self.row = (json.dumps([self.grant]), "cmanat", None, None)
        self.r.wallet._row.return_value = self.row
        pair.prepare(db)
        d.daily_fx.pin(db, fetch_rate=lambda: b'{"base":"USD","quote":"AUD","date":"1970-01-01","rate":1.5}',
                       clock=lambda: 610000)
        with patch("time.time_ns",return_value=620000000000):
            d.prepare(self.r)
            self.held = d.quote(self.r,self.grant,self.rid,d.MODEL,1024,512)
        self.assertEqual(self.held,15000000)
        self.r.wallet._row.return_value = self.row[:2] + (uid(),None)
        with db:
            db.execute("INSERT INTO target2_call VALUES(1,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (self.r.digest,self.grant,self.rid,uid(),self.held,700,d.PROJECT,"key_fixture",d.MODEL,
                     "req_fixture","resp_fixture",38,12,4))
        self.usage = dict(object="organization.usage.completions.result",api_key_id="key_fixture",
                          project_id=d.PROJECT,model=d.MODEL,batch=False,num_model_requests=1,
                          input_tokens=38,output_tokens=12,input_cached_tokens=4)
        self.cost = dict(object="organization.costs.result",project_id=d.PROJECT,api_key_id="key_fixture",
                         line_item="tokens",amount=dict(currency="usd",value=0.00001))
        fetch = patch("supplier_reader._get",side_effect=self.fetch)
        self.get=fetch.start()
        self.addCleanup(fetch.stop)

    def fetch(self,token,path):
        row = self.usage if "/usage/" in path else self.cost
        return json.dumps(dict(object="page",has_more=False,data=[
            dict(object="bucket",start_time=0,end_time=86400,results=[row])]))

    def test_closed_once_at_the_original_rate(self):
        result=d.closed_day(self.r,self.authority)
        self.assertEqual(result["final_aud_e8"],1500)
        self.assertEqual(d.closed_day(self.r,self.authority),result)
        self.cost["amount"]["value"]=0.00002
        self.assertRaises(pair.Closed,d.closed_day,self.r,self.authority)
        self.assertEqual(self.r.db.execute("SELECT amount_e8 FROM target2_day").fetchall(),[(1500,)])

    def test_no_unfinished_or_mismatched_day(self):
        self.authority.now_ms.return_value=d.DAY-1
        self.assertRaises(pair.Closed,d.closed_day,self.r,self.authority)
        self.get.assert_not_called()
        self.authority.now_ms.return_value=d.DAY
        for field,value in dict(num_model_requests=2,api_key_id="foreign",output_tokens=11).items():
            with patch.dict(self.usage,{field:value}):
                self.assertRaises(pair.Closed,d.closed_day,self.r,self.authority)
        for value in [0,0.100001]:
            self.cost["amount"]["value"]=value
            self.assertRaises(pair.Closed,d.closed_day,self.r,self.authority)
        self.assertEqual(self.r.db.execute("SELECT * FROM target2_day").fetchall(),[])

    def test_ambiguous_dispatch_keeps_hold(self):
        with self.r.db:
            self.r.db.execute("UPDATE target2_call SET generation=NULL")
        self.assertRaises(pair.Closed,d.closed_day,self.r,self.authority)
        self.get.assert_not_called()

    def test_rate_must_predate_the_persisted_dispatch_second(self):
        self.r.wallet._row.return_value = self.row
        with self.r.db:
            self.r.db.execute("UPDATE daily_fx SET observed=700100")
        with patch("time.time_ns",return_value=700600000000):
            self.assertRaises(ValueError,d.quote,self.r,self.grant,self.rid,d.MODEL,1024,512)
        with patch("time.time_ns",return_value=701000000000):
            self.assertEqual(d.quote(self.r,self.grant,self.rid,d.MODEL,1024,512),self.held)

    def test_no_boundary_crossing(self):
        self.p.update(start=85000, expires=88600)
        self.assertRaises(pair.Closed,d.prepare,self.r)
