"""Private fake inputs only. Never execute OpenTofu."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

import pilot_removal as guard


class Removal(unittest.TestCase):
    def setUp(self):
        access = dict(account="cggeyr", slot="bgav8q", grant="a12170db-2a1a-414b-8b88-96a48d72b2c1")
        root = 'module.gateway["bgav8q"]'
        box = root + ".module.host.linode_instance.gateway"
        token = root + ".cloudflare_zero_trust_access_service_token.runner_canary[0]"
        lineage, effect = str(uuid4()), str(uuid4())
        self.created = access | dict(plan_sha256="a"*64, state_endpoint="example.invalid",
            configuration_sha256="b"*64, backend_sha256="c"*64, resource_changes_sha256="d"*64,
            creates=sorted([box, token]), state_lineage=lineage, linode_label="pilot",
            linode_region="sydney", linode_size="small")
        attrs = dict(id=7, label="pilot", region="sydney", type="small")
        secret = dict(id="access", name="Arc Forge runner canary bgav8q", duration="24h")
        kind = "cloudflare_zero_trust_access_service_token"
        self.state = dict(lineage=lineage, serial=2, version=4, resources=[
            dict(module=root+".module.host", mode="managed", type="linode_instance",
                 name="gateway", instances=[dict(attributes=attrs.copy())]),
            dict(module=root, mode="managed", type=kind, name="runner_canary",
                 instances=[dict(index_key=0, attributes=secret.copy())])])
        self.plan = dict(variables=dict(runner_canary_access=dict(value=access)),
            configuration=dict(root_module=dict(variables={k:dict(ephemeral=True) for k in guard.PROVIDER_SECRETS})),
            resource_changes=[dict(address=a, mode="managed", type=t,
                change=dict(actions=["delete"], before=b, after=None))
                for a,t,b in [(box,"linode_instance",attrs), (token,kind,secret)]])
        row = dict(grant_id=access["grant"], account_id="cggeyr", slot="bgav8q",
                   plan_sha256="a"*64, effect_id=effect, create_exited=True, holder="b", runner_b="b",
                   intent_generation=1, completion_generation=2, generation=2, provider_id=7,
                   provider_receipt_id=7, expected_state_lineage=lineage, state_lineage=lineage)
        self.live = dict(create_receipt=guard.digest(self.created), status="completed", retired=True,
            grant=access["grant"], provider_id=7, state_lineage=lineage, serial=2,
            state_digest=guard.digest(self.state), ids={box:7, token:"access"}, admission=row,
            staff_request=self.created | dict(effect=effect), effect=effect, run="42", delegation="e"*64,
            lookup=dict(page=1, pages=1, results=1, data=[attrs | dict(status="running")]))
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name)
        saved = path / "saved"
        saved.write_bytes(b"saved")
        self.request = dict(operation="remove", grant=access["grant"], observed=guard.digest(self.live),
            expires=200, run="43", delegation="e"*64, plan_sha256=guard.sha256(b"saved").hexdigest(),
            footprint=guard.footprint(self.created, self.live, self.state, self.plan))
        keys = guard.PROVIDER_ENV | {guard.LINODE_INPUT, guard.TAILSCALE_INPUT}
        common = dict(HOME=str(path), PATH="/usr/bin:/bin", TF_IN_AUTOMATION="1", TF_WORKSPACE="box-bgav8q",
                      TF_VAR_runner_canary_access=json.dumps(access), AWS_EC2_METADATA_DISABLED="true")
        self.used = set()
        self.applies = 0
        self.options = dict(workspace=path, tofu=Path("/usr/bin/tofu"), saved=saved,
            read_env=common | dict.fromkeys(keys, "read"), write_env=common | dict.fromkeys(keys, "write"),
            authorize=lambda _:True, reserve=self.reserve, observe=lambda:(self.live,self.state),
            retired=lambda _:True, confirm_absent=lambda _:True)
        self.now = 100

    def reserve(self, once, approval):
        if once in self.used:
            return False
        self.used.add(once)
        return True

    def execute(self):
        def fake(args, **kw):
            if args[1] == "apply":
                self.applies += 1
            return SimpleNamespace(stdout=json.dumps(self.plan))
        with patch.object(guard.time,"time",side_effect=lambda:self.now), \
                patch.object(guard.subprocess,"run",side_effect=fake), \
                patch.object(guard,"backend_fingerprint",return_value="c"*64), \
                patch.object(guard,"configuration_fingerprint",return_value="b"*64):
            return guard.run(self.created,self.live,self.request,**self.options)

    def test_hosted_dispatch_requires_retired_matching_creation(self):
        import hosted_removal as hosted
        from github_writer_dispatch import ENVIRONMENT_PATH, ENVIRONMENT, WORKFLOW_PATH, WORKFLOW
        release = hosted.writer_release
        journal = self.options["workspace"]
        installed = dict(proof="e"*64, cluster="pilot", store="pilot-store")
        self.live["delegation"] = hosted.installation_digest(installed)
        self.live["admission"]["writer"] = "pscale_api_fixture"
        self.live["staff_request"].update(source="b"*40, github_run_id="42", github_workflow_sha="b"*40, github_run_attempt=1,
            github_workflow=WORKFLOW_PATH, github_operation="create", github_compute="github",
            github_environment_id=6100, github_environment_revision="2026-01-01T00:00:00Z")
        receipt = dict(run="42", source="b"*40, operation="create", **installed)
        for prefix in ("reserved-", "watching-", "staged-", "retired-"):
            (journal / (prefix + "42")).write_text(json.dumps(receipt))
        source = "a"*40
        repo = dict(id=1409878220, full_name="arcforgelabs/platform", owner=dict(id=283047083))
        reviewers = [dict(type="Team", reviewer=dict(id=17535378, slug="production-deployers"))]
        workflow = dict(workflow_id=12, repository=repo, head_repository=repo, path=WORKFLOW_PATH,
                        head_branch="main", event="workflow_dispatch", run_attempt=1)
        pages = {
            "commits/main": dict(sha=source),
            "actions/workflows/"+WORKFLOW: dict(id=12, path=WORKFLOW_PATH, state="active"),
            "actions/runs/42": dict(workflow, id=42, head_sha=receipt["source"], status="completed", conclusion="success"),
            "actions/runs/43": dict(workflow, id=43, head_sha=source, status="waiting", conclusion=None),
            ENVIRONMENT_PATH: dict(id=6100, name=ENVIRONMENT, updated_at="2026-01-01T00:00:00Z",
                can_admins_bypass=False, deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True),
                protection_rules=[dict(type="branch_policy"), dict(type="required_reviewers", reviewers=reviewers)]),
            ENVIRONMENT_PATH+"/deployment-branch-policies?per_page=100": dict(total_count=1,
                branch_policies=[dict(name="main", type="branch")]),
            "actions/runs/43/pending_deployments": [dict(environment=dict(id=6100, name=ENVIRONMENT), reviewers=reviewers)],
        }
        posted = []
        def post(path, body):
            posted.append((path, body))
            return dict(workflow_run_id=43,
                run_url="https://api.github.com/repos/arcforgelabs/platform/actions/runs/43",
                html_url="https://github.com/arcforgelabs/platform/actions/runs/43")
        api = SimpleNamespace(get=pages.__getitem__, post=post)
        options = dict(created=self.created, observed=self.live, installed=installed, journal=journal,
                       state=self.state, saved=b"saved", inspect_saved=lambda _:self.plan)
        self.enterContext(patch.object(hosted.time, "time", return_value=100))
        self.enterContext(patch.object(release, "DELEGATION_SHA256", self.live["delegation"]))
        self.enterContext(patch.object(release, "REMOVAL_OBSERVATION_SHA256", guard.digest(self.live)))
        with self.assertRaises(ValueError):
            hosted.dispatch_remove(api, source, **options)
        self.assertFalse(posted)
        self.enterContext(patch.object(release, "REMOVAL_DATABASE_SHA256",
                                       guard.digest(["fixture.psdb.cloud", "a"*12, "pscale_api_fixture"])))
        entry = (release.PILOT, self.request["plan_sha256"], "remove", "github", 1, "e"*64, 90, 300)
        self.enterContext(patch.object(release, "ISSUER_QUALIFICATION", entry[5]))
        self.enterContext(patch.object(release, "RELEASES", (entry,)))
        dispatch = hosted.dispatch_remove(api, source, **options)
        self.assertEqual(posted, [(hosted.DISPATCH_PATH, dispatch.inputs.dispatch_body())])
        def request():
            return hosted.request(dispatch, api.get, **options, plan=self.plan, expires=200)
        removal = request()
        self.assertEqual(removal["run"], "43")
        def admit(verify_staff):
            return hosted.admit_once(dispatch, api.get, approved=removal, verify_staff=verify_staff,
                                     **options, plan=self.plan, expires=200)
        with patch.object(hosted.PostgresPermit, "_request", return_value=True) as insert:
            with self.assertRaises(guard.Refused):
                admit(lambda _:False)
            insert.assert_not_called()
            self.assertEqual(admit(lambda proof: proof == guard.digest(removal)), guard.digest(removal))
            insert.assert_called_once()
        record = dict(operation="remove", run="43", source=source, expires_at=250, removal=removal,
                      observed=self.live, created=self.created, database=dict(
                          host="fixture.psdb.cloud", user="pscale_api_fixture." + "a"*12, password="fixture"))
        from github_plan import R2_HOST, R2_BUCKET
        url = (f"https://{R2_HOST}/{R2_BUCKET}/plans/{release.PILOT}/{removal['plan_sha256']}.tfplan"
               "?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=19700101T000140Z&X-Amz-Expires=100"
               "&X-Amz-Signature=" + "4"*64)
        keys = guard.PROVIDER_ENV | {guard.LINODE_INPUT, guard.TAILSCALE_INPUT}
        record.update(plan_pointer=dict(grant_id=release.PILOT, plan_sha256=removal["plan_sha256"],
                                        expires_at=200, download_url=url),
                      plan_env=dict(TF_VAR_state_passphrase="fixture", TF_VAR_runner_canary_access=
                                    self.options["read_env"]["TF_VAR_runner_canary_access"]),
                      read_env=dict.fromkeys(keys, "read"), write_env=dict.fromkeys(keys, "write"))
        env = dict(GITHUB_REPOSITORY="arcforgelabs/platform", GITHUB_REF="refs/heads/main",
                   GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="43",
                   GITHUB_SHA=source, GITHUB_WORKFLOW_SHA=source, GRANT=release.PILOT,
                   GITHUB_WORKFLOW_REF=f"arcforgelabs/platform/{WORKFLOW_PATH}@refs/heads/main",
                   GITHUB_JOB="writer", RUNNER_ENVIRONMENT="github-hosted",
                   OPERATION="remove", COMPUTE="github", PLAN_SHA256=removal["plan_sha256"])
        for invalid in (record | dict(write_env=record["read_env"]),
                        record | dict(plan_env=record["plan_env"] | {"TF_CLI_ARGS": "extra"}),
                        record | dict(extra="fixture"), record | dict(expires_at=99),
                        record | dict(database=record["database"] | dict(extra="fixture")),
                        record | dict(database=record["database"] | dict(host="other.psdb.cloud")),
                        record | dict(removal=removal | dict(run="44"))):
            with self.assertRaises(guard.Refused):
                hosted.publication_terms(dispatch, installed, dict(end=250, approval="a"*64),
                                         invalid, guard.digest(invalid["removal"]))
            with patch("job_delegation.custody", return_value=invalid), patch.object(hosted, "oidc_url"), \
                    patch.object(hosted, "metadata", return_value={"value":"fixture"}):
                with self.assertRaises(guard.Refused):
                    hosted.receive(env | dict(ACTIONS_ID_TOKEN_REQUEST_URL="fixture",
                                             ACTIONS_ID_TOKEN_REQUEST_TOKEN="fixture"), object())
        self.check_job(env, record, hosted)
        args = {k:v for k,v in self.options.items() if k != "reserve"}
        with patch.object(guard, "run", return_value="hold") as execute:
            with self.assertRaises(guard.Refused):
                hosted.execute(record, env=env | dict(COMPUTE="blacksmith"), **args)
            with self.assertRaises(guard.Refused):
                hosted.execute(record | dict(database=record["database"] | dict(host="other.psdb.cloud")),
                               env=env, **args)
            execute.assert_not_called()
            def expire(_):
                hosted.time.time.return_value = 201
                return True
            hosted.execute(record, env=env, **(args | dict(authorize=expire)))
            with self.assertRaises(guard.Refused):
                execute.call_args.kwargs["authorize"](guard.digest(removal))
            hosted.time.time.return_value = 100
        self.live["staff_request"]["github_run_id"] = "41"
        with self.assertRaises(guard.Refused):
            request()
        self.live["staff_request"]["github_run_id"] = "42"
        with self.assertRaises(guard.Refused):
            hosted.request(dispatch, api.get, **options, plan=self.plan, expires=301)
        pages["actions/runs/42"]["run_attempt"] = 2
        with self.assertRaises(guard.Refused):
            request()
        pages["actions/runs/42"]["run_attempt"] = 1
        (journal / "uncertain-42").touch()
        with self.assertRaises(guard.Refused):
            request()

    def check_job(self, env, record, hosted):
        import removal_job as job
        from unittest.mock import Mock
        root = self.options["workspace"]
        tool = root / "tofu"
        tool.touch(mode=0o700)
        workspace = root / "checkout/tofu/customers"
        workspace.mkdir(parents=True)
        env = env | dict(GITHUB_WORKSPACE=str(root), RUNNER_CANARY_JOBS_HOST=record["database"]["host"])
        state = json.dumps(self.state)
        gone = json.dumps(dict(version=4, lineage=self.state["lineage"], serial=3, resources=[]))
        empty = dict(data=[], results=0, page=1, pages=1)
        lookup = self.live["lookup"]
        changed = lookup | {"data": [lookup["data"][0] | {"id": 8}]}
        inventory = Mock(side_effect=[changed, lookup, lookup, empty, empty])
        def tofu(args, **kw):
            if args[1] == "apply":
                self.applies += 1
            return SimpleNamespace(stdout=json.dumps(self.plan))
        recovery = SimpleNamespace(pull_state=Mock(side_effect=[state, state, gone, gone]))
        with (patch.object(hosted, "receive", return_value=record),
              patch.object(job, "fetch", return_value=b"saved"),
              patch.object(job, "metadata", inventory),
              patch.object(job.writer, "unpack_workspace", return_value=workspace),
              patch.object(job.writer, "prepare_workspace"),
              patch.object(job, "Recovery", return_value=recovery),
              patch.object(guard, "backend_fingerprint", return_value="c"*64),
              patch.object(guard, "configuration_fingerprint", return_value="b"*64),
              patch.object(guard.subprocess, "run", side_effect=tofu),
              patch.object(hosted.RemovalPermit, "_request", return_value=True) as claim):
            with patch.object(job.release, "REMOVAL_OBSERVATION_SHA256", "d"*64), self.assertRaises(guard.Refused):
                job.run(env, root, object())
            claim.assert_not_called()
            self.assertEqual(job.run(env, root, object()), "hold")
            claim.assert_not_called()
            (root / "exact.tfplan").unlink()
            self.assertEqual(job.run(env, root, object()), "removed")
            claim.assert_called_once()
            self.assertEqual(self.applies, 1)
            self.assertEqual(inventory.call_count, 5)
            recovery.pull_state = Mock(return_value=gone)
            inventory.side_effect = [self.live["lookup"]]
            with self.assertRaises(guard.Refused):
                job.absent(object(), record["read_env"], self.created, self.live, recovery)

    def test_exact(self):
        self.assertEqual(self.execute(), "removed")
        self.assertEqual(self.applies, 1)

    def test_uncertain(self):
        self.options["confirm_absent"] = lambda _:False
        self.assertEqual(self.execute(), "reconcile")
        self.request["run"] = "44"
        self.assertEqual(self.execute(), "reconcile")
        self.assertEqual(self.applies, 1)

    def test_wait(self):
        def wait(*args):
            self.now = 200
            return True
        self.options["reserve"] = wait
        self.assertEqual(self.execute(), "reconcile")
        self.assertEqual(self.applies, 0)

    def test_missing_effect(self):
        del self.live["staff_request"]["effect"]
        self.request["observed"] = guard.digest(self.live)
        self.assertEqual(self.execute(), "hold")
        self.assertEqual(self.applies, 0)

    def test_drift(self):
        for obj,key,value in [(self.live["admission"],"provider_receipt_id",8),
                              (self.live["staff_request"],"creates",[]),
                              (self.live["staff_request"],"effect",str(uuid4())),
                              (self.live["lookup"]["data"][0],"region","other"),
                              (self.state["resources"][0]["instances"][0]["attributes"],"label","other"),
                              (self.plan["resource_changes"][1]["change"]["before"],"duration","48h"),
                              (self.plan["resource_changes"][0]["change"],"actions",["delete","create"])]:
            with self.subTest(field=key), patch.dict(obj,{key:value}), self.assertRaises(guard.Refused):
                self.live["state_digest"] = guard.digest(self.state)
                guard.footprint(self.created,self.live,self.state,self.plan)


if __name__ == "__main__":
    unittest.main()
