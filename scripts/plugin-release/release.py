#!/usr/bin/env python3
"""Platform approval binding. Official ClawHub owns validation and publishing.

Read package data only: never extract, import, install or execute plugin code.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile
import time
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ENVIRONMENT = "clawhub-release"
API = "https://api.github.com/repos/arcforgelabs/platform"
PACKAGE_NAMES = {
    "artifact-review": "@arcforgelabs/openclaw-artifact-review",
    "fergus": "@arcforgelabs/openclaw-fergus",
    "hubspot": "@arcforgelabs/openclaw-hubspot",
    "local-browser": "@arcforgelabs/openclaw-robo-local-browser",
    "maintenance": "@arcforgelabs/agent-maintenance",
    "model-instructions": "@arcforgelabs/model-notes",
    "xero": "@arcforgelabs/openclaw-xero",
}
# Historical attempts remain readable without admitting new ClawPacks.
ATTEMPT_NAMES = {
    **PACKAGE_NAMES,
    "deputy": "@arcforgelabs/openclaw-deputy",
    "field": "@arcforgelabs/openclaw-field",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def read_json(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=unique)


def identity():
    require(os.environ['GITHUB_REPOSITORY'] == 'arcforgelabs/platform', 'wrong repository')
    require(os.environ['GITHUB_REF'] == 'refs/heads/main', 'main only')
    require(os.environ['GITHUB_EVENT_NAME'] == 'workflow_dispatch', 'manual only')
    require(re.fullmatch(r'[a-f0-9]{40}', os.environ['GITHUB_SHA']), 'invalid source')
    require(all(re.fullmatch(r'[1-9][0-9]*', os.environ[k]) for k in
                ('GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT')), 'invalid run identity')
    return dict(repository=os.environ['GITHUB_REPOSITORY'], source=os.environ['GITHUB_SHA'],
                ref=os.environ['GITHUB_REF'], run=os.environ['GITHUB_RUN_ID'],
                attempt=os.environ['GITHUB_RUN_ATTEMPT'])


def describe(root, plugin):
    require(plugin in PACKAGE_NAMES, 'unknown plugin')
    packs = [p for p in Path(root).iterdir() if p.suffix == '.tgz' and
             p.is_file() and not p.is_symlink()]
    require(len(packs) == 1, 'expected exactly one tarball')
    pack = packs[0]
    require(pack.stat().st_size <= 50 * 1024 * 1024, 'tarball exceeds limit')
    with tarfile.open(pack, 'r:gz') as archive:
        metadata = None
        icon = (Path(__file__).resolve().parents[2] / 'extensions/local-browser/assets/icon.png').read_bytes()
        seen, size = set(), 0
        for member in archive:
            require(len(seen) < 10000, 'too many tar entries')
            require(member.name not in seen, 'duplicate tar entry')
            seen.add(member.name)
            require(member.name.startswith('package/') and
                    not any(p in {'..', '.', ''} for p in member.name.rstrip('/').split('/')) and
                    chr(92) not in member.name, 'unsafe tar path')
            require(member.isfile() or member.isdir(), 'unsafe tar entry')
            size += member.size
            require(size <= 50 * 1024 * 1024, 'unpacked payload exceeds limit')
            if member.name == 'package/assets/icon.png':
                require(member.isfile() and member.size == len(icon) and
                        archive.extractfile(member).read() == icon, 'wrong plugin icon')
            if member.name == 'package/package.json':
                require(member.isfile() and member.size <= 256 * 1024, 'invalid package metadata')
                metadata = json.load(archive.extractfile(member), object_pairs_hook=unique)
    require('package/assets/icon.png' in seen, 'missing plugin icon')
    require(isinstance(metadata, dict), 'missing package metadata')
    require(metadata.get('name') == PACKAGE_NAMES[plugin], 'wrong package name')
    version = metadata.get('version')
    require(isinstance(version, str) and re.fullmatch(
        r'[0-9]+[.][0-9]+[.][0-9]+(?:-[0-9A-Za-z.-]+)?(?:[+][0-9A-Za-z.-]+)?', version),
        'invalid version')
    return dict(identity(), name=metadata['name'], version=version,
                source_path=f'extensions/{plugin}', artifact=f'clawpack-{plugin}',
                tarball=pack.name, tarball_sha256=hashlib.sha256(pack.read_bytes()).hexdigest())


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


def attempt_key(name, version, attempt):
    require(isinstance(version, str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][a-zA-Z0-9.+-]+)?', version),
            'invalid attempt version')
    require(isinstance(attempt, str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', attempt),
            'missing or invalid attempt ID')
    return dict(name=name, version=version, attemptId=attempt)


def fetch_attempt(attempt, token):
    request = Request('https://clawhub.ai/api/v1/publish/attempts/' + attempt,
                      headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json'})
    try:
        with build_opener(ProxyHandler({}), NoRedirect).open(request, timeout=20) as response:
            return json.loads(response.read(1024 * 1024), object_pairs_hook=unique)
    except HTTPError as error:
        if error.code not in (408, 429) and not 500 <= error.code < 600:
            raise ValueError(f'ClawHub status refused (HTTP {error.code})') from None
    except (OSError, HTTPException):
        pass
    return None  # Only retry a transient read failure, never the upload.


def report(record):
    line = json.dumps(record, sort_keys=True)
    print(line, flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
        summary.write('    ' + line + '\n\n')


def observe(key, token):
    path = Path(os.environ['RUNNER_TEMP']) / 'attempt.json'
    previous = None

    def checkpoint(record):
        nonlocal previous
        if previous != record:
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(record) + '\n')
            tmp.replace(path)
            report(record)
            previous = record

    checkpoint(key)
    deadline = time.monotonic() + 120
    delay = 5
    while time.monotonic() < deadline:
        data = fetch_attempt(key['attemptId'], token)
        if data is not None:
            require(all(data.get(k) == v for k, v in key.items()), 'attempt identity mismatch')
            require(data.get('releaseId'), 'missing release identity')
            state = data['status']
            publication = data['publicationStatus']
            terminal = state in ('blocked', 'failed', 'expired', 'finalized')
            expected = 'published' if state == 'finalized' else state if terminal else 'pending'
            require((terminal or state in ('pending_checks', 'ready_to_finalize', 'finalizing'))
                    and publication == expected and data['terminal'] is terminal, 'invalid publication state')
            checks = {k: data['checks'][k]['status'] for k in ('trufflehog', 'clawscan')}
            require(all(v in ('pending', 'clean', 'blocked', 'failed') for v in checks.values()),
                    'invalid scan status')
            record = dict(key, status=state, publicationStatus=publication, checks=checks)
            # For plugins the registry can fingerprint the unpacked files.
            # Keep the separately verified approval.tarball_sha256 intact.
            if 'artifactSha256' in data:
                digest = data['artifactSha256']
                require(isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest),
                        'invalid registry digest')
                record['artifactSha256'] = digest
            checkpoint(record)
            require(publication in ('pending', 'published'), 'ClawHub stopped publication')
            if publication == 'published':
                require(all(v == 'clean' for v in checks.values()), 'unconfirmed checks')
            return  # An explicit status read never uploads or issues a receipt.
        else:
            print('Temporary ClawHub status error, retrying the same attempt', flush=True)
        time.sleep(max(0, min(delay, deadline - time.monotonic())))
        delay = min(delay * 2, 60)
    raise ValueError('Publication unconfirmed. Use dry_run with resume=' +
                     key['version'] + '@' + key['attemptId'] + ' to check it. Do not upload again.')


def record_delivery(root, current, result):
    """Accept only the pinned CLI's acknowledgement. Never wait on registry scans."""
    require(result.get('name') == current['name'] and result.get('version') == current['version']
            and result.get('commit') == current['source'], 'submitted package identity mismatch')
    release_id = result.get('releaseId')
    require(isinstance(release_id, str) and re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', release_id),
            'missing or invalid release ID')
    state = result.get('publicationStatus')
    require(state in ('pending', 'published') and
            result.get('status') == ('pending-publication' if state == 'pending' else 'published'),
            'ClawHub did not acknowledge delivery')
    # Do not retain the raw CLI response or inspector diagnostics.
    delivery = {k: result[k] for k in ('name', 'version', 'commit', 'releaseId', 'publicationStatus', 'status')}
    if state == 'pending' or result.get('attemptId') is not None:
        delivery.update(attempt_key(current['name'], current['version'], result.get('attemptId')))
    if result.get('artifactSha256') is not None:
        digest = result['artifactSha256']
        require(isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest), 'invalid registry digest')
        delivery['artifactSha256'] = digest
    # The registry fingerprint can differ from the approved tarball digest.
    (root / 'delivery-receipt.json').write_text(json.dumps({
        **current, 'delivery': delivery}, indent=2) + '\n')
    if state == 'published':
        (root / 'publication-receipt.json').write_text(json.dumps({
            **current, 'publication': delivery}, indent=2) + '\n')
        message = 'ClawHub confirmed publication.'
    else:
        key = delivery['version'] + '@' + delivery['attemptId']
        message = ('Publication pending. Do not upload again. For a status check, '
                   'use dry_run with resume=' + key + '.')
    (Path(os.environ['RUNNER_TEMP']) / 'attempt.json').write_text(json.dumps(delivery) + '\n')
    title = f"Delivered to ClawHub — {delivery['name']} {delivery['version']}"
    print(title, message, flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf8') as summary:
        summary.write(f'## {title}\n\n{message}\n\n')
    report(delivery)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['prepare', 'verify', 'preflight', 'receipt', 'request', 'status'])
    parser.add_argument('--root', type=Path)
    parser.add_argument('--plugin')
    parser.add_argument('--publication', type=Path)
    parser.add_argument('--resume')
    args = parser.parse_args()
    if args.mode in ('request', 'status'):
        identity()
        version, _, attempt = args.resume.partition('@')
        key = attempt_key(ATTEMPT_NAMES[args.plugin], version, attempt)
        if args.mode == 'request':
            report(key)
        else:
            observe(key, os.environ['CLAWHUB_RELEASE_TOKEN'])
        return
    if args.mode == 'preflight':
        identity()
        protection()
        return
    current = describe(args.root, args.plugin)
    receipt = args.root / 'approval.json'
    if args.mode == 'prepare':
        require(not receipt.exists(), 'approval receipt already exists')
        receipt.write_text(json.dumps(current, indent=2) + '\n')
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as summary:
            summary.write('## Exact ClawPack for configured reviewer approval\n' +
                          json.dumps(current, indent=2) + '\n')
    else:
        require(read_json(receipt) == current, 'approval identity or tarball changed')
        if args.mode == 'receipt':
            record_delivery(args.root, current, read_json(args.publication))
    print(json.dumps(current))


if __name__ == '__main__':
    main()
