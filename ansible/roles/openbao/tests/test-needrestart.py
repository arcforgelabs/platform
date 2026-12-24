#!/usr/bin/env python3
"""needrestart settings: the file parses as needrestart evals it, and matches only the guarded units."""
from pathlib import Path
import subprocess
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[4]
CONF = "files/needrestart-arcforge.conf"
# Prints each unit that an override_rc entry turns off.
PERL = r"""
my %nrconf = (override_rc => {});
my $file = shift @ARGV;
eval do { local (@ARGV, $/) = $file; <> };
die $@ if $@;
for my $unit (@ARGV) {
    print "$unit\n" if grep { $unit =~ /$_/ && !$nrconf{override_rc}{$_} } keys %{$nrconf{override_rc}};
}
"""
OTHERS = ["ssh.service", "cron.service", "tailscaled.service", "openbao-snapshot.service",
          "keycloak-backup.service", "staff-keycloak-cert.service"]
GUARDED = {
    "openbao": ["openbao.service"],
    # A systemd instance unit, split so leak-guard does not read it as an email address.
    "staff-keycloak": ["keycloak.service", "postgresql.service", "postgresql@" + "18-main.service"],
}


class NeedrestartSettings(unittest.TestCase):
    def test_only_guarded_units_are_left_running(self):
        for role, guarded in GUARDED.items():
            with self.subTest(role=role):
                conf = ROOT / "ansible/roles" / role / CONF
                out = subprocess.run(["perl", "-we", PERL, str(conf), *guarded, *OTHERS],
                                     check=True, capture_output=True, text=True)
                self.assertEqual(out.stderr, "")
                self.assertEqual(out.stdout.split(), guarded)

    def test_first_boot_writes_the_same_file(self):
        cloud = (ROOT / "tofu/staff-keycloak-host/cloud-init.yaml.tftpl").read_text()
        block = textwrap.indent((ROOT / "ansible/roles/staff-keycloak" / CONF).read_text(), "      ")
        self.assertIn("  - path: /etc/needrestart/conf.d/50-arcforge.conf\n"
                      '    permissions: "0644"\n    content: |\n' + block, cloud)


if __name__ == "__main__":
    unittest.main()
