#!/usr/bin/env python3
"""Offline boundary proof. Synthetic package and token; no publication or APIs."""
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/plugin-release/release.py'
spec = importlib.util.spec_from_file_location('release', SCRIPT)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)
ENV = dict(GITHUB_REPOSITORY='arcforgelabs/platform', GITHUB_REF='refs/heads/main',
           GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_SHA='a' * 40,
           GITHUB_RUN_ID='123', GITHUB_RUN_ATTEMPT='1')


class WorkflowRuntime(unittest.TestCase):
    def test_reusable_validator_uses_node_fix_and_remains_nonpublishing(self):
        workflow = (ROOT / '.github/workflows/plugin-clawhub-release.yml').read_text()
        fixed = '9eff61d0da2252e143016651fe5846134e4e6149'
        self.assertIn('openclaw/clawhub/.github/workflows/package-publish.yml@' + fixed, workflow)
        self.assertEqual(workflow.count(fixed), 2)
        validation = workflow.split('  validate:', 1)[1].split('  release-preflight:', 1)[0]
        self.assertIn('dry_run: true', validation)
        self.assertIn('needs: pack', validation)
        self.assertNotIn('secrets:', validation)


class Artifact(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = dict(os.environ, **ENV, RUNNER_TEMP=str(self.root), GITHUB_STEP_SUMMARY=str(self.root / 'summary'))
        self.pack()

    def pack(self, name='@arcforgelabs/openclaw-fergus', version='0.1.4', extra=None, icon=(ROOT / 'extensions/local-browser/assets/icon.png').read_bytes()):
        with tarfile.open(self.root / 'fergus.tgz', 'w:gz') as out:
            # If package lifecycle ever executes, this fixture fails loudly.
            data = json.dumps(dict(name=name, version=version,
                                   scripts={'prepublishOnly': 'exit 99', 'prepare': 'exit 99'})).encode()
            member = tarfile.TarInfo('package/package.json')
            member.size = len(data)
            out.addfile(member, io.BytesIO(data))
            if icon is not None:
                member = tarfile.TarInfo('package/assets/icon.png')
                member.size = len(icon)
                out.addfile(member, io.BytesIO(icon))
            if extra:
                member = tarfile.TarInfo(extra)
                member.type = tarfile.SYMTYPE
                member.linkname = '/tmp/not-a-release-file'
                out.addfile(member)

    def run_mode(self, mode, ok=True, env=None, *, plugin="fergus"):
        result = subprocess.run([sys.executable, '-I', str(SCRIPT), mode, '--root', str(self.root),
                                 '--plugin', plugin, '--publication', str(self.root / 'published.json')],
                                env=env or self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result

    def test_exact_same_run_tarball_and_metadata(self):
        self.run_mode('prepare')
        receipt = json.loads((self.root / 'approval.json').read_text())
        self.assertEqual(receipt, dict(repository=ENV['GITHUB_REPOSITORY'], source='a' * 40,
            ref='refs/heads/main', run='123', attempt='1', name='@arcforgelabs/openclaw-fergus',
            version='0.1.4', source_path='extensions/fergus', artifact='clawpack-fergus',
            tarball='fergus.tgz', tarball_sha256=hashlib.sha256((self.root / 'fergus.tgz').read_bytes()).hexdigest()))
        self.run_mode('verify')
        self.run_mode('prepare', False)
        for key, value in [('GITHUB_RUN_ID', '124'), ('GITHUB_RUN_ATTEMPT', '2'),
                           ('GITHUB_SHA', 'b' * 40), ('GITHUB_REF', 'refs/heads/topic'),
                           ('GITHUB_EVENT_NAME', 'push'), ('GITHUB_REPOSITORY', 'other/platform')]:
            self.run_mode('verify', False, dict(self.env, **{key: value}))
        with open(self.root / 'fergus.tgz', 'ab') as out:
            out.write(b'changed')
        self.run_mode('verify', False)

    def test_inactive_plugin_allows_attempt_lookup_but_no_new_pack(self):
        for plugin in ('deputy', 'field'):
            with self.subTest(plugin=plugin):
                name = f'@arcforgelabs/openclaw-{plugin}'
                self.pack(name=name)
                rejection = self.run_mode('prepare', False, plugin=plugin)
                self.assertIn('unknown plugin', rejection.stderr)
                result = subprocess.run(
                    [sys.executable, '-I', str(SCRIPT), 'request', '--plugin', plugin,
                     '--resume=0.1.4@existing'], env=self.env, text=True, capture_output=True, check=True)
                self.assertEqual(json.loads(result.stdout),
                                 dict(name=name, version='0.1.4', attemptId='existing'))

    def test_hubspot_release_uses_the_existing_package_and_source(self):
        plugin = 'hubspot'
        name = '@arcforgelabs/openclaw-hubspot'
        self.pack(name=name, version='0.1.10')
        self.run_mode('prepare', plugin=plugin)
        receipt = json.loads((self.root / 'approval.json').read_text())
        self.assertEqual(receipt['name'], name)
        self.assertEqual(receipt['source_path'], 'extensions/hubspot')
        self.assertEqual(receipt['artifact'], 'clawpack-hubspot')
        self.run_mode('verify', plugin=plugin)
        workflow = (ROOT / '.github/workflows/plugin-clawhub-release.yml').read_text()
        self.assertIn('hubspot) source_path=extensions/hubspot ;;', workflow)
        self.assertIn('["fergus","hubspot","local-browser","maintenance","model-instructions","xero"]', workflow)

    def test_maintenance_release(self):
        self.pack(name='@arcforgelabs/agent-maintenance', version='1.1.0')
        self.run_mode('prepare', plugin='maintenance')
        receipt = json.loads((self.root / 'approval.json').read_text())
        self.assertEqual(receipt['source_path'], 'extensions/maintenance')
        self.assertEqual(receipt['artifact'], 'clawpack-maintenance')
        self.run_mode('verify', plugin='maintenance')

    def test_xero_release(self):
        self.pack(name='@arcforgelabs/openclaw-xero', version='2026.12.1')
        self.run_mode('prepare', plugin='xero')
        receipt = json.loads((self.root / 'approval.json').read_text())
        self.assertEqual(receipt['source_path'], 'extensions/xero')
        self.assertEqual(receipt['artifact'], 'clawpack-xero')
        self.run_mode('verify', plugin='xero')
        workflow = (ROOT / '.github/workflows/plugin-clawhub-release.yml').read_text()
        self.assertIn('xero) source_path=extensions/xero ;;', workflow)

    def test_model_instructions_release(self):
        plugin = 'model-instructions'
        self.pack(name='@arcforgelabs/model-notes', version='0.1.0')
        self.run_mode('prepare', plugin=plugin)
        receipt = json.loads((self.root / 'approval.json').read_text())
        self.assertEqual(receipt['source_path'], 'extensions/model-instructions')
        self.assertEqual(receipt['artifact'], 'clawpack-model-instructions')
        self.run_mode('verify', plugin=plugin)

    def test_local_browser_source_uses_its_existing_clawhub_listing(self):
        plugin = 'local-browser'
        self.pack(name='@arcforgelabs/openclaw-local-browser', version='0.3.0')
        rejection = self.run_mode('prepare', False, plugin=plugin)
        self.assertIn('wrong package name', rejection.stderr)

        name = '@arcforgelabs/openclaw-robo-local-browser'
        self.pack(name=name, version='0.3.0')
        self.run_mode('prepare', plugin=plugin)
        receipt = json.loads((self.root / 'approval.json').read_text())
        self.assertEqual(receipt['name'], name)
        self.assertEqual(receipt['source_path'], 'extensions/local-browser')
        self.assertEqual(receipt['artifact'], 'clawpack-local-browser')
        self.run_mode('verify', plugin=plugin)

    def test_reject_wrong_metadata_ambiguous_and_symlink_artifacts(self):
        for kwargs in [dict(name='other'), dict(version='not-semver'), dict(extra='package/evil'),
                       dict(icon=None), dict(icon=b'wrong')]:
            self.pack(**kwargs)
            self.run_mode('prepare', False)
        self.pack()
        (self.root / 'second.tgz').write_bytes((self.root / 'fergus.tgz').read_bytes())
        self.run_mode('prepare', False)
        (self.root / 'second.tgz').unlink()
        (self.root / 'fergus.tgz').rename(self.root / 'original')
        (self.root / 'fergus.tgz').symlink_to(self.root / 'original')
        self.run_mode('prepare', False)

    def test_definitive_receipt_only(self):
        self.run_mode('prepare')
        published = dict(status='published', publicationStatus='published', name='@arcforgelabs/openclaw-fergus',
                         version='0.1.4', commit='a' * 40, releaseId='synthetic-release')
        for key, value in [('publicationStatus', 'pending'), ('version', '0.1.3'),
                           ('name', 'other'), ('commit', 'b' * 40), ('releaseId', '')]:
            (self.root / 'published.json').write_text(json.dumps(dict(published, **{key: value})))
            self.run_mode('receipt', False)
        (self.root / 'published.json').write_text(json.dumps(published))
        self.run_mode('receipt')
        receipt = json.loads((self.root / 'publication-receipt.json').read_text())
        self.assertEqual(receipt['publication'], published)
        self.assertEqual(receipt['attempt'], '1')
        self.assertEqual(release.read_json(self.root / 'delivery-receipt.json')['delivery'], published)


def protected():
    return dict(name=release.ENVIRONMENT, can_admins_bypass=False,
        deployment_branch_policy=dict(protected_branches=False, custom_branch_policies=True),
        protection_rules=[dict(type='required_reviewers', prevent_self_review=False,
            reviewers=[dict(type='User', reviewer=dict(id=7961255, login='IAMSamuelRodda'))])])


class Protection(unittest.TestCase):
    def check(self, env=None, branches=None, secret=None):
        def get(path):
            if path.endswith('/deployment_protection_rules'):
                return dict(total_count=0, custom_deployment_protection_rules=[])
            if '/secrets/' in path:
                return secret if secret is not None else dict(name='CLAWHUB_RELEASE_TOKEN')
            if '/deployment-branch-policies?' in path:
                return branches if branches is not None else dict(total_count=1,
                    branch_policies=[dict(name='main', type='branch')])
            return env if env is not None else protected()
        release.protection(get)

    def test_exact_managed_environment(self):
        self.check()

    def test_shared_destination_rejects_legacy_environment_and_secret(self):
        self.assertEqual(release.ENVIRONMENT, 'clawhub-release')
        with self.assertRaises(ValueError):
            self.check(env=dict(protected(), name='clawhub-fergus-release'))
        with self.assertRaises(ValueError):
            self.check(secret=dict(name='CLAWHUB_FERGUS_RELEASE_TOKEN'))
        calls = []
        def get(path):
            calls.append(path)
            if path.endswith('/deployment_protection_rules'):
                return dict(total_count=0, custom_deployment_protection_rules=[])
            if '/deployment-branch-policies?' in path:
                return dict(total_count=1, branch_policies=[dict(name='main', type='branch')])
            if '/secrets/' in path:
                return dict(name='CLAWHUB_RELEASE_TOKEN')
            return protected()
        release.protection(get)
        self.assertIn('/environments/clawhub-release/secrets/CLAWHUB_RELEASE_TOKEN', calls)
        self.assertTrue(all(path.startswith('/environments/clawhub-release') for path in calls))

    def test_configured_users_teams_and_self_review_policy(self):
        user = dict(type='User', reviewer=dict(id=42, login='another-owner'))
        team = dict(type='Team', reviewer=dict(id=43, slug='maintainer', name='Maintainers'))
        for configured in ([user], [team], [user, team],
                           [dict(type='User', reviewer=dict(id=i, login=f'owner-{i}'))
                            for i in range(1, 7)]):
            for prevent in (False, True):
                env = protected()
                env['protection_rules'][0].update(reviewers=configured, prevent_self_review=prevent)
                with self.subTest(reviewers=configured, prevent=prevent):
                    self.check(env=env)

    def test_invalid_or_missing_reviewers_and_self_review_policy_refuse(self):
        user = dict(type='User', reviewer=dict(id=42, login='another-owner'))
        invalid = [None, {}, 'reviewer', [], [None], ['user'], [{}],
                   [dict(type='Bot', reviewer=dict(id=42, login='bot'))],
                   [dict(type='User')], [dict(type='Team', reviewer=None)],
                   [dict(type='Team', reviewer=dict(id=43, name='Not a slug'))],
                   [user, user], [user] * 7]
        for kind, field in [('User', 'login'), ('Team', 'slug')]:
            for identity in ({}, {'id': 0, field: 'owner'}, {'id': -1, field: 'owner'},
                             {'id': True, field: 'owner'}, {'id': '42', field: 'owner'},
                             {'id': 42}, {'id': 42, field: ''},
                             {'id': 42, field: '  '}, {'id': 42, field: 1}):
                invalid.append([dict(type=kind, reviewer=identity)])
        for configured in invalid:
            env = protected()
            env['protection_rules'][0]['reviewers'] = configured
            with self.subTest(reviewers=configured), self.assertRaises(ValueError):
                self.check(env=env)
        for field in ('reviewers', 'prevent_self_review'):
            env = protected()
            del env['protection_rules'][0][field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                self.check(env=env)
        for policy in (None, 0, 'false'):
            env = protected()
            env['protection_rules'][0]['prevent_self_review'] = policy
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                self.check(env=env)

    def test_other_protection_failures_still_refuse_with_mixed_reviewers(self):
        env = protected()
        env['protection_rules'][0]['reviewers'].append(
            dict(type='Team', reviewer=dict(id=43, slug='maintainer')))
        for rule in [dict(type='unknown'), dict(type='required_reviewers'),
                     dict(type='wait_timer', wait_timer=1), dict(type='wait_timer'),
                     dict(type='wait_timer', wait_timer=False),
                     dict(type='branch_policy', unknown=True)]:
            changed = copy.deepcopy(env)
            changed['protection_rules'].append(rule)
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.check(env=changed)
        changed = copy.deepcopy(env)
        changed['protection_rules'][0]['unknown'] = False
        with self.assertRaisesRegex(ValueError, 'unknown review rule'):
            self.check(env=changed)
        for timer in (None, 0):
            changed = copy.deepcopy(env)
            changed['protection_rules'].append(dict(type='wait_timer', wait_timer=timer))
            self.check(env=changed)

    def test_no_implicit_default_no_bypass(self):
        bad = [dict(name=release.ENVIRONMENT, can_admins_bypass=True, protection_rules=[])]
        for key, value in [('can_admins_bypass', True), ('name', 'leak-guard'),
                           ('deployment_branch_policy', None), ('protection_rules', [])]:
            bad.append(dict(protected(), **{key: value}))
        for env in bad:
            with self.subTest(env=env), self.assertRaises(ValueError):
                self.check(env=env)
        for branches in [dict(total_count=0, branch_policies=[]), dict(total_count=2,
                         branch_policies=[dict(name='main', type='branch'), dict(name='*', type='tag')]),
                         dict(total_count=1, branch_policies=[dict(name='main', type='tag')])]:
            with self.assertRaises(ValueError):
                self.check(branches=branches)
        with self.assertRaises(ValueError):
            self.check(secret={})

    def test_denied_read_and_concurrent_change_fail_closed(self):
        with self.assertRaises(PermissionError):
            release.protection(lambda path: (_ for _ in ()).throw(PermissionError('synthetic 403')))
        calls = 0
        def get(path):
            nonlocal calls
            if path.endswith('/deployment_protection_rules'):
                return dict(total_count=0, custom_deployment_protection_rules=[])
            if '/secrets/' in path:
                return dict(name='CLAWHUB_RELEASE_TOKEN')
            if '/deployment-branch-policies?' in path:
                return dict(total_count=1, branch_policies=[dict(name='main', type='branch')])
            calls += 1
            env = protected()
            if calls > 1:
                env['protection_rules'][0]['reviewers'].append(
                    dict(type='Team', reviewer=dict(id=43, slug='maintainer')))
            return env
        with self.assertRaisesRegex(ValueError, 'changed during preflight'):
            release.protection(get)


class MetadataRead(unittest.TestCase):
    def test_missing_credential_never_contacts_github(self):
        with mock.patch.dict(os.environ, {'GH_TOKEN': ''}), \
                mock.patch.object(release, 'build_opener') as build:
            with self.assertRaisesRegex(ValueError, 'missing environment-read credential'):
                release.github_get('/environments/' + release.ENVIRONMENT)
            build.assert_not_called()

    def test_denied_or_missing_metadata_is_safe_and_never_falls_back(self):
        for status in (401, 403, 404, 422):
            with self.subTest(status=status), \
                    mock.patch.dict(os.environ, {'GH_TOKEN': 'synthetic-credential'}), \
                    mock.patch.object(release, 'build_opener') as build:
                build.return_value.open.side_effect = HTTPError(
                    release.API, status, 'synthetic-private-provider-detail', {},
                    io.BytesIO(b'synthetic-private-response'))
                with self.assertRaisesRegex(ValueError, f'HTTP {status}') as raised:
                    release.github_get('/environments/' + release.ENVIRONMENT)
                message = str(raised.exception)
                self.assertIn('configured Barnacle Actions:read and Environments:read', message)
                self.assertNotIn('owner-approved', message)
                self.assertIn('No fallback or creation allowed', message)
                self.assertNotIn('synthetic-', message)
                build.return_value.open.assert_called_once()
                request = build.return_value.open.call_args.args[0]
                self.assertEqual(request.get_method(), 'GET')
                self.assertEqual(request.get_header('Authorization'), 'Bearer synthetic-credential')

    def test_success_reads_only_metadata_with_bounded_response(self):
        with mock.patch.dict(os.environ, {'GH_TOKEN': 'synthetic-credential'}), \
                mock.patch.object(release, 'build_opener') as build:
            response = build.return_value.open.return_value
            response.status = 200
            response.read.return_value = b'{"name":"CLAWHUB_RELEASE_TOKEN"}'
            self.assertEqual(release.github_get('/environments/' + release.ENVIRONMENT +
                '/secrets/CLAWHUB_RELEASE_TOKEN'),
                {'name': 'CLAWHUB_RELEASE_TOKEN'})
            response.read.assert_called_once_with(1024 * 1024 + 1)
            build.return_value.open.assert_called_once()


class Workflow(unittest.TestCase):
    def test_repo_only_revoked_metadata_token_before_and_after_approval(self):
        text = (ROOT / '.github/workflows/plugin-clawhub-release.yml').read_text()
        preflight, publish = text.split('  release-preflight:', 1)[1].split('  publish:', 1)
        self.assertNotIn('environment:', preflight)
        self.assertIn('needs: release-preflight', publish)
        for job in (preflight, publish):
            with self.subTest(job='publish' if job == publish else 'preflight'):
                mint = job.split('    - name: Mint repository-only', 1)[1].split(
                    '    - name: Explain', 1)[0]
                self.assertIn('actions/create-github-app-token@64ab729a6294000f5aa4a4bc0b73d1f32bc45510', mint)
                self.assertIn('app-id: ${{ vars.GH_APP_ID }}', mint)
                self.assertIn('private-key: ${{ secrets.GH_APP_PRIVATE_KEY }}', mint)
                self.assertIn('owner: arcforgelabs', mint)
                self.assertIn('repositories: platform', mint)
                self.assertEqual([line.strip() for line in mint.splitlines()
                    if line.strip().startswith('permission-')],
                    ['permission-actions: read', 'permission-environments: read'])
                self.assertIn('skip-token-revoke: false', mint)
                self.assertNotIn('continue-on-error:', job)
                self.assertNotIn('github.token', job)
                self.assertNotIn('FALLBACK', job)
                self.assertNotIn('secrets: inherit', job)
                self.assertIn("failure() && steps.preflight-token.outcome == 'failure'", job)
                self.assertIn('no grant is applied by this workflow', job)
                self.assertEqual(job.count('steps.preflight-token.outputs.token'), 1)
                self.assertIn('GH_TOKEN: ${{ steps.preflight-token.outputs.token }}\n'
                    '      run: python3 -I scripts/plugin-release/release.py preflight', job)
        upload = publish.split('    - name: Upload approved', 1)[1]
        self.assertNotIn('GH_TOKEN', upload)
        self.assertNotIn('preflight-token', upload)
        self.assertLess(publish.index('release.py preflight'), publish.index('secrets.CLAWHUB'))

    def test_release_boundary_and_exact_key_proof_coupling(self):
        # No PyYAML dependency in this script: the owning workflow-lint lane
        # supplies full Actions syntax/semantic checks.
        text = (ROOT / '.github/workflows/plugin-clawhub-release.yml').read_text()
        validation = text.split('  validate:', 1)[1].split('  release-preflight:', 1)[0]
        self.assertIn('dry_run: true', validation)
        self.assertIn('package_artifact_name: clawpack-', validation)
        self.assertNotIn('secrets:', validation)
        self.assertIn('default: true', text)
        self.assertIn('if: github.ref == \'refs/heads/main\'', text)
        self.assertIn("plugin-clawhub-release.yml [${{ inputs.plugin }}]", text)
        publish = text.split('  publish:', 1)[1]
        condition = publish.split('    if: >-', 1)[1].split('    runs-on:', 1)[0]
        self.assertEqual(
            ' '.join(condition.split()),
            "${{ !cancelled() && needs.release-preflight.result == 'success'"
            " && ((inputs.resume == '' && !inputs.dry_run) || (inputs.resume != '' && inputs.dry_run)) && contains(fromJSON('[\"fergus\",\"artifact-review\",\"hubspot\",\"local-browser\",\"maintenance\",\"model-instructions\",\"xero\"]'), inputs.plugin)"
            " && github.ref == 'refs/heads/main' }}",
        )
        self.assertNotIn('--wait', publish)
        self.assertNotIn('release.py follow', publish)
        self.assertIn('release.py receipt', publish)
        self.assertIn('--publication "$RUNNER_TEMP/package-submit.json"', publish)
        self.assertIn('/clawpack/delivery-receipt.json', publish)
        self.assertNotIn('package-submit.json', publish.split('if: always()')[-1])
        self.assertEqual(publish.count(' package publish '), 1)
        self.assertLess(publish.index('exec python3 -I scripts/plugin-release/release.py status'),
                        publish.index(' package publish '))
        self.assertIn('needs: release-preflight', publish)
        self.assertIn("A configured release reviewer approved this run's exact $PLUGIN version and tarball SHA-256", publish)
        self.assertIn('name: clawhub-release', publish)
        self.assertEqual(text.count('secrets.CLAWHUB_RELEASE_TOKEN'), 1)
        upload = publish.split('    - name: Upload approved', 1)[1].split('    - name: Verify ClawHub delivery', 1)[0]
        for required in ['umask 077', 'path.chmod(0o600)', "trap 'rm -f", "path.open('x')",
                         '[ -n "$CLAWHUB_RELEASE_TOKEN" ]', 'exec python3 -I scripts/plugin-release/release.py status',
                         'release.py verify',
                         'node "$GITHUB_WORKSPACE/clawhub-source/packages/clawhub/bin/clawdhub.js"'
                         ' package publish "${packs[0]}"']:
            self.assertIn(required, upload)
        for forbidden in ['npm ', 'npx ', 'bun install', 'package pack', 'package validate', '--version ']:
            self.assertNotIn(forbidden, upload)
        self.assertLess(publish.index('bun install'), publish.index('secrets.CLAWHUB'))
        self.assertLess(publish.index('bun run --cwd packages/clawhub build'),
                        publish.index('secrets.CLAWHUB'))
        self.assertNotIn('id-token:', publish)
        self.assertIn('Stage the self-contained payload (leak and symlink checks)', text)
        self.assertEqual(text.count('secrets.PLATFORM_DENY_KEY'), 1)
        guard = (ROOT / 'ansible/roles/gateway-runner/files/platform-public-guard').read_text()
        self.assertIn(hashlib.sha256(text.encode()).hexdigest(), guard)
        self.assertIn('PROOF_TITLE = "plugin-clawhub-release.yml [fergus] validation"', guard)
        for path in ['extensions/fergus/scripts/stage-release.py', 'scripts/public-guard/denylist.py']:
            self.assertIn(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), guard)


class Publication(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.enterContext(mock.patch.dict(os.environ, RUNNER_TEMP=self.temp.name,
                                         GITHUB_STEP_SUMMARY=str(self.root / 'summary'),
                                         CLAWHUB_CONFIG_PATH=str(self.root / 'config')))
        (self.root / 'config').write_text('{"token":"synthetic-secret"}')
        self.key = release.attempt_key(release.PACKAGE_NAMES['xero'], '2026.12.2', 'abc123')
        self.result = dict(self.key, releaseId='id', commit='sha', publicationStatus='pending', status='pending-publication')
        self.pending = dict(self.result, status='pending_checks', terminal=False,
                            checks={k: dict(status='pending', summary='private text')
                                    for k in ('clawscan', 'trufflehog')})
        self.done = dict(self.pending, status='finalized', publicationStatus='published', artifactSha256='b' * 64,
                         terminal=True, checks={k: dict(status='clean') for k in self.pending['checks']})
        self.now = 0
        self.enterContext(mock.patch.object(release.time, 'monotonic', lambda: self.now))
        self.enterContext(mock.patch.object(release.time, 'sleep', self.advance))
        self.fetch = self.enterContext(mock.patch.object(release, 'fetch_attempt', wraps=release.fetch_attempt))

    def advance(self, seconds):
        self.assertEqual(release.read_json(self.root / 'attempt.json')['attemptId'], 'abc123')
        self.now += seconds

    def test_delivery_is_immediate_and_not_publication(self):
        for plugin, name in release.PACKAGE_NAMES.items():
            with self.subTest(plugin=plugin):
                result = dict(self.result, name=name, artifactSha256='b' * 64, inspectorFindings='private text')
                approved = dict(name=name, version=self.key['version'], source='sha', tarball_sha256='a' * 64)
                release.record_delivery(self.root, approved, result)
                receipt = release.read_json(self.root / 'delivery-receipt.json')
                attempt = release.read_json(self.root / 'attempt.json')
                self.assertEqual(receipt['delivery'], attempt)
                self.assertEqual(attempt['publicationStatus'], 'pending')
                self.assertEqual(attempt['artifactSha256'], 'b' * 64)
                self.assertEqual(receipt['tarball_sha256'], 'a' * 64)
                self.assertNotIn('inspectorFindings', attempt)
                self.assertFalse((self.root / 'publication-receipt.json').exists())
        self.fetch.assert_not_called()
        self.assertEqual(self.now, 0)
        summary = (self.root / 'summary').read_text()
        self.assertIn('Publication pending', summary)
        self.assertIn('resume=2026.12.2@abc123', summary)
        self.assertNotIn('private text', summary)

    def test_failed_or_unconfirmed_delivery_never_gets_a_receipt(self):
        for field, value in [('attemptId', ''), ('attemptId', '../bad'), ('releaseId', None),
                             ('name', 'other'), ('version', '2.0.0'), ('commit', 'other'),
                             ('artifactSha256', 'bad'), ('status', 'failed'),
                             ('publicationStatus', 'blocked'), ('publicationStatus', 'failed'),
                             ('publicationStatus', 'expired'), ('publicationStatus', None)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                release.record_delivery(self.root, dict(self.key, source='sha'), dict(self.result, **{field:value}))
        self.assertFalse((self.root / 'delivery-receipt.json').exists())
        self.assertFalse((self.root / 'attempt.json').exists())

    def test_explicit_status_retries_only_transient_reads(self):
        self.fetch.side_effect = [None, self.done]
        release.observe(self.key, 'test')
        self.assertEqual(self.now, 5)
        self.assertEqual(release.read_json(self.root / 'attempt.json')['publicationStatus'], 'published')
        self.assertFalse((self.root / 'publication-receipt.json').exists())

    def test_read_only_pending(self):
        self.fetch.return_value = self.pending
        release.observe(self.key, 'test')
        self.fetch.assert_called_once()
        self.assertFalse((self.root / 'publication-receipt.json').exists())

    def test_terminal_failure_or_wrong_identity(self):
        for state in ('failed', 'blocked', 'expired'):
            self.fetch.return_value = dict(self.pending, status=state, publicationStatus=state, terminal=True)
            with self.assertRaisesRegex(ValueError, 'stopped'):
                release.observe(self.key, 'test')
        for field in ('attemptId', 'name', 'version', 'terminal', 'status', 'artifactSha256'):
            self.fetch.return_value = dict(self.done, **{field: 'wrong'})
            with self.assertRaises(ValueError):
                release.observe(self.key, 'test')
        self.assertFalse((self.root / 'publication-receipt.json').exists())

    def test_status_transport(self):
        with self.assertRaises(ValueError):
            release.attempt_key('xero', '1.2.3', '../other')
        with mock.patch.object(release, 'build_opener') as build:
            call = build.return_value.open
            for code in (302, 401, 403, 404, 429, 503):
                call.side_effect = HTTPError('uri', code, 'private', {}, io.BytesIO())
                if code in (429, 503):
                    self.assertIsNone(release.fetch_attempt('abc123', 'test'))
                else:
                    with self.assertRaisesRegex(ValueError, f'HTTP {code}'):
                        release.fetch_attempt('abc123', 'test')
                request = call.call_args.args[0]
                self.assertEqual(request.get_method(), 'GET')
                self.assertEqual(request.full_url, 'https://clawhub.ai/api/v1/publish/attempts/abc123')
                self.assertIn(release.NoRedirect, build.call_args.args)


class Watch(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('watch', SCRIPT.with_name('watch.py'))
        self.watch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.watch)
        self.record = dict(name=release.PACKAGE_NAMES['xero'], version='1.2.3', digest='b' * 64)

    def test_public_scan_needs_exact_version_and_digest(self):
        data = dict(package=dict(name=self.record['name']), version=dict(
            version='1.2.3', artifact=dict(sha256='b' * 64), llmAnalysis=dict(status='suspicious')))
        with mock.patch.object(self.watch, 'urlopen') as call:
            response = call.return_value.__enter__.return_value
            response.read.return_value = json.dumps(data).encode()
            self.assertEqual(self.watch.lookup(self.record), 'published-suspicious')
            for field in ('name', 'version', 'digest'):
                self.assertEqual(self.watch.lookup(dict(self.record, **{field: 'other'})), 'check-identity')
            call.side_effect = HTTPError('url', 404, '', {}, None)
            self.assertEqual(self.watch.lookup(self.record), 'pending')
            call.side_effect = HTTPError('url', 503, '', {}, None)
            with self.assertRaises(HTTPError):
                self.watch.lookup(self.record)

    def test_successful_delivery_is_discovered_and_checked_off_runner(self):
        run = dict(databaseId=123, attempt=1, status='completed', conclusion='success',
                   displayTitle='plugin-clawhub-release.yml [xero] publish', headSha='sha')
        def answer(*args):
            if args[1] == 'list':
                return json.dumps([run])
            root = Path(args[-1])
            (root / 'clawpack').mkdir()
            approval = dict(run='123', attempt='1', source='sha', name=self.record['name'],
                            version='1.2.3', tarball_sha256=self.record['digest'])
            (root / 'clawpack/approval.json').write_text(json.dumps(approval))
            (root / 'attempt.json').write_text(json.dumps(dict(name=approval['name'], version='1.2.3',
                publicationStatus='pending', attemptId='abc123')))
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'state.json'
            with mock.patch.object(self.watch, 'gh', side_effect=answer), \
                    mock.patch.object(self.watch.subprocess, 'check_output', return_value='{"total_count":1}') as listing, \
                    mock.patch.object(self.watch, 'lookup', side_effect=['pending', 'published-clean']) as lookup, \
                    mock.patch.object(sys, 'argv', ['watch', str(state)]):
                for _ in range(3):
                    self.watch.main()
                self.assertEqual(lookup.call_count, 2)
                listing.assert_called_once()
                record = json.loads(state.read_text())['123.1']
                self.assertEqual(record['status'], 'published-clean')
                self.assertEqual(record['digest'], self.record['digest'])

    def test_bad_artifact_does_not_hide_next_plugin(self):
        runs = [dict(databaseId=i, attempt=1, status='completed', conclusion='failure',
                     displayTitle=f'plugin-clawhub-release.yml [{name}] publish')
                for i, name in enumerate(('fergus', 'xero'), 1)]
        records, errors = {}, []
        with mock.patch.object(self.watch, 'gh', return_value=json.dumps(runs)), \
                mock.patch.object(self.watch, 'read_attempt', side_effect=[ValueError(), None]) as read:
            self.watch.discover('2026-12-01', records, errors)
        self.assertEqual(errors, ['1.1'])
        self.assertEqual(records['1.1']['status'], 'discovery-error')
        self.assertEqual(read.call_args.args[3], 'xero')

    def test_pending_checks_stop_after_a_day(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'status.json'
            path.write_text(json.dumps({'1.1': dict(self.record, status='pending',
                                                    firstSeen='2025-01-01T00:00:00+00:00')}))
            with mock.patch.object(sys, 'argv', ['watch', str(path)]), \
                    mock.patch.object(self.watch, 'discover'), \
                    mock.patch.object(self.watch, 'lookup', return_value='pending') as check:
                self.watch.main()
                self.watch.main()
                check.assert_called_once()
                self.assertEqual(json.loads(path.read_text())['1.1']['status'], 'needs-review')


if __name__ == '__main__':
    unittest.main()
