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
