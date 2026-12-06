#!/usr/bin/env python3
"""Exercise replacement guards with pinned saved plans. Only built-in local resources."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

STACK = Path(__file__).resolve().parents[2] / 'tofu/prod-forge-gateway/replacement'


def load(filename):
    spec = importlib.util.spec_from_file_location(filename, STACK / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bucket = load('bucket-plan-check.py')
state = load('state-owner.py')
CONFIG = """
terraform {
  required_version = "1.13.1"
}
resource "terraform_data" "replacement" {
  input = { id = 123, label = "prod-forge-gateway-next", firewall_id = 456 }
}
resource "terraform_data" "firewall" {
  input = { id = 456, label = "prod-forge-gateway-next-fw" }
}
output "linode_id" { value = terraform_data.replacement.input.id }
output "ipv4" { value = ["192.0.2.1"] }
check "test_check" {
  assert {
    condition     = terraform_data.replacement.input.id == 123
    error_message = "fixture check failed"
  }
}
"""


class Projections(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.main = self.root / 'main.tf'
        self.main.write_text(CONFIG)
        (self.root / 'empty.tfrc').touch()
        self.run_tofu('init', '-backend=false', '-input=false')

    def run_tofu(self, *args, code=0):
        result = subprocess.run([str(TOFU), *args], cwd=self.root, timeout=60,
                                env=dict(PATH=os.defpath, HOME=str(self.root), CHECKPOINT_DISABLE='1',
                                         TF_CLI_CONFIG_FILE=str(self.root / 'empty.tfrc')),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def project(self, code):
        self.run_tofu('plan', '-input=false', '-detailed-exitcode', '-out=fixture.plan', code=code)
        plan = json.loads(self.run_tofu('show', '-json', 'fixture.plan'))
        self.assertEqual((plan['format_version'], plan['terraform_version']), ('1.2', '1.13.1'))
        self.assertNotIn('complete', plan)
        self.assertNotIn('applyable', plan)
        return plan

    def bucket_projection(self, plan):
        # Substitute the bucket schema in the real create row. No Cloudflare
        # provider, credentials, or requests are used to make the projection.
        row = plan['resource_changes'][0]
        row.update(address=bucket.ADDRESS, type='cloudflare_r2_bucket')
        row['change']['after'] = dict(bucket.EXPECTED)
        plan['resource_changes'] = [row]

    def test_bucket_create_passes_and_failed_check_refuses(self):
        plan = self.project(2)
        self.bucket_projection(plan)
        bucket.check(plan)
        self.main.write_text(CONFIG.replace('input.id == 123', 'input.id == 124'))
        failed = self.project(2)
        self.bucket_projection(failed)
        self.assertEqual(failed['checks'][0]['status'], 'fail')
        with self.assertRaises(ValueError):
            bucket.check(failed)

    def state_projection(self, plan):
        # Substitute Linode identities/values, keeping native actions, output
        # changes, moved addresses and checks untouched.
        for row in plan['resource_changes']:
            address = 'linode_firewall.replacement' if row['name'] == 'firewall' else 'linode_instance.replacement'
            row['address'] = address
            for side in ('before', 'after'):
                row['change'][side] = row['change'][side]['input']
        return plan

    def test_state_noop_and_failed_check_with_same_exit_code(self):
        ids = dict(instance='123', firewall='456')
        self.project(2)
        self.run_tofu('apply', '-input=false', 'fixture.plan')
        state.plan_ids(self.state_projection(self.project(0)), ids)
        self.main.write_text(CONFIG.replace('input.id == 123', 'input.id == 124'))
        failed = self.state_projection(self.project(0))
        self.assertEqual(failed['checks'][0]['status'], 'fail')
        with self.assertRaises(ValueError):
            state.plan_ids(failed, ids)

    def test_actual_output_change_and_moved_address_refuse(self):
        ids = dict(instance='123', firewall='456')
        self.project(2)
        self.run_tofu('apply', '-input=false', 'fixture.plan')
        self.main.write_text(CONFIG.replace('192.0.2.1', '192.0.2.2'))
        changed_output = self.state_projection(self.project(2))
        self.assertEqual(changed_output['output_changes']['ipv4']['actions'], ['update'])
        with self.assertRaises(ValueError):
            state.plan_ids(changed_output, ids)
        self.main.write_text(CONFIG.replace('"replacement" {', '"renamed" {')
                             .replace('terraform_data.replacement.', 'terraform_data.renamed.') + """
moved {
  from = terraform_data.replacement
  to   = terraform_data.renamed
}
""")
        moved = self.state_projection(self.project(2))
        self.assertTrue(any('previous_address' in r for r in moved['resource_changes']))
        with self.assertRaises(ValueError):
            state.plan_ids(moved, ids)


if __name__ == '__main__':
    TOFU = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
