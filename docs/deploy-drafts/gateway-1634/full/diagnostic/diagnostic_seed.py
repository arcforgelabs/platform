"""The diagnostic seed is a closed list: unchanged admission, its probe and codec, and a nonce."""
import base64
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import sites

HERE = Path(__file__).resolve().parent
GUEST = '/run/admission-diagnostic-1634/'
ADMISSION_SHA = '99ca18cd829eb7614cb3f5dc2620d22d122239f6eb59fcea90cf3e0e25667db2'


def inputs():
    admission = (HERE.parent/'driver/admission.py').read_bytes()
    if hashlib.sha256(admission).hexdigest() != ADMISSION_SHA:
        raise ValueError('admission differs from reviewed bytes')
    return {'admission.py': sites.instrument(admission), 'probe.py': (HERE/'probe.py').read_bytes(),
            'codes.py': (HERE/'codes.py').read_bytes()}


def build(work, nonce):
    if not re.fullmatch('[0-9a-f]{32}', nonce):
        raise ValueError('invalid challenge')
    files = [dict(path=GUEST+name, owner='root:root', permissions='0600', encoding='b64',
                  content=base64.b64encode(raw).decode('ascii'))
             for name, raw in (inputs() | {'challenge': nonce.encode('ascii')}).items()]
    config = dict(users=[], disable_root=True, ssh_pwauth=False, allow_public_ssh_keys=False,
                  cloud_init_modules=['set_hostname','write_files'], cloud_config_modules=['runcmd'],
                  cloud_final_modules=['scripts_user','power_state_change'], write_files=files,
                  runcmd=[['/usr/bin/python3','-IB',GUEST+'probe.py']],
                  power_state=dict(mode='poweroff', delay='now', timeout=30))
    for name, data in [('user-data', '#cloud-config\n'+json.dumps(config)+'\n'),
                       ('meta-data', 'instance-id: iid-1634-diagnostic-01\nlocal-hostname: rehearsal-1634\n'),
                       ('network-config', 'version: 2\nethernets: {}\n')]:
        with (work/name).open('x') as f:
            f.write(data)


if __name__ == '__main__':
    if sys.argv[1:] != ['--check-inputs']:
        sys.exit('expected --check-inputs')
    inputs()
