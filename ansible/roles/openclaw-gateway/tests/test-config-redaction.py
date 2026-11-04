#!/usr/bin/env python3
"""Real golden tasks: config diffs and invalid-validator output stay private."""
import json
import os
import pathlib
import pwd
import re
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[4]
SENTINEL = "SYNTHETIC-SECRET-MUST-NOT-APPEAR-744"

with tempfile.TemporaryDirectory() as scratch:
    folder = pathlib.Path(scratch)
    validator = folder / "invalid-validator.py"
    validator.write_text(
        "import sys\n"
        f"print({json.dumps({'valid': False, 'issues': [{'message': SENTINEL}]})!r})\n"
        f"print({SENTINEL!r}, file=sys.stderr)\n"
        "sys.exit(2)\n"
    )
    hosts = {}
    configs = []
    for host in ("synthetic_ok", "synthetic_invalid"):
        home = folder / host
        config = home / ".openclaw/openclaw.json"
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({"gateway": {"auth": {"token": SENTINEL}}, "fixture": SENTINEL}))
        configs.append(config)
        hosts[host] = {
            "ansible_connection": "local",
            "ansible_python_interpreter": sys.executable,
            "openclaw_gateway_home": str(home),
            "openclaw_gateway_cli": ["/bin/true"] if host == "synthetic_ok" else [sys.executable, str(validator)],
        }
    inventory = folder / "inventory.yml"
    inventory.write_text(yaml.safe_dump({"all": {"hosts": hosts}}))
    play = [{
        "name": "Synthetic config redaction and safe failure paths",
        "hosts": "all", "gather_facts": False,
        "vars": {
            "openclaw_gateway_user": pwd.getpwuid(os.getuid()).pw_name,
            "openclaw_gateway_env": {},
            "openclaw_gateway_customer": {
                "id": "c0test", "staff": {"emails": ["test@example.invalid"]},
                "support_email": "support@example.invalid",
            },
            "openclaw_gateway_agent_id": "synthetic",
            "openclaw_gateway_hostname": "c0test.example.invalid",
            "openclaw_gateway_widget_hostname": "c0test-widgets.example.invalid",
            "openclaw_gateway_bucket": "c0test-test",
            "openclaw_gateway_has_openai_key": False,
        },
        "tasks": [{"name": "Use production golden tasks", "ansible.builtin.include_role": {
            "name": "openclaw-gateway", "tasks_from": "golden",
        }}],
    }]
    path = folder / "proof.yml"
    path.write_text(yaml.safe_dump(play))
    env = {**os.environ, "ANSIBLE_ROLES_PATH": str(ROOT / "ansible/roles"), "ANSIBLE_NOCOLOR": "1"}
    result = subprocess.run(["ansible-playbook", "-i", str(inventory), str(path), "--check", "--diff", "-vv"],
                            env=env, text=True, capture_output=True)
    output = result.stdout + result.stderr
    assert result.returncode == 2, output
    assert SENTINEL not in output, "Synthetic secret leaked in Ansible output"
    assert re.search(r"synthetic_ok\s+:.*failed=0", output), output
    assert re.search(r"synthetic_invalid\s+:.*failed=1", output), output
    assert f"OpenClaw config validation failed at {configs[1]}" in output, output
    assert "ansible/roles/openclaw-gateway/templates/golden.json.j2" in output, output
    assert all(SENTINEL in config.read_text() for config in configs), "check proof wrote a config"
    print("PASS: actual golden --check --diff -vv; valid config passes; invalid validator fails with safe paths; all secret output withheld; configs unchanged")
