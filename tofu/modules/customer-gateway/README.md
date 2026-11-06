# customer-gateway

Everything outside the host for one customer OpenClaw Gateway, and the host
itself (platform#117). Names follow `customers/README.md` (platform#514). `tofu/customers` calls it once per
`customers/<client id>.yaml`. It copies the hand-built reference, prod-golden
(18 October 2026, New Customer Gateway page, Test build tab).

| File | Resources |
|---|---|
| `access.tf` | Group `<client id> staff`; reusable Allow policies `<client id> staff` (24 h) and `<client id> Arc Forge support` (8 h, the shared group); self-hosted app `<client id>.arcforge.space` with one login method, instant authentication, launcher hidden, HttpOnly cookies |
| `tunnel.tf` | Remotely managed tunnel `<client id>-gw`; ingress `<client id>.arcforge.space` to `http://localhost:18789` with `originRequest.access` required (team, app audience tag), `<client id>-widgets.arcforge.space` to `http://localhost:18790` with no Access, catch-all 404; the tunnel token (data source) |
| `dns.tf` | Two proxied CNAMEs to `<tunnel-id>.cfargotunnel.com`, made after the ingress rules, which are made after the app |
| `r2.tf` | Private bucket `<client id>-gw-backups`, location hint Oceania, `prevent_destroy`. No key: `mint-token` makes it on the gateway (tofu/customers README, Backup key) |
| `host.tf` | Shared ../gateway-host module, with moved blocks for existing addresses. Single-use, pre-approved `tag:customer` tailnet key; Cloud Firewall (drop all inbound, allow outbound); Linode `prod-gw-<client id>-<instance>` (g6-standard-2, ap-southeast, Ubuntu 26.04, Backup Service, the gateway's `customers-deploy` key only, no stored root password, tags `customer`, `env:prod`, `role:gw`, `client:<client id>`) |
| `../gateway-host/cloud-init.yaml.tftpl` | First boot: user `arcforge` (key only, passwordless sudo), sshd on 2222 with root login off (`ssh.socket` drop-in, `daemon-reload`, socket restart), Tailscale and cloudflared from their package repos after a fingerprint check, `tailscale up` with the key |

## Outputs

Ids and host names only, plus one `host_secrets` output marked `sensitive`:
the tunnel token. OpenTofu never prints a sensitive output. Nothing reads it yet: the
runner step that moves it into the host's secrets file is open in
platform#117.

## Not here

The backup passphrase and the Gateway password are made on the host by the
Ansible role and never enter the state. The OpenAI key and the model sign-in
stay manual.

## Shared host transition

The host resources now live in ../gateway-host.
The moved blocks preserve existing state addresses, including spent join keys.
Customer names, settings and first-boot behavior remain unchanged.
Review a no-change authenticated plan before any customer apply.
