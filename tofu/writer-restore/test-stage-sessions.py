"""Network-free checks of the disabled operator adapter."""
from contextlib import nullcontext
from dataclasses import replace
import json
import time
import unittest
from unittest.mock import Mock, patch

import stage_sessions as api


class Sessions(unittest.TestCase):
    def setUp(self):
        now = int(time.time())
        window = api.custody.Window("b"*40, "c"*64, 65534, now-1, now+1200)
        self.attempt = api.custody.owner.Attempt(window.source, window.digest, api.delivery.HOST,
            api.delivery.PREFIX + window.digest + ".json", "d"*64)
        self.ledger = Mock()
        self.ledger.authorize.side_effect = lambda *args: nullcontext("t"*40)
        self.ledger.current.return_value = self.ledger.issued.return_value = True
        self.issuer = api.Issuer(window, "a"*32, self.ledger)
        self.connect = self.enterContext(patch.object(api, "HTTPSConnection", debuglevel=0))
        self.conn = self.connect.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.reply.read.side_effect = [
            json.dumps(dict(success=True, errors=[], result=dict(accessKeyId=k*32,
                secretAccessKey=s*64, sessionToken=t*40))).encode()
            for k,s,t in [("b","c","w"),("d","e","r")]]

    def test_only_two_exact_requests(self):
        with self.issuer.credentials(self.attempt) as grant:
            self.assertEqual(grant.reader.token, "r"*40)
            self.assertNotIn(grant.writer.secret, repr(grant))
        self.assertEqual(self.ledger.issued.call_count, 2)
        self.assertEqual(self.conn.request.call_count, 2)
        for i, (actions, ttl) in enumerate([(["GetObject","PutObject","DeleteObject"],1140),
                                             (["GetObject"],1100)]):
            method, path, data, headers = self.conn.request.call_args_list[i].args
            self.assertEqual((method, path), ("POST", api.ENDPOINT))
            self.assertEqual(json.loads(data), dict(actions=actions, ttlSeconds=ttl,
                bucket="arcforge-platform-tfstate-writer-restore", parentAccessKeyId="a"*32,
                objects=["boot/" + self.attempt.digest + ".json"]))
            self.assertEqual(self.ledger.authorize.call_args_list[i].args[-1], data)
            self.assertEqual(self.ledger.issued.call_args_list[i].args[2], data)
            self.assertIsNone(self.connect.call_args_list[i].kwargs["context"].keylog_filename)
        with self.assertRaises(RuntimeError), self.issuer.credentials(self.attempt):
            self.fail("reissued")

    def test_reject_parent_and_every_field_collision_before_disclosure(self):
        from itertools import combinations
        # Include every alias inside and across responses, plus every parent alias.
        keys = ["accessKeyId", "secretAccessKey", "sessionToken"]
        for left, right in combinations(range(7), 2):
            with self.subTest(left=left, right=right):
                fields = ["t"*40] + [char*40 for char in "jklmno"]
                fields[right] = fields[left]
                issuer = api.Issuer(self.issuer.window, self.issuer.parent_id, self.ledger)
                self.ledger.reset_mock()
                self.reply.read.side_effect = [
                    json.dumps(dict(success=True, errors=[],
                                    result=dict(zip(keys, fields[i:i+3])))).encode()
                    for i in (1, 4)]
                with self.assertRaises(RuntimeError), issuer.credentials(self.attempt):
                    self.fail("aliased credential")
                self.assertEqual(self.ledger.issued.call_count, int(right >= 4))
                for call in self.ledger.issued.call_args_list:
                    self.assertEqual(call.args[3], api.sha256(fields[1].encode()).hexdigest())
                    self.assertTrue(all(value not in repr(call) for value in fields))

    def test_drift(self):
        with self.assertRaises(RuntimeError), self.issuer.credentials(replace(self.attempt,path="/other")):
            self.fail("wrong object")
        self.connect.assert_not_called()

    def test_no_fallback(self):
        self.reply.status = 302
        with self.assertRaises(RuntimeError), self.issuer.credentials(self.attempt):
            self.fail("redirect")
        self.conn.request.assert_called_once()
        self.ledger.issued.assert_not_called()

    def test_cutoff(self):
        self.ledger.issued.return_value = False
        with self.assertRaises(RuntimeError), self.issuer.credentials(self.attempt):
            self.fail("unacknowledged grant")
        self.conn.request.assert_called_once()
