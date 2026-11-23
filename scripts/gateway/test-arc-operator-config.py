#!/usr/bin/env python3
"""Arc's operator client config on Haven (#1676): the play in playbooks/openbao-agent.yml.

Runs the play itself on localhost with ansible-playbook, with every path moved
into a temporary folder and a synthetic gateway host key. No SSH, sudo,
OpenBao or network: the key-exchange proof task is left out. It skips when
ansible-playbook is missing, unless PLATFORM_TEST_NO_SKIP=1 (as in CI)."""
import base64
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
PLAY = ROOT / "ansible/playbooks/openbao-agent.yml"
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + "A" * 43


def load_client():
    loader = importlib.machinery.SourceFileLoader("client", str(ROOT / "scripts/gateway/operator-client.py"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


class ArcOperatorConfig(unittest.TestCase):
    def play(self):
        plays = yaml.safe_load(PLAY.read_text())
        found = [p for p in plays if p.get("name") == "Arc operator client config"]
        self.assertEqual(len(found), 1)
        return found[0]

    def test_the_play_targets_haven_only_and_reads_the_pin_on_the_gateway(self):
        play = self.play()
        self.assertEqual(play["hosts"], "prod-arc-haven")
        read = play["tasks"][0]
        self.assertEqual((read["ansible.builtin.slurp"]["src"], read["delegate_to"]), ("/etc/ssh/ssh_host_ed25519_key.pub", "localhost"))
        text = PLAY.read_text()
        for unsafe in ("ssh-keyscan", "accept-new", "StrictHostKeyChecking=no"):
            self.assertNotIn(unsafe, text)
        inventory = yaml.safe_load((ROOT / "ansible/inventory/hosts.yml").read_text())
        haven = inventory["all"]["children"]["openbao_agents"]["hosts"]["prod-arc-haven"]
        self.assertRegex(haven["arc_operator_private_audience"], r"^telegram:[1-9][0-9]{4,14}$")

    def test_the_play_writes_a_config_the_client_accepts(self):
        if not shutil.which("ansible-playbook"):
            if os.environ.get("PLATFORM_TEST_NO_SKIP") == "1":
                self.fail("ansible-playbook is required")
            self.skipTest("ansible-playbook is required")
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work, True)
        (work / "host.pub").write_text(KEY + " root@prod-forge-gateway\n")
        play = self.play()
        play.update(hosts="localhost", become=False)
        play["vars"]["ansible_connection"] = "local"
        play["vars"]["arc_operator_private_audience"] = "telegram:12345678"
        tasks = [t for t in play["tasks"] if "ansible.builtin.script" not in t]
        self.assertEqual(len(tasks), len(play["tasks"]) - 1)
        for task in tasks:
            for module in ("ansible.builtin.slurp", "ansible.builtin.file", "ansible.builtin.copy"):
                args = task.get(module)
                if not args:
                    continue
                for field in ("src", "path", "dest"):
                    value = args.get(field)
                    if isinstance(value, str) and value.startswith("/"):
                        args[field] = str(work) + value
                args.pop("owner", None)
                args.pop("group", None)
            task.pop("become", None)
        tasks[0]["ansible.builtin.slurp"]["src"] = str(work / "host.pub")
        tasks[4]["ansible.builtin.copy"]["src"] = str(ROOT / "scripts/gateway/operator-client.py")
        tasks[5]["ansible.builtin.copy"]["src"] = str(ROOT / "scripts/gateway/arc-operator-deliver")
        (work / "usr/local/libexec").mkdir(parents=True)
        play["tasks"] = tasks
        copy = work / "play.yml"
        copy.write_text(yaml.safe_dump([play]))
        run = subprocess.run(["ansible-playbook", "-i", "localhost,", str(copy)], capture_output=True, text=True,
                             env={**os.environ, "ANSIBLE_NOCOLOR": "1"})
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-2000:])
        pins = (work / "etc/arcforge/arc-operator-known-hosts").read_text()
        self.assertEqual(pins, "[prod-forge-gateway.tail652898.ts.net]:2222 " + KEY + "\n")
        config = json.loads((work / "etc/arcforge/arc-operator.json").read_text())
        self.assertEqual(config["machine_identity"], "prod-arc-haven")
        self.assertEqual(config["known_hosts"], "/etc/arcforge/arc-operator-known-hosts")
        self.assertEqual(config["machine_token_file"], "/run/openbao-agent/token")
        self.assertEqual(config["samuel_private_audience"], "telegram:12345678")
        self.assertEqual(len(config["openbao_addr"]), 5)
        deliver = work / "usr/local/libexec/arc-operator-deliver"
        self.assertEqual(deliver.read_bytes(), (ROOT / "scripts/gateway/arc-operator-deliver").read_bytes())
        self.assertEqual(deliver.stat().st_mode & 0o777, 0o755)
        client = load_client()
        self.assertEqual(client.STAFF_ISSUER, config["staff_issuer"])
        # The client's own checks of a route setting pass for this config.
        for origin in config["openbao_addr"]:
            self.assertRegex(origin, r"^https://prod-forge-openbao(-[2-5])?\.tail652898\.ts\.net:8200$")
        self.assertRegex(config["gateway_host"], r"^[a-z0-9][a-z0-9.-]{1,252}$")
        client.trusted_file(str(work / "etc/arcforge/arc-operator-known-hosts"))
        # A host key file that is not one Ed25519 key stops the play before any write.
        shutil.rmtree(work / "etc")
        (work / "host.pub").write_text("ssh-rsa AAAAB3NzaC1yc2E root@x\n")
        run = subprocess.run(["ansible-playbook", "-i", "localhost,", str(copy)], capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse((work / "etc/arcforge/arc-operator.json").exists())


if __name__ == "__main__":
    unittest.main()
