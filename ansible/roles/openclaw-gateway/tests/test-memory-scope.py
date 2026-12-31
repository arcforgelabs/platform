#!/usr/bin/env python3
"""Only the private patch lives here. Core checks cold storage behavior."""
import json
from pathlib import Path
import unittest

ROLE = Path(__file__).resolve().parents[1]
ROOT = ROLE.parents[2]


class MemoryScope(unittest.TestCase):
    def test_notes_only_patch(self):
        patch = json.loads((ROOT / 'hosts/prod-arc-haven/memory/config.patch.json').read_text())
        self.assertEqual(patch, {'memory': {'search': {
            'sources': ['memory'], 'rememberAcrossConversations': False}}},
                         'Haven patch may only change the two notes-only policy fields')


if __name__ == '__main__':
    unittest.main()
