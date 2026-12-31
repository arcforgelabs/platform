#!/usr/bin/env python3
"""Read-only environment checks retained for historical gateway receipts.

Read package data only: never extract, import, install or execute plugin code.
"""
import json
import os
import re
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ENVIRONMENT = "clawhub-release"
API = "https://api.github.com/repos/arcforgelabs/platform"
def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def github_get(path):
    token = os.environ.get('GH_TOKEN', '')
    require(bool(token), 'missing environment-read credential')
    opener = build_opener(ProxyHandler({}), NoRedirect)
    try:
        response = opener.open(Request(API + path, headers={
            'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
            'X-GitHub-Api-Version': '2022-11-28'}), timeout=20)
    except HTTPError as error:
        # Do not log response bodies or retry with a broader credential.
        # A 404 can also conceal a permission denial.
        raise ValueError(
            f'GitHub metadata preflight denied (HTTP {error.code}); verify configured '
            'Barnacle Actions:read and Environments:read installation grants and the '
            'existing protected environment/token metadata. No fallback or creation allowed.'
        ) from None
    with response:
        require(response.status == 200, 'GitHub preflight failed')
        raw = response.read(1024 * 1024 + 1)
        require(len(raw) <= 1024 * 1024, 'GitHub response exceeds limit')
        return json.loads(raw, object_pairs_hook=unique)


def environment_protection(get=github_get):
    path = '/environments/' + ENVIRONMENT
    env = get(path)
    require(env.get('name') == ENVIRONMENT and env.get('can_admins_bypass') is False,
            'release environment missing or bypass enabled')
    require(env.get('deployment_branch_policy') == {
        'protected_branches': False, 'custom_branch_policies': True}, 'wrong branch protection')
    rules = env.get('protection_rules')
    require(isinstance(rules, list) and all(isinstance(r, dict) for r in rules),
            'incomplete protection inventory')
    types = [r.get('type') for r in rules]
    require(all(t in {'required_reviewers', 'branch_policy', 'wait_timer'} for t in types) and
            all(types.count(t) == 1 for t in types), 'unexpected or duplicate protection')
    for rule in rules:
        if rule['type'] == 'wait_timer':
            require(set(rule) <= {'id', 'node_id', 'type', 'wait_timer'} and
                    'wait_timer' in rule and (rule['wait_timer'] is None or
                    type(rule['wait_timer']) is int and rule['wait_timer'] == 0),
                    'positive or unknown wait timer')
        elif rule['type'] == 'branch_policy':
            require(set(rule) <= {'id', 'node_id', 'type'}, 'unknown branch rule')
        else:
            require(set(rule) <= {'id', 'node_id', 'type', 'prevent_self_review', 'reviewers'},
                    'unknown review rule')
    reviewers = [r for r in rules if r.get('type') == 'required_reviewers']
    require(len(reviewers) == 1, 'missing or unexpected protection')
    review = reviewers[0]
    # GitHub owns reviewer selection. Keep required approval without pinning
    # a person, team, or the configured self-review policy.
    require(type(review.get('prevent_self_review')) is bool,
            'missing or invalid self-review policy')
    configured = review.get('reviewers')
    require(isinstance(configured, list) and 1 <= len(configured) <= 6,
            'required release reviewers must be a nonempty GitHub reviewer list')
    seen = set()
    for entry in configured:
        require(isinstance(entry, dict) and set(entry) == {'type', 'reviewer'} and
                entry.get('type') in {'User', 'Team'} and
                isinstance(entry.get('reviewer'), dict), 'invalid release reviewer')
        reviewer = entry['reviewer']
        name = reviewer.get('login' if entry['type'] == 'User' else 'slug')
        require(type(reviewer.get('id')) is int and reviewer['id'] > 0 and
                isinstance(name, str) and bool(name.strip()), 'invalid release reviewer identity')
        key = (entry['type'], reviewer['id'])
        require(key not in seen, 'duplicate release reviewer')
        seen.add(key)
    branches = get(path + '/deployment-branch-policies?per_page=100')
    require(type(branches.get('total_count')) is int and branches['total_count'] == 1 and
            len(branches.get('branch_policies', [])) == 1 and
            branches['branch_policies'][0].get('name') == 'main' and
            branches['branch_policies'][0].get('type') == 'branch', 'main branch only; no tags')
    custom = get(path + '/deployment_protection_rules')
    require(type(custom.get('total_count')) is int and custom['total_count'] == 0 and
            custom.get('custom_deployment_protection_rules') == [],
            'custom protection inventory must be empty')
    require(get(path + '/deployment_protection_rules') == custom,
            'custom protection inventory changed')
    require(get(path + '/deployment-branch-policies?per_page=100') == branches,
            'branch inventory changed during preflight')
    require(get(path) == env, 'environment changed during preflight')
    return env


def protection(get=github_get):
    # Release still REQUIRES the token. Placement uses only the protection check.
    env = environment_protection(get)
    path = '/environments/' + ENVIRONMENT
    # Metadata proves this exact environment owns the name. Do not silently
    # resolve a same-name repository secret if the environment secret is absent.
    secret = get(path + '/secrets/CLAWHUB_RELEASE_TOKEN')
    require(secret.get('name') == 'CLAWHUB_RELEASE_TOKEN', 'missing environment token metadata')
    require(get(path) == env, 'environment changed during preflight')
