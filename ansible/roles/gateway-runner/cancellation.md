# Cancellation and compute retirement boundary (#819 and #2059)

## Existing subscription boxes

Before destructive dispatch the runner checks the exact provider ID and box
label with the customers plan reader. It binds that reader to this removal
in the private dispatch receipt. After deletion and on every stage 6 or 7
retry, require both original receipts, the same reader, a provider 404 and
a complete single-page inventory with neither that ID nor the box label.
Missing or older receipts, reader rotation, multiple pages, disagreement
or uncertain reads require operator reconciliation. Never delete an old
dispatch receipt to restart the removal. No provider data goes in the journal.

After confirmed host removal and before console unlisting, the order runner
rechecks the request and retires only `box_<box>` and its `_key` credential.
Both inventories must agree with the removed box and its account. A box with
neither record needs no write. Conflicts or uncertain readback stop completion.
Resume at the recorded stage after reconciliation. Never repeat host deletion.
Keep the user, account grants, sibling boxes and usage records. Keep retired
IDs reserved. Neither refresh nor provisioning may turn disabled policies on.
The gateway locks the ClawRouter state directory across every box policy
write, including payment retries. Preserve its empty `retired-<box>` files
across recovery. Drain older writers before installing the new runner and
router together. Missing activation or an unavailable router holds completion.

Only an explicit Owner box confirmation through the fresh sign-in route can request a paid box removal. Removing an agent, including the last agent, conveys no VPS deletion authority. The legacy queue has no agent membership snapshot or immutable provider generation. Never project shared compute or a PAYG request into its ten-field subscription row.

After both halt checks, the order runner prioritizes eligible removals before builds. The timer schedules a check 45 seconds after inactivity with up to 10 seconds of jitter, one-second accuracy and a five-minute boot delay. While the customer PR is pending, the runner polls every ten seconds for up to one minute per pass. A worker takes at most one completed removal per pass. Backup, Stripe, the customer-file PR and subsequent infrastructure work can extend that delay indefinitely. The queue message is a hint. The billing watch reports overdue boxes separately and cannot authorize customer deletion.

Before backup, the worker pins the single applied host ID in the runner's private state directory. Keep both `removal-<box>.target` and `removal-<box>.dispatch` there across restarts. The dispatch file is reserved before the single destructive apply. A new worker must reconcile any uncertain dispatch. Neither file is authority to delete, and these local records cannot fence a separate host. Preserve the single-writer hold on transfer.

A halted removal needs reconciliation. Preserve the original ID and the last completed stage. Verify the journal, current customer file, subscription, state and original provider identity before resumption. An empty plan proves only what the state currently manages. The legacy stage 8 record does not independently prove provider absence.

## PAYG handoff

Billing accepted steps 1–3 as design. Implementation and live activation remain pending.

1. The account owner explicitly selects compute retirement. Resolve account, computer, immutable generation, provider ID, original creation receipt and allocation revision under one lock. Reject ambiguous ownership, shared hosts, active assignments outside the confirmed scope, replacements and concurrent rebuilds. Agent detachment alone leaves compute and billing unchanged.
2. Record one server UTC acceptance time and cancellation ID per account and lifecycle in the same durable transaction that fences new reservations, assignments and rebuilds. Identical retries return the original receipt. Hold conflicting requests. Never use `box_removals.requested_at` as the PAYG cutoff. A new generation inherits neither cancellation nor settled usage.
3. Billing serializes final and scheduled settlement against the same revision. Intersect service time with [start, acceptedAt) once. Deduplicate by account, lifecycle, meter and original UTC interval. Late usage retains the original service time, interval source and lifecycle even when payment posts in another month. Link corrections to the posted event. Keep missing costs pending. Exclude provider teardown delays and unused minimums from the customer charge. Other meters and subscriptions retain their own rules.
4. Reuse the admitted writer. The #2059 pilot requires retired creation, exact lineage and footprint, separately signed saved deletion, Staff approval, a unique SQL permit and atomic dispatch reservation. Never retry an uncertain dispatch. Reconcile the original operation by immutable provider ID. A timeout, denied read, empty state or missing label cannot confirm absence.
5. Keep the rebuild fence through independent provider absence, state readback, audit and credential retirement. Retain backups under the approved retention policy. Escalate conflicting or unavailable evidence for manual reconciliation.

Keep overlapping compute charges disabled until the billing mode is verified for the lifecycle and service interval. The legacy `claw_day` key in `ui/worker/claw-day.ts` uses claw ID and UTC day. It cannot deduplicate generation-scoped interval charges. Hold ambiguous coverage for Billing to reconcile before posting.

Proposed targets for a future automated path are p95 durable acceptance within two seconds and p95 pickup within 90 seconds of acceptance. Measure provider-confirmed absence separately, targeting p95 within ten minutes of authorized dispatch and escalating unresolved dispatches after 15 minutes. Measure approval wait separately and report total acceptance-to-absence time as well. These are design targets with no live measurements.
