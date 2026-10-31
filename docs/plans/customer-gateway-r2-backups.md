# Customer Gateway backups to R2 — proposed default

Related: #486, #117, #101, #149, #298. Design/comments only; no store, add-on,
credential, schedule or host change. R2 is selected by Samuel's later direction;
the issue body's store-selection question is superseded. Ark reviews policy,
Rig owns design, and Yak owns operations after accepted cutover.

## Existing owner, not another backup system

Use stock OpenClaw backup/archive and storage-location ownership. Core owns
snapshots, manifests, encryption and namespace claims; the bundled cloudflare
plugin's r2 provider transfers objects. Customer files117 drive later code-owned
integration after OpenBao. A bucket or configured location alone is not a schedule,
remote readable recovery point, tested restore or permission to activate it.

Do not revive retired Litestream/restic/timers, restore the removed Haven storage
entry, recreate a retired service or revoke old arc-forge-openclaw-state keys.
First inventory their named consumers under a separately authorised live task.
Latest recorded Haven concern is a native offsite schedule referring to a missing
location; remote readability/restore is not freshly verified here. This document
makes no current fleet-protection claim and does not change Haven configuration.

## Scope and complete recovery point

Stock full archives capture state, authored configuration and required includes,
auth/channel/provider records, canonical global/agent SQLite snapshots and selected
workspaces. Follow the manifest and actual configured agentDir roots, including
external roots; don't assume one agents/main path or copy live SQLite/WAL files.
A config-only export omits include dependencies and is not complete recovery.

Current stock documentation says cold transcripts are size/SHA256 checked and
embedded in the private snapshot, including full archives and Git backups; missing
or corrupt referenced archives fail creation. Qualify that behavior at the pinned
customer version with a real archived transcript and no original cold directory.
Do not assume database integrity alone proves transcript availability.

The native manifest records captured database inventory. Require complete verified
inventory rather than treating a readable legacy archive with
sqliteInventoryVerified=false as full coverage. Plugin snapshot payloads remain
opaque to archive verification; plugin/referenced external services need their own
acceptance checks. Dependencies outside the archive are explicit exclusions.

Snapshots have per-database consistency; the archive is not one atomic transaction
across config and all databases. Global portable snapshots intentionally sanitize
delivery queues/receipts: restore is not an exactly-once messaging continuation.
Reconcile pending deliveries/approvals before enabling outbound channels. Preserve
plugin version/source metadata; node_modules and generated skill indexes are not
assumed archived. Build/reinstall those only through the approved existing owners.

## Customer file and credential contract

Proposed customer-owned metadata: backup enabled, stable logical namespace plus
installation identity, location name, bucket/prefix, required residency class,
RPO/RTO/retention class, and secret references. No credential/passphrase values in
Git, generated plan/state/logs or a customer-facing API. Exact schema fields belong
to117's implementation PR, not a second independently maintained customer file.

Choose one private bucket per customer under ordinary R2 bucket-scoped credentials;
a prefix is not assumed an IAM tenant boundary. Use a prefix for native object
layout, not to claim cross-customer isolation. Office/configuration authority is
separate from the Gateway object writer. Mint each logical scoped credential once
into OpenBao and register it in298; approved delivery uses the existing runtime
secret owner. Do not manually create/copy credentials from a dashboard for this PR.

Use native provider r2 with accountId, bucket, optional prefix, accessKeyId and
secretAccessKey SecretRefs; encryption.passphrase is a separate recoverable
SecretRef. The bundled provider is subject to normal plugin deny/enable policy.
Storage is optional in stock configuration: omission is valid but provides no
backup destination; do not infer that a missing location is harmless to an already
configured schedule. Avoid replaying a redacted full settings payload as secrets.

Core storage encrypts before upload (OCSTOR1 authenticated per-object encryption).
Preserve the encryption passphrase and location marker independently of a lost
Gateway. Changing a passphrase does not re-encrypt existing archives. A retained
local --output archive is plaintext even when remote storage encryption is on;
don't add that copy by default or leave it in a general workspace.

The recovery kit must break the dependency cycle: a dead Gateway and unavailable
OpenBao must not be the only place holding its decryption material or read-only
restore access. Ark approves encrypted recovery custody and tenant access; no new
recovery key or readable copy is created here. After restore, reconcile/reissue
runtime credentials under the existing rotate/not-recover policy; do not silently
resurrect revoked grants from old state.

## Writer cannot delete committed recovery points

R2 Object Read & Write is not a put-only security promise. Restrict it to the
customer bucket and deny bucket/lock-configuration authority. Use R2 bucket locks
to protect the native archive namespace and the location marker. Proposed initial
policy is indefinite protection with no native --keep-* pruning; retention/cost
must be accepted before activation. A separate approved retention authority owns
any later removal. Do not advertise deletion separation based only on token name.

Use precise lock prefixes for <prefix>/backups/<namespace>/ and
<prefix>/openclaw-storage.json. The namespace claim is protected with its archives.
Root .openclaw-probe objects remain outside those prefixes so stock storage test's
write/read/delete cycle can work without disabling protection. Enable and read
back the correct lock rules after explicit location initialization and before
calling published archives protected. No claim that an existing bucket has locks.

R2 locks protect existing/new objects against overwrite, delete and lifecycle
removal while the rule applies. A single-object denied delete returns409; a batch
delete may return200 with per-object ObjectLockedByBucketPolicy failures. Tests
must check object/body outcomes, not only HTTP status. The object writer must also
fail to edit/remove lock rules, delete buckets or affect another customer's bucket.

