# Private recovery staging ports

Disabled source for the existing recovery services. Never package this on the restore host. It creates no listener, account, unit, policy, credential or remote connection. There is no generic proxy. Provision a fresh, non-restartable group for one approved Window and Attempt. The attended provider owner is distinct from the root staging caller. Use four separately isolated nonroot service identities for the owner, watcher, broker and issuer. Never give a credential or broker handle to the watcher.

The supervisor must independently pin each actual PID, UID, GID and retained non-inheritable pidfd before any service accepts work. Each process receives trusted local Pins with process-local descriptor numbers and the same absolute monotonic deadline at or before the approved end. Verify executable and process identity before transferring anything. Require an external hard stop covering hung callbacks, every thread and provider subprocess, at the earlier of that deadline and the wall clock window end. Keep the independent external expiry and original stop and reconciliation rules. No restart, descriptor substitution or fallback.

Supply one already connected private Linux Unix seqpacket channel per row below. Establish connections under the exact service identities with SO_PASSCRED on both ends before traffic, no duplicate descriptors, shared credentials or inheritable handles. Supervisor-created socket pairs do not identify these peers. Keep each server on a separate supervised thread. Start Watch.supervise independently and verify ready before accepting ledger traffic. Use the same monitor, Reservation, Resident and OwnerPort for the entire window.

| Client factory | Server function | Local server object |
| --- | --- | --- |
| owner_broker | serve_owner_broker | Resident |
| owner_ledger | serve_owner_ledger | monitor.ledger |
| owner_observer | serve_owner_observer | monitor |
| watch_broker | serve_watch_broker | same Resident on independent thread |
| broker_ledger | serve_broker_ledger | monitor.ledger |
| issuer_ledger | serve_issuer_ledger | monitor.ledger |
| broker_issuer | serve_broker_issuer | OwnerPort |
| watch_expiry | serve_expiry | attended owner's original expiry object |

The broker alone owns the existing authenticated Cloudflare mint API and passes the child bearer only to the isolated issuer via broker_issuer.seal_once. OwnerPort.open_once stays local. Launch privately with the existing broker and owner stderr sinks and no logging of payloads, tracebacks or process dumps. Do not let an owner channel loss stop the independent broker, issuer or watcher cleanup threads.

Each client takes the fixed connected socket and local pins. Each server takes those two values plus its local object. A false return, timeout, disconnect or missing reply cannot certify success. Keep the dedicated expiry service on the attended provision path. Its positive return proves only acknowledgement of retirement. The installed local.serve must still require separate independent certification from the protected Cutoff after retirement before reporting success. Never infer certification from a transport result. Account inventory, denial, signed source and independent session evidence, lifecycle supervision, approved custody startup and private plan approval remain separate prerequisites.

A separate watcher channel gives drain 150 seconds, with at most 120 seconds waiting for the sender lock plus the ten-second issuer drain. Stop is latched before waiting. A POST that already started may still record its authenticated ID, but cannot release the credential. No further broker provider call may start without 65 seconds remaining on its own bounded request, allowing the pinned 60-second curl limit. Revocation has a separate 300-second ceiling. Every ceiling is clipped by the original absolute deadline. No cutoff is extended. If any boundary is exhausted without a verified result the permanent hold remains. The independently enforced hard stop is still required.
