"""Synthetic transaction: unknown script stays blocked, incoming paths select original handler."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import apt_pkg
import controls as c


class Controls(unittest.TestCase):
    def setUp(self):
        apt_pkg.init_system()
        self.rows={name:dict(name=name,version='2',architecture='amd64',sha256='0'*64) for name in
                   ['cloudflared',*[f'pkg{i}' for i in range(9)]]}
        self.db={(n,'amd64'):('install ok installed',v) for n,v in [('pkg1','1'),('handler','7')]}
        self.original=({'pkg1:amd64':{'prerm':b'#!/bin/sh\nexit 0\n'},'handler':{'postinst':b'hidden-helper','triggers':b'interest-noawait named-example\n'}},
                       b'/usr/share/test handler/noawait\n',b'')
        self.scans={n:({},set()) for n in self.rows}
        self.scans['pkg1']=({'postinst':b'# synthetic\nsystemctl start hidden.service\n', 'triggers':b'activate-noawait named-example\n'},
                            {'/usr/share/test/sub/child','/lib/systemd/system/demo.service'})
        self.scans['pkg0'][1].add('/usr/share/testing/data')

    def report(self): return c.assemble(self.rows,self.db,self.original,self.scans)

    def test_scope_versions_hits_and_static_review_only(self):
        r=self.report()
        self.assertEqual(r['activation'],'blocked'); self.assertEqual(r['file_hits'],[['pkg1','/usr/share/test','handler','noawait']])
        self.assertEqual(r['declarations'],[['pkg1','activate-noawait','named-example']]); self.assertEqual(r['units'],[['pkg1','demo.service']])
        self.assertEqual([p[:3] for p in r['packages'] if p[1]], [['pkg1','1','2']])
        self.assertEqual(r['declared_hits'],[['pkg1','named-example','handler']])
        self.assertNotIn('hidden',json.dumps(r)); self.assertNotIn('systemctl',json.dumps(r))
        labels={(src,p,k):flags for src,p,v,k,h,flags in r['controls']}
        self.assertEqual(labels['original','pkg1:amd64','prerm'],['literal-noop'])
        self.assertEqual(labels['original','handler','postinst'],['review-required'])
        self.assertIn('service-manager',labels['incoming','pkg1','postinst'])
        self.assertNotIn('literal-noop',c.labels('postinst',b'#!/bin/sh\nexit 0\n# changed\n')[1])

    def test_refuse_ambiguous_status_and_downgrade(self):
        for bad in [('hold ok installed','1'),('install ok installed','2'),('deinstall ok config-files','1')]:
            self.db['pkg1','amd64']=bad
            with self.assertRaises(ValueError): self.report()
        self.db['pkg1','i386']=('install ok installed','1')
        with self.assertRaises(ValueError): self.report()

    def test_refuse_pending_state_or_bad_trigger(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'status';path.write_text('Package: aa\nArchitecture: all\nStatus: install ok installed\nVersion: 1\nTriggers-Pending: foo\n\n')
            with self.assertRaisesRegex(ValueError,'pending'): c.installed(path)
        bodies,reg,_=self.original
        for fixture in [(bodies,reg,b'pending'),(bodies,b'/bad/../path handler\n',b'')]:
            self.original=fixture
            with self.assertRaises(ValueError): self.report()

    def test_receipt_no_script_text_or_extensions(self):
        for k,v in [('activation','permitted'),('controls',[{'oops':'raw'}]),('units',[['pkg1','x.service\n::error::']]),
                    ('declarations',[['pkg1','other','arg']]),('file_hits',[['pkg1','/../private','handler','noawait']])]:
            r=deepcopy(self.report());r[k]=v
            with self.assertRaises(ValueError): c.schema.validate(r)

    def test_lock_pin_before_parsing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bundle'
            with ZipFile(p,'w') as z: z.writestr('ubuntu/ubuntu.lock.json',b'invalid not to be parsed')
            with patch.object(c.job,'ZIP_SIZE',p.stat().st_size), patch.object(c.job,'ZIP_SHA',sha256(p.read_bytes()).hexdigest()), \
                 patch.object(c.json,'loads',side_effect=AssertionError), self.assertRaisesRegex(ValueError,'independent lock'):
                c.packages(p,{})
