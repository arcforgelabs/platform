# B2 source retirement

Samuel requested retirement of the B2 stack and its checks on 10 November 2026.
Related: #149 and [Deploy #959](https://github.com/arcforgelabs/platform/issues/959).

The source change removes `tofu/xforge-b2`, its provider lock, `scripts/b2`, and its tests.
It removes B2 from automatic plans, applies, runner admission lists and helper installation.
The role also removes the obsolete `b2-mint-key` executable when installed.
Cloudflare token tests use a current stack name instead of B2.
General gateway security tests remain.
The provider environment allowlist no longer accepts B2 keys.
Current maps and setup instructions no longer route work to B2.
Retired inventory entries remain as historical evidence, not active dependencies.

## Preserved recovery material

No provider destroy, bucket delete, credential read, credential revoke or state removal is part of this change.
The encrypted state bucket remains in `tofu/bootstrap` to prevent a later bootstrap apply from deleting it.
The encrypted passphrase and any installed credentials remain untouched.
Historical records remain as evidence.
The separate hub retirement path no longer imports, changes or destroys B2 resources.
Its native no-destroy removal block protects a legacy bucket address on a later admitted apply.
No current state is read or changed here. Any future state removal needs separate authorization.
No current B2 backup, R2 migration, restore or account closure is certified.

## Delivery boundary

The workflow change removes B2 from the next main run after merge.
The gateway refuses PR plans when `plan.yml` differs from main.
This refusal remains a real required-check blocker; this change adds no bypass.
Runner list and helper removal need the existing role deployment owner after source merge.
No role installation is claimed by source publication.

## Live retirement remains separate

The source diff does not inspect or remove installed files or credentials.
The gateway role owner must verify the installed admission lists, wrapper, helper and generated sudo rule after deployment.
The secret register still records legacy B2 key retirement as unresolved under #149.
No key value is read, copied or revoked here.
The retained encrypted state bucket and passphrase are recovery material, not an active B2 deployment.
Bundled third-party hostname support is library code, not an installed provider or an active dependency.
