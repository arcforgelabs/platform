# Attended session lifecycle

This library supervises one already approved local job. Installing these files
alone gives nobody access. The deployment, authenticated publisher, operator
transport, external reservation and Staff authorization are separate dependencies.

## Supervisor contract

1. Reserve the machine externally **before** publishing a lease. Retain the
   reservation through crashes, loss of contact and failed reads. Record the
   job, operator and reason outside the guest.
2. Stage private enrollment, the current boot binding and an authenticated
   publisher. The reservation reader must return a fresh authoritative decision
   for this job. Never construct a permit from terminal input.
3. Call `start` once. An active listener indicates readiness only. The terminal
   checks the original decision and admission deadline again at connection.
   Renewals may extend the soft deadline within the original hard limit.
4. On any exception, interrupted startup, disconnect, revocation or expiry,
   withdraw the upstream grant, stop renewals and call `close` for the original
   job. A supervisor must also reconcile unfinished jobs on restart, including
   failures before the first local write. Never repeat a start to recover.
5. A stopped report covers only the two local services and local applied
   marker. Verify upstream withdrawal and the end of the actual operator
   session independently before logging closure and releasing the machine.
   Keep the reservation if proof is incomplete.

When runtime files disappear, ordinary closure fails. Only the supervisor
reconciling the original job after an independently confirmed reboot may use
`after_reboot=True`. It checks the recorded prior boot against the current
kernel boot and still requires both services to be stopped. Missing records
require manual reconciliation. Never clear markers to admit another job.

## Offline checks

Run `python3 -B -m unittest test_staff_terminal test_host_manager` in this
directory with root-owned disposable fixtures and TEST_SSHD pointing at an
isolated OpenSSH parser. Service control and terminal connections are simulated.
Use `systemd-analyze verify ./arc-staff-terminal@.service ./arc-support-lease@.service`
to check the unit files. A real connection and cutoff still require separate
verification on a disposable host before activation.

## Supervision and recovery

`supervisor.supervise` coordinates the local manager with the external owner.
Its inputs are internal services. No operator-supplied object or network
request may implement the owner, clock wait or connection callback.

The owner must durably and atomically consume one dispatch against the exact
reservation. Only a confirmed first claim can open or close the session in
this loop. Duplicates and missing replies cannot claim cleanup. The owner
must reconcile an interrupted claim independently without a second start.

Readback must come from fresh, authenticated sources for the same decision.
An active TCP listener, a request receipt or a stale connection flag cannot
confirm operator attachment. Use a monotonic local wait and bounded reads.
The lease guard remains responsible for independent cutoff on loss of contact.

The owner must condition withdrawal, publisher shutdown and disconnect on
the original job. Finish must atomically verify the reservation is unchanged,
record closure and release it. Any uncertainty keeps the external reservation
held. Recovery calls `reconcile` for an independently identified unfinished
job. It cannot create a listener.

Run `python3 -B -m unittest test_staff_terminal test_host_manager test_supervisor`
with the same isolated parser and fixture requirements as above. The tests
supply a synthetic owner. No production owner, route or grant is installed.

### Same-boot evidence

The trusted private adapter can call `supervisor.host_readback` on its
reserved permit. It returns five state fields only. Verify the machine and
job independently, measure freshness from before the read and bind the
result to the full authenticated reservation before reporting to the gateway.
An exception means there is no usable evidence. Never substitute an empty
report or infer a connection from an active listener. A changed boot needs
the separate reboot reconciliation procedure. No network service is added.
