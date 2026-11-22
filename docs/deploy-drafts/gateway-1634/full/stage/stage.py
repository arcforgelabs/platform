#!/usr/bin/env python3
"""Prepare one private dependency artifact. Never execute staged inputs."""
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_STORED

import apt_pkg
from keyrings import checked_bytes
from image import ARCHIVE, CLOUD, image_status, run
from safeio import G, M, digest, fetch, need, room, scratch_admit, seal, small
from snapshot import COMPONENTS, HOSTS, POCKETS, STAMP, indices, resolve, selection

HERE = Path(__file__).resolve().parent
PLAN = 'aa0b40f2cafa8edcc13344f22a472bb1bed0053a7b8f67d6ce56dbc878893798'


def plan():
    path = HERE/'plan.json'
    need(digest(path)==PLAN, 'historical plan changed')
    p = json.loads(path.read_bytes())
    need(len(p['assets'])==15 and len(p['role_apt_names'])==11,'wrong historical plan')
    return p


def releases(work, dest, p):
    origins = {}
    for name,pin in p['assets'].items():
        url = pin['url']
        hosts = {urlsplit(url).hostname}
        if pin['kind']=='wheel':
            url = 'https://pypi.org/pypi/ansible-core/'+pin['version']+'/json'
            md = work/'wheel.json'
            fetch(url,md,2*M,{'pypi.org'})
            rows = [r for r in json.loads(md.read_bytes())['urls'] if r['filename']==name and
                    r['packagetype']=='bdist_wheel' and r['digests']['sha256']==pin['sha256']]
            need(len(rows)==1,'wheel metadata mismatch')
            url, hosts = rows[0]['url'], {'files.pythonhosted.org'}
        elif name=='cloudflared_2026.8.2_amd64.deb':
            # Same vendor, exact original bytes. Keep the historical plan immutable.
            url='https://github.com/cloudflare/cloudflared/releases/download/2026.8.2/cloudflared-linux-amd64.deb'
            hosts={'github.com','release-assets.githubusercontent.com'}
        elif hosts=={'github.com'}:
            hosts.add('release-assets.githubusercontent.com')
        elif hosts=={'dl.k8s.io'}:
            hosts.add('cdn.dl.k8s.io')
        print('Verify release:', name, flush=True)
        fetch(url,dest/name,768*M,hosts,pin['sha256'])
        origins[name]=dict(url=url,sha256=pin['sha256'])
    return origins


def deb_id(work, path, row):
    v = run(['dpkg-deb','--show','--showformat=${Package}\\t${Version}\\t${Architecture}',str(path)], work, M)
    need(v.decode().split('\t')==[row['name'],row['version'],row['architecture']], 'unexpected deb control fields')


