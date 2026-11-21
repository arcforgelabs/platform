"""Exercise the role's real selection and rollback tasks against a local recording CLI."""
import getpass
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

role = Path(__file__).resolve().parents[1]
selector, = [task for task in yaml.safe_load((role / "tasks/main.yml").read_text())
             if task.get("ansible.builtin.include_tasks") == "coordinator.yml"]
plugin = "arcforgelabs-coordinator"
listing = ["plugins", "list", "--json"]
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    probe = root / "roles/probe"
    shutil.copytree(role / "files", probe / "files")
    (probe / "tasks").mkdir()
    shutil.copy(role / "tasks/coordinator.yml", probe / "tasks")
    (probe / "tasks/main.yml").write_text(yaml.safe_dump([selector]))
    inventory = root / "inventory"
    inventory.write_text("prod-gw-c235hc-01 ansible_connection=local\n")
    calls = root / "calls"
    state = root / "state"
    cli = root / "cli"
    cli.write_text("""#!/usr/bin/python3
import json, sys
from pathlib import Path
root = Path(__file__).parent
args = sys.argv[1:]
with (root/'calls').open('a') as log:
    print(json.dumps(args), file=log)
state = root/'state'
plugins = json.loads(state.read_text())
if args == ['plugins', 'list', '--json']:
    print(json.dumps({'plugins': plugins}))
elif args == ['plugins', 'disable', 'arcforgelabs-coordinator']:
    plugins[0]['enabled'] = False
    state.write_text(json.dumps(plugins))
elif args == ['plugins', 'uninstall', 'arcforgelabs-coordinator', '--force']:
    state.write_text('[]')
else:
    sys.exit(31)
""")
    cli.chmod(0o700)

    def run(action, mode, expected, *, check=False, customer="c235hc", fails=False):
        calls.write_text("")
        (probe / "files/c235hc-coordinator-action").write_text(action)
        variables = dict(customer=customer, openclaw_gateway_customer=dict(
            id="c235hc", account="c235hc", build="team-server"),
            openclaw_gateway_cli=[str(cli)], openclaw_gateway_user=getpass.getuser(),
            openclaw_gateway_env={})
        if mode is not None:
            variables["openclaw_gateway_runner_mode"] = mode
        play = [dict(hosts="all", gather_facts=False, roles=["probe"], vars=variables)]
        (root / "play.yml").write_text(yaml.safe_dump(play))
        cmd = ["ansible-playbook", "-i", "inventory", "play.yml"]
        result = subprocess.run(cmd + (["--check"] if check else []), cwd=root,
                                capture_output=True, text=True, timeout=30)
        assert (result.returncode != 0) == fails, (result.stdout, result.stderr)
        assert [json.loads(line) for line in calls.read_text().splitlines()] == expected, (mode, action)
        print(mode, action, "ok")

    state.write_text(json.dumps([dict(id=plugin, version="0.1.0", enabled=True)]))
    for mode in (None, "sandbox-test", "restore-test", "users", "backup-now", "unknown", "check"):
        run("remove", mode, [])
    for action in ("install", "disable", "remove"):
        run(action, "check", [listing], check=True)
    run("remove", "apply", [], check=True)
    run("hold", "apply", [])
    run("remove", "apply", [], customer="other")
    run("install", "apply", [listing])  # already installed
    for action, argv in (("disable", ["plugins", "disable", plugin]),
                         ("remove", ["plugins", "uninstall", plugin, "--force"])):
        run(action, "apply", [listing, argv])
        run(action, "apply", [listing])
    run("install", "check", [listing], check=True)  # absent, no archive staged
    next((probe / "files").glob("*coordinator*.tgz")).write_bytes(b"wrong")
    run("install", "check", [], check=True, fails=True)
