#!/usr/bin/env python3
"""Offline first-install boundaries. No host, provider, package or secret access."""
import copy
import hashlib
import importlib.machinery
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import tarfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def module(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    result = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(result)
    return result


b = module('first_install', HERE / 'replacement-first-install')
g = module('plan_guard', HERE / 'replacement-plan-check.py')
SHA = 'a' * 40


class InitialSetup(unittest.TestCase):
    def fixture(self, digest_ok=True, header=SHA):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name)
        archive = root / 'source.tar'
        with tarfile.open(archive, 'w', format=tarfile.PAX_FORMAT, pax_headers={'comment': header}) as tar:
            data = (HERE / 'replacement-first-install').read_bytes()
            info = tarfile.TarInfo('scripts/gateway/replacement-first-install')
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        manifest = root / 'manifest.json'
        digest = hashlib.sha256(archive.read_bytes()).hexdigest() if digest_ok else '0' * 64
        manifest.write_text(json.dumps(dict(source=SHA, archive_sha256=digest, deploy="Deploy2059")))
        for name, value in [('MANIFEST', manifest), ('ARCHIVE', archive), ('WORK', root / 'work')]:
            p = mock.patch.object(b, name, value)
            p.start()
            self.addCleanup(p.stop)
        return root

    def run_main(self, fail_role=False):
        owner = mock.Mock()
        owner.WORK = str(b.WORK.parent / 'role-floor')
        owner.command.return_value = ['ansible-playbook', 'fixed-role']
        owner.source_digest.return_value = 'tree'
        run = mock.Mock()
        if fail_role:
            run.side_effect = [None, None, b.subprocess.CalledProcessError(1, ['ansible-playbook'])]
        with mock.patch.object(b, 'fresh'), mock.patch.object(b, 'private_file'), mock.patch.object(b, 'load_owner', return_value=owner), mock.patch.object(b.subprocess, 'run', run), mock.patch.object(b.sys, 'argv', ['first-install']):
            try:
                result = b.main()
            except (ValueError, OSError, b.subprocess.CalledProcessError):
                result = 1
        return result, owner, run

    def test_exact_archive_uses_owner_verification(self):
        root = self.fixture()
        code, owner, run = self.run_main()
        self.assertEqual(code, 0)
        owner.load.return_value.capture_bootstrap_pin.assert_called_once_with(owner)
        owner.finish_install.assert_called_once_with(str(root/'work'/SHA/'ansible'), SHA, expected='tree')
        self.assertIn('platform_bootstrap_keep_root=true', run.call_args_list[-1].args[0])
        self.assertFalse(b.MANIFEST.exists())
        self.assertTrue(b.WORK.exists())

    def test_bad_digest_executes_nothing(self):
        self.fixture(digest_ok=False)
        code, owner, run = self.run_main()
        self.assertEqual(code, 1)
        run.assert_not_called()
        owner.finish_install.assert_not_called()

    def test_wrong_commit_header_executes_nothing(self):
        self.fixture(header='b' * 40)
        code, owner, run = self.run_main()
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_role_failure_no_activation_and_no_retry(self):
        self.fixture()
        code, owner, run = self.run_main(fail_role=True)
        self.assertEqual(code, 1)
        owner.finish_install.assert_not_called()
        owner.record.assert_called_once_with(SHA)  # Floor only, not success.
        code, owner, run = self.run_main()
        self.assertEqual(code, 1)
        run.assert_not_called()

    def test_existing_host_refused(self):
        with mock.patch.object(b.os, 'geteuid', return_value=0), mock.patch.object(b.socket, 'gethostname', return_value='prod-forge-gateway-next'), mock.patch.object(b.os.path, 'lexists', return_value=True):
            self.assertRaises(ValueError, b.fresh)
        with mock.patch.object(b.os, 'geteuid', return_value=0), mock.patch.object(b.socket, 'gethostname', return_value='prod-forge-gateway'):
            self.assertRaises(ValueError, b.fresh)

    def test_unsafe_file_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'unsafe'
            p.write_text('synthetic')
            p.chmod(0o666)
            self.assertRaises(ValueError, b.private_file, p)
            link = Path(d) / 'link'
            link.symlink_to(p)
            self.assertRaises(ValueError, b.private_file, link)


