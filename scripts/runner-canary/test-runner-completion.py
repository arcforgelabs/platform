"""Offline Runner B boundary checks. No live credentials, database or provider."""
from dataclasses import asdict
import os
from pathlib import Path
import tempfile
from unittest import TestCase, main
from unittest.mock import Mock, patch
from uuid import UUID

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import runner_completion as c
from runner_completion import canonical, digest, gh


class Completion(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.enterContext(patch.object(c.time, "time", return_value=2000))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / "tofu").touch()
        self.enterContext(patch.object(c.worker, "PSQL", self.root / "tofu"))
        if os.getuid() == 0:
            self.enterContext(patch.object(c, "private"))
            for name in ("getuid", "geteuid"):
                self.enterContext(patch.object(os, name, return_value=3000))
        pin = "2"*64
        self.enterContext(patch.object(c.release, "DELEGATION_SHA256", pin))
        self.enterContext(patch.object(c.release, "ISSUER_QUALIFICATION", "3"*64))
        grant, source = c.release.PILOT, "d"*40
        terms = gh.WriterInputs(grant, "b"*64, "create", "github")
        self.job = gh.Dispatch(21, source, terms, gh.ProtectedEnvironment(77, "fixture"))
        a, b, writer = "pscale_api_a", "pscale_api_b", "pscale_api_w"
        self.lineage = "00000000-0000-4000-8000-000000000001"
        plan = dict(grant=grant, plan_sha256=terms.plan_sha256, slot="bgav8q", account="cggeyr",
                    effect="00000000-0000-4000-8000-000000000002", source=source, writer=c.worker.WRITER,
                    state_endpoint="https://" + c.worker.R2_HOST, state_lineage=self.lineage,
                    runners=dict(a=dict(db_user=a, uid=1), b=dict(db_user=b, uid=2)),
                    monthly_quote_cents=1, monthly_cap_cents=1, deploy=9, expires_at=1600,
                    backend_sha256="4"*64, configuration_sha256="5"*64, resource_changes_sha256="6"*64,
                    creates=['module.gateway["bgav8q"].module.host.linode_instance.gateway'],
                    linode_label="fixture", linode_region="region", linode_size="size")
        staff = dict(plan, operation=c.worker.OPERATION, request_sha256="1"*64, github_run_id="21",
                     github_run_attempt=1, github_workflow=gh.WORKFLOW_PATH, github_workflow_sha=source,
                     github_operation="create", github_compute="github", github_environment_id=77,
                     github_environment_revision="fixture")
        row = dict(grant_id=grant, effect_id=plan["effect"], account_id=plan["account"], slot="bgav8q",
                   plan_sha256=terms.plan_sha256, staff_approval_sha256=digest(staff), expected_state_lineage=self.lineage,
                   runner_a=a, runner_b=b, writer=writer, holder=a, generation=1, intent_generation=1,
                   provider_id=None, provider_receipt_id=92, state_lineage=None, completion_generation=None,
                   create_exited=True, lease_until=1900)
        scope = digest(dict(source=source, delegation=pin, inputs=asdict(terms)))
        self.data = dict(key=dict(scope=scope, generation=1, pause_id=self.lineage, fence="f"*64),
                         receipt=dict(run="21", operation="create", source=source, end=1700),
                         admission=row, staff_proof=canonical(staff).decode(), plan_receipt=plan,
                         expires=2250, delegation=pin)
        repo = dict(id=gh.REPOSITORY_ID, full_name=gh.REPOSITORY, owner=dict(id=gh.OWNER_ID))
        self.run_data = dict(id=21, head_sha=source, head_branch="main", path=gh.WORKFLOW_PATH,
                             event="workflow_dispatch", repository=repo, head_repository=repo, run_attempt=1,
                             status="completed", conclusion="success")
        host, branch = "test.psdb.cloud", "branch123456"
        self.bundle = dict(runner_db=dict(host=host, user=b+"."+branch, password="test-runner"),
                           writer_db=dict(host=host, user=writer+"."+branch, password="test-writer"),
                           plan_env=dict(TF_VAR_runner_canary_access=canonical({k: plan[k] for k in
                                         ("account", "slot", "grant")}).decode(), TF_VAR_state_passphrase="test"),
                           read_env={key: "test" for key in c.worker.PROVIDER_ENV |
                                     {c.worker.LINODE_INPUT, c.worker.TAILSCALE_INPUT}})
        self.acquire = Mock(return_value=self.bundle)
        self.denied = ""
        self.phases = []
        self.result = dict(provider_id=92, generation=2, lineage=self.lineage)

        def signer():
            key = Ed25519PrivateKey.generate()

            def sign(phase, run, nonce):
                self.phases.append(phase)
                proof = {"fresh-runner-b-and-writer-read-only-providers": self.bundle,
                         "confirmed-claim-and-observation": self.result, "completed-row-readback": self.result}
                body = canonical(dict(order=digest(self.order), nonce=nonce, phase=phase,
                                      evidence=digest(proof.get(phase))))
                return key.sign(c._DOMAIN + (b"denied" if self.denied == phase else body))

            return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw), sign
        observer, sign = signer()
        cleanup, watch = signer()
        self.cfg = c.Installation(self.root, self.root, self.root / "tofu", (host, branch, writer), observer,
                                  cleanup, lambda: (self.job, canonical(self.data)), lambda key: True,
                                  lambda path: self.run_data, sign, watch, self.acquire)
        self.enterContext(patch.object(c, "INSTALLATION", self.cfg))
        self.order = c._bind(self.cfg)[1]
        self.enterContext(patch.object(c.db, "_probe"))
        self.claim = self.enterContext(patch.object(c.worker, "claim", return_value=2))
        self.enterContext(patch.object(c, "backend_fingerprint", return_value="4"*64))
        self.enterContext(patch.object(c, "configuration_fingerprint", return_value="5"*64))
        self.observe = self.enterContext(patch.object(c.Recovery, "observe",
                                                      return_value=c.Observation(92, 92, UUID(self.lineage))))
        self.permit = self.enterContext(patch.object(c, "PostgresPermit", autospec=True)).return_value
        self.permit.can_reconcile.return_value = self.permit.finish.return_value = True

    def held(self):
        with self.assertRaises(RuntimeError):
            c.complete()
        self.assertFalse((self.root / "completion-confirmed").exists())

    def test_completion_once(self):
        self.assertEqual(c.complete(), digest(dict(self.order, result=self.result)))
        with self.assertRaises(RuntimeError):
            c.complete()
        self.claim.assert_called_once()
        self.permit.finish.assert_called_once()
        self.permit.reserve.assert_not_called()
        self.assertEqual(self.permit.finish.call_args.args[1:3], ("pscale_api_b", 2))
        for file in self.root.iterdir():
            self.assertNotIn(b"test-writer", file.read_bytes())

    def test_lost_fence_before_finish(self):
        def observe():
            self.live = False
            return c.Observation(92, 92, UUID(self.lineage))

        self.live = True
        self.observe.side_effect = observe
        with patch.object(c, "INSTALLATION", c.Installation(**(vars(self.cfg) | {
                "current": lambda _: self.live}))):
            self.held()
        self.observe.assert_called_once()
        self.permit.finish.assert_not_called()

    def test_unretired_unsuccessful_or_active_lease(self):
        self.denied = "original-retired-lease-expired"
        self.held()
        self.denied = ""
        self.run_data["conclusion"] = "failure"
        self.held()
        self.run_data["conclusion"] = "success"
        self.data["admission"]["lease_until"] = 2001
        self.held()
        self.acquire.assert_not_called()

    def test_mismatched_receipt(self):
        self.observe.return_value = c.Observation(93, 93, UUID(self.lineage))
        self.held()
        self.permit.finish.assert_not_called()
        self.assertIn("credentials-denied-no-sessions", self.phases)

    def test_no_provider_write(self):
        self.bundle["write_env"] = {}
        self.held()
        self.claim.assert_not_called()

    def test_claim_refused(self):
        self.claim.return_value = None
        self.held()
        self.observe.assert_not_called()

    def test_lost_finish(self):
        self.permit.finish.side_effect = TimeoutError()
        self.held()
        self.held()
        self.claim.assert_called_once()
        self.permit.finish.assert_called_once()
        self.assertTrue((self.root / "completion-retired").is_file())

    def test_no_retirement_confirmation(self):
        self.denied = "credentials-denied-no-sessions"
        self.held()
        self.permit.finish.assert_called_once()

    def test_lost_issuance(self):
        self.acquire.side_effect = TimeoutError()
        self.held()
        self.held()
        self.acquire.assert_called_once()
        self.assertTrue((self.root / "completion-retired").is_file())


if __name__ == "__main__":
    main()
