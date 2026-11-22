"""Metadata-only qualification, not an installer. Never run control or payload bytes."""
from hashlib import sha256
import json
import re
from zipfile import ZipFile, ZIP_STORED

import apt_pkg
import control_schema as schema
import job
import signed
from signed import need

LOCK = '84119f98b9bdf6b07b0942a4d5fb9b227e9442674bf1aca2e950c19dae7bb62e'
STATUS = '607863ad1d2ba94403bb46a9df9c3b20d35373a3dcca0bc8768a5cb52de945f2'
CF = 'cloudflared_2026.8.2_amd64.deb'


def packages(bundle, plan):
    # Called only AFTER authenticating and extracting the original status; do not
    # expand the bundle beside the raw disk. Authenticate before either parser.
    need(bundle.stat().st_size==job.ZIP_SIZE and signed.digest(bundle)==job.ZIP_SHA,'wrong accepted ZIP')
    with ZipFile(bundle) as z:
        i, = [i for i in z.infolist() if i.filename=='ubuntu/ubuntu.lock.json']
        need(i.compress_type==ZIP_STORED and 0<i.file_size==i.compress_size<=1048576,'unexpected lock member')
        raw = z.read(i)
    need(sha256(raw).hexdigest()==LOCK,'wrong independent lock')
    rows=json.loads(raw)['debs']
    need(len(rows)==9 and CF not in rows,'wrong lock count')
    cf=plan['assets'][CF]
    rows[CF]=dict(name='cloudflared',version=cf['version'],architecture='amd64',sha256=cf['sha256'])
    need(len({v['name'] for v in rows.values()})==10 and all(schema.token(v['name'],schema.NAME) for v in rows.values()),'wrong package names')
    return rows


# Exact complete bytes (not a regex for a line that looks inert). Labels never
# authorize even this body: interpreter/startup and other phases are separate.
NOOP = {sha256(b).hexdigest() for b in (b'#!/bin/sh\nexit 0\n', b'#!/bin/sh\nset -e\nexit 0\n')}
WORDS = {'service-manager': rb'systemctl|systemd-run|daemon-reload|telinit',
         'service-helper': rb'invoke-rc\.d|service\s|deb-systemd-|update-rc\.d|/init\.d/',
         'process-launch': rb'start-stop-daemon|nohup|\bexec\b|\bspawn|subprocess|Popen',
         'trigger-helper': rb'dpkg-trigger', 'python-helper': rb'py3compile|py3clean|compileall',
         'connector': rb'cloudflared|tailscale', 'workload': rb'platform-|order-runner|batch|user-sync'}


def labels(member,body):
    h=sha256(body).hexdigest()
    if member=='triggers': return h,['declarations']
    if h in NOOP: return h,['literal-noop']
    return h,['review-required',*sorted(k for k,v in WORDS.items() if re.search(v,body,re.I))]


def installed(status):
    result={}
    with status.open('rb') as f:
        for r in apt_pkg.TagFile(f):
            need(not r.get('Triggers-Awaited') and not r.get('Triggers-Pending'),'pending original triggers')
            name,arch=r['Package'],r['Architecture']
            key=(name,arch)
            need(key not in result,'ambiguous original status')
            result[key]=(r['Status'],r['Version'])
    return result


def declarations(body):
    for line in body.decode('ascii').splitlines():
        words=line.partition('#')[0].split()
        if not words:
            continue
        need(len(words)==2 and words[0] in schema.ACTIONS and
             (schema.path(words[1]) or schema.token(words[1],schema.NAME)), 'unsupported trigger declaration')
        yield words


def assemble(rows, db, original, scans):
    scripts, registry, unincorp = original
    need(not unincorp,'pending unincorporated triggers')
    report=dict(activation='blocked',packages=[],controls=[],file_hits=[],declared_hits=[],declarations=[],units=[],registry_sha256=sha256(registry).hexdigest())
    interests=[]
    for line in registry.decode('ascii').splitlines():
        root,handler=line.split()
        owner,sep,mode=handler.partition('/')
        need(schema.path(root) and schema.token(owner,schema.STEM) and (not sep or mode=='noawait'),'unsupported file interest')
        interests.append((root,owner,mode or 'await'))
    need(len(interests)<=512,'too many file interests')
    def state(name):
        base,_,arch=name.partition(':')
        hits=[v for (n,a),v in db.items() if n==base and (not arch or arch==a)]
        need(len(hits)<=1 and (not hits or hits[0][0]=='install ok installed'),'unsupported original package state')
        return hits[0][1] if hits else None
    def emit(side,stem,version,bodies):
        for member,body in sorted(bodies.items()):
            need(member in schema.MEMBERS,'unsupported script member')
            report['controls'].append([side,stem,version,member,*labels(member,body)])
    roots={root for root,_,_ in interests}
    declared_owners={}
    for owner,bodies in scripts.items():
        for action,target in declarations(bodies.get('triggers',b'')):
            if action.startswith('interest'):
                declared_owners.setdefault(target,set()).add(owner)
    relevant=set()
    for filename,row in sorted(rows.items()):
        name,new=row['name'],row['version']; old=state(name)
        need(old is None or apt_pkg.version_compare(new,old)>0,'not an addition or upgrade')
        report['packages'].append([name,old,new,row['architecture'],row['sha256']]); relevant.add(name)
        bodies,paths=scans[filename]; emit('incoming',name,new,bodies)
        # Ancestor matching avoids the /usr/share/foo vs /usr/share/foobar ambiguity.
        matched=set()
        for p in paths:
            cursor=p
            while cursor:
                if cursor in roots: matched.add(cursor)
                cursor=cursor.rpartition('/')[0]
            unit=re.fullmatch(r'/(?:usr/)?lib/systemd/(?:system|user)/([^/]+\.(?:service|timer|socket|path|target))',p)
            if unit: report['units'].append([name,unit[1]])
        for root,owner,mode in interests:
            if root in matched:
                report['file_hits'].append([name,root,owner,mode]); relevant.add(owner)
        for action,target in declarations(bodies.get('triggers',b'')):
            report['declarations'].append([name,action,target])
            if action.startswith('activate'):
                for owner in sorted(declared_owners.get(target,())):
                    report['declared_hits'].append([name,target,owner]); relevant.add(owner)
    for owner in sorted(relevant):
        base=owner.partition(':')[0]; stems=[k for k in scripts if k.partition(':')[0]==base]
        need(len(stems)<=1 and (state(owner) is None or len(stems)==1),'missing or ambiguous original control stem')
        if stems and scripts[stems[0]]:
            ver=state(stems[0]); need(ver is not None,'orphaned original controls')
            if not any(r[1]==stems[0] and r[0]=='original' for r in report['controls']):
                emit('original',stems[0],ver,scripts[stems[0]])
    for k in ('controls','packages','units','file_hits','declared_hits','declarations'): report[k].sort()
    schema.validate(report)
    return report
