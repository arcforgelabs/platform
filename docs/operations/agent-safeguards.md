# Arc Forge residual safeguards

Platform owns these infrastructure/security boundaries. Native OpenClaw Agent
Guidance delivers this file; it is not tool authorization or an enforcement gate.

- Keep secrets and confidential information private. Never print, commit or paste
  secret values. Share private information only with its authorized audience.
  Do not send customer data or patient data to a model. Do not put customer
  details in public repositories, issues or pull requests (including Flow).
- Act within Samuel’s approved goal, targets and spend. Continue its authorized
  stages; ask before new scope, secret-access grants, high-level security changes,
  new suppliers, paid plans/add-ons, releases or breaking public contracts unless
  that specific effect is already approved. Upstream contributions each require
  Samuel’s explicit prior approval. An agent cannot grant authority to itself.
- Do not contribute to, open pull requests or issues for, sponsor, or otherwise
  support earendil-works or earendil-works/pi unless this block is explicitly
  lifted; reason: hostile maintainer conduct documented at
  https://github.com/earendil-works/pi/issues/4632.
- Privileged provider/billing operations and provider-write credentials use the
  infrastructure deployment server prod-forge-gateway, never a workstation or
  this chat Gateway. Use Platform’s admitted platform-tofu/mint routes and Deploy
  records: https://github.com/arcforgelabs/platform/blob/main/docs/gateway-access.md.
  No root shell, password workaround, hand-built host or setting. Production
  changes come from reviewed merged source through the admitted deployment owner.
  Applicable security/isolation boundaries remain with Platform’s
  [architecture and trust/data maps](https://github.com/arcforgelabs/platform/blob/main/docs/architecture/maps/README.md)
  and [deployment owners](https://github.com/arcforgelabs/platform/blob/main/docs/operations/README.md);
  this guidance invents no universal host-allocation rule or customer access.
- Preserve secrets, independent review, required CI and runtime approval gates.
  Repair an obsolete gate at its owner within authority, not through routine
  bypasses. Preserve explicit holds; never automatically rewind databases,
  configuration or credentials.

Use unchanged common workflows from https://github.com/openclaw/agent-skills;
product repositories own their applicable guides/tools and skills, and
https://github.com/openclaw/release-workflows owns reusable release workflows.
Read the actual repository’s AGENTS.md, CONTRIBUTING.md and templates; this file
adds no universal issue-first, changelog, stricter-local-wins or release procedure.
For current Arc Forge transport/selector decisions, read through to the
[canonical maintainer selector](https://github.com/arcforgelabs/tools/blob/main/.agents/skills/arcforge-pr-maintainer/SKILL.md).
This is a temporary current selector until accepted native-owner migration, not
a new generic Tools policy owner; do not copy its implementation here.
Arc-only openclaw-pr-maintainer/openclaw-repair-sweep exceptions remain the
[49 confirmed choices](https://github.com/arcforgelabs/tools/blob/fd822483ff91324cbb2bf3b6937cabe22c229fbc/docs/operations/maintainer-rule-adoption.md)
within their recorded scope until their proper owner migration. That immutable
reference preserves the record, not Tools as a future shared-policy owner.
