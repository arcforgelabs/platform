# Single setup service binding

Disabled operator-side source. No CLI, systemd privilege for operators or
credential input. Keep this adapter and stage_unit outside the temporary
directory. The reviewed installer alone binds INSTALLATION. Require the
independent signed source, admission, withdrawal, denial and deadline gates,
one exclusive host window, and the host prerequisites in stage-deadline.md
and stage-unit.md. Reserve manager reloads for a window with no pending
unrelated changes. A daemon reload affects the whole manager.

Provision /var/lib/writerstage-control once as a new empty, durable, protected
root 0700 directory separate from the deadline and reservation directories.
Never clear or replace it. The immutable root binding supplies unit_sha256,
entry_hashes, worker_uids, worker_gids, window, attempt and current(). Require current()
to check the exact live approval, unique claims, installation
pins, independent cleanup readiness and unexpired lease. It must never renew.

The root-only Staff job calls stage_service.start_once(). It binds the
private listener after Staff approval and before service admission. Its
context retains the one bound socket until acceptance or failure. After the
watchdog readiness pipe and before peer dispatch, the supervisor must atomically
publish a root 0600 armed file next to hold. Use the identical sorted compact
JSON line with newline plus integer launcher, watchdog, owner, watch, broker,
issuer and linode PIDs. Pass the entire verified row to connect_once(row).
The adapter checks both records, kernel identities, process parents, pidfds
and active manager PID. stage_listener.bound supplies connect_once, using
this one listener's accept(pins, staff) with the original approved
window, attempt and deadline. Bind the broker's exact PID, UID, GID and
independently validated retained pidfd, with the same checks for Staff.
Keep both pidfds open until exit. No address-based identity or new listener.

An independent root withdrawal job must already be armed before starting.
On every outcome preserve cleanup time for the watcher through verified
retirement or the original hard cutoff. Terminal loss must never stop cleanup.
Run withdraw() under the independent authority even for incomplete setup.
It attempts a stop and a persistent mask of the exact reviewed fragment,
then a manager reload even if stop failed. Unknown fragments require manual
reconciliation. The separate inverse removes package entries, Staff command
and volatile broker storage. Keep the mask and all claims. Call verified()
with the independently retained hold SHA256 after removal. Only literal True
confirms local service denial. Any failure, missing receipt or ambiguity
requires reconciliation without replay. Prove both provider denials, Staff
denial, package removal and observer closure separately.
