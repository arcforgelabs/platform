# prod-rustdesk-relay

Samuel's RustDesk ID server and relay, alone on its own Linode (one job per
box, Samuel 25 Oct 2026; platform#155). It replaces the relay on
`prod-monitoring` before that box is destroyed. New keys: Samuel pairs his
devices again once.

| Resource | What it is |
|---|---|
| `linode_instance.relay` | Nanode 1 GB (`g6-nanode-1`, about US$5 a month) in Sydney, Ubuntu 24.04, operator key only, no Linode backups |
| `linode_firewall.relay` | Inbound: TCP 21115-21117 and UDP 21116 from anywhere, everything else dropped. Outbound: open. Attached at create time |
| `tailscale_tailnet_key.join` | Single use, pre-approved, one hour, `tag:rustdesk-relay` |
| `cloudflare_dns_record.relay_v4`, `relay_v6` | `rustdesk.arcforge.au` A and AAAA, DNS only (not proxied) |

## Why a public box

The relay is the remote desktop path when Tailscale or SSH is broken, so
clients reach it over the internet. Cloudflare cannot carry it: RustDesk needs
raw TCP and UDP 21116, which Workers and Tunnel do not give to normal
clients, and Spectrum costs far more than the box.

## First boot

cloud-init (`cloud-init.yaml.tftpl`) does everything; no Ansible role:

1. The `arcforge` admin user and sshd on 2222, root login and passwords off.
2. Tailscale, after a check of its apt key fingerprint, joined as
   `tag:rustdesk-relay` without Tailscale SSH (Tailworm, security#11).
3. `rustdesk-server-hbbs` and `rustdesk-server-hbbr` from the GitHub release
   `.deb` files, checked against the sha256 values in `var.rustdesk_server`.
   On a mismatch nothing is installed.
4. Drop-ins run both as the `rustdesk` system user with `-k _`, so a client
   without the server key is refused. hbbs makes its key pair in
   `/var/lib/rustdesk-server/` on first start.

To change the version, read both `.deb` hashes from the release and change
`var.rustdesk_server`. A running host ignores it (`ignore_changes =
[metadata]`); rebuild the host or upgrade it by hand with the same check.

## Class: `main`

The state holds the tailnet join key, so the stack is planned only on a push
to main (`platform_plan_stacks` in the gateway-runner role).

## Bring it live

Agents do every step on the forge server; each live step gets a deploy record.

1. Merge this stack, then apply `tofu/bootstrap` from a root shell: it makes
   the bucket `arcforge-platform-tfstate-prod-rustdesk-relay`.
2. `platform-tofu new-state-key tofu/prod-rustdesk-relay`.
3. Write `plan/prod-rustdesk-relay.env` and `apply/prod-rustdesk-relay.env`:
   R2 keys for this bucket only (`mint-token`), a Linode token, a Tailscale
   OAuth client allowed to make `tag:rustdesk-relay` keys, a Cloudflare token
   with DNS edit on `arcforge.au` (apply) or DNS read (plan), and
   `TF_VAR_operator_ssh_public_key`.
4. Run the gateway-runner role, then add `tofu/prod-rustdesk-relay` to
   `PLAN_STACKS_MAIN` and `APPLY_STACKS` in `.github/workflows/plan.yml` and
   to `platform_apply_stacks`. That merge applies the stack.
5. Read the public key over SSH (`/var/lib/rustdesk-server/id_ed25519.pub`)
   and give it to Samuel. Not secret. He sets ID server and relay server to
   `rustdesk.arcforge.au` and the key on each device.
6. Test: one session from a device off the tailnet.
