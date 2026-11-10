# B2 source retirement

Samuel requested retirement of the B2 stack and its checks on 10 November 2026.
Related: #149 and [Deploy #959](https://github.com/arcforgelabs/platform/issues/959).

The source change removes `tofu/xforge-b2`, its provider lock, `scripts/b2`, and its tests.
It removes B2 from automatic plans, applies, runner admission lists and helper installation.
The role also removes the obsolete `b2-mint-key` executable when installed.
Cloudflare token tests use a current stack name instead of B2.
General gateway security tests remain.

## Preserved recovery material

No provider destroy, bucket delete, credential read, credential revoke or state removal is part of this change.
The encrypted state bucket remains in `tofu/bootstrap` to prevent a later bootstrap apply from deleting it.
The encrypted passphrase and any installed credentials remain untouched.
Historical records and the separate hub retirement resources remain as evidence.
No current B2 backup, R2 migration, restore or account closure is certified.

## Delivery boundary

The workflow change removes B2 from the next main run after merge.
The gateway refuses PR plans when `plan.yml` differs from main.
This refusal remains a real required-check blocker; this change adds no bypass.
Runner list and helper removal need the existing role deployment owner after source merge.
No role installation is claimed by source publication.
