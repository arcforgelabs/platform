from dataclasses import replace
import base64
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import uuid

import console_journal as j
import dispatch_fence as f
import test_private_review
import test_staff_scope
import attended_start as a
import proof_setup
import console_cloud_proof as cloud


class Start(unittest.TestCase):
    def setUp(self):
        self.now = int(time.time())
        self.enterContext(patch("time.time", side_effect=lambda: self.now))
        self.enterContext(patch("time.sleep", side_effect=lambda d: setattr(self,"now",self.now+d)))
        fixture = test_private_review.Review()
        fixture.setUp()
        user = test_staff_scope.Staff()
        user.setUp()
        self.plan = fixture.plan
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        params = root, "a"*64, "b"*64, bytes(range(32))
        f.provision(*params, targets=(j.TARGET,))
        auth = f.Authority(*params)
        j.install(auth)
        lease = self.enterContext(auth.exclusive(params[2],j.reservation(fixture.order),target=j.TARGET))
        self.o = replace(fixture.order, pause_id=lease.pause_id,generation=lease.generation)
        self.key = a.attempt(self.o)
        self.owner = owner = Mock()
        owner.openbao_address.return_value = "https://prod-forge-openbao.tail652898.ts.net:8200"
        owner.enrolled_subject.return_value = user.subject
        for check in (owner.reviewed,owner.current,owner.verified_staff_setup,
                      owner.revocation_verified,owner.matches_start):
            check.return_value = True
        self.staff = s = Mock()
        s.NoRedirect = runpy.run_path("scripts/openbao/staff-login.py")["NoRedirect"]
        self.receiver = a.Decision(owner, s)
        self.store = j.Journal(auth,lease.attempt,self.receiver.verify_start,None,lease=lease)
        self.assertTrue(self.store.prepare_once(self.o))
        self.claims = dict(user.claims,auth_time=self.now+1,iat=self.now+2,exp=self.now+302)
        self.dev = dict(device_code="fixture",user_code="ABCD-1234",interval=5,expires_in=300,
                        verification_uri_complete=a.scope.ISSUER+"/device?user_code=ABCD-1234")
        def post(op,issuer,path,fields):
            if path == "auth/device":
                return 200,self.dev
            payload = base64.urlsafe_b64encode(j.encoded(self.claims)).decode().strip("=")
            return 200,dict(access_token="fixture."+payload+".fixture")
        s.post.side_effect = post
        self.bao = dict(request_id=str(uuid.uuid4()),auth=dict(user.auth,client_token="fixture"))
        s.bao.side_effect = [j.encoded(self.bao),b""]
        self.job = dict(id=21,run_id=20,run_attempt=1,head_sha="e"*40,name="authorize",
                        labels=["ubuntu-24.04"],status="waiting")
        self.run = dict(id=20,head_branch="main",head_sha="e"*40,path=cloud.PATH,
                        event="workflow_dispatch",run_attempt=1,status="waiting",
                        repository=dict(full_name=cloud.REPO,id=1409878220,owner=dict(id=283047083)))
        self.settings = dict(use_default=True,use_immutable_subject=True,
                             sub_claim_prefix="repo:arcforgelabs@283047083/platform@1409878220")
        self.b = cloud.Binding(self.o.scope,"sha256:"+"4"*64,"5"*32,"e"*40,20,21,self.now+200)
        self.args = (self.o,self.b.image,self.b.instance,self.run,dict(total_count=1,jobs=[self.job]))

    def request(self):
        self.receiver.request(self.store,self.o,self.plan)

    def test_actual_journal_once(self):
        self.request()
        self.assertEqual(self.staff.bao.call_args.args[0],["token","revoke","-self"])
        self.assertEqual(self.store.approval_binding(self.key),self.receiver.proof[2])
        scope = proof_setup.review(self.b,*self.args,self.settings)
        self.assertEqual(scope["role"]["bound_subject"],scope["subject"])
        self.assertEqual(scope["custom_claims"]["run_id"],"20")
        self.run.update(status="in_progress")
        self.job.update(status="in_progress",runner_group_name="GitHub Actions",runner_group_id=0)
        pending = self.b.issue(*self.args)
        self.run.update(status="completed",conclusion="success")
        self.job.update(status="completed",conclusion="success")
        self.owner.authenticated_delivery.return_value = pending.finish(*self.args,
            "Console proof SHA-256 "+a.digest(j.encoded(pending.record())))
        self.assertTrue(self.store.consume_and_start(self.o,self.key))
        self.assertFalse(self.store.consume_and_start(self.o,self.key))
        self.assertEqual(len(self.store.approval_receipt(self.key)),64)

    def test_rejects_unrelated_account_and_revokes(self):
        self.claims["sub"] = str(uuid.uuid4())
        with self.assertRaises(ValueError):
            self.request()
        self.assertEqual(self.staff.bao.call_args.args[0],["token","revoke","-self"])
        self.assertFalse(self.store.started(self.key))

    def test_missing_denial(self):
        self.owner.revocation_verified.return_value = False
        with self.assertRaises(ValueError):
            self.request()
        with self.assertRaises(ValueError):
            self.store.consume_and_start(self.o,self.key)
        self.assertFalse(self.store.started(self.key))

    def test_wrong_environment(self):
        with self.assertRaises(ValueError):
            proof_setup.review(self.b,*self.args,dict(self.settings,use_immutable_subject=False))

    def test_no_other_device_link(self):
        self.dev["verification_uri_complete"] = "https://example.invalid/"
        with self.assertRaises(ValueError):
            self.request()
        self.owner.display.assert_not_called()
