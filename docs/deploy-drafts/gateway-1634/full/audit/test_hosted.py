"""Synthetic hosted contract. No live API, image, runner, credentials or namespace."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import hosted_verify as hosted
import intake
import job
import verify
import yaml


class Response(io.BytesIO):
    status = 200
    headers = {}


class Hosted(unittest.TestCase):
    def test_admission(self):
        env = dict(GITHUB_EVENT_NAME='push', GITHUB_REF=job.AUDIT_REF, GITHUB_RUN_ATTEMPT='1',
                   RUNNER_ENVIRONMENT='github-hosted', GITHUB_REPOSITORY=job.REPO, GITHUB_REPOSITORY_ID=str(job.REPO_ID), GITHUB_SHA='c'*40)
        event = dict(created=True, deleted=False, before='0'*40, after='c'*40, ref=job.AUDIT_REF,
                     repository=dict(id=job.REPO_ID, private=True))
        intake.admission(env,event)
        for key, val in [('before','1'*40), ('deleted', True), ('created', False), ('after', 'd'*40), ('ref','refs/heads/main')]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                intake.admission(env, dict(event, **{key:val}))
        with self.assertRaises(ValueError):
            intake.admission(dict(env, GITHUB_RUN_ATTEMPT='2'),event)

    def test_route_excludes_consumed_attempt(self):
        workflows = Path(__file__).resolve().parents[5]/'.github/workflows'
        route = yaml.load((workflows/'gateway-audit-deps-1634-once.yml').read_bytes(), Loader=yaml.BaseLoader)['on']
        self.assertEqual(route, {'push': {'branches': ['proof/1634-package-controls-01']}})
        self.assertEqual(job.AUDIT_REF, 'refs/heads/'+route['push']['branches'][0])

    def test_recreated_branch_with_prior_run_refused(self):
        one = dict(id=24, head_sha='a'*40, head_branch=job.AUDIT_REF.split('/',2)[2], run_attempt=1,
                   path='.github/workflows/gateway-audit-deps-1634-once.yml')
        with patch.object(intake,'metadata',return_value=dict(total_count=1,workflow_runs=[one])):
            intake.sole_attempt('fixture',24,'a'*40)
        with patch.object(intake,'metadata',return_value=dict(total_count=2,workflow_runs=[one,one])), self.assertRaises(ValueError):
            intake.sole_attempt('fixture',24,'a'*40)

    def records(self):
        repo = dict(id=job.REPO_ID)
        run = dict(id=job.RUN, repository=repo, head_repository=repo, run_attempt=1, head_sha=job.COMMIT,
                   head_branch=job.STAGE_BRANCH, status='completed', conclusion='success', event='push',
                   path='.github/workflows/gateway-stage-deps-1634-once.yml')
        artifact = dict(id=job.ARTIFACT, expired=False, size_in_bytes=job.ZIP_SIZE, digest='sha256:'+job.ZIP_SHA,
                        workflow_run=dict(id=job.RUN, head_sha=job.COMMIT, repository_id=job.REPO_ID, head_repository_id=job.REPO_ID))
        return run,artifact

    def test_run_artifact_binding(self):
        run,artifact = self.records()
        intake.qualify(run,artifact)
        for src, key in [(run,'run_attempt'), (run,'conclusion'), (artifact,'expired'), (artifact,'id'), (artifact,'digest'),
                         (artifact,'size_in_bytes'), (artifact['workflow_run'],'id'), (artifact['workflow_run'],'head_repository_id')]:
            with self.subTest(key=key), patch.dict(src,{key:'wrong'}), self.assertRaises(ValueError):
                intake.qualify(run,artifact)

    def test_token_never_follows_the_redirect(self):
        run, artifact = self.records()
        def deny(url):
            with self.assertRaises(ValueError):
                intake.blob_url(url)
        for url in ('http://a.blob.core.windows.net/file','https://bad.invalid/file',
                    'https://evil.invalid@a.blob.core.windows.net/file','https://a.blob.core.windows.net.evil.invalid/x'):
            deny(url)
        loc = 'https://example.blob.core.windows.net/input?fixture=1'
        err = HTTPError('https://api.github.com',302,'found',{'Location':loc},None)
        with tempfile.TemporaryDirectory() as tmp, patch.object(intake, 'metadata', side_effect=[run,artifact]), \
             patch.object(intake,'api',side_effect=err) as token_req, patch.object(intake.HTTP,'open',return_value=Response(b'x')) as new_req, \
             self.assertRaisesRegex(ValueError, 'pin mismatch'):
            intake.artifact(Path(tmp), 'synthetic')
        token_req.assert_called_once_with(f'artifacts/{job.ARTIFACT}/zip','synthetic')
        new_req.assert_called_once_with(loc,timeout=90)  # plain URL, no auth headers

    def test_vendor_exception_requires_exact_name_url_and_original_pin(self):
        key = 'cloudflared_2026.8.2_amd64.deb'
        pin = verify.inputs.plan()['assets'][key]
        receipt = dict(url='https://github.com/cloudflare/cloudflared/releases/download/2026.8.2/cloudflared-linux-amd64.deb', sha256=pin['sha256'])
        self.assertTrue(verify.origin_matches(key,pin,receipt))
        self.assertFalse(verify.origin_matches(key,pin,dict(receipt,url=receipt['url']+'?alternate=1')))
        self.assertFalse(verify.origin_matches(key,dict(pin,sha256='0'*64),dict(receipt,sha256='0'*64)))
        self.assertFalse(verify.origin_matches('another.deb',pin,receipt))

    def test_image_evidence_precedes_candidate(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hosted.keyrings,'checked_bytes'), \
                patch.object(hosted.signed,'verify_image',side_effect=ValueError('untrusted original')) as sig, \
                patch.object(hosted.image,'extract') as extract, patch.object(verify,'unpack') as unpack:
            p = Path(tmp)
            seen = []
            with self.assertRaisesRegex(ValueError,'untrusted original'):
                hosted.run(p, p/'inputs', seen.append)
            self.assertEqual(seen, ['keys', 'plan', 'image-signature'])
            sig.assert_called_once_with(p, p/'inputs', job.IMAGE_SHA, Path(hosted.keyrings.CLOUD),hosted.signed.IMAGE_SIGNER)
            extract.assert_not_called()
            unpack.assert_not_called()

    def test_status_is_derived_from_external_image_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hosted.signed,'verify_image'):
            p = Path(tmp)
            def extract(work, qcow, pin, dest, mark, inspect):
                self.assertEqual((work,qcow,pin),(p,p/'input'/job.IMAGE_NAME,job.IMAGE_SHA))
                dest.write_bytes(b'original raw status bytes')
                return dict(inode='42')
            with patch.object(hosted.image,'extract',side_effect=extract):
                sha, facts = hosted.status_from_image(p,p/'input',Path('/trusted/cloud'))
            self.assertEqual(sha, verify.inputs.sha(b'original raw status bytes'))
            self.assertEqual(facts,dict(inode='42'))


if __name__ == '__main__':
    unittest.main()
