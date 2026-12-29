import http.client
import json
import threading
import time
import unittest
import uuid
from unittest.mock import Mock
import target2_box as b


class LocalTest(unittest.TestCase):
    def setUp(self):
        self.pin = dict(account_id="cmanat", sku="personal", candidate="c"*40, order_id=str(uuid.uuid4()),
                        hold=str(uuid.uuid4()), start=int(time.time())-1, expires=int(time.time())+3590)
        self.data = dict(model=b.pair.MODEL, stream=True, messages=[
            dict(role="system",content="local"), dict(role="user",content=[dict(type="text",text="nonce")])])
        self.server = b.Single(("127.0.0.1",0),b.Local)
        self.addCleanup(self.server.server_close)
        self.server.pin, self.server.credentials = self.pin, {}
        self.server.bearer, self.server.claimed = "a"*64, False
        self.server.exchange = Mock(return_value="first reply\n\ndata: second")
        self.server.timeout = 2

    def post(self, path=b.PATH, **headers):
        worker = threading.Thread(target=self.server.handle_request)
        worker.start()
        client = http.client.HTTPConnection(*self.server.server_address,timeout=3)
        try:
            request = {"Content-Type":"application/json", "Authorization":"Bearer " + self.server.bearer,
                       "Host":"127.0.0.1:18647"}
            client.request("POST", path, json.dumps(self.data), {**request, **headers})
            response = client.getresponse()
            return response.status, response.read().decode()
        finally:
            client.close()
            worker.join()

    def test_local_stream(self):
        code, body = self.post()
        self.assertEqual(code,200)
        first, end, done, empty = body.split("\n\n")
        self.assertEqual((done,empty),("data: [DONE]",""))
        self.assertEqual(json.loads(first[6:])["choices"][0]["delta"]["content"],self.server.exchange.return_value)
        self.assertEqual(json.loads(end[6:])["choices"][0]["finish_reason"],"stop")
        self.assertEqual(self.post(),(400,""))
        self.server.exchange.assert_called_once_with(self.pin,{},"nonce")

    def test_no_general_access(self):
        for headers in [dict(Origin="https://example.invalid"),dict(Host="example.invalid"),
                        dict(Authorization="Bearer wrong"),dict(path="/v1/responses")]:
            self.assertEqual(self.post(**headers),(400,""))
        self.pin["expires"] = 0
        self.assertEqual(self.post(),(400,""))
        self.server.exchange.assert_not_called()

    def test_no_fallback_or_replay(self):
        self.server.exchange.side_effect = ValueError("private")
        self.assertEqual(self.post(),(400,""))
        self.assertEqual(self.post(),(400,""))
        self.server.exchange.assert_called_once()

    def test_no_history_or_other_models(self):
        for key,value in [("model","other"),("stream",False),("n",2),
                          ("messages",self.data["messages"]*2),
                          ("messages",[dict(role="user",content=[dict(type="image")])])]:
            original=self.data[key] if key in self.data else 1
            self.data[key]=value
            self.assertEqual(self.post(),(400,""))
            self.data[key]=original
        self.server.exchange.assert_not_called()
