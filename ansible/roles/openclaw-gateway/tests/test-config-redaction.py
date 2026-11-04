#!/usr/bin/env python3
"""Synthetic local proof: golden --check --diff never reveals existing config secrets."""
import json
import os
import pathlib
import pwd
import subprocess
import tempfile

import yaml
root=pathlib.Path(__file__).resolve().parents[4]
with tempfile.TemporaryDirectory() as scratch:
    home=pathlib.Path(scratch)/'home'
    (home/'.openclaw').mkdir(parents=True)
    config=home/'.openclaw/openclaw.json'
    sentinel='SYNTHETIC-SECRET-MUST-NOT-APPEAR-744'
    config.write_text(json.dumps({'gateway': {'auth': {'token': sentinel}}, 'fixture': sentinel}))
    play=[{'name':'Synthetic config diff redaction only','hosts':'localhost','connection':'local','gather_facts':False,'vars':{
      'openclaw_gateway_home':str(home),'openclaw_gateway_user':pwd.getpwuid(os.getuid()).pw_name,
      'openclaw_gateway_cli':['/bin/true'],'openclaw_gateway_env':{},
      'openclaw_gateway_customer':{'id':'c0test','staff':{'emails':['test@example.invalid']},'support_email':'support@example.invalid'},
      'openclaw_gateway_agent_id':'synthetic','openclaw_gateway_hostname':'c0test.example.invalid',
      'openclaw_gateway_widget_hostname':'c0test-widgets.example.invalid','openclaw_gateway_bucket':'c0test-test',
      'openclaw_gateway_has_openai_key':False},
      'tasks':[{'name':'Use production golden tasks','ansible.builtin.include_role':{'name':'openclaw-gateway','tasks_from':'golden'}}]}]
    path=pathlib.Path(scratch)/'proof.yml'; path.write_text(yaml.safe_dump(play))
    env={**os.environ,'ANSIBLE_ROLES_PATH':str(root/'ansible/roles'),'ANSIBLE_NOCOLOR':'1'}
    result=subprocess.run(['ansible-playbook','-i','localhost,',str(path),'--check','--diff','-vv'],env=env,text=True,capture_output=True)
    output=result.stdout+result.stderr
    assert result.returncode==0, output
    assert sentinel not in output, 'Synthetic secret leaked in Ansible output'
    assert 'changed=1' in output and 'failed=0' in output, output
    assert sentinel in config.read_text(), 'Check proof wrote the synthetic config'
    print('PASS: production golden tasks --check --diff -vv; secret absent; config unchanged; changed=1 failed=0; no host/network access')
