import base64
import unittest
from unittest.mock import Mock,patch
from reset_staff import StaffExchange
from reset_receiver import CLIENT, MOUNT, ROLE, POLICY, ACTION, role_spec
from reset_types import Refused, canonical
import test_reset_record


class Exchange(unittest.TestCase):
    def setUp(self):
        t = test_reset_record.Reset("test_seal")
        t.setUp()
        self.addCleanup(t.doCleanups)
        o = self.owner = t.owner
        o.holder = "deadbeef-0000-0000-0000-000000000001"
        o.private_ca.return_value = None
        o.pinned_addresses.return_value = ("https://staff.invalid","https://bao.invalid")
        o.verify_staff_pins.return_value = True
        o.request_deadline.return_value = 149
        o.read_role_spec.return_value = role_spec(t.binding,o.holder)
        def pending(binding,challenge,expires):
            o.current_request.return_value = challenge
            return True
        o.bind_device.side_effect = pending
        o.consume_device.return_value = True
        self.args = CLIENT,MOUNT,ROLE,t.raw,t.binding
        self.login = Mock()
        self.exchange = StaffExchange(o,self.login)
        self.enterContext(patch("reset_staff.urllib.request.build_opener"))
        self.enterContext(patch("reset_staff.ssl.create_default_context"))
        self.enterContext(patch("reset_staff.time.sleep"))
        self.enterContext(patch("reset_staff.time.time",side_effect=[125,126,126,126,126,126,126,126]))
        payload = base64.urlsafe_b64encode(canonical(dict(iss="https://staff.invalid",
            sub=o.holder,azp=CLIENT,auth_time=126,exp=145))).decode()
        self.login.post.side_effect = [(200,dict(verification_uri_complete="https://staff.invalid/verify",
            device_code="fixture",expires_in=20)),(200,dict(access_token="fixture."+payload+".fixture"))]
        self.auth = dict(metadata=dict(action=ACTION,private_subject=o.holder,configured_holder=o.holder),
                         policies=[POLICY],token_policies=[POLICY],client_token="fixture")
        self.login.bao.side_effect = lambda args,*rest: canonical(dict(auth=self.auth,
            request_id="deadbeef-0000-0000-0000-000000000002")) if args[0]=="write" else b""

    def test_exact(self):
        receipt=self.exchange.request_once(*self.args)
        self.assertEqual(receipt["challenge"],self.owner.current_request.return_value)
        self.assertEqual(receipt["expires"],145)
        self.assertEqual(self.login.bao.call_args.args[0],["token","revoke","-self"])
        self.assertNotIn("fixture",str(receipt))
        with self.assertRaises(Refused):
            self.exchange.request_once(*self.args)

    def test_wrong_action(self):
        self.auth["metadata"]["action"]="prod-forge-gateway/role-run"
        with self.assertRaises(Refused):
            self.exchange.request_once(*self.args)
        self.assertEqual(self.login.bao.call_args.args[0],["token","revoke","-self"])
        self.owner.consume_device.assert_not_called()

    def test_wrong_request(self):
        self.owner.current_request.side_effect=["wrong"]
        with self.assertRaises(Refused):
            self.exchange.request_once(*self.args)
        self.owner.deliver_private.assert_not_called()

    def test_cleanup_required(self):
        original=self.login.bao.side_effect
        self.login.bao.side_effect=[original(["write"]),RuntimeError()]
        with self.assertRaises(RuntimeError):
            self.exchange.request_once(*self.args)
        self.owner.consume_device.assert_not_called()
