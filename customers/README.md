# customers

One file per customer OpenClaw Gateway, `<name>.yaml`. A pull request that
adds a file is the whole request for a new Gateway (platform#117):
`tofu/customers` builds the Cloudflare, R2, Tailscale and Linode side, and
`ansible/playbooks/openclaw-gateway.yml` sets up the host.

The file name is the short name. It names the address
`<name>.arcforge.space`, the Access app, the tunnel `<name>-openclaw`, the
bucket `<name>-openclaw-backups` and the host `prod-<name>`.

```yaml
# customers/acme.yaml
name: acme                     # the same as the file name
login: email_code              # email_code, or arcforge (Arc Forge sign-in, tofu/keycloak); google or microsoft later
staff:
  email_domain: acme.com.au    # or emails: [a@acme.com.au, b@acme.com.au]
support_email: support@example.com  # Arc Forge support: administrator in OpenClaw, 8 h in Access
agent_name: Acme
```

| Field | Goes to |
|---|---|
| `name` | Every resource name and both host names |
| `login` | The only login method on the Access app |
| `staff.email_domain` or `staff.emails` | The `<name> staff` Access group. `staff.emails` is also OpenClaw's `allowUsers` |
| `support_email` | The shared `Arc Forge support` Access group, and OpenClaw's `identityScopes` (admin) |
| `agent_name` | `openclaw onboard --agent-name` |

No secret goes in this folder. Staff addresses are personal information:
list only the people the customer named.

What stays manual after merge: the model OAuth sign-in, the customer's
OpenAI embeddings key, copying the backup passphrase to Bitwarden, and each
person's first sign-in and role (`users.setRole`).
