"""Offline tests for pre-sudo admission, host package trust, exact image signer and route."""
import copy
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

import yaml
import admit
import image
import keyrings

HERE = Path(__file__).resolve().parent


class Trust(unittest.TestCase):
    def test_admission(self):
        env = dict(GITHUB_EVENT_NAME='push', GITHUB_REF=admit.REF, GITHUB_RUN_ATTEMPT='1', GITHUB_RUN_NUMBER='1',
                   RUNNER_ENVIRONMENT='github-hosted', GITHUB_REPOSITORY=admit.REPO,
                   GITHUB_REPOSITORY_ID=str(admit.REPO_ID), GITHUB_SHA='c'*40)
        event = dict(ref=admit.REF, created=True, deleted=False, forced=False, before='0'*40, after=env['GITHUB_SHA'],
                     repository=dict(id=admit.REPO_ID,full_name=admit.REPO,private=True))
        admit.check(env,event)
        for field in env:
            with self.assertRaises(ValueError): admit.check(env | {field:'other'},event)
        for field in event.keys()-{'repository'}:
            with self.assertRaises(ValueError): admit.check(env,event | {field:'other'})
        for field in event['repository']:
            bad = copy.deepcopy(event); bad['repository'][field] = 'other'
            with self.assertRaises(ValueError): admit.check(env,bad)

    def test_signer(self):
        tool = '/usr/bin/gpgv'
        ring = Path(image.CLOUD)
        good = f'[GNUPG:] VALIDSIG {image.IMAGE_SIGNER} 2026-11-08 123\n'.encode()
        for text in [good,b'',good+good,good.replace(image.IMAGE_SIGNER.encode(),b'0'*40)]:
            with patch('image.checked_bytes') as checked, patch('image.run',return_value=text) as run:
                if text == good: image.signed(HERE,str(ring),'sums','sig')
                else:
                    with self.assertRaisesRegex(ValueError,'unexpected cloud image signer'):
                        image.signed(HERE,str(ring),'sums','sig')
                checked.assert_called_once_with(ring,anchor=True)
                self.assertEqual(run.call_args.args[0],[tool,'--homedir',str(HERE),'--keyring',str(ring),
                                                       '--status-fd','1','sig','sums'])
        with patch('image.checked_bytes',side_effect=ValueError), patch('image.run') as run:
            with self.assertRaises(ValueError): image.signed(HERE,str(ring),'sums','sig')
            run.assert_not_called()

    def test_apt_sources(self):
        # Ask the real host APT to enumerate URIs only, without downloads, sudo, system lists or installation.
        root = '/var/lib/gateway-1634-observe-apt'
        sources = (HERE/'host.sources.list').read_text()
        for line in sources.splitlines():
            self.assertEqual(line.split('] ')[0], 'deb [arch=amd64 signed-by='+keyrings.ARCHIVE)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for d in ['lists/partial','debs/partial','empty']: (work/d).mkdir(parents=True)
            (work/'sources.list').write_text(sources)
            cfg=work/'apt.conf'; cfg.write_text((HERE/'host.apt.conf').read_text().replace(root,tmp))
            env=dict(PATH='/usr/bin:/bin',LC_ALL='C',APT_CONFIG=str(cfg))
            opts=subprocess.check_output(['/usr/bin/apt-config','dump'],env=env,text=True)
            for key in ['parts','sourceparts','netrcparts','trustedparts','preferencesparts']:
                self.assertIn(f'Dir::Etc::{key} "{work}/empty";',opts)
            self.assertNotIn('Pre-Invoke',opts)
            rows = subprocess.check_output(['/usr/bin/apt-get','--print-uris','update'],env=env,text=True).splitlines()
            urls = [r.split("'")[1] for r in rows]
            self.assertEqual({urlsplit(u).netloc for u in urls},{'archive.ubuntu.com','security.ubuntu.com'})
            self.assertEqual({u for u in urls if u.endswith('InRelease')},{f'https://{host}/ubuntu/dists/{p}/InRelease'
                             for host,p in [('archive.ubuntu.com','noble'),('archive.ubuntu.com','noble-updates'),
                                            ('security.ubuntu.com','noble-security')]})

    def test_alternate_routes(self):
        workflows = HERE.parents[4]/'.github/workflows'
        pushes={}; followers={}
        for f in workflows.iterdir():
            if f.suffix not in ('.yml','.yaml'): continue
            triggers = yaml.load(f.read_bytes(),Loader=yaml.BaseLoader)['on']
            if isinstance(triggers,str): triggers = {triggers:None}
            if isinstance(triggers,list): triggers = dict.fromkeys(triggers)
            self.assertNotIn('create',triggers)
            if 'push' in triggers: pushes[f.name] = triggers['push']['branches']
            if 'workflow_run' in triggers: followers[f.name] = triggers['workflow_run']['workflows']
        self.assertEqual(pushes,{'ci.yml':['main'],'data.yml':['main'],'workflow-sanity.yml':['main'],
                         'gateway-admission-diagnostic-1634-once.yml':['proof/1634-admission-diagnostic-01'],
                         'gateway-admission-diagnostic-1634-02.yml':['proof/1634-admission-diagnostic-02'],
                         'gateway-guest-mount-1634-once.yml':['proof/1634-guest-mount-once'],
                         'gateway-stock-witness-1634-once.yml':[admit.BRANCH]})
        self.assertEqual(followers,{'security-review.yml':['CI']})


if __name__ == '__main__': unittest.main()
