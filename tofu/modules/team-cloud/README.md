# team-cloud

One team cloud box: a customer box on one Vultr cloud instance, for the
catalogue product `team` (plan Team, Samuel, 23 November 2026).
`tofu/customers` calls it once for each box whose customer file entry has
`build: team-cloud`. Only the order runner writes that field, from the
catalogue.

It is `../team-server` with another host. The inputs, the names, the edge
(`../gateway-edge`) and the outputs are the same, and it uses the first-boot
template of `../team-server` (one copy). Keep `main.tf` and `variables.tf` in
step with `../team-server`.

| Resource | What it is |
|---|---|
| `vultr_firewall_group.gateway` | No rule: Vultr drops all inbound traffic |
| `vultr_instance.gateway` | `prod-gw-<box id>-<instance>`, `vx1-g-2c-8g-120s` (2 vCPU, 8 GB, 120 GB NVMe; the default since 27 November 2026, earlier boxes pin `vx1-m-2c-16g-120s`) in Sydney, Ubuntu 26.04, IPv6 off, Vultr backups off (the box has its own R2 backups), the customer tags |
| `vultr_block_storage.worktrees` | 40 GB NVMe block volume, attached live. The `openclaw-gateway` role makes it the Btrfs mount `/srv/openclaw-worktrees` (layout `block-volume`); state stays on ext4 root, as upstream's Optimal setup asks |

## Size

- 16 GB is the floor: a team server uses about 7.9 GB at idle.
- Start small, grow in place (Samuel, 23 November 2026). Vultr resizes a cloud
  instance up in place (it restarts, the IP stays), never down. The reviewed
  steps are `vx1-g-4c-16g-240s` and `vx1-m-4c-32g-240s`; whether Vultr offers
  the m-to-g step on a live box is not yet seen.
- The block volume grows live; `btrfs filesystem resize max` then grows the
  mount with no restart. New worktrees use it with no setting change.

## Limits

- Neither root nor the block volume is mirrored by us. Vultr runs both on its
  own storage; the role's layout `block-volume` accepts one empty disk only on
  this build.
- The `customers` Vultr service user needs the `firewall` ACL for the firewall
  group (`tofu/vultr-identities`).

[Attended administrator SSH](direct/README.md) is opt-in for one reviewed
generation. Existing servers ignore changes to user data. Use the in-place
installer for those servers.
