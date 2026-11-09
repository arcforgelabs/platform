# customers

One file per customer OpenClaw Gateway, `<client id>.yaml`. A pull request
that adds a file is the whole request for a new Gateway (platform#117):
`tofu/customers` builds the Cloudflare, R2, Tailscale and Linode side, and
`ansible/playbooks/openclaw-gateway.yml` sets up the host.

## Names (platform#514)

The file name is the client ID: `c` and five Crockford base 32 characters
(0-9 and a-z without i, l, o and u), random, for example `c7k2mq`. It says
nothing about the client. Make one with `scripts/customers/client-id new`, never by
hand, and never change it. Every name takes the ID, and only this file
holds the client's real names (`display_name` and `legal_name`):

| Thing | Name |
|---|---|
| Linode, OS host name, tailnet name | `prod-gw-<client id>-<instance>`, for example `prod-gw-c7k2mq-01` |
| Firewall | `prod-gw-<client id>-<instance>-fw` |
| Addresses | `<client id>.arcforge.space`, `<client id>-widgets.arcforge.space` |
| Access | group and policy `<client id> staff`, app `<client id> OpenClaw` |
| Tunnel | `<client id>-gw` |
| Backup bucket | `<client id>-gw-backups` |
| Linode tags | `customer`, `env:prod`, `role:gw`, `client:<client id>` |

`gw` is the role code for an OpenClaw Gateway, the only client role today.
The instance starts at `01`. A replacement is built as the next instance
beside the old one. Existing customers retain their state under the
[state-preservation contract](../docs/operations/customer-state-preservation.md).
The restore test is one gate, not approval to delete the old host:
`sudo -n platform-customer-gateway restore-test <client id> main`.
Retirement needs separate authority for each named resource.

Find a client from an ID, or an ID from a name, with
`scripts/customers/client-id whois <client id or part of a name>`. It searches
`display_name` and `legal_name`, not `agent_name`: name a client by its business name. In chat, write the
ID; add the display name only in private threads.

```yaml
# customers/c7k2mq.yaml
id: c7k2mq                     # the same as the file name
display_name: Acme Pty Ltd     # the name we use in chat; only here
legal_name: Acme Holdings Group Pty Ltd  # optional: the registered company name; only here
login: email_code              # email_code, or arcforge (Arc Forge sign-in, tofu/keycloak); google or microsoft later
staff:
  email_domain: acme.com.au    # or emails: [a@acme.com.au, b@acme.com.au]
support_email: support@example.com  # Arc Forge support: administrator in OpenClaw, 8 h in Access
agent_name: Acme
# instance: "02"               # only for a replacement; default 01
```

| Field | Goes to |
|---|---|
| `id` | Every resource name and both host names |
| `display_name` | Nothing outside this folder. The name we use for the client. Must be unique |
| `legal_name` | Nothing outside this folder. Optional: the registered company name, when it differs |
| `instance` | The host name. Optional, two digits, default `01` |
| `login` | The only login method on the Access app |
| `staff.email_domain` or `staff.emails` | The `<client id> staff` Access group. `staff.emails` is also OpenClaw's `allowUsers` |
| `support_email` | The shared `Arc Forge support (customers)` Access group, and OpenClaw's `identityScopes` (admin) |
| `agent_name` | `openclaw onboard --agent-name` |

No secret goes in this folder. Staff addresses are personal information:
list only the people the customer named.

What stays manual after merge: approving the model OAuth sign-in
(`platform-customer-gateway model-login`), the customer's
OpenAI embeddings key, copying the backup passphrase to Bitwarden, and each
person's first sign-in and role (`users.setRole`).
