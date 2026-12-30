# Retire a server after migration

[Issue #3013](https://github.com/arcforgelabs/platform/issues/3013) sets the operating target.
An eligible retired Vultr server takes **under 30 seconds, one approval, no
per-server PR and no per-server deployment**. Start with deletion. A customer
keeps their box, subscription, backups and replacement.

## Status

The [gateway](../../scripts/vultr/gateway.py) runs the
[retirement operation](../../scripts/vultr/retirement.py) against private
inventory after a reviewed full role install. The only admitted inventory
writer is the [disposable fixture](../../scripts/vultr/disposable.py).
It records the two retired identities and their active peer together.
The operator selects a record, never a raw provider ID. The gateway checks
the original allocation receipts and live ownership again after approval.
An existing intent allows readback only. Customer retirement remains disabled. Never replay the
Reef migration or retirement. Its old instance was manually terminated.
Check storage, routing, monitoring and state separately.

## Disposable provider trial

Use the [attended gateway](../gateway-access.md) as Samuel. Check release
eligibility and the queue first. Keep one installed full main SHA throughout
both timed runs. Choose a fresh batch of 12 lowercase hexadecimal characters.
The only command form is
`sudo -n /usr/local/sbin/platform-role-direct vultr-retire SHA trial-BATCH-STEP`.
Check each write with
`sudo -n /usr/local/sbin/platform-role-direct status trial-BATCH-STEP`.
Keep approval links and private inventory out of issues.

| Step | Expected effect |
| --- | --- |
| `setup` | One Staff approval to rent three Sydney vc2-1c-1gb servers at most USD 5/month each. Install and verify one ICMP rule from a documentation address before boot. No volumes, backups, customer data or service routes. |
| `check` | Read complete provider inventory, report readiness and reconcile late absence locally. Wait for all three running before the first delete. |
| Selection from `check` for a, then b | Submit one command per target. Approve the named permanent root loss once for each. Keep the peer and firewall. Record the visible terminal interval, gateway milliseconds including Staff wait, version, operation reference and status. |
| `close` | After both targets are confirmed absent, approve removal of the remaining peer and the exclusive firewall with its rule. Verify a closed result and the journal. |
| `abort` | Only for incomplete setup, failed readiness, an interrupted or failed trial or a version change. Separately approve removal of known, unchanged test resources. Unrecognized members or unresolved deletes block removal. Never count cleanup as a timed run. |

When setup stops before the first VM allocation, run `check`. It verifies the
firewall receipt, complete instance and firewall lists, and direct provider
readback. If the provider omits the group instance count, only this recovery
path can use the complete instance list to prove zero attachments. A conflicting
count, incomplete list or unverifiable rule total blocks removal. With no VM attempt, `abort` can remove only the matching unused
firewall and its verified rule, or close an already absent allocation without
a provider write. Check the journal and the final absence report. A missing
VM receipt after an attempted allocation still requires reconciliation.

The gateway records provider IDs from creation responses in a private
SQLite registry. Use the 32-character selection from `check` as STEP. No operator-supplied provider IDs or name-based adoption. An
interrupted start spends that journal. Inspect status and run `check`
before recovery. A lost creation reply requires provider reconciliation
of the reported batch, even after known resources were removed. Never
retry an uncertain delete or start a second batch to work around a hold.
A late read can establish absence but cannot turn a missed timing into a pass.
Verify no billed resources remain in Vultr.

The terminal trial measures provider power and server status only. It
cannot certify Console timing, application health, persistent volume
retention or an existing customer ownership transfer. The test servers
are outside OpenTofu from birth.

## One owner per resource

Git defines policy, templates and the reviewed operation. Deploy changes to
those through the existing gateway process. An installed operation records
each use in the gateway journal. It requires no release for a new server ID.

OpenTofu retains foundational infrastructure, shared DNS, Access and backups.
Before enabling retirement, move lifecycle ownership of eligible compute to
a transactional registry. Under the same lock used by provisioning, fence the
old writer, transfer the binding and prove a fresh normal plan cannot recreate
the old machine or change the replacement. Migrate [estate checks](../../tofu/estate/README.md) and all inventory readers
before activation. Keep existing resources under their
current owner until this succeeds. Fail closed on an incomplete handoff.

The registry records account, logical box, provider account, immutable instance
IDs, active generation, inventory revision and lifecycle. Bind persistent disks
and dedicated firewalls separately. Switch traffic, inventory, monitoring and
backup targeting during cutover. Verify the replacement and fence the old
host before marking it retired. Every writer and recovery process must honor
deletion intent and permanent deletion records, including after a restore.

## Operator experience

1. From an authenticated session, choose a retired server. Show the verified
   name, region, size, permanent root loss, retained volumes and ongoing charges,
   replacement and proposed cleanup. Never ask the operator to type a provider ID.
2. Approve those effects once with hardware authentication. Recheck authority,
   the exact approved snapshot and expiry under the box lock. An unrelated
   workspace difference does not block a safe retirement. Changed dependencies
   invalidate the preview. Show the resource, action and changed field names
   without raw provider responses, credentials or private identifiers.
3. Record intent durably before dispatch. Preserve all persistent disks.
   The first slice requires them already detached. Later support for detachment
   must cover the exact disk in the same approval and verify retention before
   deleting compute. Never modify shared resources or the replacement.
4. Verify provider absence, retained storage and replacement health. Show
   pending on uncertainty. Reconcile from a fresh complete inventory after a
   lost response or a manual deletion. Never resubmit an uncertain delete.
5. Record the actor, approval reference, installed version, target, times and
   result. Report reconciliation work separately. Check provider charges,
   monitoring and inventory. Remove a dedicated firewall only when exclusive
   ownership and explicit approval cover that action. Never cancel the customer's
   subscription or remove a backup as a side effect.

## Release proof

Time from selecting Delete to verified absence and healthy replacement in
the UI. Approve immediately in two disposable trials using the same installed
version and distinct targets. Measure human wait separately and include it in
elapsed time. An accepted request alone cannot pass. A slow provider misses
the target and stays pending. Verify isolation and an empty follow-up plan.
Do not treat local fixture timing as provider evidence.

## Implementation boundary

[The Python library](../../scripts/vultr/retirement.py) accepts only trusted
adapters. The caller must hold the lifecycle lock through observation, dispatch
and readback. It must use the registered provider account, fresh complete
inventory and current access checks. The approval verifier must validate and
consume a fresh hardware proof for the complete preview and return a nonsecret
receipt reference. The private SQLite registry keeps the original inventory records, intent
and timing. A verified intent is a tombstone. The gateway audit journal
keeps the Staff receipt and preview digest. Customer cutover evidence,
Console integration, background reconciliation and
timed provider trials remain required before activation.
