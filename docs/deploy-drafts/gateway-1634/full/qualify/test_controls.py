"""Offline qualification tests: no live manager connection, kernel hook, scratch unit or VM."""
from contextlib import contextmanager
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

import control,result,seed
HERE=Path(__file__).resolve().parent
sys.path.extend([str(HERE.parent/'driver'),str(HERE.parent/'observe')])
import admission,kernel_exec,scratch_manager as sm
from gi.repository import Gio,GLib


class Controls(unittest.TestCase):
    def test_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); seed.build(p,'0'*32)
            cfg=json.loads((p/'user-data').read_text().split('\n',1)[1]); files={f['path']:f for f in cfg['write_files']}
            names=['admission.py','systemd_events.py','kernel_exec.py','pid1_peer.py','manager_watch.py','control.py',
                   'scratch_manager.py','result.py','challenge']
            self.assertEqual(set(files),{seed.GUEST+n for n in names})
            for f,d in seed.AUTHORS:
                self.assertEqual(base64.b64decode(files[seed.GUEST+f]['content']), (HERE.parent/d/f).read_bytes())
            self.assertEqual(cfg['runcmd'],[['/usr/bin/python3','-IB',seed.GUEST+'control.py']]); self.assertEqual(cfg['users'],[])
            self.assertEqual(cfg['cloud_final_modules'],['scripts_user','power_state_change']); self.assertEqual(cfg['power_state']['mode'],'poweroff')
            self.assertTrue(all(f['permissions']=='0600' for f in files.values()))
            self.assertEqual((p/'network-config').read_text(),'version: 2\nethernets: {}\n')
            with self.assertRaises(FileExistsError): seed.build(p,'1'*32)

    def test_refuse_each_changed_reviewed_input_before_seed_write(self):
        read=Path.read_bytes
        for name in seed.PINS:
            target=HERE.parent/name
            with tempfile.TemporaryDirectory() as tmp, patch.object(Path,'read_bytes',lambda p: read(p)+(b'!' if p==target else b'')):
                with self.assertRaisesRegex(ValueError,'reviewed bytes'): seed.build(Path(tmp),'0'*32)
                self.assertFalse(list(Path(tmp).iterdir()))

    def test_nss_merge(self):
        old=b'# fixture\npasswd: compat systemd\nhosts: files dns # local comment\ngroup: compat\n'
        self.assertEqual(control.local_hosts(old),old.replace(b'files dns',b'files'))
        for bad in (b'# missing',old+old):
            with self.assertRaises(ValueError): control.local_hosts(bad)
        with patch.object(admission,'require_guest',side_effect=admission.AdmissionError('unexpected disk mount')), \
             patch('os.open',side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,'disk mount'): control.admit_controls()

    def test_receipt(self):
        n='0'*32
        def line(s): return b'boot noise\n'+result.PREFIX+n.encode()+b' '+s.encode()+b'\r\npoweroff\n'
        yes=line('ok.loaded.loaded.restart-seen.controls-seen'); self.assertTrue(result.parse(yes,n)['qualified'])
        for s in ['refused.untested.untested.untested.untested','ok.unavailable.loaded.untested.ambiguous','refused.loaded.unavailable.untested.untested',
                  'ok.loaded.unavailable.restart-seen.untested','ok.loaded.loaded.ambiguous.controls-seen']:
            self.assertFalse(result.parse(line(s),n)['qualified'])
        for raw in [b'',yes+yes,yes.replace(b'0'*32,b'1'*32),yes.replace(b'\r\npoweroff\n',b''),b'x'*(2**20)+yes,
                    line('ok.loaded.loaded.untested.controls-seen'),line('refused.loaded.loaded.restart-seen.controls-seen')]:
            with self.assertRaises(ValueError): result.parse(raw,n)

    def test_no_controls_before_admission(self):
        with patch.object(control,'smoke_identity',return_value=False),patch.object(admission,'require_guest',side_effect=ValueError('not admitted')),patch('subprocess.run') as effect:
            self.assertEqual(control.controls(),'refused.untested.untested.untested.untested'); effect.assert_not_called()
            with self.assertRaises(ValueError): sm.exercise('0'*32)
            effect.assert_not_called()

    def test_library_probe_on_admission_refusal(self):
        with patch.object(control,'smoke_identity',return_value=True),patch.object(kernel_exec,'_Lib',side_effect=OSError), \
             patch.object(admission,'require_guest',side_effect=ValueError),patch.object(control,'exec_controls') as hook, \
             patch.object(sm,'exercise') as unit:
            self.assertEqual(control.controls(),'refused.loaded.unavailable.untested.untested')
            hook.assert_not_called(); unit.assert_not_called()

    def test_latch_must_be_clean_then_specific_refusal(self):
        for vals,ok in [([8,9,ValueError('execution outside the admitted driver cgroup')],True),
                        ([8,9,9],False),([8,9,ValueError('unhealthy')],False),([8,10],False)]:
            @contextmanager
            def guard(_): yield Mock(check=Mock(side_effect=vals))
            with patch.object(kernel_exec,'guest_exec_guard',guard),patch.object(control.subprocess,'run') as cmd:
                if ok:
                    control.exec_controls('b'*32)
                    self.assertEqual(cmd.call_args_list[0].args[0],['/usr/bin/true']); args=cmd.call_args_list[1].args[0]
                    self.assertIn('--unit='+control.SCRATCH,args); self.assertIn('/system.slice/'+control.SCRATCH,args[-1]); self.assertIn('--wait',args)
                else:
                    with self.assertRaises(ValueError): control.exec_controls('b'*32)

    def test_restart_rejects_ambiguous_frames(self):
        def signal(s,sig,args):
            m=Gio.DBusMessage.new_signal(sm.ROOT,sm.MANAGER,s); m.set_body(GLib.Variant(sig,args)); return m
        job=sm.ROOT+'/job/3'; new=signal('JobNew','(uos)',(3,job,sm.NAME))
        removed=signal('JobRemoved','(uoss)',(3,job,sm.NAME,'done'))
        def reply(typ):
            call=Gio.DBusMessage.new_method_call(None,job,sm.PROPERTIES,'Get'); call.set_serial(7)
            m=call.new_method_reply(); m.set_body(GLib.Variant('(v)',(GLib.Variant('s',typ),))); return m
        sequences=[([new,removed,reply('restart')],True),([removed],False),([new,new],False),([new,reply('start')],False),
                   ([signal('Reloading','(b)',(True,))],False),([signal('JobNew','(uos)',(3,job,'other.service'))],False)]
        for frames,ok in sequences:
            s=sm.Scan(Mock(get=Mock(return_value=7))); s.open=True
            with patch.object(sm,'receive',side_effect=frames):
                if ok:
                    for _ in frames: s.read()
                    self.assertTrue(s.done and s.typed); self.assertEqual(s.ident,3)
                else:
                    with self.assertRaises(ValueError):
                        for _ in frames: s.read()

    def test_colliding_name_is_not_stopped(self):
        with patch.object(sm,'require_guest'),patch.object(sm.subprocess,'run',side_effect=ValueError('unit exists')) as cmd:
            with self.assertRaises(ValueError): sm.exercise('b'*32)
            self.assertEqual(cmd.call_count,1); self.assertIn('--unit='+sm.NAME,cmd.call_args.args[0])
