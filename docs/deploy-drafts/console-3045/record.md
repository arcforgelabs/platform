# Console release draft for #3045

### Target

Deliver the agent portraits and reviewed Console code to production.
The permissions layout picker was local only. The onboarding fix respects
existing eligibility and prepaid sales remain off. This draft identifies the release for review.
Keep the actual queue TOML in private scratch and create the journal only
through the [native owner](../../gateway-access.md#the-order-and-the-journal).
The previous #2766 job has its own Worker pin and history. Leave it closed.

### Change

One in-place Worker update with its static assets. Preserve every binding,
secret version, listing, traffic allocation and database. No migration, pilot,
payment activation, purchase or inventory write belongs to this order.

| Evidence | Exact value |
| --- | --- |
| Source and workflow | `34e3751e9a19fb3b10ab532ef7129a0297fd7430` |
| Reviewed PR head | `06e7c95747b75e155e5cf8908ec149003af7cb74` |
| Included onboarding fix #3037 | `8704fdc70015550f7f4f0d378fdde3f6fe66366d` |
| Main CI | [52662819661](https://github.com/arcforgelabs/platform/actions/runs/52662819661) |
| Platform Deploy | [52663354499](https://github.com/arcforgelabs/platform/actions/runs/52663354499), attempt 1, console-production, dev |
| Canonical confirmation SHA-256 | `aa81e80a60f92a0017fca8094ca9e3d3ea8211ab157b79ba0e38d1cd855834a5` |
| Git archive SHA-256 | `974ee896bd2cb79ca3f67969dbc522a7a1d28d089d8eab42228ac38f3d6babaa` |
| Worker SHA-256 | `75b417f154c814eff55eeb95f9a605374d2c49d38629be1505b65b68d16b98dc` |
| Asset manifest SHA-256 | `448f5c258f43f9f001c8d95d6931e1f05159641abdc9603f70ea9174430e9b6c` |

### Gates before this record opens

From the reviewed checkout with fresh remote refs, verify the existing
confirmation. Compare the printed digest with the table.

```sh
source_sha=34e3751e9a19fb3b10ab532ef7129a0297fd7430
python3 -I -B scripts/release/read-confirmation.py 52663354499 "$source_sha" console-production dev "$source_sha"
git merge-base --is-ancestor 8704fdc70015550f7f4f0d378fdde3f6fe66366d "$source_sha"
git diff --exit-code 06e7c95747b75e155e5cf8908ec149003af7cb74 "$source_sha" -- ui tofu/console/bundle
```

### V0 attended release

The operator who applies the update also checks the result. A separate
post-deployment checker is planned for V1 in #3055. Keep the independent
review of the plan before approval.

1. Confirm the installed tools and queue clearance with Gateway Deploy.
   Use the confirmed archive and compare both hashes above. Verify the UI
   review and that the confirmation is unused. Run private `queue-check order`
   and `queue-check job` against fresh main. Use the approved source above.
2. Read the [release evidence](../../gateway-access.md#console-release-evidence).
   Match the last successful journal, state lineage, serial and hashes to
   the live version serving all traffic. Confirm health, a compatible recovery
   version, all 45 bindings, four listing records, D1 history, migration
   deferral and pilots off. Stop on drift or an unfinished order.
3. Keep the [comparison hold](../../gateway-access.md#console-3045-comparison-hold)
   until a reviewed, installed release owner admits this exact update.
   Neither diagnostic plan from #3051 can be applied. Preserve the tunnel
   check and every live listing entry.
4. Under the Console lock, independently review the full refreshed private
   saved plan. Require zero creates, one in-place Worker update and zero
   destroys. Only the Worker code and assets may change. Stop on unknown
   assets, replacement, changed secret versions or any other effect.
5. Require fresh hardware approval for the exact order, confirmation,
   installed engine, configuration, state, plan digest and runner generation.
   Record the start and consume approval once through the native journal.
   Apply the same saved plan once. Keep other writers excluded through
   verification. Keep the order and plan private.

### Verify before closing

Check the active version, traffic, served assets and portraits against the
approved cut. Verify unchanged bindings, listings, inventory and database.
Check public health, signed-in UI, session denials, agents, rehearsal and
billing. Require a clean follow-up plan, audit record, retirement of temporary
access and cleanup. Record the results in the private journal.

If a result is uncertain, keep the job held and reconcile the original
journal before any further write. Never replay an approval. Recovery
requires a separately approved forward release.

### Result

Preparation only. This record grants no permission to apply.
