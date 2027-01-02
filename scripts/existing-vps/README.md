# Read one existing Vultr server and prepare attended SSH

ARC-78 supports [ARC-95](https://linear.app/arcforgelabs/issue/ARC-95).
This code grants no production access. There is no dispatch trigger.
Use synthetic data until a reviewed job has independent credentials and approval.
The reader works separately from the Access change.

## Read without a host login

Use a disposable Linux runner and OpenTofu 1.13.1. Give it a private directory.
Run `python3 -B inventory.py "$private/current.json" < "$private/asset.json"`.
The output path must be new. Discard the directory on failure or after use.

Use the independent company register for the input. Supply its ARC-95
`owner` object (called `ownership` in the resolver), Cloudflare `account_id`,
and registered work volume `disk_id` and `size_gb`. Do not guess an ID from a name.
Limit the job to the approved company asset before releasing any credentials.
Use the current [customers workspace](../../tofu/customers/README.md) only.
Require a read-only R2 identity scoped to the selected object and required listing.
Stop if that isolation or direct access to the customers encryption key is unavailable.
OpenTofu decrypts the workspace in memory. Only the named output reaches Python.
Never give this reader state write permission.

Use [temporary R2 credentials](https://developers.cloudflare.com/r2/api/s3/temporary-credentials/).
The job supplies INVENTORY_ACCESS_KEY_ID, INVENTORY_SECRET_ACCESS_KEY, INVENTORY_SESSION_TOKEN,
INVENTORY_PASSPHRASE, VULTR_READ and CLOUDFLARE_READ privately.
No keys are provisioned here. Check the projected generation, server, tunnel and disk.
This checks one known attachment. It cannot discover every disk or prove a backup.
The [team-cloud layout](../../tofu/modules/team-cloud/main.tf) uses root for state
and a separate volume for worktrees. Verify both at the agreed recovery point.
Console Export still uses the deployment gateway. The SSH owner handles recovery,
backup and host installation. Stop without independent administrator access.

## Contract for the protected GitHub Actions job

The Access adapter depends on [#3259](https://github.com/arcforgelabs/platform/pull/3259).
Use only a reviewed main checkout containing both changes. Never load PR code with credentials.
No existing writer may own these three objects. Register a dedicated encrypted
direct-admin R2 bucket and key before use. Prove exclusive lock contention and release
with synthetic state first. Use the default workspace and one fixed key per box.

**Activation blocker.** OpenTofu uses one R2 session for the state and its
`.tflock`. R2 gives both objects the same allowed operations. A read-only
session cannot take the lock. Do not disable locking or give a reader write access.
Both commands must run inside the same separately admitted state writer role.
Require explicit approval for this role before planning. If Platform requires
state to stay technically read-only until apply, stop here.
Only that protected role may receive temporary DIRECT_ACCESS_KEY_ID,
DIRECT_SECRET_ACCESS_KEY, DIRECT_SESSION_TOKEN and DIRECT_PASSPHRASE.
Limit access to this box's direct state and lock. Require an independent
state recovery copy and compare state before and after planning.
No customers state writes. Freeze competing changes through verification.

1. Verify the named Deploy record, role, company ownership, backup, recovery login,
   installer health, existing deny rules and rollback from #3259. Check the pinned commit.
   Serialize by box. Stop on any overlapping route, grant, target or other writer.
2. Pass a callable to `access.run(read_evidence, revision, deploy)`. Each call must fetch
   authenticated evidence anew. Supply the reader fields except owner, plus the exact
   Customize link as `link`, verified Google IdP UUID as `google_idp`, staff `operator`,
   and independent named `grant_email`. In `sources` supply the resolver's fresh
   readAt, picker, ownership, recovery, complete access results and route.
   Never accept operator-supplied claims. Only an empty target list and absent route qualify.
3. Keep the returned receipt, changes and encrypted plan private. Review the exact
   policy, target and /32 route. Bind independent review and required human approval
   to the receipt including commit, Deploy, identity and plan digest. Expire unused plans.
   The receipt describes the change. It cannot authenticate approval.
4. Only the protected apply job can receive CLOUDFLARE_WRITE.
   Verify approval, freshness, source and exclusive ownership outside this library.
   Pass the verified receipt as `approved` and the original encrypted bytes as `saved`.
   Never rebuild the plan for apply. Catch exceptions without logging inputs or diagnostics.
5. After the empty follow-up plan, use independent provider reads and the #3259
   resolver to confirm the target, route and effective policy. Verify intended login,
   denials, expiry and service health. Record redacted results in the Deploy journal.
   On timeout, drift or partial apply, stop and reconcile. Use the approved #3259
   rollback with the SSH owner. Never force unlock, retry blindly or destroy a stack.

Run `python3 -B -m unittest -v test_existing` in this directory without credentials.
The tests use synthetic responses. They do not establish live authority or provider acceptance.
