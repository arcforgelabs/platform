from pathlib import Path
from unittest.mock import patch, Mock
import hashlib
import json
import runpy
import tempfile
import unittest
import hosted_admission as h
from github_plan import R2_BUCKET, R2_HOST, Refused, BAO
from writer import Refused as PlanRefused
from github_writer_dispatch import HOSTED_WRITER, WriterInputs, bind_dispatch, protected_environment

root = Path(__file__).resolve().parents[2]
fixtures = runpy.run_path(str(root / "scripts/runner-canary/test-github-writer-dispatch.py"))
INPUTS, SOURCE = fixtures["INPUTS"], fixtures["SOURCE"]


class Check(unittest.TestCase):
    def exercise(self, fault):
        fixture = fixtures["Fixture"]()
        payload = b"fixture-only plan"
        digest = hashlib.sha256(payload).hexdigest()
        terms = WriterInputs("a12170db-2a1a-414b-8b88-96a48d72b2c1", digest, "create", "github")
        dispatch = bind_dispatch(
            terms.dispatch_body(),
            fixture.response,
            expected=terms,
            source=SOURCE,
            environment=protected_environment(fixture.get),
        )
        manifest = {
            "grant": terms.grant,
            "account": "cggeyr",
            "slot": "bgav8q",
            "plan_sha256": digest,
            "effect": terms.grant,
            "monthly_quote_cents": 2900,
            "monthly_cap_cents": 2900,
            "state_endpoint": f"https://{R2_HOST}",
            "state_lineage": terms.grant,
            "expires_at": 1200,
            "linode_label": "prod-gw-bgav8q-01",
            "linode_region": "ap-southeast",
            "linode_size": "g6-standard-2",
            "writer": HOSTED_WRITER,
            "source": "a" * 40,
            "deploy": 1,
            "resource_changes_sha256": "a" * 64,
            "backend_sha256": "b" * 64,
            "configuration_sha256": "c" * 64,
            "creates": ['module.gateway["bgav8q"].fixture'],
            "runners": {"a": {"uid": 101, "db_user": "pscale_api_runnera"}, "b": {"uid": 102, "db_user": "pscale_api_runnerb"}},
        }
        settings = dict(
            jobs_host="pilot.psdb.cloud",
            db_writer="pscale_api_writer",
            jobs_branch="branch123456",
            staff_entity_id=terms.grant,
            openbao_address=BAO,
            deploy=1,
            plan_sha256=digest,
            quote=2900,
            cap=2900,
        )
        for change in (
            dict(grant=INPUTS.grant),
            dict(account="c23456"),
            dict(slot="b23456"),
            dict(deploy=2),
            dict(monthly_quote_cents=2800),
        ):
            with self.assertRaises((Refused, PlanRefused)):
                h.dispatch_create(fixture, SOURCE, manifest | change, manifest, settings)
        fixture.pages["commits/main"] = {"sha": SOURCE}
        fixture.post = Mock(return_value=fixture.response)
        self.assertEqual(h.dispatch_create(fixture, SOURCE, manifest, manifest.copy(), settings), dispatch)
        fixture.post.assert_called_once_with(h.DISPATCH_PATH, terms.dispatch_body())
        with tempfile.TemporaryDirectory() as td:
            plan = Path(td) / "saved"
            plan.write_bytes(payload)
            plan.chmod(0o600)
            manifest["plan"] = str(plan)
            native = runpy.run_path(
                str(root / "ansible/roles/gateway-runner/files/platform-reef-native-approval")
            )

            def wait(api, requester, entity, request, authorize, **kw):
                authorize(request, "fixture")
                if fault == "cancel":
                    fixture.pages[fixtures["RUN_PATH"]]["status"] = "completed"
                if fault == "file":
                    plan.write_bytes(b"changed")
                if fault == "proof":
                    request["github_run_id"] = "999"
                return request

            native.update(wait_for_approval=wait, make_api=Mock(), authorize_staff=Mock())
            api = native["make_api"].return_value

            from writer_permissions import preview
            permissions = preview(dispatch, fixture.get)
            role_path, role = next(iter(permissions["job_role"].items()))
            reads = []

            def metadata(method, path, token, *args):
                if token != "inspector":
                    return api.return_value
                self.assertEqual(method, "GET")
                reads.append(path)
                if path == role_path:
                    data = dict(
                        role, allowed_redirect_uris=None, bound_claims_type="string", callback_mode="client",
                        claim_mappings=None, clock_skew_leeway=0, expiration_leeway=0, groups_claim="",
                        max_age=0, not_before_leeway=0, oauth2_metadata=None, oidc_disable_confirmation=False,
                        oidc_scopes=None, token_bound_cidrs=[], token_max_ttl=0, token_num_uses=0,
                        token_period=0, token_policies_template_claims=False, token_strictly_bind_ip=False,
                        user_claim_json_pointer=False, verbose_oidc_logging=False,
                    )
                    if fault == "ttl":
                        data["token_explicit_max_ttl"] = 120
                    if fault == "late" and len(reads) == 9:
                        data["bound_subject"] = "another-job"
                    return {"data": data}
                name = path.removeprefix("sys/policies/acl/")
                text = permissions["policies"][name]
                if fault == "acl" and len(reads) == 6:
                    text += "# changed"
                return {"data": dict(
                    name=name, policy=text, version=1, cas_required=False,
                    allow_slashes_in_identity_templates=False, allow_wildcards_in_identity_templates=False,
                    modified="2026-12-18T11:00:00Z",
                )}

            api.side_effect = metadata

            def verify(bao, run, expected):
                api.return_value = {
                    "data": {"metadata": {"version": 1}, "data": {} if fault == "verifier" else expected}
                }
                h.verified_admission(bao, "publisher", run, expected)
                api.return_value = {"data": {"version": 1}}

            from github_writer import PROVIDER_ENV, TAILSCALE_INPUT, LINODE_INPUT

            keys = PROVIDER_ENV | {TAILSCALE_INPUT, LINODE_INPUT}
            pointer = {
                "expires_at": 1300,
                "grant_id": terms.grant,
                "plan_sha256": digest,
                "download_url": f"https://{R2_HOST}/{R2_BUCKET}/plans/{terms.grant}/{digest}.tfplan?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=19700101T001640Z&X-Amz-Expires=300&X-Amz-Signature={'a' * 64}",
            }
            dbinfo = dict(host=settings["jobs_host"], password="fixture")
            bundle = dict(
                runner_db=dict(dbinfo, user="pscale_api_runnera.branch123456"),
                writer_db=dict(dbinfo, user="pscale_api_writer.branch123456"),
                plan_env={
                    "TF_VAR_state_passphrase": "fixture",
                    "TF_VAR_runner_canary_access": json.dumps(
                        {k: manifest[k] for k in ("account", "slot", "grant")}
                    ),
                },
                read_env={k: "fixture-read" for k in keys},
                write_env={k: "fixture-write" for k in keys},
                plan_pointer=pointer,
                expires_at=1300,
            )
            if fault == "bundle":
                bundle["runner_db"]["user"] = "pscale_api_runnerb.branch123456"
            if fault == "branch":
                bundle["writer_db"]["user"] = "pscale_api_writer.branch654321"
            if fault == "pin":
                settings["jobs_branch"] = "branch000000"
            self.enterContext(patch("time.time", return_value=1000))

            with (
                patch.object(h, "CONFIG", Path(td)),
                patch.object(h, "admit", return_value=True) as db,
                patch("github_writer_dispatch.subprocess.run") as git,
            ):
                git.return_value.returncode = 0

                def run():
                    return h.approve_and_admit(
                        dispatch,
                        fixture.get,
                        manifest,
                        manifest.copy(),
                        settings,
                        "fixture",
                        native,
                        td,
                        Mock(),
                        verify,
                        bundle,
                        "publisher",
                        inspector="publisher" if fault == "shared" else "inspector",
                        clock=lambda: 1000,
                    )

                if fault == "late":
                    with self.assertRaises(Refused):
                        run()
                    db.assert_called_once()
                    self.assertFalse(any(c.args[0] == "POST" for c in api.call_args_list))
                elif fault == "sql":
                    db.return_value = False
                    with self.assertRaises(Refused):
                        run()
                    db.assert_called_once()
                    self.assertEqual(api.call_args.args[0], "GET")
                elif fault:
                    with self.assertRaises(Refused):
                        run()
                    db.assert_not_called()
                    if fault in ("ttl", "shared"):
                        native["authorize_staff"].assert_not_called()
                else:
                    self.assertEqual(run(), (Path(td) / "staff-approval.json").read_bytes())
                    with self.assertRaises(Refused):
                        run()
                    db.assert_called_once()
                    self.assertEqual(len(reads), 12)
                    self.assertEqual(
                        api.call_args.args[:3],
                        ("POST", "runner-canary/data/github-writes/create/58103", "publisher"),
                    )
                    self.assertEqual(api.call_args.args[3]["options"], {"cas": 0})

    def test_workstation(self):
        for fault in (None, "proof", "cancel", "file", "sql", "verifier", "bundle", "branch", "pin", "ttl", "shared", "acl", "late"):
            with self.subTest(fault=fault):
                self.exercise(fault)


if __name__ == "__main__":
    unittest.main()
