#!/usr/bin/env python3
"""Bad boxes that the box gate must stop (platform#254).

    python3 -I scripts/policy/test-box-policy.py

Each test writes a small fake repo with one safe Linode box and one safe
Vultr box, breaks one thing, and checks that box-policy.py names the right
rule. The last test runs the gate on this repo, which must pass.
"""
import datetime
import importlib.util
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("box_policy", HERE / "box-policy.py")
box_policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(box_policy)

TODAY = datetime.date(2026, 10, 27)

CLOUD_INIT = """#cloud-config
write_files:
  - path: /etc/ssh/sshd_config.d/10-arcforge.conf
    content: |
      PasswordAuthentication no
      PermitRootLogin prohibit-password
  - path: /etc/nftables.conf
    content: |
      table inet filter {
        chain input {
          type filter hook input priority 0; policy drop;
          ct state established,related accept
          iif "lo" accept
          iifname "tailscale0" tcp dport 22 accept
          udp dport 41641 accept comment "Tailscale direct connections"
        }
      }
"""

LINODE = """
variable "image" {
  type    = string
  default = "linode/ubuntu26.04"
}

resource "linode_firewall" "box" {
  label           = "box-fw"
  inbound_policy  = "DROP"
  outbound_policy = "ACCEPT"
}

resource "linode_instance" "box" {
  label       = "box"
  image       = var.image
  firewall_id = linode_firewall.box.id # attached at create time

  metadata {
    user_data = base64encode(templatefile("${path.module}/cloud-init.yaml.tftpl", {}))
  }
}
"""

VULTR = """
variable "os_id" {
  type    = number
  default = 2760
}

# No rule: Vultr drops all inbound traffic that no rule accepts.
resource "vultr_firewall_group" "box" {
  description = "box: no inbound"
}

resource "vultr_instance" "box" {
  label             = "box"
  os_id             = var.os_id
  firewall_group_id = vultr_firewall_group.box.id
  user_data         = templatefile("${path.module}/cloud-init.yaml.tftpl", {})
}
"""

SOPS = """passphrase: ENC[AES256_GCM,data:abc=,iv:def=,tag:ghi=,type:str]
sops:
    age: []
"""


