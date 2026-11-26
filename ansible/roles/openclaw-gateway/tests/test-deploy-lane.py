#!/usr/bin/env python3
"""Only a deploy_lane box joins the tailnet, with one tag, no Tailscale SSH and inbound shut."""
from pathlib import Path
import unittest
import yaml
from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar, trust_as_template

ROLE = Path(__file__).resolve().parents[1]
REPO = ROLE.parents[2]


def switch(customer):
    values = yaml.safe_load((ROLE / 'defaults/main.yml').read_text()) | {'openclaw_gateway_customer': customer}
    return Templar(loader=DataLoader(), variables=values).template(
        trust_as_template(values['openclaw_gateway_deploy_lane']))


class DeployLane(unittest.TestCase):
    def test_off_unless_the_customer_file_says_so(self):
        self.assertFalse(switch({'id': 'c0test'}))
        self.assertFalse(switch({'id': 'c0test', 'deploy_lane': False}))
        self.assertTrue(switch({'id': 'c0test', 'deploy_lane': True}))

    def test_one_box_has_it(self):
        boxes = []
        for path in (REPO / 'customers').glob('*.yaml'):
            data = yaml.safe_load(path.read_text())
            for box_id, box in (data.get('boxes') or {data['id']: data}).items():
                if (box or {}).get('deploy_lane'):
                    boxes.append(box_id)
        self.assertLessEqual(len(boxes), 1, boxes)

    def test_the_lane_box_keeps_tailscale_and_no_other_customer_box_does(self):
        main = yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
        leave = next(t for t in main if t.get('ansible.builtin.import_tasks') == 'no-tailnet.yml')
        join = next(t for t in main if t.get('ansible.builtin.import_tasks') == 'deploy-lane.yml')
        self.assertEqual(leave['when'], "openclaw_gateway_profile == 'customer' and not openclaw_gateway_deploy_lane")
        self.assertEqual(join['when'], "openclaw_gateway_profile == 'customer' and openclaw_gateway_deploy_lane")

    def test_join_is_one_tag_no_ssh_inbound_shut_and_no_stored_key(self):
        tasks = yaml.safe_load((ROLE / 'tasks/deploy-lane.yml').read_text())
        join = next(t for t in tasks if t.get('name') == 'Join the tailnet with the deploy-lane tag only')
        argv = next(t for t in join['block'] if t['name'] == 'Start the sign-in')['ansible.builtin.command']['argv']
        self.assertIn('--advertise-tags={{ openclaw_gateway_deploy_lane_tag }}', argv)
        for flag in ('--ssh=false', '--shields-up', '--accept-routes=false'):
            self.assertIn(flag, argv)
        self.assertFalse([a for a in argv if 'auth-key' in a or 'authkey' in a])
        keep = next(t for t in tasks if t.get('name') == 'Keep inbound shut and Tailscale SSH and routes off')
        self.assertIn('--shields-up=true', keep['ansible.builtin.command']['argv'])
        self.assertIn('--ssh=false', keep['ansible.builtin.command']['argv'])
        defaults = yaml.safe_load((ROLE / 'defaults/main.yml').read_text())
        self.assertEqual(defaults['openclaw_gateway_deploy_lane_tag'], 'tag:deploy-lane')
        self.assertIn('"tag:deploy-lane"', (REPO / 'tofu/tailscale/policy.hujson').read_text())


if __name__ == '__main__':
    unittest.main()
