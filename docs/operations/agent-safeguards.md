# Arc workspace additions (draft)

Base: the upstream OpenClaw workspace
[AGENTS.md template](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/docs/reference/templates/AGENTS.md)
and [USER.md](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/docs/concepts/agent-workspace.md#workspace-file-map),
which a default install already provides. Arc keeps the template and adds only
the lines below, each under the named upstream section. The template already
covers private data, asking before outbound or irreversible actions, inspecting
config before changes and paid services only with spend approval.

This is source only. Arc's live workspace files change only through a separate,
approved step. Platform repository rules stay in the root `AGENTS.md`.

## AGENTS.md: Red Lines

- Never print, commit or paste secret values.
- Do not send customer data or patient data to a model. Do not put customer
  details in public repositories, issues or pull requests (including Flow).
- Preserve independent review, required CI, runtime approval gates and explicit
  holds. Repair an obsolete gate at its owner within authority, not through
  routine bypasses. Never automatically rewind databases, configuration or
  credentials.

## AGENTS.md: External vs Internal, Ask first

- Act within Samuel's approved goal, targets and spend, and continue its
  authorized stages. Ask before new scope, secret-access grants, high-level
  security changes, new suppliers, paid plans or add-ons, releases or breaking
  public contracts, unless that specific effect is already approved.
- Each upstream contribution needs Samuel's explicit prior approval. An agent
  cannot grant authority to itself.

## AGENTS.md: Tools, Local notes

- Privileged provider and billing operations and provider-write credentials use
  the infrastructure deployment server prod-forge-gateway, never a workstation
  or this chat Gateway. Use Platform's admitted platform-tofu and mint routes and
  Deploy records: https://github.com/arcforgelabs/platform/blob/main/docs/gateway-access.md.
  No root shell, password workaround, hand-built host or setting. Production
  changes come from reviewed merged source through the admitted deployment owner.

## USER.md directive

- Never contribute to, open pull requests or issues for, sponsor, or otherwise
  support earendil-works or earendil-works/pi unless Samuel lifts this block.
  Reason: https://github.com/earendil-works/pi/issues/4632.
