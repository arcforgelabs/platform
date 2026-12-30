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

Use the confirmed archive, never a rebuild. Compare the Worker and UI
manifest with the reviewed bytes using the trusted release engine.
Require queue clearance, independent review, exact UI review and a
qualified installed owner before binding a fresh order. Verify that the
confirmation remains unused. The offline [Console policy](../../../scripts/release/console-route.md)
cannot open a journal or grant a write.

Verify a fresh installation receipt and read the [Console release evidence](../../gateway-access.md#console-release-evidence)
before and after delivery. Require one healthy active version serving all
traffic and a compatible, available recovery target. Stop if either is missing.
Use private `queue-check order` and `queue-check job` with fresh main and
the observed plan counts `0,1,0`. Stop if the exact approved source cannot
be reconciled. Never substitute the commit that adds this draft.

Recheck the private baseline against the successful job receipt, current
provider traffic, active version and state lineage, serial and hashes. Stop
on drift or an unresolved job. Verify effective bindings, listing membership,
D1 history and absence of new schema dependencies. Require explicit migration
deferral for these bytes and verify all pilots remain off.

### How it will be applied

Under the shared Console lease, independently inspect the full refreshed
protected saved plan. Require zero creates, one update and zero destroys.
Accept only the two artifact changes above. Stop on any other effect,
including changed secret versions, unknown asset values or replacement.
Keep provider data, plan bytes and the actual order private.

Bind the exact confirmation, trusted engine, state, configuration, plan
digest, pause ID and runner generation to the order. Require fresh native
hardware approval. The qualified owner must consume it once, record start
and fence the target atomically before applying the same bytes once.

### Proof

Have the independent observer check the provider version, traffic, served
asset fingerprint, deployment journal, bindings, inventory, database,
public health, signed-in UI, session denials, agents, rehearsal and billing.
Verify the empty follow-up plan, audit, credential retirement and cleanup
before releasing the fence. Reconcile an uncertain result against the
original journal. Recovery requires a separately approved forward release.

### Result

Preparation only. Record the actual outcome in the private journal.
