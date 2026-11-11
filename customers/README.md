# customers

One file per customer OpenClaw Gateway, `<client id>.yaml`. A pull request
that adds a file is the whole request for a new Gateway (platform#117):
`tofu/customers` builds the Cloudflare, R2 and Linode side (no Tailscale: customer hosts are reached through their own tunnel, platform#986), and
`ansible/playbooks/openclaw-gateway.yml` sets up the host.

## Names (platform#514)

The file name is the client ID: `c` and five Crockford base 32 characters
(0-9 and a-z without i, l, o and u), random, for example `c7k2mq`. It says
nothing about the client. Make one with `scripts/customers/client-id new`, never by
hand, and never change it. Every name takes the ID, and only this file
holds the client's real names (`display_name` and `legal_name`):

| Thing | Name |
|---|---|
| Linode, OS host name | `prod-gw-<client id>-<instance>`, for example `prod-gw-c7k2mq-01` |
| Firewall | `prod-gw-<client id>-<instance>-fw` |
| Addresses | `<client id>.arcforge.space`, `<client id>-widgets.arcforge.space`, `<client id>-ssh.arcforge.space` (SSH through the tunnel, build service token only) |
| Access | group and policy `<client id> staff`, app `<client id> OpenClaw` |
| Tunnel | `<client id>-gw` |
| Backup bucket | `<client id>-gw-backups` |
| Linode tags | `customer`, `env:prod`, `role:gw`, `client:<client id>` |

`gw` is the role code for an OpenClaw Gateway, the only client role today.
The instance starts at `01`. A replacement is built as the next instance
beside the old one; the old one is deleted after the new one passes its
restore test (platform#486):
`sudo -n platform-customer-gateway restore-test <client id> main`.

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
# backup_prefix: openclaw-2    # only to start backups clean; default openclaw
# support_access:              # only when the customer grants it (platform#986)
#   until: 2027-11-11          # last day of support access, UTC (ends 00:00 UTC the next day)
#   granted_by: Jo Admin       # the customer's admin who granted it
#   record: "#1234"            # the issue or Deploy record that holds their written OK
```

| Field | Goes to |
|---|---|
| `id` | Every resource name and both host names |
| `display_name` | Nothing outside this folder. The name we use for the client. Must be unique |
| `legal_name` | Nothing outside this folder. Optional: the registered company name, when it differs |
| `instance` | The host name. Optional, two digits, default `01` |
| `login` | The only login method on the Access app |
| `staff.email_domain` or `staff.emails` | The `<client id> staff` Access group. `staff.emails` is also OpenClaw's `allowUsers` |
| `support_email` | The shared `Arc Forge support (customers)` Access group (on the SSH app only while `support_access` is open), OpenClaw's `identityScopes` (admin), and the only certificate name sshd accepts as `arcforge` |
| `agent_name` | `openclaw onboard --agent-name` |
| `backup_prefix` | Optional. The backup folder in `<client id>-gw-backups`, default `openclaw`. Set a new one only when the old backups cannot be read (their passphrase is lost), so the host can start clean. The old objects stay in the bucket |
| `support_access` | Optional. The customer's grant, SSH only: the customer's sign-in page never gets the support policy. Access admits the support group to the SSH app and signs a short-lived certificate for each session while the grant is open. `until` is the last day, inclusive, in UTC. Two locks close it: the next plan after the end drops the support policy, and the host itself refuses support certificates after the end (OpenSSH `expiry-time`, set by the host run), with no plan or run needed. To end a grant early, remove `support_access`, then plan and apply this stack: Access then blocks support at once, and the next host run empties the principals file. No grant: Arc Forge support has no access. Later the console writes this field when a customer admin presses the grant button (platform#986) |

No secret goes in this folder. Staff addresses are personal information:
list only the people the customer named.

What stays manual after merge: approving the model OAuth sign-in
(`platform-customer-gateway model-login`), the customer's
OpenAI embeddings key, the customer's backup passphrase (the customer makes it
in the Platform console and puts it in their Gateway's Settings → Secrets;
Arc Forge keeps no copy, see the
[role README](../ansible/roles/openclaw-gateway/README.md#customer-backup-passphrase)),
and each person's first sign-in and role (`users.setRole`). Backups start by
themselves within 5 minutes of the passphrase being saved.
