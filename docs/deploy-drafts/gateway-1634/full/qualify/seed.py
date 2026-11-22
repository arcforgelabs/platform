"""Build a private qualification-only NoCloud seed. No role data or host-derived configuration."""
import base64
import hashlib
import sys
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
GUEST = '/run/stock-witness-1634/'
AUTHORS = (('admission.py','driver'), ('systemd_events.py','observe'), ('kernel_exec.py','observe'),
           ('pid1_peer.py','observe'), ('manager_watch.py','observe'), ('control.py','qualify'),
           ('scratch_manager.py','qualify'), ('result.py','qualify'))

# SHA-256 of the reviewed guest inputs at 59cbd943736038d3e7b3dfd20b53762dfbab7d93.
PINS = {
    'driver/admission.py': '99ca18cd829eb7614cb3f5dc2620d22d122239f6eb59fcea90cf3e0e25667db2',
    'observe/systemd_events.py': '2a0462683ddf5df8e26c780f770733b3076dbb8f522e92eda14c1cf6792b1d01',
    'observe/kernel_exec.py': '6473c3a1c60f0caa85afc85539e1140f8efed3666d86aafbcdc90707204d174d',
    'observe/pid1_peer.py': 'f78147bc7bd201dbf3cdbe158a3f3d2c06a4e2df6af4c817dba992035183d70e',
    'observe/manager_watch.py': '5b96fe77b37bc54733efc2b12a710c67e4911bc901bae8f06f1cdad2a50839b2',
}


def inputs():
    if {d+'/'+f for f,d in AUTHORS if d!='qualify'} != set(PINS):
        raise ValueError('wrong external guest input set')
    for f,d in AUTHORS:
        name=d+'/'+f
        raw=(HERE.parent/name).read_bytes()
        if d!='qualify' and hashlib.sha256(raw).hexdigest()!=PINS[name]:
            raise ValueError('guest input differs from reviewed bytes')
        yield f,raw


def build(work,nonce):
    if not re.fullmatch('[0-9a-f]{32}',nonce): raise ValueError('invalid challenge')
    def item(path,b):
        return dict(path=path,permissions='0600',owner='root:root',encoding='b64',content=base64.b64encode(b).decode())
    files = [item(GUEST+f,raw) for f,raw in inputs()]
    files.append(item(GUEST+'challenge',nonce.encode()))
    config=dict(users=[],disable_root=True,ssh_pwauth=False,allow_public_ssh_keys=False,
                cloud_init_modules=['set_hostname','write_files'],cloud_config_modules=['runcmd'],
                cloud_final_modules=['scripts_user','power_state_change'],write_files=files,
                runcmd=[['/usr/bin/python3','-IB',GUEST+'control.py']],
                power_state=dict(mode='poweroff',delay='now',timeout=30))
    for name,data in [('user-data','#cloud-config\n'+json.dumps(config)+'\n'),
                      ('meta-data','instance-id: iid-1634-stock-01\nlocal-hostname: rehearsal-1634\n'),
                      ('network-config','version: 2\nethernets: {}\n')]:
        with (work/name).open('x') as f: f.write(data)


if __name__=='__main__':
    if sys.argv[1:]!=['--check-inputs']: raise SystemExit('expected --check-inputs')
    list(inputs())
