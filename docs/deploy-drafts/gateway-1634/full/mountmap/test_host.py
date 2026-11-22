"""Offline validation of the production route, trust-to-parser handoff and export boundary."""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import yaml

import host
import image
from test_mount_map import fixture

WORKFLOW = host.HERE.parents[4]/'.github/workflows/gateway-image-mount-map-1634-02.yml'
BASE = '954b905f0c09ad6f79c1e659de838bcc63d336a0'
SHA = 'e'*40
BRANCH = 'refs/heads/proof/1634-image-mount-map-02'


class HostTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        # Host/reader integration fixtures never invoke networked converter preparation.
        selected=patch.object(host.converter,'prepared',side_effect=lambda _:nullcontext(image.QEMU_IMG))
        selected.start(); self.addCleanup(selected.stop)

    def test_sole_private_creation(self):
        env = dict(GITHUB_EVENT_NAME='push', GITHUB_REF=BRANCH, GITHUB_SHA=SHA, GITHUB_RUN_ATTEMPT='1',
                   GITHUB_RUN_NUMBER='1', GITHUB_RUN_ID='123', RUNNER_ENVIRONMENT='github-hosted',
                   GITHUB_REPOSITORY='arcforgelabs/platform', GITHUB_REPOSITORY_ID='1409878220')
        repo = dict(id=1409878220, full_name='arcforgelabs/platform', private=True)
        event = dict(created=True, forced=False, deleted=False, before='0'*40, after=SHA, ref=BRANCH, repository=repo)
        host.creation(env,event)
        for key, v in env.items():
            with self.subTest(key), self.assertRaises(ValueError): host.creation(dict(env, **{key:v+'x'}), event)
        for key, v in dict(created=False, forced=True, deleted=True, before=SHA, after='a'*40, ref='main').items():
            with self.subTest(key), self.assertRaises(ValueError): host.creation(env,dict(event, **{key:v}))
        for key, v in dict(id=1, full_name='other/platform', private=False).items():
            with self.subTest(key), self.assertRaises(ValueError): host.creation(env,dict(event,repository=dict(repo, **{key:v})))
        result = subprocess.run(['/usr/bin/python3','-IB',host.HERE/'host.py','inspect'], env={}, capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual((result.stdout,result.stderr), (b'',b'MOUNT_MAP_REFUSED env-route\n'))

    def test_preflight_missing_reader_and_event_are_independent(self):
        eventfile=self.work/'event'
        env=dict(GITHUB_EVENT_PATH=str(eventfile),GITHUB_EVENT_NAME='push',GITHUB_REF=host.REF,GITHUB_SHA=SHA,
                 GITHUB_RUN_ATTEMPT='1',GITHUB_RUN_NUMBER='1',GITHUB_RUN_ID='42',RUNNER_ENVIRONMENT='github-hosted',
                 GITHUB_REPOSITORY=host.REPO,GITHUB_REPOSITORY_ID=str(host.REPO_ID),RUNNER_TEMP=str(self.work))
        event=dict(ref=host.REF,created=True,forced=False,deleted=False,before='0'*40,after=SHA,
                   repository=dict(full_name=host.REPO,id=host.REPO_ID,private=True))
        with (patch.dict(os.environ,env),patch('os.getuid',return_value=1000),patch('os.geteuid',return_value=1000),
              patch.object(host.platform,'machine',return_value='x86_64'),patch.object(host.platform,'freedesktop_os_release',
                   return_value=dict(ID='ubuntu',VERSION_ID='24.04')),patch('os.access',return_value=True),
              patch.object(host,'free',return_value=10*host.G),patch.object(image,'fetch',side_effect=AssertionError)):
            eventfile.write_text(json.dumps(event))
            for missing,code in [('/usr/bin/gpgv','reader-gpgv'),('/usr/sbin/blkid','reader-blkid'),
                                 ('/usr/sbin/sfdisk','reader-sfdisk'),('/usr/sbin/debugfs','reader-debugfs')]:
                with patch.object(Path,'is_file',lambda p:str(p)!=missing),self.assertRaisesRegex(host.Refusal,'^'+code+'$'):
                    host.main(['admit'])
            with patch.object(Path,'is_file',lambda p:str(p)!=image.QEMU_IMG):
                self.assertEqual(host.admission(),self.work) # preparation still required before image intake
            eventfile.write_text(json.dumps(event|{'before':SHA}))
            with patch.object(Path,'is_file',side_effect=AssertionError),self.assertRaisesRegex(host.Refusal,'^event-sha$'):
                host.admission()
            eventfile.write_text('private-invalid')
            with self.assertRaisesRegex(host.Refusal,'^event-json$'): host.admission()

    def test_exact_tree_gate_and_workflow(self):
        w = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(w['on'], {'push':{'branches':[BRANCH.split('refs/heads/')[1]]}})
        self.assertEqual(w['permissions'], {'contents':'read'})
        job, = w['jobs'].values()
        self.assertEqual((job['timeout-minutes'],job['runs-on']),('25','ubuntu-24.04'))
        checkout, guard, rings, inspect = job['steps']
        self.assertEqual(checkout['uses'],'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1')
        self.assertEqual(checkout['with'],{'fetch-depth':'2','persist-credentials':'false','ref':'${{ github.sha }}'})
        self.assertNotIn('uses',rings); self.assertNotIn('uses',inspect)
        # Run the actual shell guard against fixture Git observations. No git writes, sudo, checkout or intake.
        cmd, source = guard['run'].rsplit('/usr/bin/python3',1)
        self.assertIn('host.py" admit',source)
        full = 'docs/deploy-drafts/gateway-1634/full/'
        names = ['A\t.github/workflows/'+WORKFLOW.name,'M\t'+full+'stage/image.py']
        names += ['M\t'+full+'mountmap/'+s for s in ('host.py','mount_map.py','test_host.py','README.md')]
        names += ['A\t'+full+'mountmap/'+s for s in ('converter.py','test_converter.py','preflight-evidence.md','refusal.py','test_measurement_stages.py')]
        observations = dict(GITHUB_SHA=SHA, PERSON=SHA+' '+BASE, CHANGES='\n'.join(names), MODE='100644 blob', STATUS='')
        git = '''git() { case "$1" in
            rev-list) echo "$PERSON";; diff) echo "$CHANGES";; ls-tree) echo "$MODE";; status) echo "$STATUS";; *) return 2;; esac; }
'''
        for change, allowed in [({},True),({'PERSON':SHA+' '+SHA},False),({'PERSON':SHA+' '+BASE+' '+SHA},False),
                                ({'CHANGES':observations['CHANGES']+'\nM\tAGENTS.md'},False),
                                ({'CHANGES':'\n'.join(names[:-1])},False),({'MODE':'120000 blob'},False),
                                ({'STATUS':'?? ignored.py'},False)]:
            with self.subTest(change):
                p = subprocess.run(['bash','-c',git+cmd], env=observations|change, capture_output=True)
                self.assertEqual(p.returncode == 0, allowed, p.stderr)

    def test_reject_before_parser_and_cleanup(self):
        def detached_only(url,dst,*_):
            self.assertIn(dst.name,('SHA256SUMS','SHA256SUMS.gpg'))
            dst.write_bytes(b'untrusted')
        with (patch.object(host.keyrings,'checked_bytes',side_effect=ValueError('no anchors')),
              patch.object(image,'fetch',side_effect=AssertionError), self.assertRaisesRegex(host.Refusal,'^keyring-archive$')):
            host.inspect(self.work)
        with (patch.object(host.keyrings,'checked_bytes'), patch.object(image,'fetch',side_effect=detached_only),
              patch.object(image,'signed',side_effect=ValueError('bad sig')),
              patch.object(host.mount_map,'inspect_raw',side_effect=AssertionError), self.assertRaisesRegex(host.Refusal,'^sums-signature$')):
            host.inspect(self.work)
        self.assertEqual(list(self.work.iterdir()),[])
        with (patch.object(host.keyrings,'checked_bytes'), patch.object(image,'fetch',side_effect=detached_only),
              patch.object(image,'signed'), self.assertRaisesRegex(host.Refusal,'^sums-pin$')):
            host.inspect(self.work)
        self.assertEqual(list(self.work.iterdir()),[])

    def test_conversion_handoff_and_typed_only_export(self):
        source = fixture(self.work)
        scratch = self.work/'scratch'; scratch.mkdir()
        header = bytearray(104); header[:4] = b'QFI\xfb'
        struct.pack_into('>IQIIQI',header,4,3,0,0,16,source.stat().st_size,0)
        pin = hashlib.sha256(header).hexdigest()
        def fetch(url,dst,*_):
            form = {'SHA256SUMS': f'{pin} *{image.NAME}\n'.encode(),'SHA256SUMS.gpg':b'fixture',image.NAME:header}
            dst.write_bytes(form[dst.name])
        real_run = subprocess.run
        def convert(cmd,**kw):
            if cmd[0] == image.QEMU_IMG:
                shutil.copyfile(source,cmd[-1]); return
            return real_run(cmd,**kw)
        with (patch.object(host.keyrings,'checked_bytes'), patch.object(image,'signed'),
              patch.object(image,'fetch',side_effect=fetch), patch.object(host,'IMAGE_SHA',pin),
              patch.object(image.subprocess,'run',side_effect=convert),patch.dict(os.environ,GITHUB_SHA=SHA,GITHUB_RUN_ID='42')):
            text = host.inspect(scratch)  # real bounded header, raw mode, GPT/filesystem readers and output filter
        self.assertEqual(list(scratch.iterdir()),[])
        self.assertLessEqual(len(text),4096)
        result=json.loads(text)
        self.assertEqual((result['image_sha256'],result['commit'],result['run_id']),(pin,SHA,'42'))
        self.assertEqual([(r['target'],r['slot']) for r in result['mounts']], [('/',7),('/boot',2),('/boot/efi',11)])
        table={k:v for k,v in result.items() if k not in ('schema','image_sha256','commit','run_id','signer')}
        for bad in (dict(table,raw_log='no'),dict(table,disk_guid='label'),dict(table,last_usable=True)):
            with self.assertRaises(ValueError): host.receipt(bad,SHA,'42')
        table['mounts'][0]['target'] = '/from-image'
        with self.assertRaises(ValueError): host.receipt(table,SHA,'42')
