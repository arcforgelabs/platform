"""No third-party dependencies: admit the hosted creation before any sudo, APT or image IO."""
import json
import os
from pathlib import Path
import platform
import re
import sys

BRANCH = 'proof/1634-stock-witness-qualification-01'
REF = 'refs/heads/' + BRANCH
DIAGNOSTIC = 'refs/heads/proof/1634-admission-diagnostic-01'
REPO = 'arcforgelabs/platform'
REPO_ID = 1409878220


def check(env, event, *, diagnostic=False):
    ref = DIAGNOSTIC if diagnostic else REF
    expected = dict(GITHUB_EVENT_NAME='push', GITHUB_REF=ref, GITHUB_RUN_ATTEMPT='1', GITHUB_RUN_NUMBER='1',
                    RUNNER_ENVIRONMENT='github-hosted', GITHUB_REPOSITORY=REPO, GITHUB_REPOSITORY_ID=str(REPO_ID))
    head = env.get('GITHUB_SHA','')
    repo = event['repository']
    if not (all(env.get(k) == v for k,v in expected.items()) and re.fullmatch('[0-9a-f]{40}',head)
            and event['created'] is True and event['deleted'] is False and event['forced'] is False
            and event['ref'] == ref and event['before'] == '0'*40 and event['after'] == head
            and repo['id'] == REPO_ID and repo['full_name'] == REPO and repo['private'] is True):
        raise ValueError('not the one-use private creating push')


def hosted(*, diagnostic=False):
    release = platform.freedesktop_os_release()
    if not (os.getuid() == os.geteuid() != 0 and platform.machine() == 'x86_64'
            and (release['ID'],release['VERSION_ID']) == ('ubuntu','24.04')):
        raise ValueError('not the required non-root Noble runner')
    if os.environ.get("GITHUB_EVENT_NAME") != "push":
        raise ValueError("not a push event")
    with Path(os.environ['GITHUB_EVENT_PATH']).open('rb') as f:
        raw = f.read(1024**2+1)
    if len(raw) > 1024**2:
        raise ValueError('oversized event')
    check(os.environ,json.loads(raw), diagnostic=diagnostic)


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--diagnostic']):
        sys.exit('unrecognized host route')
    hosted(diagnostic=bool(sys.argv[1:]))
