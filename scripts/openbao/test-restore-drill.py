#!/usr/bin/env python3
"""Real restore entry point; synthetic SSH/API results, no host or secret access."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("restore-drill.sh")


class RestoreAdmission(unittest.TestCase):
    def run_drill(self, identity, seal="transit", initialized=False, ssh_rc=0, status_rc=2,
                  save_failure=False, revoke_rc=0):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixtures = {
                "id": "#!/bin/sh\necho 0\n",
                "mktemp": '#!/bin/sh\nmkdir "$FIXTURE/work"; echo "$FIXTURE/work"\n',
                "ssh": '#!/bin/sh\nprintf "%s" "$IDENTITY"\nexit "$SSH_RC"\n',
                "tailscale": "#!/bin/sh\necho '{\"MagicDNSSuffix\":\"example.invalid\"}'\n",
                # Stop at the first authenticated call. Admission uses real shell/jq.
                "bao": '''#!/bin/sh
if [ "$1" = status ]; then
  printf '%s' "$STATUS"
  exit "$STATUS_RC"
fi
printf '%s\n' "$*" >>"$FIXTURE/effects"
if [ "$SAVE_FAILURE" = 1 ]; then
  case "$1 $2 $3" in
    'login -method=cert -token-only')
      touch "$FIXTURE/active-token"
      echo synthetic-token-never-print
      exit 0 ;;
    'operator raft snapshot') exit 72 ;;
    'token revoke -self')
      [ "$REVOKE_RC" = 0 ] || exit "$REVOKE_RC"
      rm "$FIXTURE/active-token"
      exit 0 ;;
  esac
fi
exit 71
''',
            }
            for name, content in fixtures.items():
                (root / name).write_text(content)
                (root / name).chmod(0o755)
            result = subprocess.run(["bash", str(SCRIPT), "--live"],
                env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}",
                     "FIXTURE": tmp, "IDENTITY": json.dumps(identity),
                     "SSH_RC": str(ssh_rc), "STATUS_RC": str(status_rc),
                     "SAVE_FAILURE": "1" if save_failure else "0", "REVOKE_RC": str(revoke_rc),
                     "STATUS": json.dumps({"type": seal, "initialized": initialized, "sealed": True})},
                text=True, capture_output=True, timeout=5)
            effects = (root / "effects").read_text() if (root / "effects").exists() else ""
            return result, effects, (root / "active-token").exists()

    def test_failed_snapshot_revokes_its_token_or_reports_cleanup_gap(self):
        for revoke_rc in (0, 73):
            with self.subTest(revoke_rc=revoke_rc):
                result, _, active = self.run_drill(self.identity(), save_failure=True, revoke_rc=revoke_rc)
                self.assertEqual(result.returncode, 72, result.stderr)
                self.assertEqual(active, revoke_rc != 0, "a failed snapshot must not leave an unreported token")
                if revoke_rc:
                    self.assertIn("token cleanup failed", result.stderr)
                self.assertNotIn("synthetic-token-never-print", result.stdout + result.stderr)

    def identity(self):
        return {"Self": {"HostName": "prod-forge-openbao-drill",
                         "DNSName": "prod-forge-openbao-drill.example.invalid.",
                         "Tags": ["tag:openbao-drill"]}}

    def test_unsafe_drill_refuses_before_source_login_or_snapshot(self):
        for patch in ({"Tags": ["tag:openbao"]},
                      {"Tags": ["tag:openbao-drill", "tag:openbao"]},
                      {"HostName": "prod-forge-openbao"},
                      {"DNSName": "prod-forge-openbao.example.invalid."}):
            with self.subTest(patch=patch):
                identity = self.identity()
                identity["Self"].update(patch)
                result, effects, _ = self.run_drill(identity)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(effects, "", "refusal must precede source authentication")
                self.assertIn("drill identity", result.stderr)

    def test_failed_transport_or_missing_identity_refuses_source_access(self):
        for identity, ssh_rc, status_rc in (({}, 0, 2), (self.identity(), 255, 2),
                                            (self.identity(), 0, 1)):
            with self.subTest(identity=identity, ssh_rc=ssh_rc, status_rc=status_rc):
                result, effects, _ = self.run_drill(identity, ssh_rc=ssh_rc, status_rc=status_rc)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(effects, "")

    def test_only_fresh_transit_target_can_reach_source_login(self):
        for seal, initialized in (("shamir", False), ("static", False), ("transit", True)):
            with self.subTest(seal=seal, initialized=initialized):
                result, effects, _ = self.run_drill(self.identity(), seal, initialized)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(effects, "", "refusal must precede source authentication")
                self.assertIn("fresh transit", result.stderr)
        result, effects, _ = self.run_drill(self.identity())
        self.assertEqual(result.returncode, 71, result.stderr)
        self.assertIn("login -method=cert", effects)


if __name__ == "__main__":
    unittest.main()
