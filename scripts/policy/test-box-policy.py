#!/usr/bin/env python3
"""Bad boxes that the box gate must stop.

    python3 -I scripts/policy/test-box-policy.py

Each test writes a small fake repo with one safe Linode box, one safe
Vultr box and one safe Google Cloud box, breaks one thing, and checks that box-policy.py names the right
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

GOOGLE = """
variable "image" {
  type    = string
  default = "ubuntu-os-cloud/ubuntu-2604-lts-amd64"
}

# No firewall rule: Google's implied rules deny all ingress.
resource "google_compute_network" "box" {
  name                    = "box"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "box" {
  name          = "box"
  network       = google_compute_network.box.id
  ip_cidr_range = "10.80.0.0/28"
}

resource "google_compute_instance" "box" {
  name = "box"

  boot_disk {
    initialize_params {
      image = var.image
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.box.id
    access_config {}
  }

  metadata = {
    user-data = templatefile("${path.module}/cloud-init.yaml.tftpl", {})
  }
}
"""

SOPS = """passphrase: ENC[AES256_GCM,data:abc=,iv:def=,tag:ghi=,type:str]
sops:
    age: []
"""


class BoxGate(unittest.TestCase):
    def repo(self, linode=LINODE, vultr=VULTR, google=GOOGLE, cloud_init=CLOUD_INIT, files=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for stack, code in (("tofu/linode-box", linode), ("tofu/vultr-box", vultr), ("tofu/google-box", google)):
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

    def test_linode_for_each_box_on_its_own_firewall_passes(self):
        self.assertEqual(self.rules(self.repo(linode=LINODE.replace("linode_firewall.box.id", "linode_firewall.box[each.key].id"))), (set(), []))

    def test_linode_for_each_box_on_another_key_firewall(self):
        self.assertStops("BOX-FW-1", linode=LINODE.replace("linode_firewall.box.id", 'linode_firewall.box["other"].id'))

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

    def test_vultr_counted_box_with_its_own_counted_group_passes(self):
        counted = VULTR.replace("firewall_group_id = vultr_firewall_group.box.id", "firewall_group_id = vultr_firewall_group.box[0].id")
        self.assertEqual(self.rules(self.repo(vultr=counted)), (set(), []))

    def test_vultr_box_with_another_stacks_counted_group(self):
        self.assertStops("BOX-FW-4", vultr=VULTR.replace("firewall_group_id = vultr_firewall_group.box.id", "firewall_group_id = vultr_firewall_group.other[0].id"))

    def test_vultr_bare_metal_with_host_firewall_passes(self):
        metal = VULTR.replace('resource "vultr_instance" "box"', 'resource "vultr_bare_metal_server" "box"').replace("  firewall_group_id = vultr_firewall_group.box.id\n", "")
        self.assertEqual(self.rules(self.repo(vultr=metal)), (set(), []))

    def test_vultr_bare_metal_without_host_firewall(self):
        metal = VULTR.replace('resource "vultr_instance" "box"', 'resource "vultr_bare_metal_server" "box"').replace("  firewall_group_id = vultr_firewall_group.box.id\n", "")
        no_fw = CLOUD_INIT.split("  - path: /etc/nftables.conf")[0]
        self.assertStops("BOX-FW-8", vultr=metal, cloud_init=no_fw)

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

    def test_only_exact_non_routable_icmp_activation_rule(self):
        rule = """
resource "vultr_firewall_rule" "reef_move" {
  count             = length(local.reef_move)
  firewall_group_id = vultr_firewall_group.reef_move[0].id
  protocol          = "icmp"
  ip_type           = "v4"
  subnet            = "192.0.2.1"
  subnet_size       = 32
}
"""
        stage = rule.replace("reef_move", "staff_stage")
        stage_path = "tofu/customers/staff-stage.tf"
        self.assertEqual(self.rules(self.repo(files={stage_path: stage})), (set(), []))
        for changed in (stage.replace("icmp", "tcp"), stage.replace("32", "0"),
                        stage.replace("local.staff_stage", "local.reef_move")):
            self.assertStops("BOX-FW-5", files={stage_path: changed})
        path = "tofu/customers/reef-move.tf"
        self.assertEqual(self.rules(self.repo(files={path: rule})), (set(), []))
        self.assertStops("BOX-FW-5", vultr=VULTR + rule)
        for changed in (rule.replace("icmp", "tcp"), rule.replace("32", "0"),
                        rule.replace("192.0.2.1", "8.8.8.8"),
                        rule.replace("32", '32\n  source = "cloudflare"'),
                        rule + rule.replace("reef_move", "another")):
            self.assertStops("BOX-FW-5", files={path: changed})

    # Ubuntu version
    def test_google_box_on_the_default_network(self):
        self.assertStops("BOX-FW-6", google=GOOGLE.replace("subnetwork = google_compute_subnetwork.box.id", 'network = "default"'))

    def test_google_box_on_a_subnetwork_from_elsewhere(self):
        self.assertStops("BOX-FW-6", google=GOOGLE.replace("google_compute_subnetwork.box.id", "var.shared_subnetwork"))

    def test_google_firewall_allows_ingress(self):
        rule = """
resource "google_compute_firewall" "ssh" {
  network       = google_compute_network.box.id
  source_ranges = ["0.0.0.0/0"]
  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}
"""
        self.assertStops("BOX-FW-7", google=GOOGLE + rule)

    def test_google_egress_rule_passes(self):
        rule = 'resource "google_compute_firewall" "out" {\n  direction = "EGRESS"\n  allow {\n    protocol = "tcp"\n  }\n}\n'
        self.assertEqual(self.rules(self.repo(google=GOOGLE + rule)), (set(), []))

    def test_old_ubuntu_on_google(self):
        self.assertStops("BOX-OS-1", google=GOOGLE.replace("ubuntu-2604-lts", "ubuntu-2404-lts"))

    def test_google_box_without_template(self):
        self.assertStops("BOX-SSH-1", google=GOOGLE.replace('templatefile("${path.module}/cloud-init.yaml.tftpl", {})', '"#cloud-config"'))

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

    def test_sops_json_passes_and_plain_json_stops(self):
        # SOPS JSON (the OpenBao recovery kit, #434) has "sops": {...}, not a
        # YAML "sops:" line; it is just as encrypted.
        kit = '{\n\t"root_token": "ENC[AES256_GCM,data:xyz,iv:a,tag:b,type:str]",\n\t"sops": {\n\t\t"age": []\n\t}\n}\n'
        self.assertEqual(self.rules(self.repo(files={"secrets/recovery/kit.sops.json": kit})), (set(), []))
        self.assertStops("BOX-SEC-1", files={"secrets/recovery/leak.sops.json": '{"root_token": "s.plain", "sops": {}}\n'})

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
