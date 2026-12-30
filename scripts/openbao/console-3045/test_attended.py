"""Offline fixtures. No account, network or deployment."""
import base64
from contextlib import nullcontext
from dataclasses import fields, replace
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import attended as cmd


class Approval(unittest.TestCase):
    def setUp(self):
        self.argv = ["console-3045-apply", cmd.SOURCE, cmd.JOURNAL]
        self.now = 100
        self.enterContext(patch.object(cmd.time, "time", side_effect=lambda: self.now))
        self.enterContext(patch.object(cmd.time, "monotonic", side_effect=lambda: self.now))
        self.enterContext(patch.object(cmd.time, "sleep", side_effect=self.tick))
        self.enterContext(patch.object(cmd.urllib.request, "build_opener"))
        self.staff = Mock()
        self.staff.post.side_effect = self.post
        self.staff.bao.side_effect = self.bao
        self.holder = "12e0ff31-2a01-46c2-9f5c-8221339f568a"
        self.claims = dict(sub=self.holder, console_3045_holder=self.holder, azp=cmd.CLIENT,
                           console_3045_action=cmd.ACTION, console_3045_release=cmd.SOURCE,
                           iss=cmd.ISSUER, exp=405, iat=105, auth_time=101)
        self.meta = dict(private_subject=self.holder, configured_holder=self.holder,
                         action=cmd.ACTION, release=cmd.SOURCE)
        self.job = j = Mock()
        j.exclusive_session.return_value = nullcontext(j)
        j.enrolled_subject.return_value = self.holder
        j.openbao_address.return_value = "https://prod-forge-openbao.tail652898.ts.net:8200"
        j.installed.return_value = "1"*40
        j.engine.return_value = "2"*64
        j.configuration.return_value = "3"*64
        j.state.return_value = "4"*64
        j.independent_review.return_value = "5"*64
        j.pause.return_value = "733341ec-98c9-4c36-ac79-4647cdc659ef"
        j.generation.return_value = 2
        self.plan = Mock()
        self.plan.read.return_value = b"private saved plan"
        self.plan.apply.return_value = 0
        j.sealed_plan.return_value = nullcontext(self.plan)
        for name in ("current", "record_review", "bind_once", "consume_and_start", "record_exit",
                     "verify_and_retire", "close_verified"):
            getattr(j, name).return_value = True

    def tick(self, seconds):
        self.now += seconds

    def post(self, op, issuer, endpoint, payload):
        self.assertEqual(issuer, cmd.ISSUER)
        self.assertEqual(payload["client_id"], cmd.CLIENT)
        if endpoint == "auth/device":
            return 200, dict(device_code="fixture", user_code="TEST-ONLY", expires_in=300,
                             verification_uri_complete=issuer + "/device?user_code=TEST-ONLY")
        self.assertEqual(payload["device_code"], "fixture")
        data = base64.urlsafe_b64encode(json.dumps(self.claims).encode()).decode()
        return 200, dict(access_token=f"fixture.{data}.fixture")

    def bao(self, args, body, env):
        if args[0] == "token":
            self.assertEqual(args, ["token", "revoke", "-self"])
            self.assertEqual(env["BAO_TOKEN"], "ephemeral")
            return b""
        self.assertEqual(args[2], "auth/jwt-console-3045/login")
        self.assertEqual(json.loads(body)["role"], "console-3045")
        return json.dumps(dict(request_id="4e293fad-b79a-488a-a994-af812c6b01b2",
                               auth=dict(metadata=self.meta, client_token="ephemeral",
                                         token_policies=["console-3045-auth"],
                                         policies=["console-3045-auth"]))).encode()

    def held(self):
        with self.assertRaisesRegex(ValueError, "release held"):
            cmd.execute(self.job, self.staff, self.argv)
        self.job.close_verified.assert_not_called()

    def test_bound_saved_plan(self):
        self.assertEqual(cmd.execute(self.job, self.staff, self.argv), "verified")
        scope = self.job.record_review.call_args.args[0]
        self.assertEqual(self.job.bind_once.call_args.args[0], scope.binding)
        self.assertEqual(self.job.consume_and_start.call_args.args[0], scope)
        self.assertEqual(self.job.consume_and_start.call_args.args[-1], 401)
        self.plan.apply.assert_called_once_with(self.plan.read.return_value)
        for field in fields(scope):
            value = getattr(scope, field.name)
            other = 3 if type(value) is int else "a" + value[1:] if value[0] != "a" else "b" + value[1:]
            self.assertNotEqual(replace(scope, **{field.name: other}).binding, scope.binding)

    def test_no_alternate_command(self):
        self.argv[1] = "e"*40
        self.held()
        self.job.exclusive_session.assert_not_called()

    def test_old_role_and_stale_or_unrelated_proofs_denied(self):
        for bad in (dict(azp="openbao-gateway-role"), dict(console_3045_release="a"*40),
                    dict(iat=100), dict(iat=106), dict(exp=406),
                    dict(auth_time=100), dict(exp=104), dict(sub="other"), dict(auth_time=True)):
            with self.subTest(bad=bad), patch.dict(self.claims, bad):
                self.now = 100
                self.held()
                self.assertEqual(self.staff.bao.call_args.args[0], ["token", "revoke", "-self"])
        self.job.consume_and_start.assert_not_called()

    def test_no_display_before_binding(self):
        self.job.bind_once.return_value = False
        self.held()
        self.job.display.assert_not_called()

    def test_changed_plan(self):
        self.plan.read.side_effect = [b"plan A", b"plan B"]
        self.held()
        self.job.consume_and_start.assert_not_called()

    def test_unconfirmed_start_or_expiry_blocks_writer(self):
        for answer in (False, True):
            self.now = 100
            def consume(*args):
                if answer:
                    self.tick(300)
                return answer
            self.job.consume_and_start.side_effect = consume
            self.held()
        self.plan.apply.assert_not_called()

    def test_uncertain_apply_never_retried(self):
        self.plan.apply.side_effect = RuntimeError("private")
        self.held()
        self.plan.apply.assert_called_once()
        self.assertEqual(self.job.record_exit.call_args.args[-1], 1)

    def test_postchecks_hold(self):
        self.job.verify_and_retire.return_value = False
        self.held()
        self.plan.apply.assert_called_once()

    def test_no_reuse_after_denial(self):
        self.staff.post.side_effect = [self.post(None, cmd.ISSUER, "auth/device", dict(client_id=cmd.CLIENT)),
                                       (400, {"error": "access_denied"})]
        self.held()
        self.staff.bao.assert_not_called()
        self.job.consume_and_start.assert_not_called()

    def test_revoke_must_succeed(self):
        self.staff.bao.side_effect = [self.bao(["write", "", "auth/jwt-console-3045/login"],
                                              '{"role":"console-3045"}', {}), SystemExit("private")]
        self.held()
        self.job.consume_and_start.assert_not_called()

    def test_inert_client_and_revocation_only(self):
        role = json.loads((HERE / "role.json").read_text())
        self.assertEqual(role["bound_claims"]["console_3045_release"], cmd.SOURCE)
        self.assertEqual(role["bound_claims"]["console_3045_action"], cmd.ACTION)
        self.assertEqual(role["bound_audiences"], [cmd.CLIENT])
        self.assertTrue(role["token_no_default_policy"])
        self.assertEqual(role["token_policies"], ["console-3045-auth"])
        client = (HERE / "staff.tf.example").read_text()
        self.assertRegex(client, r"\benabled\s+= false")
        for expected in (cmd.SOURCE, cmd.ACTION, cmd.CLIENT, 'keycloak_user.staff["samuel"].id'):
            self.assertIn(expected, client)
        self.assertEqual((HERE / "console-3045-auth.hcl").read_text().splitlines()[1:],
                         ['path "auth/token/revoke-self" { capabilities = ["update"] }'])


if __name__ == "__main__":
    unittest.main()
