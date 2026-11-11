# customer-gateway

Everything outside the host for one customer OpenClaw Gateway, and the host
itself (platform#117). Names follow `customers/README.md` (platform#514). `tofu/customers` calls it once per box:
once per version 1 `customers/<client id>.yaml`, and once per entry under
`boxes` in a version 2 file. `box_id` is null for an account's first box,
which keeps the client ID, so every name takes `coalesce(box_id, client_id)`.
With `login = "arcforge"` there is no staff list: the Access group is one
`organization` claim rule for the client ID (`../gateway-edge`, `account_claim`). It copies the hand-built reference, prod-golden
(18 October 2026, New Customer Gateway page, Test build tab).

| File | Resources |
|---|---|
| `edge.tf` | Shared ../gateway-edge owner; preserves the customer staff/support Access policies, remotely managed UI/widget tunnel, two proxied DNS records and private backup bucket through moved blocks |
| `host.tf` | Shared ../gateway-host module, with moved blocks for existing addresses. No tailnet (platform#986): the tunnel token goes in at first boot and cloudflared starts, so the tunnel is the only way in. Cloud Firewall (drop all inbound, allow outbound); Linode `prod-gw-<box id>-<instance>` (g6-standard-2, ap-southeast, Ubuntu 26.04, Backup Service, the gateway's `customers-deploy` key only, no stored root password, tags `customer`, `env:prod`, `role:gw`, `client:<client id>`, and `box:<box id>` for a `b` box) |
| `../gateway-host/cloud-init.yaml.tftpl` | First boot: user `arcforge` (key only, passwordless sudo), sshd on 2222 with root login off (`ssh.socket` drop-in, `daemon-reload`, socket restart), cloudflared from its package repo after a fingerprint check, the tunnel token (root only) and `cloudflared.service` started. No Tailscale |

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

## Shared edge transition

The edge resources now live in ../gateway-edge. All nine former edge addresses
move into module.edge; the DNS move preserves both hostname keys. All customer
callers and outputs remain unchanged, including the sensitive connector token.
The maintenance caller has its own staff IdP admission and cannot change customer
staff authentication policy. Require an authenticated no-change customer plan
before applying this extraction.
