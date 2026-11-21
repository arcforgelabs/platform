"""Exercise the real role selector/tasks in Ansible check mode, with a recording CLI."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
import yaml

role = Path(__file__).resolve().parents[1]
selector = yaml.safe_load((role / "tasks/main.yml").read_text())[-1]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    testrole = root / "roles/probe"
    shutil.copytree(role / "files", testrole / "files")
    (testrole / "tasks").mkdir()
    shutil.copy(role / "tasks/coordinator.yml", testrole / "tasks")
    (testrole / "tasks/main.yml").write_text(yaml.safe_dump([selector]))
    inventory = root / "inventory"
    inventory.write_text("prod-gw-c235hc-01 ansible_connection=local\n")
    calls = root / "calls"
    cli = root / "cli"
    cli.write_text('#!/bin/sh\necho "$*" >> "$CALLS"\n[ "$*" = "plugins list --json" ] || exit 31\necho "$INVENTORY"\n')
    cli.chmod(0o700)
    for action, customer, present, tamper, expected in (
        ("install", "c235hc", False, False, 1), ("disable", "c235hc", True, False, 1),
        ("remove", "c235hc", True, False, 1), ("hold", "c235hc", False, False, 0),
        ("install", "other", False, False, 0), ("install", "c235hc", False, True, 0),
    ):
        calls.write_text("")
        (testrole / "files/c235hc-coordinator-action").write_text(action)
        if tamper:
            next((testrole / "files").glob("*coordinator*.tgz")).write_bytes(b"wrong")
        play = [{"hosts": "all", "gather_facts": False, "roles": ["probe"], "vars": {
            "customer": customer, "openclaw_gateway_customer": {"id": "c235hc","account":"c235hc","build":"team-server"},
            "openclaw_gateway_cli": [str(cli)], "openclaw_gateway_user": __import__("getpass").getuser(),
            "openclaw_gateway_env": {"CALLS": str(calls), "INVENTORY":json.dumps({"plugins":[
                {"id":"arcforgelabs-coordinator","version":"0.1.0","enabled":True}] if present else []})}}}]
        (root / "play.yml").write_text(yaml.safe_dump(play))
        p = subprocess.run(["ansible-playbook","-i",str(inventory),"--check",str(root / "play.yml")],
                           cwd=root, capture_output=True, text=True)
        assert (p.returncode != 0) == tamper, (p.stdout,p.stderr)
        assert calls.read_text().splitlines() == ["plugins list --json"] * expected, action
        print(action, customer, "tampered" if tamper else "ok", "mutation calls: 0")
