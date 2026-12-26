"""Offline fixed grant dispatch contract. Never start a service."""
import configparser
from pathlib import Path
import unittest

import jinja2
import yaml


ROLE = Path(__file__).resolve().parents[1]
TASKS = yaml.safe_load((ROLE / 'tasks/order-runner.yml').read_text())


class Dispatch(unittest.TestCase):
    def test_only_selected_pairs(self):
        expression = next(t['ansible.builtin.set_fact']['platform_grant_instances']
                          for t in TASKS if 'ansible.builtin.set_fact' in t)
        env = jinja2.Environment()
        env.filters['zip'] = zip
        select = env.compile_expression(expression[2:-2])
        for enabled, slots, expected in [
            (True, [], []), (False, [dict(grant_id='x', box='a')], []),
            (True, [dict(grant_id='x', box='a'), dict(grant_id='y', box='b')], ['x-a', 'y-b']),
        ]:
            self.assertEqual(select(platform_order_runner_enabled=enabled,
                                    platform_fixed_grant_slots=slots), expected)

    def test_slot_service_and_recurrence(self):
        timer = configparser.ConfigParser(interpolation=None)
        timer.read(ROLE / 'files/platform-fixed-grant@.timer')
        self.assertEqual(timer['Timer']['OnUnitInactiveSec'], '10min')
        self.assertIn('OnActiveSec', timer['Timer'])
        self.assertEqual(timer['Install']['WantedBy'], 'timers.target')
        service = configparser.ConfigParser(interpolation=None)
        service.read_string(jinja2.Template((ROLE / 'templates/platform-fixed-grant.service.j2').read_text())
                            .render(item=dict(grant_id='g', box='b'), platform_libexec_dir='/tools'))
        self.assertEqual(service['Service']['ExecStart'], '/tools/platform-order-runner grant g b')
        self.assertEqual(service['Unit']['ConditionPathExists'], '/etc/arcforge/platform/order-runner.enabled')

    def test_staff_cloud_uses_explicit_entry_point(self):
        template = jinja2.Template((ROLE / 'templates/platform-fixed-grant.service.j2').read_text())
        rendered = template.render(item=dict(grant_id='g', box='b', staff_cloud=True), platform_libexec_dir='/tools')
        self.assertIn('ExecStart=/tools/platform-order-runner staff-cloud g b\n', rendered + '\n')

    def test_withdrawal_disables_timer_before_removing_service(self):
        tasks = yaml.safe_load((ROLE / 'tasks/withdraw-fixed-grant.yml').read_text())
        stop = tasks[0]['ansible.builtin.systemd_service']
        self.assertEqual(stop, dict(name='{{ grant_unit }}.timer', enabled=False, state='stopped'))
        self.assertEqual(tasks[1]['ansible.builtin.file']['state'], 'absent')


if __name__ == '__main__':
    unittest.main()
