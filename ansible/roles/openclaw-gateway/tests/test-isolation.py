import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'filter_plugins'))
from box_settings import box_isolation


class Isolation(unittest.TestCase):
    def setUp(self):
        self.cfg = {
            'gateway': {'roles': {'definitions': {'administrator': {}, 'member': {}}}},
            'agents': {'entries': {'repair': {'tools': {'exec': {'host': 'gateway'}},
                                              'sandbox': {'mode': 'off'}}}},
            'tools': {'deny': ['message'], 'elevated': {'enabled': True}},
            'desktop': {'host': {'enabled': False}},
            'env': {'vars': {'DISPLAY': ':1', 'LANG': 'C'}},
        }

    def test_preserve_stricter_restrictions(self):
        old = copy.deepcopy(self.cfg)
        want = box_isolation(self.cfg)
        self.assertEqual(self.cfg, old)
        self.assertEqual(box_isolation(want), want)
        self.assertIn('message', want['tools']['deny'])
        self.assertNotIn('alsoAllow', want['tools'])
        self.assertEqual(want['env']['vars'], {'LANG': 'C'})
        self.assertFalse(want['desktop']['host']['enabled'])
        self.assertFalse(want['tools']['elevated']['enabled'])
        for role in want['gateway']['roles']['definitions'].values():
            self.assertEqual(role['sandbox'], 'required')

    def test_agent_override(self):
        agent = box_isolation(self.cfg)['agents']['entries']['repair']
        self.assertEqual(agent['tools']['exec']['host'], 'sandbox')
        self.assertIn('local_browser', agent['tools']['deny'])
        self.assertEqual(agent['sandbox']['mode'], 'all')
        self.assertEqual(agent['sandbox']['workspaceAccess'], 'none')
        self.assertEqual(agent['sandbox']['docker']['binds'], [])
        self.assertFalse(agent['sandbox']['browser']['allowHostControl'])

    def test_native_desktop_and_owner_policy(self):
        host = {'enabled': True, 'port': 5900, 'passwordFile': '/example/password'}
        self.cfg['desktop']['host'] = host
        self.cfg['tools']['deny'] = ['gateway', 'computer']
        want = box_isolation(self.cfg)
        self.assertEqual(want['desktop']['host'], host)
        self.assertIn('gateway', want['tools']['deny'])
        self.assertIn('computer', want['tools']['deny'])
        host['managed'] = True
        with self.assertRaises(ValueError):
            box_isolation(self.cfg)

    def test_unapproved_network(self):
        for key in ['docker', 'browser']:
            self.cfg['agents']['defaults'] = {'sandbox': {key: {'network': 'host'}}}
            with self.assertRaises(ValueError):
                box_isolation(self.cfg)


if __name__ == '__main__':
    unittest.main()
