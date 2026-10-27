# customer-gateway

Everything outside the host for one customer OpenClaw Gateway, and the host
itself (platform#117). `tofu/customers` calls it once per
`customers/<name>.yaml`. It copies the hand-built reference, prod-golden
(18 October 2026, New Customer Gateway page, Test build tab).

| File | Resources |
|---|---|
| `access.tf` | Group `<name> staff`; reusable Allow policies `<name> staff` (24 h) and `<name> Arc Forge support` (8 h, the shared group); self-hosted app `<name>.arcforge.space` with one login method, instant authentication, launcher hidden, HttpOnly cookies |
| `tunnel.tf` | Remotely managed tunnel `<name>-openclaw`; ingress `<name>.arcforge.space` to `http://localhost:18789` with `originRequest.access` required (team, app audience tag), `<name>-widgets.arcforge.space` to `http://localhost:18790` with no Access, catch-all 404; the tunnel token (data source) |
| `dns.tf` | Two proxied CNAMEs to `<tunnel-id>.cfargotunnel.com`, made after the ingress rules, which are made after the app |
| `r2.tf` | Private bucket `<name>-openclaw-backups`, location hint Oceania, `prevent_destroy`; an account token for that bucket only |
| `host.tf` | Single-use, pre-approved `tag:customer` tailnet key; Cloud Firewall (drop all inbound, allow outbound); Linode `prod-<name>` (g6-standard-2, ap-southeast, Ubuntu 26.04, Backup Service, operator key only, no stored root password, tag `customer`) |
| `cloud-init.yaml.tftpl` | First boot: user `arcforge` (key only, passwordless sudo), sshd on 2222 with root login off (`ssh.socket` drop-in, `daemon-reload`, socket restart), Tailscale and cloudflared from their package repos after a fingerprint check, `tailscale up` with the key |

## Outputs

Ids and host names only, plus one `host_secrets` output marked `sensitive`:
the tunnel token and the R2 S3 key pair (token id, SHA-256 of the token
value). OpenTofu never prints a sensitive output. Nothing reads it yet: the
runner step that moves it into the host's secrets file is open in
platform#117.

## Not here

The backup passphrase and the Gateway password are made on the host by the
Ansible role and never enter the state. The OpenAI key and the model sign-in
stay manual.