Indefinite locks have cost-growth and retention implications. If finite retention
or pruning is selected later, first specify a separate writer-revocation/generation
and deletion procedure: never unlock historical objects while a compromised
writer can still delete them. Do not silently combine native pruning with locks
and call upload success a successful retained backup job. Account administrators
can change lock configuration; this is separation from the Gateway writer, not
an irreversible defence against the Cloudflare account owner.

New/cloned installations use separate namespaces. A deliberate takeover of an
existing native owner.json may conflict with its lock: do not weaken protection or
force an overwrite. A restored installation retaining its original device identity
can continue; qualify that exact version/claim behavior. Stop the old installation
before an approved ownership transition. An active clone must never share retention.

## Australia and compute placement are separate decisions

R2 remains the target. Its current documentation says location hints are best
effort, not guarantees. The published jurisdiction restrictions/endpoint choices
checked here do not establish an Australian guarantee; the installed plugin
reference lists only eu/fedramp jurisdiction values. Therefore setting hint oc or
creating a bucket from an Australian host cannot be labelled Australia-only.

Retain an explicit residency acceptance gap: obtain the relevant written/vendor
or technical enforcement evidence acceptable to Ark/Samuel before customer data.
If it is unavailable, hold activation for that data class instead of silently
choosing another store or weakening the requirement. A selected R2 product does
not itself resolve its location guarantee. No bucket/provider read or creation was
performed in this design task.

Coordinate final Gateway locations and default customer/team routes with the
existing placement/access design. Vultr is an unselected compute candidate, not
an approved machine, price or rebuild. Compare actual single-core performance and
representative Gateway/update timings before proposing cutover; do not promise a
provider move fixes an updater. Backup recovery custody and bucket ownership must
remain independent of whichever compute host is selected.

## Scheduling and observable failure

Choose RPO, RTO, retention, archive CPU/scratch allowance and cost limits with the
owners before enabling a timer. Avoid repeated multi-gigabyte full archives just
to invent a tighter RPO; measure real customer volume and select supported stock
snapshot/archive cadence. A database-only fast path is not a full config,
credential/workspace recovery point. This design restores no historical copier.

Before scheduling, qualify the exact native/provider version and its init/test/
backup/verify/restore semantics with synthetic state. Explicitly initialize only
the intended new location. Keep marker and passphrase identity; never replace a
wrong-key marker to make a failed check green. Configure namespace and encryption
through the supported owning surface, not a hand-edited live config patch.

Report last attempt and last verified success separately, per customer/destination.
Alert on missing location, failed upload, wrong key, incomplete manifest, stale
remote point, lock/retention refusal and failed restore. A local success, upload
size acknowledgement or historical publication is not current remote readability.
Don't record status ok for a failed prune, inaccessible cabinet or untested boot.

## Required isolated restore before acceptance

Use a fresh throwaway Gateway with synthetic sessions/credentials and a cold
transcript. No existing customer data, production state overwrite or live channel
send. A later approved paid throwaway host is not provisioned by this source PR.

1. Native create captures all configured canonical databases/config includes and
   referenced cold payloads. Reject a missing/corrupt referenced archive before
   publication. Verify the manifest/database inventory and encrypted remote copy.
2. With the Gateway writer, try single/batch deletion, overwrite and lock edit;
   protected objects remain readable and unchanged. Attempt another tenant's
   bucket and arbitrary caller prefix; no cross-tenant access. Check batch bodies.
3. Lose the synthetic host state; use separately held marker, passphrase and
   read-only restore credential. Restore into a new empty target, with the source
   cold directory absent. Wrong key, tampered archive and nonempty target refuse.
4. Start the pinned Gateway isolated from outbound messaging/provider side effects,
   prove intended chats/search/cold transcript read and config/agent identities,
   then perform an explicitly approved harmless continuation. Reconcile delivery/
   approval rollback rather than asserting exactly-once continuation. Isolated
   SQLite integrity without a Gateway boot is not this gate.
5. Prove duplicate installation/namespace behavior and failed-copy/freshness alert.
   Record elapsed capture/restore/boot time, size, scratch/CPU, version and outcome;
   compare with the approved RPO/RTO and retention/cost policy. No invented targets.

Only then accept117 integration and mark486 complete. Keep the old recovery
originals and any working route until the new path proves remote read and restore.
Rollback disables the new schedule/config through the owning code with a Deploy
record; it does not delete archives, replace the marker, revoke credentials or
recreate retired services. Each such action requires its own exact authority.

## Evidence and unresolved decisions

Source-only review of installed stock backup/storage/Cloudflare provider guides
and public R2 documentation. No live archive, credential, bucket, schedule, plugin
install, configuration save or restore ran. Current deployment state is unknown,
not inferred from historical maps calling every Gateway backup live.

- Samuel: final compute/customer/team route selection and explicitly accepted
  residency interpretation; no reopening the already selected R2 product.
- Ark: tenant bucket/credential/lock policy, recovery custody, enforceable residency
  evidence and any finite-retention/deletion design. Indefinite locks are proposed,
  not approved cost or an irreversible account-owner lock.
- Rig/Yak and customer owner: RPO/RTO, measured cadence/scratch limits, alert/restore
  ownership and named cutover window. Cas/Pax retain visibility of protection gaps.

References: [stock backup](https://docs.openclaw.ai/cli/backup),
[storage locations](https://docs.openclaw.ai/concepts/storage-locations),
[Cloudflare provider](https://docs.openclaw.ai/plugins/cloudflare),
[R2 data location](https://developers.cloudflare.com/r2/reference/data-location/),
[bucket locks](https://developers.cloudflare.com/r2/buckets/bucket-locks/),
[token permissions](https://developers.cloudflare.com/r2/api/tokens/), and
[default backup issue486](https://github.com/arcforgelabs/platform/issues/486).
Public references are moving documents; implementation pins the exact supported
core/plugin version and validates behavior rather than treating documentation as
an installation result.
