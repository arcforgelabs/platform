import unittest
from unittest.mock import Mock
from reset_provision import *
from reset_types import Refused


class Provision(unittest.TestCase):
    def setUp(self):
        self.want = settings(dict(bound_issuer="https://staff.invalid",public_keys={"id":{"public_key":"fixture"}}),
            "deadbeef-0000-0000-0000-000000000001","1"*64,
            'path "auth/token/revoke-self" { capabilities = ["update"] }')
        self.admin = Mock()
        self.c = Mock()
        for name in ("locked","verified_source_and_subject","begin_once","record_configuration"):
            getattr(self.c,name).return_value=True
        self.admin.policies.return_value=["default"]
        self.mounts={MOUNT_NAME+"/":dict(type="jwt",accessor="test")}
        self.admin.mounts.side_effect=[{"existing/":{}},self.mounts,self.mounts]
        self.admin.roles.return_value=[ROLE]
        self.admin.policy.return_value=self.want[2]
        self.role=dict(self.want[1],token_ttl=300,token_max_ttl=300,token_explicit_max_ttl=300)
        self.admin.read.side_effect=[dict(self.want[0],default_role="",jwks_url="",oidc_discovery_url=""),self.role]

    def test_setup(self):
        self.assertEqual(len(create_once(self.admin,self.want,self.c)),64)
        self.admin.enable_jwt.assert_called_once_with(MOUNT_NAME)
        self.c.record_configuration.assert_called_once()

    def test_existing(self):
        self.admin.mounts.side_effect=[self.mounts]
        with self.assertRaises(Refused):create_once(self.admin,self.want,self.c)
        self.admin.enable_jwt.assert_not_called()

    def test_wrong_subject(self):
        self.role["bound_claims"]={}
        with self.assertRaises(Refused):create_once(self.admin,self.want,self.c)
        self.c.record_configuration.assert_not_called()

    def test_lost_lock(self):
        self.c.locked.return_value=False
        with self.assertRaises(Refused):create_once(self.admin,self.want,self.c)
        self.admin.enable_jwt.assert_not_called()

    def test_boundary(self):
        for index,counts in [(1,(0,0,0)),(3,(1,0,1)),(6,(1,1,2))]:
            self.setUp()
            self.c.locked.side_effect=[True]*index+[False]
            with self.assertRaises(Refused):create_once(self.admin,self.want,self.c)
            self.assertEqual((self.admin.enable_jwt.call_count,self.admin.install_policy.call_count,
                              self.admin.write.call_count),counts)

    def test_receipt(self):
        holder=self.want[1]["bound_claims"]["sub"]
        evidence=verification("fixture",self.want)
        source="1"*40
        address="https://test.invalid"
        proof=dict(evidence,source=source,holder=digest(canonical(holder)))
        p=dict(source=source,holder=proof["holder"],role=self.want[1],issuer=self.want[0]["bound_issuer"],
               bao_address=address,readback=proof["readback"])
        self.assertTrue(confirm(proof,self.want,source,holder,address,p))
        for obj in (p,proof):
            for k in obj:
                saved=obj[k]
                obj[k]="f"*64
                with self.assertRaises(Refused):confirm(proof,self.want,source,holder,address,p)
                obj[k]=saved
