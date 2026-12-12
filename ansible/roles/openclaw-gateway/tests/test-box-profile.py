#!/usr/bin/env python3
"""Many boxes per account (customers/README.md, version 2), without a host.

1. The playbook's first play makes one host for each box, from version 1 and
   version 2 files, with the box's own fields and names.
2. The real identity tasks accept an arcforge box only with a box user list
   and refuse a staff block, an empty list or a wrong host name.
3. The rendered recommended setup of an arcforge box: allowUsers is exactly
   the box's list, administrators get operator.admin, listed people start as
   member. A version 1 email_code box is unchanged.
Synthetic names only. Run: python3 -I tests/test-box-profile.py (Ansible on PATH).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
ANSIBLE = ROLE.parents[1]
ENV = {**os.environ, 'ANSIBLE_LOCALHOST_WARNING': 'false', 'ANSIBLE_INVENTORY_UNPARSED_WARNING': 'false', 'ANSIBLE_NOCOLOR': '1'}

V1 = {'id': 'cacme0', 'display_name': 'Acme', 'instance': '02', 'login': 'email_code',
      'staff': {'emails': ['ann@acme.example']}, 'support_email': 'support@arcforge.example', 'agent_name': 'Acme'}
V2 = {'id': 'cqrs00', 'login': 'arcforge', 'support_email': 'support@arcforge.example',
      'boxes': {'cqrs00': {'agent_name': 'Quarry'},
                'b4x9tz': {'agent_name': 'Sales', 'instance': '02', 'backup_prefix': 'openclaw-2'}}}


def run(*args, **kw):
    return subprocess.run(args, capture_output=True, text=True, env=ENV, **kw)


class Inventory(unittest.TestCase):
    def hosts(self, *extra):
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        (work / 'customers').mkdir()
        (work / 'ansible/playbooks').mkdir(parents=True)
        shutil.copytree(ANSIBLE / 'playbooks/tasks', work / 'ansible/playbooks/tasks')
        for f in (V1, V2):
            (work / 'customers' / f"{f['id']}.yaml").write_text(yaml.safe_dump(f))
        first = yaml.safe_load((ANSIBLE / 'playbooks/openclaw-gateway.yml').read_text())[0]
        out = work / 'hosts.json'
        first['tasks'].append({'name': 'Dump', 'ansible.builtin.copy': {
            'dest': str(out),
            'content': "{{ dict(groups['customer_gateways'] | map('extract', hostvars) | map(attribute='inventory_hostname') "
                       "| zip(groups['customer_gateways'] | map('extract', hostvars) | map(attribute='openclaw_gateway_customer')"
                       " | zip(groups['customer_gateways'] | map('extract', hostvars) | map(attribute='openclaw_gateway_box_users')))) | to_json }}"}})
        play = work / 'ansible/playbooks/first.yml'
        play.write_text(yaml.safe_dump([first]))
        r = run('ansible-playbook', '-i', 'localhost,', str(play), *extra)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(out.read_text())

    def test_one_host_per_box(self):
        hosts = self.hosts()
        self.assertEqual(set(hosts), {'prod-gw-cacme0-02', 'prod-gw-cqrs00-01', 'prod-gw-b4x9tz-02'})
        v1, _ = hosts['prod-gw-cacme0-02']
        self.assertEqual((v1['id'], v1['account'], v1['agent_name'], v1['staff']), ('cacme0', 'cacme0', 'Acme', V1['staff']))
        sales, users = hosts['prod-gw-b4x9tz-02']
        self.assertEqual((sales['id'], sales['account'], sales['agent_name'], sales['backup_prefix'], sales['login']),
                         ('b4x9tz', 'cqrs00', 'Sales', 'openclaw-2', 'arcforge'))
        self.assertNotIn('boxes', sales)
        self.assertEqual(users, {})

    def test_box_users_reach_only_the_named_box(self):
        lists = json.dumps({'users': ['ann@quarry.example'], 'administrators': ['bob@quarry.example']})
        hosts = self.hosts('-e', 'customer=b4x9tz', '-e', json.dumps({'box_users': json.loads(lists)}))
        self.assertEqual(set(hosts), {'prod-gw-b4x9tz-02'})
        self.assertEqual(hosts['prod-gw-b4x9tz-02'][1], json.loads(lists))


class Identity(unittest.TestCase):
    def check(self, host, customer, box_users, release='resolute', imported=None, then=(), config=None):
        work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, work)
        if imported is not None:
            (work / '.arcforge').mkdir()
            (work / '.arcforge' / 'agent-id').write_text(imported + '\n')
        if config is not None:
            (work / '.openclaw').mkdir()
            (work / '.openclaw' / 'openclaw.json').write_text(json.dumps(config))
        play = work / 'identity.yml'
        play.write_text(yaml.safe_dump([{
            'hosts': 'all', 'connection': 'local', 'gather_facts': False,
            'vars': {'ansible_distribution': 'Ubuntu', 'ansible_distribution_release': release,
                     'openclaw_gateway_profile': 'customer', 'openclaw_gateway_zone': 'arcforge.space',
                     'openclaw_gateway_customer': customer, 'openclaw_gateway_box_users': box_users,
                     'openclaw_gateway_home': str(work)},
            'tasks': [{'ansible.builtin.include_tasks': str(ROLE / 'tasks/identity.yml')}, *then],
        }]))
        return run('ansible-playbook', '-i', f'{host},', str(play))

    def box(self, **kw):
        return {'id': 'b4x9tz', 'account': 'cqrs00', 'instance': '02', 'login': 'arcforge',
                'support_email': 'support@arcforge.example', 'agent_name': 'Sales', **kw}

    def test_arcforge_box_with_no_users_is_accepted(self):
        r = self.check('prod-gw-b4x9tz-02', self.box(), {'users': [], 'administrators': []})
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_an_imported_agent_keeps_its_own_id(self):
        # platform-customer-gateway import: the box takes the archive's agent id.
        for marker, expected in (('restored', 'restored'), ('Not An Id!', 'main'), (None, 'main')):
            then = [{'ansible.builtin.assert': {'that': f'openclaw_gateway_agent_id == "{expected}"'}}]
            r = self.check('prod-gw-b4x9tz-02', self.box(), {'users': [], 'administrators': []}, imported=marker, then=then)
            self.assertEqual(r.returncode, 0, (marker, r.stdout))

    def test_existing_agent_keeps_its_id_when_its_name_changes(self):
        config = {'agents': {'entries': {'first': {'default': True}, 'sales': {
            'name': 'New display name',
            'identity': {'name': 'New display name'},
        }}}, 'gateway': {'roles': {'definitions': {'member': {'agents': ['sales']}}}}}
        then = [{'ansible.builtin.assert': {'that': 'openclaw_gateway_agent_id == "sales"'}}]
        r = self.check('prod-gw-b4x9tz-02', self.box(), {'users': [], 'administrators': []},
                       config=config, then=then)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_arcforge_box_with_its_list_is_accepted(self):
        r = self.check('prod-gw-b4x9tz-02', self.box(), {'users': ['ann@quarry.example'], 'administrators': ['bob@quarry.example']})
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_team_server_box_is_accepted(self):
        for build in ('team-server', 'team-cloud'):
            r = self.check('prod-gw-b4x9tz-02', self.box(build=build), {'users': ['ann@quarry.example'], 'administrators': []})
            self.assertEqual(r.returncode, 0, (build, r.stdout))

    def test_only_a_team_server_may_run_ubuntu_24_04(self):
        good = {'users': ['ann@quarry.example'], 'administrators': []}
        r = self.check('prod-gw-b4x9tz-02', self.box(build='team-server'), good, release='noble')
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotEqual(self.check('prod-gw-b4x9tz-02', self.box(), good, release='noble').returncode, 0)
        # A team cloud box is a Vultr instance: it runs 26.04 like any box.
        self.assertNotEqual(self.check('prod-gw-b4x9tz-02', self.box(build='team-cloud'), good, release='noble').returncode, 0)
        self.assertNotEqual(self.check('prod-gw-b4x9tz-02', self.box(build='team-server'), good, release='jammy').returncode, 0)

    def test_refused(self):
        good = {'users': ['ann@quarry.example'], 'administrators': []}
        for name, host, customer, users in [
            ('no list', 'prod-gw-b4x9tz-02', self.box(), {}),
            ('half a list', 'prod-gw-b4x9tz-02', self.box(), {'users': ['ann@quarry.example']}),
            ('staff block', 'prod-gw-b4x9tz-02', self.box(staff={'emails': ['ann@quarry.example']}), good),
            ('capital letters', 'prod-gw-b4x9tz-02', self.box(), {'users': ['Ann@Quarry.example']}),
            ('wrong host', 'prod-gw-cqrs00-01', self.box(), good),
            ('another account id as box id', 'prod-gw-cacme0-02', self.box(id='cacme0'), good),
            ('unknown build type', 'prod-gw-b4x9tz-02', self.box(build='metal'), good),
            # The pinned OpenClaw refuses Cloudflare's email-code identity (c0test, 16 Nov 2026).
            ('email code sign-in', 'prod-gw-cacme0-02', {'id': 'cacme0', 'instance': '02', 'login': 'email_code', 'agent_name': 'Acme', 'support_email': 'support@arcforge.example', 'staff': {'emails': ['ann@quarry.example']}}, good),
        ]:
            with self.subTest(name):
                self.assertNotEqual(self.check(host, customer, users).returncode, 0)


class Rendered(unittest.TestCase):
    def render(self, identity, box_users, customer=None):
        return self.render_all(identity, box_users, customer)['gateway']

    def render_all(self, identity, box_users, customer=None):
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        values = defaults | yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text()) | {
            'openclaw_gateway_profile': 'customer', 'openclaw_gateway_identity': identity,
            'openclaw_gateway_box_users': box_users, 'openclaw_gateway_customer': customer or identity,
        }
        template = trust_as_template((ROLE / 'templates/recommended-setup.json.j2').read_text())
        return json.loads(Templar(loader=DataLoader(), variables=values).template(template))

    def test_team_server_box_is_a_customer_box_with_team_storage(self):
        box = {'id': 'b4x9tz', 'login': 'arcforge', 'agent_name': 'Sales', 'support_email': 'support@arcforge.example'}
        users = {'users': ['ann@quarry.example'], 'administrators': ['ann@quarry.example']}
        standard = self.render_all(box, users)
        self.assertNotIn('worktreeRoot', standard)
        for build in ('team-server', 'team-cloud'):
            team = self.render_all(box | {'build': build}, users)
            self.assertEqual(team['worktreeRoot'], '/srv/openclaw-worktrees')
            # Nothing else differs: the same sign-in, users and roles as any box.
            self.assertEqual({k: v for k, v in team.items() if k != 'worktreeRoot'}, standard)
        self.assertEqual(self.render_all(box | {'build': 'metal'}, users), standard)

    def test_arcforge_box(self):
        gw = self.render({'id': 'b4x9tz', 'login': 'arcforge', 'agent_name': 'Sales', 'support_email': 'support@arcforge.example'},
                         {'users': ['ann@quarry.example', 'bob@quarry.example'], 'administrators': ['bob@quarry.example']})
        self.assertEqual(gw['auth']['trustedProxy']['allowUsers'], ['ann@quarry.example', 'bob@quarry.example'])
        self.assertEqual(gw['auth']['identityScopes'], {'support@arcforge.example': ['operator.admin'], 'bob@quarry.example': ['operator.admin']})
        self.assertEqual(gw['roles']['default'], 'member')

    def test_owner_only_arcforge_box_starts_people_as_administrator(self):
        box = {'id': 'b4x9tz', 'login': 'arcforge', 'agent_name': 'Sales', 'support_email': 'support@arcforge.example'}
        gw = self.render(box, {'users': [], 'administrators': ['Eli@quarry.example']})
        self.assertEqual(gw['auth']['trustedProxy']['allowUsers'], ['eli@quarry.example'])
        self.assertEqual(gw['roles']['default'], 'administrator')
        # The first staff member brings the member default back.
        gw = self.render(box, {'users': ['ann@quarry.example'], 'administrators': ['eli@quarry.example']})
        self.assertEqual(gw['roles']['default'], 'member')

    def test_arcforge_box_with_no_users_is_closed(self):
        gw = self.render({'id': 'b4x9tz', 'login': 'arcforge', 'agent_name': 'Sales', 'support_email': 'support@arcforge.example'},
                         {'users': [], 'administrators': []})
        self.assertEqual(gw['auth']['trustedProxy']['allowUsers'], ['no-box-user@closed.invalid'])

    def test_version_1_email_code_box_is_unchanged(self):
        identity = yaml.safe_load((ROLE / 'tests/recommended-setup-vars.yml').read_text())['openclaw_gateway_identity']
        gw = self.render(identity | {'login': 'email_code'}, {})
        self.assertEqual(gw['auth']['trustedProxy']['allowUsers'], ['staff@example.com'])
        self.assertEqual(gw['auth']['identityScopes'], {'support@example.com': ['operator.admin']})
        self.assertEqual(gw['roles']['default'], 'observer')


if __name__ == '__main__':
    unittest.main()
