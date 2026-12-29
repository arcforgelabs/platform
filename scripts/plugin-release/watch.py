"""Check pending Platform releases from an operator workstation. Read only."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import urlopen

REPO = 'arcforgelabs/platform'
WORKFLOW = 'plugin-clawhub-release.yml'


def gh(*args):
    return subprocess.check_output(['gh', *args, '--repo', REPO], timeout=60,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def discover(since, records, errors):
    runs = json.loads(gh('run', 'list', '--workflow', WORKFLOW, '--branch', 'main',
                         '--event', 'workflow_dispatch', '--created', '>=' + since,
                         '--limit', '1000', '--json',
                         'databaseId,attempt,displayTitle,status,conclusion,headSha'))
    for run in runs:
        match = re.fullmatch(r'plugin-clawhub-release\.yml \[([a-z-]+)\] publish', run['displayTitle'])
        if not match or run['status'] != 'completed':
            continue
        rid = str(int(run['databaseId']))
        key = rid + '.' + str(int(run['attempt']))
        if key in records and records[key]['status'] != 'discovery-error':
            continue
        try:
            read_attempt(run, rid, key, match[1], records)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
            records[key] = dict(status='discovery-error', error=type(exc).__name__)
            errors.append(key)


def read_attempt(run, rid, key, plugin, records):
    artifact = 'clawhub-publication-' + plugin
    listing = json.loads(subprocess.check_output(
        ['gh', 'api', f'repos/{REPO}/actions/runs/{rid}/artifacts?name={artifact}'],
        timeout=30, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
    if not listing['total_count']:
        return  # Some builds stop before submission.
    with tempfile.TemporaryDirectory() as folder:
        gh('run', 'download', rid, '--name', artifact, '--dir', folder)
        root = Path(folder)
        attempt = root / 'attempt.json'
        published = root / 'clawpack/publication-receipt.json'
        if attempt.exists():
            data = json.loads(attempt.read_bytes())
        elif published.exists():
            data = json.loads(published.read_bytes())['publication']
        else:
            return
        approval = json.loads((root / 'clawpack/approval.json').read_bytes())
        if (approval['source'] != run['headSha'] or approval['run'] != rid or
                approval['attempt'] != str(run['attempt']) or
                approval['name'] != data['name'] or approval['version'] != data['version'] or
                not re.fullmatch(r'@arcforgelabs/[a-z0-9-]+', data['name']) or
                not re.fullmatch(r'\d+\.\d+\.\d+[-+.a-zA-Z0-9]*', data['version'])):
            raise ValueError('Unexpected approval for ' + key)
        status = data.get('publicationStatus', 'pending')
        records[key] = dict(name=data['name'], version=data['version'],
                            digest=data.get('artifactSha256', approval['tarball_sha256']),
                            status='published-awaiting-scan' if status == 'published' else status)


def lookup(record):
    url = ('https://clawhub.ai/api/v1/packages/' + quote(record['name'], safe='') +
           '/versions/' + quote(record['version'], safe=''))
    try:
        with urlopen(url, timeout=15) as response:
            result = json.loads(response.read(4 * 1024 * 1024))
    except HTTPError as error:
        if error.code == 404:
            return 'pending'
        raise
    version = result['version']
    if (result['package']['name'] != record['name'] or version['version'] != record['version']
            or not re.fullmatch('[a-f0-9]{64}', record['digest'])
            or (version.get('artifact') or {}).get('sha256') != record['digest']):
        return 'check-identity'
    scan = (version.get('llmAnalysis') or {}).get('status')
    return 'published-' + (scan if scan in ('clean', 'suspicious', 'malicious') else 'awaiting-scan')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state', type=Path)
    path = parser.parse_args().state
    records = json.loads(path.read_bytes()) if path.exists() else {}
    now = datetime.now(timezone.utc)
    errors = []
    try:
        discover((now - timedelta(days=7)).date().isoformat(), records, errors)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        errors.append('discovery (check GitHub CLI 2.50+ and Actions read access)')
    for key, item in records.items():
        if item['status'] not in ('pending', 'published-awaiting-scan'):
            continue
        start = item.setdefault('firstSeen', now.isoformat())
        try:
            item['status'] = lookup(item)
            item['checked'] = now.isoformat()
            item.pop('error', None)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            item['error'] = type(exc).__name__
            errors.append(key)
        if (item['status'] in ('pending', 'published-awaiting-scan') and
                now - datetime.fromisoformat(start) >= timedelta(hours=24)):
            item['status'] = 'needs-review'
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(records, indent=2) + '\n')
    tmp.replace(path)
    if errors:
        raise SystemExit('Release check failed for ' + ', '.join(errors))


if __name__ == '__main__':
    main()
