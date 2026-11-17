# team-server

One team server: a customer box on one bare metal host.
`tofu/customers` calls it once for each box whose customer file entry has
`build: team-server`. Only the order runner writes that field, from the
catalogue product `team-server`.

It is `../customer-gateway` with another host. The inputs, the names, the
edge (`../gateway-edge`: tunnel, Access, DNS, backup bucket) and the outputs
are the same, so every tool that reads `tofu/customers` outputs sees one map
of boxes. Keep `main.tf` and `variables.tf` in step with `../customer-gateway`.
It is its own module because a host address in `../customer-gateway` must not
move: `platform-tofu destroy-target` and the order runner name it.

| File | Resources |
|---|---|
| `main.tf` | The edge, and `vultr_bare_metal_server.gateway`: `prod-gw-<box id>-<instance>`, `vbm-6c-32gb-amd` in Sydney (one fixed size), Ubuntu 24.04 (Vultr refuses 26.04 on this plan), two NVMe disks mirrored (`mdisk_mode = "raid1"`), IPv6 off, the customer tags |
| `cloud-init.yaml.tftpl` | First boot: user `arcforge` (the gateway's `customers-deploy` key only), sshd on 2222 with root login off, a host firewall that drops all inbound traffic, the metadata guard, cloudflared from its package repo after a fingerprint check, the tunnel token (root only) and `cloudflared.service` started. No tailnet |

## Limits

- Vultr has no firewall group for bare metal. The host firewall is the only
  inbound guard, and the public address is open from first power-on until
  first boot loads it (seconds; only stock sshd with key-only sign-in is up).
- The disk layout of a `raid1` Vultr install is not documented by Vultr and
  is not proven here. The role's layout step (`openclaw-gateway`
  `tasks/team-layout.yml`) reads the disks: when mirrored root uses both
  whole disks, it makes the approved 400 GiB worktree image on root; any
  other layout is refused with no change.
- `tofu/customers` has no Vultr key placed. The first team server order needs
  that placement and its Deploy record.
- The tests use fake providers. Only a live plan proves that Vultr accepts
  the values.
