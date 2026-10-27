# Tags on the operator workstations listed in devices.yaml (platform#173).
# Each tag decides what the device can reach and who can reach it; the
# grants are in policy.hujson. A device that is not joined yet is skipped.
locals {
  devices_file = yamldecode(file("${path.module}/devices.yaml"))
  tagged_devices = {
    for name, d in local.devices_file.devices : name => d
    if local.devices_file.manage_tags && d.joined
  }
}

data "tailscale_device" "workstation" {
  for_each = local.tagged_devices
  hostname = each.key
}

resource "tailscale_device_tags" "workstation" {
  for_each  = local.tagged_devices
  device_id = data.tailscale_device.workstation[each.key].node_id
  tags      = toset(each.value.tags)
  # The policy goes first: the apply client may add or remove only the tags
  # that its tag:tailscale-apply owns, and a new owner must be live before
  # the retag (Deploy #299). So a tag leaves tagOwners only in a later pull
  # request, after no device holds it.
  depends_on = [tailscale_acl.policy]
}
