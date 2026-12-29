import time
import unittest
from unittest.mock import Mock, patch
from test_service import Identity, GROUP, ORIGIN
from approval.qualification import create, COOKIE


class Check(unittest.TestCase):
    def setUp(self):
        self.provider = Mock()
        self.provider.redirect.return_value = "https://arcforgelabs.cloudflareaccess.com/"
        self.subject = "9" * 64
        self.end = int(time.time()) + 300
        self.app = create(self.provider, self.subject, self.end)
        self.client = self.app.test_client()

    def start(self):
        r = self.client.post("/check", base_url=ORIGIN, headers={"Origin": ORIGIN})
        self.assertEqual(r.status_code, 303)
        request = self.provider.redirect.call_args.args[0]
        self.provider.verify.return_value = Identity(request, "a"*64, self.subject, (GROUP,), self.end)
        return self.client.get_cookie(COOKIE, domain=ORIGIN[8:]).value

    def finish(self):
        return self.client.post("/saml/acs", base_url=ORIGIN, data={"SAMLResponse": "fixture"}).status_code

    def test_once(self):
        page = self.client.get("/check", base_url=ORIGIN)
        self.assertEqual(page.headers["Referrer-Policy"], "same-origin")
        cookie = self.start()
        self.assertEqual(self.finish(), 200)
        self.client.set_cookie(COOKIE, cookie, domain=ORIGIN[8:])
        self.assertEqual(self.finish(), 409)
        self.provider.verify.assert_called_once()

    def test_denied(self):
        for field, wrong in (("subject","8"*64), ("groups",()), ("request","wrong"), ("until",0)):
            self.start()
            self.provider.verify.return_value = Identity(**{**vars(self.provider.verify.return_value),field:wrong})
            self.assertEqual(self.finish(), 409)
        self.start()
        self.provider.verify.side_effect = ValueError()
        self.assertEqual(self.finish(), 409)

    def test_expired_restart_and_isolation(self):
        self.assertEqual(self.client.post("/check", base_url=ORIGIN).status_code, 409)
        cookie = self.start()
        with patch("time.time", return_value=self.end+1):
            self.assertEqual(self.finish(), 409)
        self.client = create(self.provider, self.subject, self.end).test_client()
        self.client.set_cookie(COOKIE, cookie, domain=ORIGIN[8:])
        self.assertEqual(self.finish(), 409)
        self.assertEqual({r.rule for r in self.app.url_map.iter_rules()}, {"/check","/saml/acs"})
        self.provider.verify.assert_not_called()
