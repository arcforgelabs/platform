# work-gateway

Code for the internal OpenClaw work Gateway, `prod-forge-work`.
This is a scaffold. It does not adopt or change the live hand build.
The estate register uses `state: code` because the stack exists.
That state does not prove an apply or a live cutover.

Host facts: [arcforgelabs/infrastructure#439](https://github.com/arcforgelabs/infrastructure/pull/439),
[`manifest.yaml`](https://github.com/arcforgelabs/infrastructure/blob/feat/prod-forge-work-host/environments/prod-forge-work/manifest.yaml).
The defaults match Sydney (`syd`), Ubuntu 26.04, and VX1 `vx1-g-4c-16g-240s`.
Samuel keeps the live 16 GB plan:
[arcforgelabs/business#160](https://github.com/arcforgelabs/business/issues/160).
Customer Gateways stay on Linode.

## Owners

| Owner | Responsibility |
|---|---|
| This stack | Vultr instance, empty firewall group, one-time Tailscale join key, first boot |
| [openclaw-gateway role](../../ansible/roles/openclaw-gateway/README.md) | Stock OpenClaw, service user, Docker, Node, settings, tunnel service, backups, checks after first boot |
| [Host record](https://github.com/arcforgelabs/infrastructure/pull/439) | Current host facts, access, services, recovery |
| [vultr-identities](../vultr-identities/README.md) | Existing `svc-work-gateway` identity and `apply/work-gateway.env` placement |

First boot makes `arcforge` with the gateway's public deploy key.
It disables root and password login.
OpenSSH listens on port 2222. The host firewall accepts it only on `tailscale0`.
The Vultr firewall group has no inbound rules.
Tailscale and cloudflared connect out. Tailscale SSH stays off.
Cloudflared is installed but does not start with a tunnel token.
No runtime secret or OpenClaw installation is in this template.
Provider disk backups stay off. The role owns encrypted OpenClaw backups.

The host currently uses `tag:customer`, as the manifest records.
The intended `tag:work-gateway` waits for
[arcforgelabs/platform#452](https://github.com/arcforgelabs/platform/pull/452).
A later change must add that tag, its join authority, and its access grants.
This change does not edit the tailnet policy.

## Gates before a build

Every live step needs Samuel's typed go and a Deploy record.
Run privileged writes only from `prod-forge-gateway`.
Merge is the deploy. This scaffold does not enter the automatic apply list.
Do not import, resize, rebuild, or delete the live host from this branch.

1. Review the plan and the live host record with Samuel.
2. Apply the bootstrap bucket change from the gateway after approval.
   The bucket is `arcforge-platform-tfstate-work-gateway`.
3. Make the stack passphrase once on the gateway with
   `platform-tofu new-state-key tofu/work-gateway`.
   Merge the encrypted `secrets/tofu-state/work-gateway.sops.yaml` file.
   Set its dates in the [secret register](../../docs/secrets/register.toml).
   Sibling stacks hold real encrypted files, so this scaffold has no fake SOPS file.
4. Place bucket-only R2 credentials in the gateway's stack environment file.
   Use the existing `svc-work-gateway` Vultr key as `VULTR_API_KEY`.
   Use a Tailscale join client scoped to the current tag.
   Set `TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`, and
   `TF_VAR_gateway_ssh_public_key` there. Never print their values.
   Any new long-lived client needs its own secret register row before use.
5. Add an internal-host entry point for the existing configuration role.
   Its current customer playbook accepts customer names and does not accept this host.
   Keep the role as the configuration owner. Do not put an internal host in `customers/`.
   Configure runtime secrets through OpenBao. Do not copy the hand build's secrets.
6. Prove the approved plan on the gateway before a rebuild.
   Class this stack as `main`: its encrypted state holds the join key.
   Never give its state or write keys to pull request code.
7. Resolve the old tailnet device name before the new host joins.
   First boot stops if Tailscale gives it a different name.
   Coordinate this with the approved cutover. Do not remove the old device in advance here.
8. Build from this stack with `svc-work-gateway`, then configure through the role.
   Prove sign-in, backups, and a restore before the cutover.
9. Delete the hand build only with Samuel's separate go for that named host.

`prevent_destroy` blocks replacement and deletion of a managed instance.
A future approved rebuild needs a reviewed change to that guard.
`ignore_changes` keeps a spent join key or a template edit from changing user data.
The join key is single-use, pre-approved, and valid for one hour.
The template removes its temporary key file on success or failure.

## Offline proof

```bash
tofu -chdir=tofu/work-gateway init -backend=false -input=false
tofu -chdir=tofu/work-gateway validate
tofu -chdir=tofu/work-gateway test
tofu fmt -check -recursive tofu/work-gateway
```

Tests use fake providers and synthetic values. They do not need credentials.
Initialization downloads the pinned providers. Tests make no provider calls.
They prove the requested plan and rendered first boot, not a live build.
A live gateway plan, cloud-init boot, role run, and restore remain unproved.

Related: [arcforgelabs/platform#176](https://github.com/arcforgelabs/platform/issues/176),
[arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215),
[arcforgelabs/infrastructure#435](https://github.com/arcforgelabs/infrastructure/pull/435).
