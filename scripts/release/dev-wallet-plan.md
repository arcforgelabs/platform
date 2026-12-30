# Check a dev wallet plan

Use this comparison only for private review after the active Console release
has closed. It cannot run a plan. The artifact executor still refuses binding
changes. Keep the shared Console lock and obtain a new reviewed order for each
step. Do not reuse an approval or a saved plan from another step.

Pass a complete refreshed saved plan to dev_wallet_plan.compare. Independently
verify the provider, backend, source, configuration, private plan hash, owner,
order, fresh box, deployed artifact hashes and exact disconnected bindings.
Never derive the expected values from the plan under inspection. Keep these
inputs private. Stop on missing proof or incompatible provider output.

1. Run the store comparison with no database ID. Only the dedicated D1 creation
   and its ID output may change. After an approved operation, verify the ID,
   name and account in both state and the provider before continuing.
2. Run connect with that ID. Only the dev database and owner settings may be
   added. Verify the sole active Worker and its bindings. Use the authenticated
   wallet publisher without an offer. Compare the signed-in owner's balance and
   usage to the current grant and verify other owners cannot see them.
3. For rollback, stop new offers and run disconnect with the same scope and
   current independently verified baseline excluding the pair. Keep the store,
   receipts, holds, reporting and independent cleanup timer. Verify the original
   bindings and owner view. Never repeat an uncertain write.

A successful comparison grants no launch authority. Before an offer require
the independent expiry worker, approved price and funding, one launch,
verified disposal of the exact instance, disk and firewall, and settlement
with a later usage check. Server retirement alone leaves the service active.
