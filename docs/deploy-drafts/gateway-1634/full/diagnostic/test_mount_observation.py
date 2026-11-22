"""Read-only transport tests. The driver owns device-identity regressions."""
from pathlib import Path
import unittest
from unittest.mock import patch

import mount_admission as admission
import codes
import mount_probe
import mount_seed


class MountObservation(unittest.TestCase):
    def test_seed_contains_exact_mount_probe_and_checker(self):
        source = Path(__file__).resolve().parent
        actual = mount_seed.inputs()
        self.assertEqual(set(actual), {'admission.py', 'probe.py', 'codes.py'})
        self.assertEqual(actual['admission.py'], (source/'mount_admission.py').read_bytes())
        self.assertEqual(actual['probe.py'], (source/'mount_probe.py').read_bytes())

    def test_only_successful_check_can_emit_matching_receipt(self):
        nonce = 'd'*32
        for failure, expected in [(None, 'mounts-match'),
                                  (admission.AdmissionError('unexpected disk mount'), 'mount-disk'),
                                  (FileNotFoundError('do not emit this path'), 'mount-check-refused')]:
            with patch.object(admission, '_check_guest_disks', side_effect=failure):
                raw = codes.line(nonce, mount_probe.observe()) + b'\n'
            self.assertEqual(codes.parse(raw, nonce), {'reason': expected})
            with self.assertRaises(ValueError):
                codes.parse(raw, 'e'*32)
