#!/usr/bin/env python3
"""Run each clipboard entry point with synthetic values and failed providers."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ClipboardFailures(unittest.TestCase):
    def test_all_consumers_clear_after_validation_and_provider_failure(self):
        cases = [
            ('scripts/gateway/place-copied', ['--copied', 'apply/grafana.env', 'GRAFANA_AUTH'], 'glsa_' + 'a' * 32),
            ('scripts/gateway/rotate-key', ['--copied', '--var', 'STRIPE_API_KEY', 'stripe-key'], 'sk_live_' + 'a' * 32),
            ('scripts/linode/with-parent', ['store', '--copied'], 'a' * 40),
            ('scripts/wazuh/encrypt-tailscale-audit-client', ['--copied'], 'tskey-client-synthetic-' + 'a' * 32),
        ]
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / 'xclip').write_text('#!/bin/sh\nif [ "$1" = -o ]; then cat "$CLIP_FILE"; else cat >"$CLIP_FILE"; fi\n')
            for tool in ('ssh', 'sops'):
                (work / tool).write_text('#!/bin/sh\necho "${0##*/}" >>"$TRACE_FILE"\ncat >/dev/null\nexit 22\n')
            (work / 'curl').write_text('''#!/bin/sh
echo curl >>"$TRACE_FILE"
cat >/dev/null
[ -n "${ENCRYPT_PHASE:-}" ] || exit 22
printf '{"scope":"logs:configuration:read"}\\n'
''')
            for tool in ('xclip', 'curl', 'ssh', 'sops'):
                (work / tool).chmod(0o755)
            clip = work / 'clipboard'
            env = {**os.environ, 'PATH': f'{work}:{os.environ["PATH"]}', 'CLIP_FILE': str(clip), 'TRACE_FILE': str(work / 'trace'),
                   'GATEWAY_SUDO_PASSWORD_CMD': 'false'}
            env.pop('WAYLAND_DISPLAY', None)
            for script, args, value in cases:
                phases = [('validation', 'bad'), ('provider', value)]
                if script in ('scripts/linode/with-parent', 'scripts/wazuh/encrypt-tailscale-audit-client'):
                    phases.append(('encryption', value))
                for phase, contents in phases:
                    env['ENCRYPT_PHASE'] = '1' if phase == 'encryption' else ''
                    with self.subTest(script=script, phase=phase):
                        clip.write_text(contents)
                        (work / 'trace').write_text('')
                        result = subprocess.run(['bash', str(ROOT / script), *args], env=env,
                                                capture_output=True, text=True)
                        self.assertNotEqual(result.returncode, 0)
                        trace = (work / 'trace').read_text().splitlines()
                        if phase == 'encryption':
                            self.assertIn('sops', trace, 'encryption failure boundary was not reached')
                        elif phase == 'provider' and script != 'scripts/gateway/rotate-key':
                            self.assertIn('curl', trace, 'provider failure boundary was not reached')
                        elif phase == 'validation':
                            self.assertFalse(trace, 'invalid value reached an external tool')
                        self.assertFalse(clip.read_text(), 'clipboard must be empty after failure')
                        if contents != 'bad':
                            self.assertFalse(contents in result.stdout + result.stderr, 'value reached output')


if __name__ == '__main__':
    unittest.main()
