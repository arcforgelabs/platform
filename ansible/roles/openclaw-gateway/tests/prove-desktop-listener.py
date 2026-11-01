#!/usr/bin/env python3
"""Exercise the real task entry with a socket on a disposable hosted runner.

Never bind the production default VNC port on a development or Gateway host.
A synthetic attach configuration stops each case before any package/write task.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

if os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
    raise SystemExit('Run only on a disposable GitHub-hosted runner; this proof binds port 5900.')

role = Path(__file__).resolve().parents[1]
ansible = Path(sys.executable).with_name('ansible-playbook')
with tempfile.TemporaryDirectory(prefix='desktop-listener-proof-') as directory:
    home = Path(directory)
    config = home / '.openclaw/openclaw.json'
    config.parent.mkdir()
    original = json.dumps({'desktop': {'host': {'port': 12345}}})
    config.write_text(original)
    play = home / 'probe.json'
    play.write_text(json.dumps([{
        'hosts': 'localhost', 'connection': 'local', 'gather_facts': False,
        'vars': {'ansible_distribution': 'Ubuntu', 'ansible_architecture': 'x86_64',
                 'ansible_python_interpreter': sys.executable,
                 'openclaw_gateway_home': str(home), 'openclaw_gateway_desktop_position': 'bottom'},
        'tasks': [{'ansible.builtin.include_tasks': str(role / 'tasks/desktop.yml')}],
    }]))
    # Hold the port for the whole proof. Bound-but-not-listening is the free case.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 5900))
        for occupied in (False, True):
            if occupied:
                listener.listen(32)
            for check in (False, True):
                command = [str(ansible), '-i', 'localhost,', str(play)]
                if check:
                    command.append('--check')
                result = subprocess.run(command, text=True, capture_output=True, timeout=30)
                output = result.stdout + result.stderr
                expected = ('Port 5900 already has a listener.' if occupied else
                            'Existing attach-mode desktop settings need a separately approved migration')
                if result.returncode == 0 or expected not in output or 'changed=0' not in output:
                    raise AssertionError(output)
                if config.read_text() != original:
                    raise AssertionError('The read-only guard changed the fixture configuration')
                print(json.dumps({'listener': occupied, 'check_mode': check,
                                  'expected_guard': expected, 'changed': 0}))
print('Four real Ansible listener/preflight cases passed.')
