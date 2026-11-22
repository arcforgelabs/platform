"""One hosted, non-root, image-only inspection; no optional inputs or downstream job."""
import json
import os
from pathlib import Path
import platform
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'stage')]
import image
import keyrings
from refusal import Refusal, stage
import converter
import mount_map
from safeio import G, M, free, need

REF = 'refs/heads/proof/1634-image-mount-map-03'
REPO = 'arcforgelabs/platform'
REPO_ID = 1409878220
IMAGE_SHA = '7b90593f5532b49b7e3fe3d2743f0d1f0d822e5b07cebcd8e00c0df8069ecab9'


def creation(env, event):
    def check(code, fn):
        with stage(code): need(fn(), code)
    check('env-route', lambda: env['GITHUB_EVENT_NAME']=='push' and env['GITHUB_REF']==REF and
          env['RUNNER_ENVIRONMENT']=='github-hosted')
    check('env-repository', lambda: env['GITHUB_REPOSITORY']==REPO and env['GITHUB_REPOSITORY_ID']==str(REPO_ID))
    check('env-attempt', lambda: env['GITHUB_RUN_ATTEMPT']==env['GITHUB_RUN_NUMBER']=='1')
    check('env-identity', lambda: re.fullmatch('[0-9a-f]{40}',env['GITHUB_SHA']) and
          re.fullmatch('[1-9][0-9]{0,19}',env['GITHUB_RUN_ID']))
    check('event-flags', lambda: event['created'] is True and event['forced'] is False and event['deleted'] is False)
    check('event-ref', lambda: event['ref']==REF)
    check('event-sha', lambda: event['before']=='0'*40 and event['after']==env['GITHUB_SHA'])
    check('event-repository', lambda: event['repository']['full_name']==REPO and event['repository']['id']==REPO_ID
          and event['repository']['private'] is True)


def admission():
    with stage('env-route'): need(os.environ.get('GITHUB_EVENT_NAME')=='push','not push')
    with stage('privilege'): need(os.getuid()==os.geteuid()!=0,'wrong user')
    with stage('event-read'):
        with Path(os.environ['GITHUB_EVENT_PATH']).open('rb') as event: data=event.read(M+1)
        need(len(data)<=M,'oversized event')
    with stage('event-json'): event=json.loads(data)
    creation(os.environ,event)
    with stage('platform'):
        release=platform.freedesktop_os_release()
        need((release['ID'],release['VERSION_ID'],platform.machine())==('ubuntu','24.04','x86_64'),'wrong runner')
    for path,code in (('/usr/bin/gpgv','reader-gpgv'),('/usr/sbin/sfdisk','reader-sfdisk'),
                      ('/usr/sbin/blkid','reader-blkid'),('/usr/sbin/debugfs','reader-debugfs')):
        with stage(code): need(Path(path).is_file() and os.access(path,os.X_OK),'missing reader')
    with stage('scratch-path'):
        root=Path(os.environ['RUNNER_TEMP'])
        need(root.is_absolute() and root.resolve()==root and root.is_dir(),'unsafe scratch')
    with stage('scratch-space'): need(free(root)>=10*G,'insufficient space')
    return root


def receipt(table, sha, run_id):
    # Separate export boundary: never log raw tool output, fstab strings, filesystem labels or exception text.
    need(table.keys() == {'disk_guid','sector_size','disk_sectors','first_usable','last_usable','partitions',
                          'mounts','gpt_sha256'}, 'unexpected receipt fields')
    max_sector = 6*G//512
    def number(n, high):
        return type(n) is int and 1 <= n <= high
    def guid(s):
        return isinstance(s, str) and re.fullmatch('[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', s)
    need(guid(table['disk_guid']) and table['sector_size'] == 512 and type(table['sector_size']) is int
         and all(number(table[k], max_sector) for k in ('disk_sectors','first_usable','last_usable'))
         and re.fullmatch('[0-9a-f]{64}', table['gpt_sha256']), 'invalid receipt geometry')
    parts, mounts = table['partitions'], table['mounts']
    need(type(parts) is list and 3 <= len(parts) <= 4 and type(mounts) is list and len(mounts)==3, 'receipt counts')
    keys = {'slot','start','sectors','partuuid','type_guid'}
    for p in parts:
        need(p.keys()==keys and number(p['slot'],256) and number(p['start'],max_sector) and number(p['sectors'],max_sector)
             and guid(p['partuuid']) and guid(p['type_guid']), 'invalid receipt partition')
    for m,(target,fs) in zip(mounts, (('/','ext4'),('/boot','ext4'),('/boot/efi','vfat')), strict=True):
        need(m.keys()==keys|{'target','fstype'} and m['target']==target and m['fstype']==fs
             and any(all(type(m[k]) is type(p[k]) and m[k]==p[k] for k in keys) for p in parts), 'invalid receipt mount')
    need(re.fullmatch('[0-9a-f]{40}', sha) and re.fullmatch('[1-9][0-9]{0,19}', run_id), 'invalid run identity')
    result = json.dumps(dict(schema='gateway-1634-image-mount-map-v1', commit=sha, run_id=run_id,
                             image_sha256=IMAGE_SHA, signer=image.IMAGE_SIGNER, **table), sort_keys=True, separators=(',',':'))
    need(len(result) <= 4096, 'receipt too large')
    return result


def inspect(root):
    for ring,code in ((keyrings.ARCHIVE,'keyring-archive'),(keyrings.CLOUD,'keyring-cloud')):
        with stage(code): keyrings.checked_bytes(Path(ring),anchor=True)
    with stage('workspace'), tempfile.TemporaryDirectory(prefix='mountmap-1634-',dir=root) as tmp:
        work=Path(tmp)
        with converter.prepared(work) as executable:
            qcow=image.authenticated_qcow(work,work,IMAGE_SHA,stage=stage)
            with image.converted_raw(work,qcow,IMAGE_SHA,converter=executable,stage=stage) as raw:
                table=mount_map.inspect_raw(work,raw)
    with stage('receipt'): return receipt(table,os.environ['GITHUB_SHA'],os.environ['GITHUB_RUN_ID'])


def main(argv):
    with stage('entry'): need(argv in (['admit'],['inspect']),'unknown phase')
    os.umask(0o077)
    root=admission()
    if argv==['inspect']: print(inspect(root))


if __name__=='__main__':
    try: main(sys.argv[1:])
    except Refusal as exc: sys.exit('MOUNT_MAP_REFUSED '+exc.code)
    except Exception: sys.exit('MOUNT_MAP_REFUSED internal')
