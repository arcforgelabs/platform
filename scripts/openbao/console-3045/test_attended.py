"""Offline fixtures. No account, network or deployment."""
import base64
from contextlib import nullcontext
from dataclasses import fields, replace
import json
import os
import runpy
import tempfile
from functools import partial
from types import SimpleNamespace
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import attended as cmd
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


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
        j.private_job.return_value = nullcontext(j)
        gateway = HERE.parents[2] / "ansible/roles/gateway-runner/files"
        j.direct = SimpleNamespace(**runpy.run_path(str(gateway / "platform-role-direct")))
        j.role = role = SimpleNamespace(**runpy.run_path(str(gateway / "platform-role-self")))
        folder = self.enterContext(tempfile.TemporaryDirectory())
        role.host_lock = partial(role.host_lock, lock_dir=folder)
        role.installed_source = Mock()
        role.installed_source().selected.return_value = "1"*40
        self.status = dict(source="1"*40, activation="verified", installed_floor="1"*40,
                           full_role_success="1"*40, dependencies=dict.fromkeys(
                               ("source-owner", "github-reader", "source-reader", "role-target", "runner-config"),
                               "present"))
        role.installed_status = Mock(return_value=self.status)
        self.units = Mock(return_value=SimpleNamespace(stdout=b""))
        self.prior = Mock()
        ns = j.direct.console_3045_session.__wrapped__.__globals__
        self.enterContext(patch.dict(ns, console_3045_prior=self.prior, subprocess=SimpleNamespace(run=self.units)))
        self.approval_type = j.direct.Console3045Approval
        j.direct.Console3045Approval = Mock(return_value=j)
        j.enrolled_subject.return_value = self.holder
        j.openbao_address.return_value = "https://prod-forge-openbao.tail652898.ts.net:8200"
        j.installed.return_value = "1"*40
        j.engine.return_value = "2"*64
        j.configuration.return_value = "3"*64
        j.state.return_value = "4"*64
        j.review_evidence.side_effect = lambda rendered, target, plan: dict(
            target=target, plan=plan, source=cmd.SOURCE, confirmation=cmd.CONFIRMATION, stack=cmd.STACK,
            before=dict(worker="73b1be93f0a8b4ef31140eb451bed6a4c76e340c2623cd6bb0d8357bfe976a33",
                        assets="c43b81057c21c7dadfd47105aff94dc78b2ac00ba93e96e85bfb6bf90a969873"),
            after=dict(worker="75b417f154c814eff55eeb95f9a605374d2c49d38629be1505b65b68d16b98dc",
                       assets="448f5c258f43f9f001c8d95d6931e1f05159641abdc9603f70ea9174430e9b6c"),
            changes={"cloudflare_workers_script.console": "update"}, unchanged_resources=8,
            unchanged_bindings=45, unchanged_registrations=4, refresh_records=3)
        self.reviewer = Ed25519PrivateKey.generate()
        public = self.reviewer.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.enterContext(patch.object(cmd, "REVIEW_PUBLIC_KEY", public))
        j.independent_review.side_effect = lambda report, statement: self.reviewer.sign(statement)
        j.pause.return_value = "733341ec-98c9-4c36-ac79-4647cdc659ef"
        j.generation.return_value = 2
        self.plan = Mock()
        self.plan.read.return_value = b"private saved plan"
        self.plan.apply.return_value = 0
        j.sealed_plan.return_value = nullcontext(self.plan)
        for name in ("current", "record_review", "bind_once", "consume_and_start", "record_exit",
                     "close_verified"):
            getattr(j, name).return_value = True

        # Digest of the private postcheck record.
        j.verify_and_retire.return_value = "6"*64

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

    def locks(self):
        role = self.job.role
        return (role.TOOLS_LOCK, "console", "order-runner-console", role.ROLE_LOCK)

    def released(self):
        for name in self.locks():
            os.close(self.job.role.host_lock(name, wait=0))

    def test_contention_precedes_private_access_and_releases_partial_locks(self):
        for name in self.locks():
            with self.subTest(lock=name):
                fd = self.job.role.host_lock(name, wait=0)
                try:
                    self.held()
                finally:
                    os.close(fd)
                self.released()
        self.job.private_job.assert_not_called()
        self.staff.post.assert_not_called()

    def test_exclusion_through_close(self):
        def blocked(*args):
            for name in self.locks():
                with self.assertRaises(self.job.role.Refused):
                    os.close(self.job.role.host_lock(name, wait=0))
            return True
        self.job.record_review.side_effect = blocked
        self.job.consume_and_start.side_effect = blocked
        self.job.verify_and_retire.side_effect = lambda *_: blocked() and "6"*64
        self.job.close_verified.side_effect = blocked
        self.assertEqual(cmd.execute(self.job, self.staff, self.argv), "verified")
        self.prior.assert_called_once_with(self.job.journals)
        self.released()

    def test_active_unit_invalid_prior_or_incomplete_activation(self):
        self.units.return_value.stdout = b"active"
        self.held()
        self.units.return_value.stdout = b""
        self.prior.side_effect = ValueError()
        self.held()
        self.prior.side_effect = None
        for key in self.status:
            with self.subTest(key=key), patch.dict(self.status, {key: "missing"}):
                self.held()
        self.job.private_job.assert_not_called()
        self.staff.post.assert_not_called()
        self.released()

    def test_changed_installation_during_sign_in(self):
        self.job.display.side_effect = lambda *args: self.status.update(installed_floor="9"*40)
        self.held()
        self.job.consume_and_start.assert_not_called()
        self.plan.apply.assert_not_called()
        self.released()

    def test_bound_saved_plan(self):
        self.assertEqual(cmd.execute(self.job, self.staff, self.argv), "verified")
        scope = self.job.record_review.call_args.args[0]
        self.assertEqual(self.job.bind_once.call_args.args[0], scope.binding)
        self.assertEqual(self.job.consume_and_start.call_args.args[0], scope)
        self.assertEqual(self.job.consume_and_start.call_args.args[-1], 401)
        self.plan.apply.assert_called_once_with(self.plan.read.return_value)
        self.job.review_evidence.assert_called_once_with(
            self.plan.show.return_value, scope.review_target, scope.plan)
        self.job.independent_review.assert_called_once()
        report, statement = self.job.independent_review.call_args.args
        self.assertEqual(report, cmd.review_request(
            self.job.review_evidence.side_effect(None, scope.review_target, scope.plan), scope))
        values = json.loads(statement)
        self.assertEqual(values["report"], cmd.digest(report))
        self.assertEqual(values["target"], scope.review_target)
        self.assertEqual(values["plan"], scope.plan)
        self.assertEqual(scope.review, cmd.digest(statement + self.reviewer.sign(statement)))
        for field in fields(scope):
            value = getattr(scope, field.name)
            other = 3 if type(value) is int else "a" + value[1:] if value[0] != "a" else "b" + value[1:]
            self.assertNotEqual(replace(scope, **{field.name: other}).binding, scope.binding)

    def native(self, history):
        def append(account, row, *, durable):
            self.assertTrue(durable)
            history.append(dict(row, at="test"))
        journals = SimpleNamespace(journal_file=lambda account: None,
                                   journal_entries=lambda account, strict: list(history),
                                   journal_append=append)
        namespace = self.job.direct.console_3045_record.__globals__
        self.enterContext(patch.dict(namespace, private_journal=lambda *_: None,
                                     console_3045_prior=lambda *_: None))
        native = self.approval_type(journals, None)
        self.job.journals = journals
        def create(owner, current):
            self.assertIs(owner, journals)
            native.current = current
            return self.job
        self.job.direct.Console3045Approval.side_effect = create
        for method in ("record_review", "bind_once", "consume_and_start", "record_exit", "close_verified"):
            setattr(self.job, method, Mock(wraps=getattr(native, method)))
        return native

    def test_native_start_is_durable_and_single_use(self):
        history = []
        native = self.native(history)
        def apply(saved):
            self.assertEqual(history[-1]["event"], "start")
            self.assertIn("proof_sha256", history[-1])
            self.assertIn("request", history[-1]["context"])
            return 0
        self.plan.apply.side_effect = apply
        self.assertEqual(cmd.execute(self.job, self.staff, self.argv), "verified")
        self.assertEqual([r["event"] for r in history], ["open", "review", "start", "end", "verify", "close"])
        self.assertEqual(history[-2]["observation_sha256"], "6"*64)
        self.assertNotIn("fixture", json.dumps(history))
        with self.assertRaises(ValueError):
            native.consume_and_start(*self.job.consume_and_start.call_args.args)

    def test_changed_review_or_session_stops_before_start(self):
        for change in ("session", "time", "review", "request"):
            with self.subTest(change=change):
                self.now = 100
                history = []
                native = self.native(history)
                def display(*args):
                    if change == "session":
                        native.pid = -1
                    if change == "time":
                        self.tick(301)
                    if change == "review":
                        history[0]["context"]["review_sha256"] = "0"*64
                    if change == "request":
                        history.insert(0, dict(journal="old", context=dict(
                            request="4e293fad-b79a-488a-a994-af812c6b01b2")))
                self.job.display.side_effect = display
                self.held()
                self.plan.apply.assert_not_called()
                self.assertEqual(history[-1]["event"], "review")

    def test_refuse_private_data_and_wrong_report_before_review(self):
        evidence = self.job.review_evidence.side_effect
        for change in (dict(secret="private"), dict(unchanged_bindings=46), dict(plan="0"*64),
                       dict(unchanged_registrations=3), dict(refresh_records=True), dict(after={})):
            self.job.review_evidence.side_effect = lambda *args: evidence(*args) | change
            self.held()
        self.job.independent_review.assert_not_called()
        self.staff.post.assert_not_called()

    def test_no_enrollment_stops_before_access(self):
        for pin in (None, bytes(32), b"wrong"):
            with patch.object(cmd, "REVIEW_PUBLIC_KEY", pin):
                self.held()
        self.job.private_job.assert_not_called()
        self.staff.post.assert_not_called()

    def test_private_review_bound_to_plan_before_device(self):
        for key in ("target", "decision", "report", "reviewer", "purpose", "nonce", "source",
                    "issued", "expires", "confirmation", "plan"):
            def invalid(report, statement):
                values = json.loads(statement)
                values[key] = "different"
                return self.reviewer.sign(json.dumps(values, sort_keys=True, separators=(",", ":")).encode())
            self.job.independent_review.side_effect = invalid
            self.held()
        self.job.independent_review.side_effect = lambda _, s: Ed25519PrivateKey.generate().sign(s)
        self.held()
        self.staff.post.assert_not_called()

    def test_no_replay_even_with_same_plan_and_clock(self):
        captured = []
        def repeat(_, statement):
            captured.append(self.reviewer.sign(statement))
            return captured[0]
        self.job.independent_review.side_effect = repeat
        self.job.record_review.return_value = False
        self.held()
        self.job.record_review.return_value = True
        self.held()
        self.assertNotEqual(*captured)
        self.staff.post.assert_not_called()

    def test_expired_review_stops_before_start(self):
        def slow(_, statement):
            self.tick(296)
            return self.reviewer.sign(statement)
        self.job.independent_review.side_effect = slow
        self.claims.update(auth_time=397, iat=401, exp=600)
        self.held()
        self.job.consume_and_start.assert_not_called()
        self.plan.apply.assert_not_called()

    def test_no_alternate_command(self):
        self.argv[1] = "e"*40
        self.held()
        self.job.private_job.assert_not_called()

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
        client = (HERE.parents[2] / "tofu/staff-keycloak/console-3045.tf").read_text()
        self.assertRegex(client, r"\bdefault\s+= false")
        self.assertRegex(client, r"\benabled\s+= var\.console_3045_approval_enabled")
        for expected in (cmd.SOURCE, cmd.ACTION, cmd.CLIENT, 'keycloak_user.staff["samuel"].id'):
            self.assertIn(expected, client)
        self.assertEqual((HERE / "console-3045-auth.hcl").read_text().splitlines()[1:],
                         ['path "auth/token/revoke-self" { capabilities = ["update"] }'])


if __name__ == "__main__":
    unittest.main()
