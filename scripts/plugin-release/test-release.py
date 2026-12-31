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


if __name__ == '__main__':
    unittest.main()
