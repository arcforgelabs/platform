# Handover: gateway firewall and Cloudflare token cleanup

Status on 29 Oct 2026. Work from 24 to 25 Oct 2026, and a read-only check on 29 Oct after the 26 Oct rebuild. This file holds no secret value.

## Scope

- Firewall layers of `prod-forge-gateway`: [#10](https://github.com/arcforgelabs/security/issues/10).
- Cloudflare token cleanup after the 24 Oct leak: [incident record](../incidents/2026-10-24-pwned-by-ark-cf-token.md), section "Cleanup, 25 Oct 2026".

## Done

| Item | Proof |
|---|---|
| Public SSH (2222/tcp) on the gateway is closed on IPv4 and IPv6. UFW allows 2222 on `tailscale0` only. | Applied 25 Oct 14:11 UTC. UFW backup `/root/ufw-backup-20261025-141116`. Tested closed from outside; tailnet SSH works. Record: [infrastructure#438](https://github.com/arcforgelabs/infrastructure/pull/438). |
| Other public ports checked. Only 80/443 tcp, 443 udp, 51820 udp and 41641 udp answer. LiteLLM 4000 is not published. The old `100.64.0.11:22` listener is gone. | `servers/prod-forge-gateway/docs/firewall-layers.md` in infrastructure#438. |
| Workstation SSH alias `prod-forge-gateway` points at the MagicDNS name. | Backup `~/.ssh/config.bak-20261026` on workstation-01. |
| Read-only check after the 26 Oct rebuild. New public IPv4 194.195.127.214, no public IPv6, tailnet 100.86.4.100. Linode Cloud Firewall `prod-forge-gateway-fw` has no rules, default inbound Drop: every public port is closed, 2222 included. This is the design in platform `tofu/prod-forge-gateway`. `PasswordAuthentication no`; `PermitRootLogin no` is read first. `samuel` password locked, not in `sudo`. Lish mode is keys only. | [#10 comment](https://github.com/arcforgelabs/security/issues/10#issuecomment-6486056417), [firewall comment](https://github.com/arcforgelabs/security/issues/10#issuecomment-6486066831) |
| Cloudflare user tokens: all deleted except the agent token and the arcforge.au Tunnel token. Account tokens: all deleted except `arc-forge-master`. | Incident record, cleanup section. Samuel's decision: rebuild tokens from scratch with OpenTofu. |

## Open

The rebuilt gateway comes from arcforgelabs/platform `tofu/prod-forge-gateway`. By design it drops all public inbound traffic, has no website (Caddy), no customer WireGuard edge, and no Docker. OpenTofu sets no `root_pass`, but Linode may make a random one and keep it in state (unconfirmed, [platform#450](https://github.com/arcforgelabs/platform/issues/450)). Do not add public firewall rules.

| # | Item | Needs | Where |
|---|---|---|---|
| 1 | The old Horizon, Embark and Arc Haven hosts still use the retired WireGuard path, which the new gateway does not serve. Their access and gateway metrics are down until the platform build replaces them. | Platform upgrade owner | [platform#446](https://github.com/arcforgelabs/platform/issues/446) |
| 2 | Remove the old public IPv4 of destroyed Linode 95292482 from every allowlist, DNS record and config. Linode gave it to another server. | A PR per repo; check live Cloudflare token IP conditions | [platform#445](https://github.com/arcforgelabs/platform/issues/445) |
| 3 | infrastructure records still describe the old gateway (`docs/install/forge-gateway-rebuild.md` steps 7 and 8, `firewall-layers.md`, `docs/network.md`). Point them at the platform stack. | A PR in infrastructure | infrastructure |
| 4 | Read `nft list ruleset` and `sshd -T` on the host to confirm the code matches. | Root, through the identity in `/etc/sudoers.d/platform-operators` | [platform#447](https://github.com/arcforgelabs/platform/issues/447); tick #10 |
| 5 | Keep one console login that works, or record that Reset Root Password and rescue mode (both reboot) are the accepted way back if the tailnet fails. | Samuel | [platform#447](https://github.com/arcforgelabs/platform/issues/447) |
| 6 | Seven Linode Cloud Firewalls are attached to nothing: `arc-forge-crabbox-fw`, `operator-agent-fw`, `prod-forge-postgres-fw`, `prod-golden-fw`, `prod-security-fw`, `staging-embark-fw`, `staging-horizon-fw`. Bring them into OpenTofu or delete them. | Samuel's go per firewall | [platform#448](https://github.com/arcforgelabs/platform/issues/448) |
| 7 | Replace `arc-forge-master` with scoped tokens. | Samuel | [#13](https://github.com/arcforgelabs/security/issues/13) |
| 8 | New scoped tokens for each OpenClaw Gateway's R2 backup. They broke when the old tokens were deleted (accepted). | Samuel | Incident record, cleanup section |

## Where to start

1. Read #10 (with the 29 Oct comments), the incident record and `servers/prod-forge-gateway/docs/firewall-layers.md` in infrastructure. That page describes the host before the 26 Oct rebuild.
2. `samuel` cannot use sudo on the rebuilt host. Root-only reads need the identity in `platform-operators`. Agents do not log in as root.
3. `sudo` drops `SSH_CONNECTION`. A script that checks it must get it passed through: `sudo SSH_CONNECTION="$SSH_CONNECTION" bash <script>`.

## Do not

- Do not add public firewall rules to the gateway. The way back, if the tailnet fails, is in Open item 5.
- Do not assume an old Cloudflare token exists. Check the dashboard first.
