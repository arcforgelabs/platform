import unittest
from unittest.mock import Mock
from reset_history_admin import HistoryAdmin
from reset_provision import MOUNT_NAME, PREFIX, ROLE_PATH, POLICY
from reset_types import Refused


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.transport=Mock(return_value=True)
        self.locked=Mock(return_value=True)
        self.want=({"issuer":"test"},{"role":"test"},"test")
        self.a=HistoryAdmin(self.transport,self.want,self.locked)

    def test_only_once(self):
        self.a.enable_jwt(MOUNT_NAME)
        self.a.write(PREFIX+"config",self.want[0])
        self.a.install_policy(POLICY,self.want[2])
        self.a.write(ROLE_PATH,self.want[1])
        with self.assertRaises(Refused):self.a.enable_jwt(MOUNT_NAME)
        self.assertEqual(self.transport.call_count,4)

    def test_ambiguous(self):
        self.transport.return_value=None
        with self.assertRaises(Refused):self.a.enable_jwt(MOUNT_NAME)
        with self.assertRaises(Refused):self.a.write(PREFIX+"config",self.want[0])
        self.transport.assert_called_once()

    def test_lost_lock(self):
        self.locked.side_effect=[True,False,True]
        with self.assertRaises(Refused):self.a.enable_jwt(MOUNT_NAME)
        with self.assertRaises(Refused):self.a.write(PREFIX+"config",self.want[0])
        self.transport.assert_called_once()

    def test_other(self):
        with self.assertRaises(Refused):self.a.read("other")
        with self.assertRaises(Refused):self.a.roles("other")
        with self.assertRaises(Refused):self.a.policy("other")
        with self.assertRaises(Refused):self.a.write(ROLE_PATH,self.want[1])
        self.transport.assert_not_called()

    def test_mutated(self):
        self.a.enable_jwt(MOUNT_NAME)
        self.want[0]["issuer"]="other"
        with self.assertRaises(Refused):self.a.write(PREFIX+"config",self.want[0])
        self.transport.assert_called_once()

    def test_envelope(self):
        self.transport.return_value={"data":{"keys":["default"]}}
        self.assertEqual(self.a.policies(),["default"])
        self.transport.return_value={"data":{"token/":{"type":"token"}}}
        self.assertEqual(self.a.mounts(),{"token/":{"type":"token"}})

    def test_bad_reply_stops_attempt(self):
        for reply in (None,{},{"keys":["x"]},{"data":[]},{"data":{"other":1}},
                      {"errors":["failed"],"data":{"keys":["x"]}},
                      *({"data":{"keys":value}} for value in
                        ([],[""],["x","x"],[True],"x",[" x"],["a\nb"],None))):
            with self.subTest(reply=reply):
                transport=Mock(return_value=reply)
                owner=HistoryAdmin(transport,self.want,self.locked)
                with self.assertRaises(Refused):owner.policies()
                with self.assertRaises(Refused):owner.enable_jwt(MOUNT_NAME)
                transport.assert_called_once()