class BoxGate(unittest.TestCase):
    def repo(self, linode=LINODE, vultr=VULTR, cloud_init=CLOUD_INIT, files=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for stack, code in (("tofu/linode-box", linode), ("tofu/vultr-box", vultr)):
            (root / stack).mkdir(parents=True)
            (root / stack / "main.tf").write_text(code)
            (root / stack / "cloud-init.yaml.tftpl").write_text(cloud_init)
        (root / "secrets" / "tofu-state").mkdir(parents=True)
        (root / "secrets" / "tofu-state" / "box.sops.yaml").write_text(SOPS)
        for name, text in (files or {}).items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        return root

    def rules(self, root):
        lines, _ = box_policy.run(root, TODAY)
        return {line.split()[0] for line in lines}, lines

    def assertStops(self, rule, **kwargs):
        found, lines = self.rules(self.repo(**kwargs))
        self.assertIn(rule, found, f"the gate let it through: {lines}")

    def test_safe_boxes_pass(self):
        self.assertEqual(self.rules(self.repo()), (set(), []))

    # Firewall default-deny
    def test_open_linode_firewall(self):
        self.assertStops("BOX-FW-2", linode=LINODE.replace('inbound_policy  = "DROP"', 'inbound_policy  = "ACCEPT"'))

    def test_linode_box_without_firewall(self):
        self.assertStops("BOX-FW-1", linode=LINODE.replace("firewall_id = linode_firewall.box.id", ""))

    def test_linode_box_on_a_firewall_from_elsewhere(self):
        self.assertStops("BOX-FW-1", linode=LINODE.replace("linode_firewall.box.id", "var.shared_firewall_id"))

    def test_linode_inbound_rule(self):
        rule = """
  inbound {
    label    = "ssh"
    action   = "ACCEPT"
    protocol = "TCP"
    ports    = "22"
    ipv4     = ["0.0.0.0/0"]
  }
}

resource "linode_instance" "box" {"""
        self.assertStops("BOX-FW-3", linode=LINODE.replace('}\n\nresource "linode_instance" "box" {', rule, 1))

    def test_vultr_box_without_firewall_group(self):
        self.assertStops("BOX-FW-4", vultr=VULTR.replace("firewall_group_id = vultr_firewall_group.box.id", ""))

    def test_vultr_firewall_rule(self):
        rule = """
resource "vultr_firewall_rule" "ssh" {
  firewall_group_id = vultr_firewall_group.box.id
  protocol          = "tcp"
  ip_type           = "v4"
  subnet            = "0.0.0.0"
  subnet_size       = 0
  port              = "22"
}
"""
        self.assertStops("BOX-FW-5", vultr=VULTR + rule)

    # Ubuntu version
    def test_old_ubuntu_on_linode(self):
        self.assertStops("BOX-OS-1", linode=LINODE.replace("ubuntu26.04", "ubuntu22.04"))

    def test_old_ubuntu_on_vultr(self):
        self.assertStops("BOX-OS-1", vultr=VULTR.replace("2760", "2284"))

    def test_module_passes_old_ubuntu(self):
        call = '\nmodule "gw" {\n  source = "./x"\n  image  = "linode/ubuntu24.04"\n}\n'
        self.assertStops("BOX-OS-1", linode=LINODE + call)

    # No public SSH, no passwords
    def test_ssh_passwords_on(self):
        self.assertStops("BOX-SSH-1", cloud_init=CLOUD_INIT.replace("PasswordAuthentication no", "PasswordAuthentication yes"))

    def test_root_password_login(self):
        self.assertStops("BOX-SSH-1", cloud_init=CLOUD_INIT.replace("PermitRootLogin prohibit-password", "PermitRootLogin yes"))

    def test_password_rule_only_in_a_comment(self):
        self.assertStops("BOX-SSH-1", cloud_init=CLOUD_INIT.replace("      PasswordAuthentication no", "      # PasswordAuthentication no"))

    def test_public_ssh_in_host_firewall(self):
        self.assertStops("BOX-SSH-2", cloud_init=CLOUD_INIT.replace('iifname "tailscale0" tcp dport 22 accept', "tcp dport 22 accept"))

    def test_host_firewall_accepts_by_default(self):
        self.assertStops("BOX-SSH-2", cloud_init=CLOUD_INIT.replace("policy drop;", "policy accept;"))

    # Fail closed on a new provider
    def test_unknown_server_type(self):
        new = 'resource "hcloud_server" "box" {\n  name = "box"\n}\n'
        self.assertStops("BOX-NEW-1", linode=LINODE + new)

    # No secrets in plain text
    def test_plain_secret_file(self):
        self.assertStops("BOX-SEC-1", files={"secrets/tofu-state/leak.sops.yaml": "passphrase: hunter2-hunter2\n"})

    def test_age_private_key_in_repo(self):
        key = "AGE-SECRET-KEY-1" + "Q" * 58
        self.assertStops("BOX-SEC-1", files={"notes/key.txt": key + "\n"})

    # Exceptions
    def test_exception_lets_one_rule_through(self):
        table = "## Exceptions\n\n| Rule | Where | Why | Fix | Ends | Record |\n|---|---|---|---|---|---|\n| `BOX-OS-1` | `tofu/vultr-box` | vendor | upgrade | 2027-01-01 | #1 |\n"
        found, lines = self.rules(self.repo(vultr=VULTR.replace("2760", "2284"), files={"docs/box-exceptions.md": table}))
        self.assertEqual(lines, [])

    def test_expired_exception(self):
        table = "## Exceptions\n\n| Rule | Where | Why | Fix | Ends | Record |\n|---|---|---|---|---|---|\n| `BOX-OS-1` | `tofu/vultr-box` | vendor | upgrade | 2026-10-01 | #1 |\n"
        self.assertStops("BOX-EXC-1", vultr=VULTR.replace("2760", "2284"), files={"docs/box-exceptions.md": table})

    def test_unused_exception(self):
        table = "## Exceptions\n\n| Rule | Where | Why | Fix | Ends | Record |\n|---|---|---|---|---|---|\n| `BOX-FW-2` | `tofu/vultr-box` | none | none | 2027-01-01 | #1 |\n"
        self.assertStops("BOX-EXC-1", files={"docs/box-exceptions.md": table})

    # This repo
    def test_this_repo_passes(self):
        lines, count = box_policy.run(HERE.parents[1], datetime.date.today())
        self.assertGreater(count, 5)
        self.assertEqual(lines, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
