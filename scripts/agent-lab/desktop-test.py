#!/usr/bin/python3
"""Drive the real terminal through the sandbox-only RFB socket."""
import json
import struct
import subprocess
import time
from pathlib import Path

docker = ['docker']
ids = subprocess.check_output(docker + ['ps', '-q', '--no-trunc', '--filter',
                                        'ancestor=arc-workdesk:lab-v3']).split()
cid, = ids
box, = json.loads(subprocess.check_output(docker + ['inspect', cid]))
host = box['HostConfig']
assert box['Config']['User'] == '1000:1000'
assert host['ReadonlyRootfs'] and host['CapDrop'] == ['ALL']
assert not host['Privileged'] and not host['PortBindings']
assert 'no-new-privileges' in host['SecurityOpt']
assert all(m['Destination'] in ['/workspace', '/workspace/.agents', '/workspace/skills',
                                '/workspace/.agents/skills', '/openclaw/git-tools'] for m in box['Mounts'])
workspace, = [Path(m['Source']) for m in box['Mounts'] if m['Destination'] == '/workspace']
assert workspace.resolve().parent == Path.home() / '.openclaw/sandboxes'
proof = max(workspace.glob('proof-*/ok'), key=lambda p: p.stat().st_mtime_ns).parent
assert proof.name[6:].isdigit()
cmd = ['docker', 'exec', '-i', cid]
subprocess.run(cmd + ['sh', '-ec', """
test "$(stat -c %a /tmp/arc-run/vnc)" = 600
! grep -Eq ':(1714|1778) ' /proc/net/tcp /proc/net/tcp6
test ! -e /var/run/docker.sock && test ! -w /etc && test ! -e /etc/arc-agent-vm
"""], check=True)
with subprocess.Popen(cmd + ['socat', 'STDIO', 'UNIX-CONNECT:/tmp/arc-run/vnc'],
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE) as relay:
    def send(data):
        relay.stdin.write(data)
        relay.stdin.flush()

    read = relay.stdout.read
    assert read(12) == b'RFB 003.008\n'
    send(b'RFB 003.008\n')
    assert 1 in read(read(1)[0])
    send(b'\x01')
    assert read(4) == bytes(4)
    send(b'\x01')
    header = read(24)
    assert struct.unpack('>HH', header[:4]) == (1280, 800)
    read(int.from_bytes(header[-4:], 'big'))
    line = f'arc-desktop repair && arc-proof > {proof.name}/desktop && echo "Desktop check complete"'
    for key in [*map(ord, line), 0xff0d]:
        for down in [1, 0]:
            send(struct.pack('>BBHI', 4, down, 0, key))
    for _ in range(100):
        if (proof / 'desktop').exists() and (proof / 'desktop').read_bytes() == (proof / 'shell').read_bytes():
            break
        time.sleep(.1)
    else:
        raise RuntimeError('VNC terminal did not match the shell')
    assert (workspace / '.arc-repair-request').is_file()
    print('PASS: VNC input, matching UID, namespaces, capabilities, mounts and repair request')