class PlanGuard(unittest.TestCase):
    def test_public_console_output_is_replacement_only(self):
        template = (ROOT / 'tofu/prod-forge-gateway/cloud-init.yaml.tftpl').read_text()
        block = template.split('runcmd:' + chr(10), 1)[1].split('%{ endif ~}', 1)[0]
        self.assertTrue(block.startswith('%{ if first_install != null ~}'))
        import yaml
        command = yaml.safe_load(block.split(chr(10), 1)[1])[0]
        self.assertEqual(command[:3], ['sh', '-eu', '-c'])
        script = command[3]
        self.assertIn('cat /etc/ssh/ssh_host_ed25519_key.pub > /dev/console', script)
        self.assertIn('ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256 > /dev/console', script)
        self.assertEqual(script.count('/etc/ssh/ssh_host_ed25519_key.pub'), 2)
        self.assertNotIn('/etc/ssh/ssh_host_ed25519_key ', script)
        for secret in ('authkey', 'user-data', 'inputs.json', 'first_install.manifest'):
            self.assertNotIn(secret, script)
        self.assertIn('first_install     = null', (ROOT / 'tofu/prod-forge-gateway/main.tf').read_text())

    def plan(self):
        host = dict(label='prod-forge-gateway-next', region='ap-southeast', type='g6-standard-2', image='linode/ubuntu26.04', backups_enabled=False)
        wall = dict(inbound_policy='DROP', outbound_policy='ACCEPT', inbound=[])
        return dict(format_version='1.2', terraform_version='1.13.1', errored=False, configuration={'root_module': {'resources': [{'address': 'linode_instance.replacement', 'expressions': {'firewall_id': {'references': ['linode_firewall.replacement.id', 'linode_firewall.replacement']}}}]}}, resource_changes=[dict(address=address, mode='managed', change=dict(actions=['create'], after=after)) for address, after in [('linode_instance.replacement', host), ('linode_firewall.replacement', wall)]])

    def test_exact_creates(self):
        g.check(self.plan())

    def test_existing_state_and_altered_effects_refused(self):
        for mutate in [lambda p: p.update(prior_state={'values': {'root_module': {'resources': [{}]}}}),
                       lambda p: p['resource_changes'][0]['change'].update(actions=['delete', 'create']),
                       lambda p: p['resource_changes'][0]['change'].update(importing={'id': 'old'}),
                       lambda p: p['resource_changes'][0]['change']['after'].update(label='prod-forge-gateway'),
                       lambda p: p.update(format_version='unsupported'),
                       lambda p: p.update(errored=True),
                       lambda p: p.update(checks=[{'status': 'unknown'}]),
                       lambda p: p.update(deferred_changes=[{}]),
                       lambda p: p.update(resource_drift=[{}]),
                       lambda p: p['resource_changes'][1]['change']['after'].update(inbound=[{'action': 'ACCEPT'}]),
                       lambda p: p['resource_changes'][1]['change'].update(after_unknown={'inbound': True}),
                       lambda p: p['configuration']['root_module']['resources'][0]['expressions'].update(firewall_id={'references': ['linode_firewall.other.id']})]:
            p = self.plan()
            mutate(p)
            self.assertRaises(ValueError, g.check, p)

    def test_inventory_is_separate_and_jobs_off(self):
        import yaml
        groups = yaml.safe_load((ROOT / 'ansible/inventory/hosts.yml').read_text())['all']['children']
        host = groups['gateway_replacement']['hosts']['prod-forge-gateway-next']
        self.assertNotIn('prod-forge-gateway-next', groups['gateway']['hosts'])
        for key, value in host.items():
            if key.endswith('_enabled'):
                self.assertIs(value, False, key)
        self.assertEqual(host['platform_deploy_keys'], [])
        self.assertIs(host['platform_copy_state_passphrases'], False)
        self.assertIn("selectattr('name', 'equalto', 'samuel')", host['platform_operators'])


if __name__ == '__main__':
    unittest.main()