def assemble(work):
    """Private, empty, single-writer scratch; caller must have passed host admission."""
    apt_pkg.init_system()
    p = plan()
    payload = work/'payload'
    ev,rel,ub = [payload/n for n in ('provenance','release','ubuntu')]
    for d in (ev,rel,ub):
        d.mkdir(parents=True)
    status = ub/'image-dpkg-status'
    image = image_status(work,ev,status,p['image_sha256'])
    origins = releases(work,rel,p)
    allow = {'release/'+n:r['sha256'] for n,r in origins.items()}
    cf, = [rel/n for n,v in p['assets'].items() if v['name']=='cloudflared']
    cf_row = dict(p['assets'][cf.name],architecture='amd64')
    deb_id(work,cf,cf_row)
    sources = indices(work,ev)
    requirements = sorted(set(p['role_apt_names']+p['base_requirements']))
    ops = resolve(work,status,sources,requirements,[cf])
    all_ops = ops.copy()
    # A same-named newer/different package already on the image is not proof
    # of the separate pinned local deb. Ambiguity stops this candidate.
    need(ops.pop('cloudflared', None)==(cf_row['version'],'amd64'), 'cloudflared not uniquely selected')
    locks,debs = selection(sources,ops)
    for src in sources:
        src.unlink()
    for n,row in locks.items():
        need(n!=cf.name,'conflicting filename')
        fetch(debs[n]['url'],ub/n,512*M,HOSTS,row['sha256'],debs[n]['size'])
        deb_id(work,ub/n,row)
        allow['ubuntu/'+n] = row['sha256']
    # Re-solve with NO indices, only actual pinned debs, not system lists.
    second = resolve(work,status,[],requirements,[cf,*[ub/n for n in sorted(locks)]])
    need(second==all_ops,
         'selected bytes are not the simulated closure')
    allow['ubuntu/image-dpkg-status'] = image['status_sha256']
    lock_sha = small(ub/'ubuntu.lock.json',dict(suite='resolute',architecture='amd64',image_sha256=image['sha256'],
                                                status_sha256=image['status_sha256'],debs=locks))
    allow['ubuntu/ubuntu.lock.json'] = lock_sha
    metadata = ['SHA256SUMS','SHA256SUMS.gpg',*[s+'_InRelease' for s in POCKETS],
                *[s+'_'+c+'_Packages.xz' for s in POCKETS for c in COMPONENTS]]
    for n in metadata:
        allow['provenance/'+n]=digest(ev/n)
    record=dict(status='candidate; not independently reviewed',plan_sha256=PLAN,lock_sha256=lock_sha,
                image=image,snapshot_utc=STAMP,release_files=origins,ubuntu_debs=debs,indices=list(sources.values()),
                archive_keyring_sha256=digest(Path(ARCHIVE)),apt_version=apt_pkg.VERSION,
                policy='amd64; equal-priority authenticated indices; always include phased; no recommends', requirements=requirements)
    allow['provenance/candidate.json']=small(ev/'candidate.json',record)
    return payload, allow


def archive(work, payload, allow):
    size=seal(payload,allow)
    room(work,size+4*M)
    dst=work/'gateway-stage-1634-candidate.zip'
    with ZipFile(dst,'x',compression=ZIP_STORED,allowZip64=False) as z:
        for name in sorted(allow):
            need(len(name.encode())<=512,'overlong ZIP member')
            z.write(payload/name,name)
    need(dst.stat().st_size <= 2*G-M,'archive too large for single artifact with transport framing')
    return dst


def admission():
    env = os.environ
    expected = {'GITHUB_REPOSITORY':'arcforgelabs/platform','GITHUB_REPOSITORY_ID':'1409878220',
                'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1',
                'GITHUB_REF':'refs/heads/proof/1634-stage-deps-03','RUNNER_ENVIRONMENT':'github-hosted'}
    need(all(env.get(k)==v for k,v in expected.items()), 'wrong staging invocation')
    evt=json.loads(Path(env['GITHUB_EVENT_PATH']).read_bytes())
    need(evt['repository']['private'] is True and evt['created'] is True and evt['before']=='0'*40
         and evt['after']==env['GITHUB_SHA'] and evt['ref']==expected['GITHUB_REF'], 'not the creating push')


def main():
    admission()
    need(os.geteuid()!=0, 'unprivileged only')
    os.umask(0o077)
    for cmd in ('/usr/sbin/debugfs','/usr/sbin/sfdisk','apt-get','dpkg-deb','xz','gpgv'):
        need(shutil.which(cmd,path='/usr/bin:/bin') is not None,'missing preinstalled tool: '+cmd)
    for k in (ARCHIVE, CLOUD):
        checked_bytes(Path(k), anchor=True)
    host=Path(os.environ['RUNNER_TEMP'])
    root=host/'stage-1634/fs'
    scratch_admit(host,root)
    with tempfile.TemporaryDirectory(dir=root,prefix='work-') as tmp:
        work=Path(tmp)
        dst=archive(work,*assemble(work))
        dst.rename(root/dst.name)
        print('Candidate archive:', dst.name, digest(root/dst.name), (root/dst.name).stat().st_size, flush=True)


if __name__=='__main__':
    main()
