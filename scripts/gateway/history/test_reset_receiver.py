import unittest
from unittest.mock import Mock
import test_reset_record
from reset_receiver import ACTION, CLIENT, POLICY, Receiver, role_spec
from reset_types import Refused


class Tests(unittest.TestCase):
    def setUp(self):
        t = self.t = test_reset_record.Reset("test_seal")
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.staff = Mock()
        self.staff.verify_configuration.return_value = True
        self.holder = "deadbeef-0000-0000-0000-000000000001"
        self.receipt = dict(subject=self.holder,holder=self.holder,action=ACTION,
            manifest=t.binding,request_id="deadbeef-0000-0000-0000-000000000002",
            authenticated_at=126,challenge="9"*64,expires=150,policy=POLICY,client=CLIENT,revoked=True)
        self.staff.request_once.return_value = self.receipt
        t.owner.ready_for_staff.return_value = True
        t.owner.begin_staff.return_value = True
        t.owner.merges_open.return_value = True
        t.owner.clock.side_effect = [125,126]
        def keep(binding,journal,proof,deadline):
            t.owner.verified_staff_proof.return_value = proof
            t.owner.clock.side_effect = None
            t.owner.clock.return_value = 127
            return True
        t.owner.record_staff.side_effect = keep
        self.r = Receiver(t.record,t.owner,self.staff,self.holder)

    def test_exact(self):
        t = self.t
        self.r.accept(t.raw)
        self.assertFalse(t.record.db.execute("SELECT 1 FROM claim").fetchone())
        t.owner.merges_open.return_value = False
        self.r.consume(t.raw)
        with self.assertRaises(Refused):
            self.r.consume(t.raw)
        with self.assertRaises(Refused):
            Receiver(t.record,t.owner,self.staff,self.holder).accept(t.raw)
        self.staff.request_once.assert_called_once()

    def test_ordinary_role_refused(self):
        self.receipt["action"]="prod-forge-gateway/role-run"
        with self.assertRaises(Refused):
            self.r.accept(self.t.raw)

    def test_wrong_manifest(self):
        self.receipt["manifest"]="a"*64
        with self.assertRaises(Refused):
            self.r.accept(self.t.raw)

    def test_cached(self):
        self.receipt["authenticated_at"]=125
        with self.assertRaises(Refused):
            self.r.accept(self.t.raw)

    def test_revocation(self):
        self.receipt["revoked"]=False
        with self.assertRaises(Refused):
            self.r.accept(self.t.raw)

    def test_late_expiry(self):
        t = self.t
        self.r.accept(t.raw)
        t.owner.clock.side_effect=[128,128,128,128,150]
        with self.assertRaises(Refused):
            self.r.consume(t.raw)
        self.assertIsNone(t.record.db.execute("SELECT 1 FROM claim").fetchone())

    def test_policy(self):
        spec = role_spec(self.t.binding,self.holder)
        self.assertEqual(spec["bound_claims"]["gateway_history_action"],ACTION)
        self.assertEqual(spec["bound_claims"]["sub"],self.holder)
        self.assertEqual(spec["bound_claims"]["gateway_history_holder"],self.holder)
        self.assertEqual(spec["token_policies"],[POLICY])
        self.staff.verify_configuration.return_value=False
        with self.assertRaises(Refused):
            self.r.accept(self.t.raw)
        self.staff.request_once.assert_not_called()
