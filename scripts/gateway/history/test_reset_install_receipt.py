import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
import reset_install_receipt as r
from reset_types import Refused,decode
import test_reset_provision as fixture


class Setup(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.enterContext(patch.object(r,"ROOT",self.folder))
        self.owner=Mock()
        self.owner.locked.return_value=True
        self.owner.setup_authorized.return_value=True
        self.owner.verified_installed_source.return_value="1"*40
        f=fixture.Provision()
        f.setUp()
        self.desired=f.want
        self.owner.independent_staff_subject.return_value=self.desired[1]["bound_claims"]["sub"]
        self.job=r.Ceremony(self.owner,self.desired)
        self.record=r.verification("test",self.desired)

    def test_writes(self):
        def append(name,data,locked):
            self.assertTrue(locked())
            with (self.folder/name).open("xb") as f:f.write(data)
        with patch.object(r,"append",append):
            self.assertTrue(self.job.begin_once())
            with self.assertRaises(FileExistsError):r.Ceremony(self.owner,self.desired).begin_once()
            with self.assertRaises(Refused):self.job.record_configuration(dict(self.record,accessor="other"))
            self.assertTrue(self.job.record_configuration(self.record))
            with self.assertRaises(Refused):self.job.begin_once()
            self.assertEqual(decode((self.folder/"provisioned.json").read_bytes())["accessor"],"test")

    def test_changed(self):
        self.owner.setup_authorized.return_value=False
        with self.assertRaises(Refused):self.job.begin_once()
        self.owner.independent_staff_subject.return_value="other"
        with self.assertRaises(Refused):r.Ceremony(self.owner,self.desired)

    def test_identity_only(self):
        from reset_types import HOST
        subject=self.owner.independent_staff_subject.return_value
        info=dict(target=HOST,journal="installer",source="1"*40,staff_subject=subject,
                  job="00000000-0000-0000-0000-000000000002",proof_sha256="e"*64)
        rows=[dict(info,event="start"),dict(info,event="end",result="done",exit=0)]
        def item(addr,**data):
            data.update(realm_id="staff")
            return dict(mode="managed",address=addr,change=dict(actions=["no-op"],before=data,after=data))
        plan=dict(resource_changes=[
            item('keycloak_user.staff["samuel"]',username="samuel",enabled=True,id=subject),
            item("keycloak_openid_client.gateway_history[0]",client_id="openbao-gateway-history",id="fixture"),
            item('keycloak_openid_hardcoded_claim_protocol_mapper.gateway_history["gateway_history_holder"]',
                 client_id="fixture",claim_name="gateway_history_holder",claim_value=subject)])
        def verify():
            return r.corroborate_subject(rows,"installer","1"*40,plan,"no-op")
        self.assertEqual(verify(),subject)
        for obj,key,bad in [(rows[0],"staff_subject","other"),(rows[1],"exit",1),(rows[1],"job","other"),
                            (plan["resource_changes"][0]["change"]["after"],"enabled",False),
                            (plan["resource_changes"][2]["change"]["after"],"claim_value","other")]:
            old=obj[key]
            obj[key]=bad
            with self.assertRaises(Refused):verify()
            obj[key]=old
