#!/usr/bin/env python3
"""Staff and billed-customer deploys must invoke the same deploy script.

python3 ansible/roles/gateway-runner/tests/test-staff-customer-deploy-script.py

The compared path is the script each real command entry point passes to its
deploy invocation. It is not an expected string in this file.
"""
import importlib.machinery
import importlib.util
import json
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


HELPERS = load("customer_gateway_tests", os.path.join(HERE, "test-platform-customer-gateway.py"))


def deploy_script(cmd):
    """The script argument of the one deploy invocation, not a tool or secret read."""
    if not cmd or cmd[0] != "ansible-playbook":
        raise AssertionError(f"deploy entry did not invoke a playbook script: {cmd}")
    return cmd[1]


class StaffAndCustomerDeployScriptTests(unittest.TestCase):
    def test_staff_and_billed_customer_deploy_commands_invoke_the_same_script(self):
        files = os.path.join(HERE, "..", "files")
        registry = os.path.join(HERE, "..", "defaults", "main.yml")
        with open(registry) as handle:
            text = handle.read()
        # Installed command names come from the mint registry, then their source files.
        staff = "platform-team-gateway"
        customer = "platform-customer-gateway"
        self.assertIn(f"dest: {staff}", text)
        self.assertIn(f"dest: {customer}", text)
        customer_cmd = load("billed_customer_deploy", os.path.join(files, customer))
        staff_entry = os.path.join(files, staff)

        customer_script = self.invoke_customer(customer_cmd)
        staff_script = self.invoke_staff(staff_entry, customer_cmd)
        self.assertEqual(
            staff_script,
            customer_script,
            f"staff deploy invokes {staff_script}; billed-customer deploy invokes {customer_script}",
        )

    def invoke_customer(self, command):
        tests = HELPERS.PlatformCustomerGatewayTests()
        rs, work, secrets = tests.fake()
        seen = []

        def run(cmd, **kw):
            if cmd[0] == command.PLATFORM_TOFU:
                return mock.Mock(returncode=0, stdout=json.dumps(HELPERS.OUTPUTS).encode())
            seen.append(cmd)
            return mock.Mock(returncode=0)

        with tests.patched(rs, work, secrets, owner=command), mock.patch.object(command.subprocess, "run", side_effect=run):
            self.assertEqual(command.main(["apply", "c0test", HELPERS.SHA]), 0)
        self.assertEqual(len(seen), 1)
        return deploy_script(seen[0])

    def invoke_staff(self, entry_path, owner_command):
        tests = HELPERS.PlatformCustomerGatewayTests()
        rs, work, secrets = tests.fake(backup=None)
        unpack = rs.unpack

        def team_unpack(stream, dest, tops):
            unpack(stream, dest, tops)
            folder = os.path.join(dest, "hosts", owner_command.TEAM_HOST)
            os.makedirs(folder)
            with open(os.path.join(folder, "gateway.yml"), "w") as handle:
                handle.write("openclaw_gateway_profile: team\n")

        rs.unpack = team_unpack
        config = {
            "hostname": "team.arcforge.space",
            "widget_hostname": "widgets.arcforge.space",
            "staff": {"emails": ["admin@arcforge.au"]},
            "support_email": "admin@arcforge.au",
        }
        seen = []

        def run(cmd, **kw):
            if cmd[0] == owner_command.PLATFORM_TOFU:
                self.assertEqual(cmd[1:], ["output", "tofu/work-gateway"])
                payload = {
                    "host_secrets": {"value": {"tunnel_token": "SYNTHETIC-TUNNEL"}},
                    "gateway_config": {"value": config},
                }
                return mock.Mock(returncode=0, stdout=json.dumps(payload).encode())
            seen.append(cmd)
            return mock.Mock(returncode=0)

        with tests.team_entry(rs, work, secrets) as entry, mock.patch.object(owner_command.subprocess, "run", side_effect=run):
            # team_entry loads the staff command from the registry source path.
            self.assertEqual(os.path.realpath(entry.__file__), os.path.realpath(entry_path))
            self.assertEqual(entry.main(["apply", "main"]), 0)
        self.assertEqual(len(seen), 1)
        return deploy_script(seen[0])


if __name__ == "__main__":
    unittest.main()
