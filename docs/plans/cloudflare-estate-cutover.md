# Cloudflare estate: next code gaps

## Current continuation — 1 November 2026

**This dated plan is not proof of native Linux login or artifact feedback.**

Cloudflare Access + Keycloak → fresh Linux app login → authorised remote Haven → local artifact → annotation in chat.

Use the [current Claude Code handover](https://github.com/arcforgelabs/artifacts/blob/cursor/platform-upgrade-2026-10-30/artifacts/platform-upgrade-2026-10-30/next-steps.md).
It owns the seven acceptance checks and current source findings.
Keep the separate MFA workaround paused under [#498](https://github.com/arcforgelabs/platform/issues/498).
Keep Haven data and conversations. Do not apply an older “start from zero” instruction to this path.
Workstation provisioning, server desktop setup and SSH routing do not prove native-app authentication or annotation.
Existing review, merge, Deploy, recovery and live approval gates remain.
This documentation update authorises no implementation, installation or cutover.

Confirm exact Team application, policy, identity provider and tunnel ownership before any cutover.
The inventory remains not_read. The console stack does not establish ownership of team.arcforge.au.
Preserve identity restrictions, MFA and origin authorisation. No separate workaround is active.


Related: [arcforgelabs/platform#199](https://github.com/arcforgelabs/platform/issues/199),
[arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215),
[arcforgelabs/platform#20](https://github.com/arcforgelabs/platform/issues/20).

This is a draft for the next import step. It does not claim the Cloudflare
workstream or change its order. The
[Cloudflare handover](https://github.com/arcforgelabs/platform/issues/191#issuecomment-6485520018)
names the zone import as unfinished work.

## Why this step

The active server rebuilds and secret work have owners. The work gateway has
[arcforgelabs/platform#459](https://github.com/arcforgelabs/platform/pull/459).
The customer stacks wait for
[arcforgelabs/platform#221](https://github.com/arcforgelabs/platform/issues/221).
The estate check's Google Cloud work also has an
[owner](https://github.com/arcforgelabs/platform/issues/215#issuecomment-6495027165).

This draft only prepares the missing Cloudflare inventory. It does not take
those tasks, the policy work, or the
[documentation repairs](https://github.com/arcforgelabs/platform/pull/430).
The Cloudflare owner still directs the import under
[arcforgelabs/platform#191](https://github.com/arcforgelabs/platform/issues/191).

## What the source proves

Source checked: `4282925` on 29 October 2026. No provider inventory was read.
Code presence does not prove a live import or a clean plan.

| Resource family | Existing code owner | Gap to resolve before import |
|---|---|---|
| Zone and shared domain name records | [zone-security](../../tofu/zone-security/main.tf) reads the zone and owns its security settings. It does not own the zone or its records. | List the zones and records. Name the purpose and one code owner for each retained item. |
| Customer records and tunnels | [customer-gateway](../../tofu/modules/customer-gateway/README.md), through [customers](../../tofu/customers/README.md) | Match live identifiers to existing resource addresses. Keep customer rebuilds with their owner. Do not import the old customer hosts. |
| Customer Access apps, groups and policies | [access.tf](../../tofu/modules/customer-gateway/access.tf) | Match existing items before any new resource can duplicate them. The shared support group arrives as `support_group_id`; this module does not create it. |
| Customer sign-in source | [keycloak/main.tf](../../tofu/keycloak/main.tf), `cloudflare_zero_trust_access_identity_provider.arcforge` | Establish which live sign-in sources remain necessary. Keep secrets and activation with the existing owner. |
| Accounts record and tunnel | [keycloak-host/tunnel.tf](../../tofu/keycloak-host/tunnel.tf) | Match the live record, tunnel and ingress configuration to this stack. |
| Console Access app and Worker domain | [console/main.tf](../../tofu/console/main.tf) | Keep these resources in this stack. Check the live identifiers and state ownership. |
| Documentation Worker domain | [docs-site/main.tf](../../tofu/docs-site/main.tf) | Account for its provider-managed domain name record. Do not also import that record into another stack. |
| Edge rules, zone settings and logs | [edge-rules](../../tofu/edge-rules/README.md), [zone-security](../../tofu/zone-security/README.md), [edge-logs](../../tofu/edge-logs/README.md) | The handover records these as applied. Use their existing state owners; do not create a second zone ruleset. |
| Other shared Access items and tunnels | No complete inventory in this draft | Record each item's purpose, dependencies and owner before choosing import or retirement. |

The [server register](../../tofu/estate/register.yaml) does not cover these
resources. Its `gate` output cannot prove this Cloudflare cutover.

## Files for the next change

- [cloudflare-estate-register.toml](cloudflare-estate-register.toml) is an empty
  inventory stub. It holds metadata and evidence links only. No job reads it.
- Add resource definitions to the existing owner files in the table where
  possible. Add each import block in that owner's `imports.tf`.
- If shared items have no existing owner, propose `tofu/cloudflare-shared/`
  with `README.md`, `main.tf` and `imports.tf`. Choose its scope after the
  inventory. Do not create empty stacks, state buckets or secret files now.

Do not move a resource between states without a separate reviewed plan.
Do not put record contents, tokens, private addresses of people, Access member
lists or tunnel credentials in the register. Keep sensitive configuration in
its approved secret path. Record a reference only.

## Next evidence

1. The Cloudflare owner claims the bounded inventory task on
   [arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215).
2. Read resource metadata through an approved read-only path. Record every
   account and zone in scope, the read date and a GitHub evidence link.
3. Record every item as `unresolved`, `import`, `already_managed` or `retire`.
   An unknown purpose stays `unresolved` until the owner decides.
4. For each retained item, name one stack, one resource address and its code
   file. Check existing state ownership before adding an import block.
5. Add definitions and import blocks in a separate code pull request. Check
   the import syntax against that stack's pinned provider version.
6. Show the gateway plan in that pull request. Investigate any proposed
   create, update, replacement or delete. The import must preserve live use.

An import changes state and needs Samuel's go and a Deploy record. Each
retirement also needs his go for the named item. This draft authorizes neither.
Do not change the registrar as part of a Cloudflare import.

The cutover remains open until the inventory has no unresolved items, each
retained item has one state owner, and its plan shows no change after import.
Retirements need their own evidence. The later drift gate remains in
[arcforgelabs/platform#20](https://github.com/arcforgelabs/platform/issues/20).
