#!/usr/bin/python3
"""Exercise the real OpenClaw shell and browser with a local scripted model."""
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

CLI = '/opt/arc-agent-lab/current/npm/node_modules/.bin/openclaw'
PROOF = 'proof-' + str(time.time_ns())
TASKS = [
    ('exec', {'command': ' && '.join([
        'test "$(id -u)" = 1000', 'test "$PWD" = /workspace',
        'test ! -e /agent', 'test ! -S /var/run/docker.sock', 'test ! -w /etc',
        'test ! -e /etc/arc-agent-vm', 'test ! -e /home/openclaw/.arcforge',
        'test ! -e /tmp/.X11-unix/X1',
        f'mkdir {PROOF}', f'python3 -m venv --without-pip {PROOF}/venv',
        f'{PROOF}/venv/bin/python -c "print(123)" > {PROOF}/ok',
        f'grep -qx 123 {PROOF}/ok', 'echo WORKSPACE_OK'])}),
    ('browser', {'action': 'tabs', 'target': 'sandbox'}),
    ('browser', {'action': 'tabs', 'target': 'host'}),
    ('exec', {'command': 'echo STILL_SANDBOXED && id -u'}),
]


class Model(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        replies = [m['content'] for m in request['messages'] if m['role'] == 'tool']
        self.server.replies = replies

        n = len(replies)
        delta, end = {'role': 'assistant', 'content': 'finished'}, 'stop'
        # OpenClaw recommends one retry for a cold browser transport timeout.
        # Never retry a policy rejection or any shell command.
        cold = len(replies) >= 2 and 'timed out after 3000ms' in str(replies[1])
        index = n - 1 if cold else n
        if index < len(TASKS):
            name, args = TASKS[index]
            delta = {'role': 'assistant', 'tool_calls': [
                {'index': 0, 'id': f'call_{n}', 'type': 'function',
                 'function': {'name': name, 'arguments': json.dumps(args)}}]}
            end = 'tool_calls'
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.end_headers()
        for part, finish in [(delta, None), ({}, end)]:
            chunk = {'id': 'chatcmpl-test', 'object': 'chat.completion.chunk',
                     'created': int(time.time()), 'model': 'fixture',
                     'choices': [{'index': 0, 'delta': part, 'finish_reason': finish}]}
            self.wfile.write(('data: ' + json.dumps(chunk) + '\n\n').encode())
        self.wfile.write(b'data: [DONE]\n\n')


def run(*argv):
    return subprocess.check_output(argv, text=True, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=95)


def main():
    assert socket.gethostname() == 'iso-fro' and Path('/etc/arc-agent-vm').is_file()
    assert os.getuid() != 0 and run('id', '-Gn').strip() == 'openclaw'
    assert 'name=rootless' in json.loads(run('docker', 'info', '--format', '{{json .SecurityOptions}}'))
    os.chdir(Path.home())
    cfg = json.loads(Path('.openclaw/openclaw.json').read_text())
    assert list(cfg['models']['providers']) == ['labtest']
    assert cfg['models']['providers']['labtest']['baseUrl'] == 'http://127.0.0.1:18236/v1'
    assert cfg['desktop']['host']['enabled'] and cfg['desktop']['host']['port'] == 5900
    assert not Path('/tmp/.X11-unix/X1').exists()
    print(run(CLI, '--version').strip(), run(CLI, 'config', 'validate').strip())
    for session in ['main', 'dashboard:fixture', 'cron:fixture:run:1']:
        result = json.loads(run(CLI, 'sandbox', 'explain', '--session', 'agent:main:' + session, '--json'))
        box = result['sandbox']
        assert box['workspaceAccess'] == 'none'
        assert box['sessionIsSandboxed'] and not result['elevated']['enabled']
        # A signed-in creator with required sandboxing gets a profile-specific
        # runtime, which OpenClaw reports as agent scope after the first chat.
        assert cfg['agents']['defaults']['sandbox']['scope'] == 'session'
        assert all(r['sandbox'] == 'required' for r in cfg['gateway']['roles']['definitions'].values())
        assert box['scope'] == 'session' or (session == 'main' and box['scope'] == 'agent')
        assert 'local_browser' not in box['tools']['allow']
        assert 'gateway' in box['tools']['allow'] and 'gateway' not in box['tools']['deny']
        print(session, 'sandboxed')
    with HTTPServer(('127.0.0.1', 18236), Model) as model:
        threading.Thread(target=model.serve_forever, daemon=True).start()
        try:
            payload = {'model': 'openclaw/default', 'user': PROOF,
                       'messages': [{'role': 'user', 'content': 'Run the local isolation fixture.'}]}
            request = urllib.request.Request('http://127.0.0.1:18789/v1/chat/completions',
                data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json',
                'X-OpenClaw-Scopes': 'operator.read,operator.write',
                'X-Forwarded-For': '192.0.2.20', 'X-Lab-Identity': 'operator@example.test'})
            with urllib.request.urlopen(request, timeout=90) as response:
                assert json.load(response)['choices'][0]['message']['content'].strip() == 'finished'
        finally:
            model.shutdown()
        if len(model.replies) == 5:
            assert 'timed out after 3000ms' in str(model.replies[1])
            print('Cold browser transport retried once')
            del model.replies[1]
        shell, browser, denied, final = model.replies
        assert 'STILL_SANDBOXED' in str(final) and '1000' in str(final)

        assert 'WORKSPACE_OK' in str(shell), str(shell)[:150]
        proof, = Path('.openclaw/sandboxes').glob('*/' + PROOF + '/ok')
        assert proof.read_text().strip() == '123'
        assert 'about:blank' in str(browser)
        assert 'host browser control is disabled by sandbox policy' in str(denied).lower() and 'about:blank' not in str(denied)
    print('PASS: workspace, package environment, browser and host refusal')


if __name__ == '__main__':
    main()
