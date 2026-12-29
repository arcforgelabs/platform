# Retire a server after migration

[Issue #3013](https://github.com/arcforgelabs/platform/issues/3013) sets the operating target.
An eligible retired Vultr server takes **under 30 seconds, one approval, no
per-server PR and no per-server deployment**. Start with deletion. A customer
keeps their box, subscription, backups and replacement.

## Status

The first implementation is a library with offline tests. It has no credentials,
production entry point or provider writer. Existing operator restrictions stay
in force. Do not run a historical job to handle a new target. Never replay the
Reef migration or retirement. Its old instance was manually terminated. Check
storage, routing, monitoring and state separately without repeating deletion.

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
receipt reference. The local operation ledger guards against duplicate writes.
It does not replace the inventory registry or the gateway audit journal.
Those production adapters, Console integration, background reconciliation and
timed provider trials remain required before activation.
