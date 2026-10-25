# Migration stub: land `tofu/tailscale` after drift reconcile

**Not executable yet.** Needs Samuel’s live export (§ runbook) and design acceptance.

## Goal

One home: `platform/tofu/tailscale/`. Delete infrastructure twin after cutover.
Supersede [#100](https://github.com/arcforgelabs/platform/pull/100)’s gateway-resident
**write** OAuth client.

## Steps (future PR D)

1. Rebase #100’s stack files onto the design/scripts/runbook stack (**C**), or
   cherry-pick `main.tf` / `versions.tf` / lockfile only.
2. Replace `policy.hujson` with the **reconciled** live export (not a blind #100 copy).
3. Fold [#130](https://github.com/arcforgelabs/platform/pull/130) Haven `tcp:2222` grant + tests.
4. Provider: plan/drift use read-only client only; apply uses `TAILSCALE_API_KEY`
   one-hour token from `mint-apply-token` (never `apply/tailscale.env` client secret).
5. Keep `overwrite_existing_content` unset/false; keep `import` blocks.
6. Gate: first `tofu plan` zero/near-zero on ACL.
7. Wire `platform_plan_stacks` / runner only after Samuel places the read client.
8. Open infrastructure delete PR for `terraform/tailscale` (and duplicate policy path).

## Explicitly out of scope for agents

- Live `tofu plan` / `apply`
- Creating OAuth clients
- Touching `docs/architecture/maps/` or #131
