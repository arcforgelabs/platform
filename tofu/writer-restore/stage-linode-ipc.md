# Private Linode planner transport

No listener, reconnect, fallback, approval or account provisioning. The reviewed
launcher must arm the original watch and pass exactly one connected AF_UNIX
SOCK_SEQPACKET endpoint to each peer, created after identity separation.
Enable SO_PASSCRED before sending anything. Set close-on-exec on every local
endpoint and pidfd. A socketpair made by the launcher cannot authenticate
distinct peers. Use the existing all-listening barrier and handoff discipline.
Remove the temporary locked writer-stage-linode identity after verified
withdrawal and process shutdown. No account is created or removed here.

Construct Pins(planner, linode, watch, window, attempt, deadline_ns, account)
with stage_ipc.Party for each process. Use the actual root planner, temporary
locked Linode service and original watcher, each with a separate pinned pidfd.
validate(pins) verifies all three, the fixed nonroot service account mappings,
window and original monotonic horizon and returns the attempt pin. It does
not authenticate the current caller by itself. Each transport must additionally
verify its own endpoints. A separate Staff handoff may reuse the pins but
must authenticate its own sender and receiver and use its own channel.

Assign Planner(sock, pins) to stage_linode.INSTALLATION. Delegate the Linode
service's receive_reservation and serve_once to a single Supervisor(sock,pins)
instance. Use the same pins on the service binding. Close both ends in finally
including on abandoned purchase, lost planner or failed initialization.
Keep the supervisor alive until the planner receives the final reply. EOF,
wrong scope, reordered or duplicate calls, expired time and watch or peer
death refuse the exchange. The parent service must withdraw on failure and
the independent guard must reconcile missing proof. Never retry an uncertain
call. A transport reply cannot replace signed purchase or withdrawal proof.

Each canonical frame binds protocol version, window pin, attempt binding,
account, deadline, roles, phase and increasing sequence. Requests and replies
carry matching SCM_CREDENTIALS and SO_PEERCRED. Both phases have the same
strict order. Reserve the exact recipe, check inventory, confirm guard,
issue once, recheck inventory, confirm working access, confirm guard, delete
the same ID, confirm restored inventory, confirm HTTP 401, verify retirement.
Unrelated entries become one-way per-phase aliases. Only the issue reply
contains a child value. The parent stays inside its dedicated supervisor.
A durable guard must reject a second reservation after restart and verify
the spend approval independently before any write login.

The offline test uses in-process Linux seqpacket endpoints with fixture roles
and a separate account validation check. No real user or provider grant,
independent process isolation or deployment was tested.
