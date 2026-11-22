"""Hosted-runner online intake ONLY. Never parse ZIP, disk image or signed contents here."""
import hashlib
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import job

M = 1 << 20
API = 'https://api.github.com/repos/'+job.REPO+'/actions/'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def admission(env, event):
    expected = dict(GITHUB_EVENT_NAME='push', GITHUB_REF=job.AUDIT_REF, GITHUB_RUN_ATTEMPT='1',
                    RUNNER_ENVIRONMENT='github-hosted', GITHUB_REPOSITORY=job.REPO, GITHUB_REPOSITORY_ID=str(job.REPO_ID))
    need(all(env.get(k) == v for k, v in expected.items()) and event['created'] is True and event['deleted'] is False
         and event['before'] == '0'*40 and event['after'] == env['GITHUB_SHA'] and event['ref'] == job.AUDIT_REF
         and event['repository']['id'] == job.REPO_ID and event['repository']['private'] is True, 'not admitted audit creation')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


HTTP = build_opener(ProxyHandler({}), NoRedirect())


def api(path, token):
    request = Request(API+path, headers={'Authorization':'Bearer '+token, 'Accept':'application/vnd.github+json',
                                         'X-GitHub-Api-Version':'2022-11-28'})
    return HTTP.open(request, timeout=45)


def metadata(path, token):
    with api(path, token) as res:
        data = res.read(M+1)
        need(res.status == 200 and len(data) <= M, 'unexpected metadata')
        return json.loads(data)


def qualify(run, artifact):
    need(run['id'] == job.RUN and run['run_attempt'] == 1 and run['head_sha'] == job.COMMIT and
         run['head_branch'] == job.STAGE_BRANCH and run['status'] == 'completed' and run['conclusion'] == 'success'
         and run['event'] == 'push' and run['path'] == '.github/workflows/gateway-stage-deps-1634-once.yml'
         and run['repository']['id'] == job.REPO_ID and run['head_repository']['id'] == job.REPO_ID, 'wrong staging run')
    link = artifact['workflow_run']
    need(artifact['id'] == job.ARTIFACT and artifact['expired'] is False and artifact['size_in_bytes'] == job.ZIP_SIZE
         and artifact['digest'] == 'sha256:'+job.ZIP_SHA and link['id'] == job.RUN and link['head_sha'] == job.COMMIT
         and link['repository_id'] == link['head_repository_id'] == job.REPO_ID, 'wrong or expired artifact')


def blob_url(url):
    u = urlsplit(url)
    need(u.scheme == 'https' and u.netloc == u.hostname and not u.fragment and
         u.hostname.endswith(('.blob.core.windows.net', '.actions.githubusercontent.com', '.githubusercontent.com')),
         'unexpected artifact storage origin')
    return url


def store(res, path, limit, *, size=None, pin=None):
    n, h = 0, hashlib.sha256()
    length = res.headers.get('Content-Length')
    need(res.status == 200 and (length is None or (0 < int(length) <= limit and size in (None, int(length)))),
         'unexpected download length/status')
    with path.open('xb') as dst:
        while block := res.read(min(M, limit-n+1)):
            n += len(block)
            need(n <= limit, 'download too large')
            dst.write(block)
            h.update(block)
    need(0 < n and (size is None or n == size) and (not pin or h.hexdigest() == pin), 'download pin mismatch')


def sole_attempt(token, run_id, sha):
    branch = job.AUDIT_REF.removeprefix('refs/heads/')
    page = metadata('runs?'+urlencode(dict(branch=branch, event='push', per_page=2)), token)
    runs = page['workflow_runs']
    need(page['total_count'] == len(runs) == 1 and runs[0]['id'] == run_id and runs[0]['head_sha'] == sha
         and runs[0]['head_branch'] == branch and runs[0]['run_attempt'] == 1
         and runs[0]['path'] == '.github/workflows/gateway-audit-deps-1634-once.yml', 'not the sole audit run')


def artifact(dest, token):
    path = 'artifacts/'+str(job.ARTIFACT)
    qualify(metadata('runs/'+str(job.RUN), token), metadata(path, token))
    try:
        with api(path+'/zip', token):
            raise ValueError('expected signed artifact redirect')
    except HTTPError as e:
        with e:
            need(e.code == 302, 'artifact download not available')
            location = blob_url(e.headers['Location'])
    # New credential-free request; do not forward API headers, print signed URLs or follow further redirects.
    with HTTP.open(location, timeout=90) as res:
        store(res, dest/'candidate.zip', job.ZIP_SIZE, size=job.ZIP_SIZE, pin=job.ZIP_SHA)


def canonical(dest):
    for name, limit, pin in [('SHA256SUMS', M, None), ('SHA256SUMS.gpg', M, None), (job.IMAGE_NAME, 1024*M, job.IMAGE_SHA)]:
        with HTTP.open(job.IMAGE_BASE+name, timeout=90) as res:
            store(res, dest/name, limit, pin=pin)


if __name__ == '__main__':
    try:
        admission(os.environ, json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes()))
        dest = Path(os.environ['RUNNER_TEMP'])/'audit-1634/fs/inputs'
        if sys.argv[1:] == ['artifact']:
            token = os.environ.pop('AUDIT_API_TOKEN')
            sole_attempt(token, int(os.environ['GITHUB_RUN_ID']), os.environ['GITHUB_SHA'])
            artifact(dest, token)
        elif sys.argv[1:] == ['canonical']:
            canonical(dest)
        elif sys.argv[1:] != ['admit']:
            raise ValueError('unknown phase')
    except Exception as exc:
        # urllib errors may contain a signed URL. Never print raw diagnostics from this transfer phase.
        sys.exit('audit intake refused in '+str(sys.argv[1:])+': '+type(exc).__name__)
