# Support grants from the console (#1534)

Source implementation; not a production activation receipt. c235hc (the
catalogue team-server in customers/c235hc.yaml) is the first proof target.
It uses the customer playbook, not the separate internal team host profile.

## Owners and boundaries

- An account Owner or Admin opens Support access on an agent card. The Worker
  reads the live Keycloak account role and the box/account relation from KV.
  Members, outsiders and another account's box cannot change a grant.
- The sole grant authority for an Arc Forge sign-in box is the Organization
  group /boxes/<box>'s support_grant attribute: JSON {until, granted_by,
  reason, at}. The Worker sets the author and time; the end is within seven
  days. End now stores until: null. No YAML fallback on these boxes.
- Stock Keycloak 26.8.1 group-by-path defaults to a brief response without
  attributes. Both readers explicitly request briefRepresentation=false.
  Organization group PUT supports attributes under the existing
  manage-organizations permission; no new credential or permission is needed.
- D1's existing backup_requests owner queues the fixed support job and records
  its job state. This is a box job, not a backup operation. It uses the existing
  authenticated runner pull/report API, timer, per-box serialization and host
  lock. The job re-reads Keycloak; the queued ask carries no grant authority.
  Failed jobs remain failed; a new console request is a distinct ask.
- The short support mode runs only the support tag, with base skipped. The
  usual preflight tag includes team disk provisioning and provider-secret
  reads; those are deliberately excluded. Support's own identity/CA/expiry
  assertions run before its writes. It changes only SSH trust, principals and
  its journal entry, not OpenClaw config, plugins, disks, backup or model keys.
  There is no new sudo rule. Internal maintenance/team profiles do not accept
  this mode; catalogue team-server boxes do.
- Access always offers the support-group certificate policy on the SSH app.
  The customer UI remains customer-only. The root-owned host principals file
  gates new connections and has stock OpenSSH expiry-time. Missing, malformed,
  ended, expired or over-seven-day authority renders an empty file. Failed
  Keycloak reads refuse the run, never substitute old YAML authority.
  The runner subtracts one second from the requested end because OpenSSH's
  integer-second comparison accepts the expiry second itself; this closes
  conservatively rather than accepting a connection after the requested end.

## What End now means

End now requests an empty principals file. It blocks **new SSH connections
once the short job succeeds**. An unreachable box, failed job or queued job
is not a closed gate. Automatic expiry rejects new connections on the host
without a job. Neither action terminates an established shell or an SSH
multiplexer; further channels on an existing authenticated connection can
continue. The disposable stock-sshd test proves this limitation as well as
fresh-connection refusal. Session termination would be a distinct security
operation and is not wired to this SSH path.

## Records and explicit remaining work

The console shows the requested grant, the last job state and the last ten
grant/end request events from account_audit. It never presents these as an
independent host-access observation. If Keycloak succeeds and the D1 write
fails, the request may have changed: re-read state before retrying. A later
full role run also reads Keycloak and can apply that saved authority.

A changed principals gate writes an arcforge-support journal event with box
ID and expiry. sshd's arcforge LogLevel VERBOSE records certificate identity,
session start and disconnect. security-agent already reads sshd by journal
identifier; this source adds arcforge-support to that same collector. This
is forwarding configuration, not evidence that a live Wazuh manager retained
an event. Existing Wazuh/agent owners must prove collection at deployment.

**#1534 is not fully closed by this source stage:** the console does not yet
query Wazuh or join SSH session starts/ends into a per-box who/when/duration
report. No Wazuh read credential, new API bridge or parallel event database
is invented here. The security-agent/Wazuh owner must supply that bounded
read/report contract. Grant/end request history is in D1; applied gate and
session events are in the box journal/Wazuh path, not falsely one unified log.

## Delivery dependencies (parent/operator owned)

1. Independent review, required CI, reviewed merge. Build the checked-in console
   bundle and apply migration 0013 through the console owner before the new UI.
2. Install the reviewed gateway tool shelf so the existing enabled box-job
   runner knows support; retain activation switches, Deploy records and locks.
3. Cut the selected SSH policy source through the **correct per-box customer
   state** for c235hc, with an admitted deployment route. Shared customers
   state is not a substitute. Coordinate the existing #1546/#1547 repair owner;
   do not start a duplicate role run or repeat a failed cut.
4. Apply only the reviewed SSH/support area and security-agent collector needed
   for this feature. This does not authorize an existing-box defaults rollout.
   Legacy email-code boxes still use their YAML host-expiry input and have no
   console grant route. Their UI is not opened to support.
5. Prove on c235hc from its administrator's console: grant, one completed job,
   a fresh support certificate connection, End now and a fresh-connection
   refusal; then natural host expiry without a job and retained events. Show
   any pre-existing session separately. No source test substitutes for this.

## Bounded first-box Access activation

The shared-state `1118 tofu-apply-customers` route cannot select a box
workspace. For c235hc only, the existing reviewed-apply owner accepts these
fixed certificate wires after the reviewed tools are installed:

- `1534 support-ssh-plan-c235hc SHA`: plan with the existing apply keys; prints
  addresses/counts only, no apply. This is not the read-only-key plan route.
- `1534 support-ssh-apply-c235hc SHA`: named-go, fixed 0 add / 1 update.

Both use `tofu/customers@box-c235hc`, the canonical per-state lock across the
whole saved-plan transaction, reviewed main source, installed-tool floor and
the existing per-state applied floor. The floor advances before apply, even
if the provider then fails. No older-commit override is admitted.

The one permitted update is the existing team-server SSH application: retain
the build policy at precedence 1 and add the existing support policy at 2.
The guard resolves that policy from the same saved plan. Any other field,
unknown value, resource, workspace, import, move, delete, replacement or
count refuses. Customer Control UI restrictions remain unchanged. A second
plan must be empty. Parent-owned Deploy #1557 retains activation and live
acceptance; source tests are not an activation receipt.

### Refused attachment shape

A policy-attachment refusal includes bounded `shape` JSON: list counts capped
at four, the first three entries' known field names/null fields, precedence
categories (1, 2, null, other), trusted support-ID match and first-entry
preservation booleans. IDs, arbitrary field names and values are never printed.
This is refusal evidence; policy values are not printed.

Cloudflare 5.27.0's [PoliciesModel](https://github.com/cloudflare/terraform-provider-cloudflare/blob/v5.27.0/internal/services/zero_trust_access_application/model.go#L236-L246)
includes seven optional fields beyond id/precedence. Deploy #1559's distinct
plan job `20261118T040846Z-4dc2b6d8` at reviewed diagnostic source
`f28c7b6cfe4205ba39420d90954a372964e6926b` measured precisely those seven
fields as null on both entries, with the build entry preserved and the new
entry matching the existing support ID at precedence 2. The strict new-entry
dictionary comparison caused the refusal; nothing was applied.

The new support reference accepts only the required trusted id and integer
precedence 2 plus absent or null `decision, include, name, connection_rules,
exclude, mfa_config, require`. No non-null value or other field is discarded.
The existing build entry is compared unchanged and requires integer precedence
1. No whole-list normalization occurs. The fixed plan scope, unknown-value
refusal, source floors and state locks remain unchanged. This is source proof,
not a successful live activation receipt; parent retains the distinct next job.

## Default-off managed-session cutoff (#1534)

The [managed socket and services](../../components/support-session/) are not
installed or enabled by a role. There is no network listener and the session
handler still defaults to `/usr/bin/false`. Ordinary SSH and the Console End
now job are unchanged. This is a cutoff for the managed path only, not an
established-session guarantee for the current SSH path.

The serialized `support` job still reads only the human `support_grant`
attribute and sends `closed` or `unbound` to the identity-checked role,
which removes `/run/arc-support.lease` if present. Neither decision stages,
starts or extends a lease. An unsuccessful read/job or unreachable host may
not withdraw the source; the independent local cutoff is still required.

### Console binding metadata (default off)

The Worker can annotate an explicit existing human grant PUT with `managed:
{instance, workload, profile}`. There is no managed-only grant or new Console
UI action in this slice. This variant still performs the usual human grant
and queues the same human support job. It is refused unless the Worker has
one exact `MANAGED_SUPPORT_ENROLLMENT` tuple (`account`, `box`, `instance`,
`workload`, `profile`) and the live account authorization and box mapping
agree. No binding is configured in deployment. Instance is a separately
assigned 32-character lowercase hex enrollment ID, not a box name or a
hostname; a rebuild must get a new instance ID. Workload and profile are
exact names, not globs or permissions by themselves.

The Worker generates a fresh generation on every bound PUT. It stores the
binding as a single `managed_support_binding` attribute in the same group
update as the unchanged four-field `support_grant`; plain PUT and End now
remove the binding. An authenticated Console read with `managed_generation`
compares the exact configured tuple and generation against a fresh full
Keycloak group read and requires a valid current grant window. It returns no
binding for missing, ambiguous, malformed, stale or mismatched state. The
response still reports `host_status: unverified`. It is a point-in-time
Console observation, not a workload-authenticated decision, lease, or host
closure receipt. No runner, signer, or host reads this metadata.

The synthetic host boundary uses a root-staged snapshot via `LoadCredential=`.
It is one ASCII line: 32 lowercase hex generation characters, Linux boot ID,
soft deadline and hard deadline (absolute `CLOCK_BOOTTIME` nanoseconds),
separated by single spaces and terminated by a newline. The guard refuses
missing, malformed, wrong-boot, elapsed and overlong snapshots. It reads the
copied deadlines once (maximum initial soft window: 27 seconds). Withdrawal
or atomic replacement of the source ends the current activation; the guard
does not reload or grant authority from a replacement.

At the earlier of the soft deadline and three seconds before the hard
deadline, the guard exits to start systemd teardown. The three seconds budget
includes two seconds of TERM grace and one second for manager propagation;
leases without that remaining hard-deadline budget never signal ready. The
previous code began teardown at the hard deadline itself, so a TERM-resistant
process could remain alive past it. The new budget is not a guarantee under
suspend, scheduling/manager stalls or unkillable tasks; `RuntimeMaxSec` is a
fallback, not an absolute hard-deadline guarantee. The socket is bound to the
lease, and accepted workloads run in separate non-root cgroups bound to the
socket. Work handed off outside those cgroups is not covered.

The [hosted synthetic job](../../.github/workflows/support-session-proof.yml)
uses a fixed handler and checks pidfds for both workloads and detached
children by the original hard deadline, rather than counting the stop request
or listener EOF as proof of exit. It also checks that an unrelated unit
survives. Removal, guard exit, manager stop requests and job success are not
closure receipts.

**Before enabling:**

- **Admission:** the existing authority must supply an authenticated decision
  for the exact enrolled instance, named agent, privilege and generation.
  The Console metadata check is not that decision. Keycloak group PUT has
  no compare-and-set here; before admission, prove ordering and fencing for
  concurrent re-grants, End now, and rollback. There is no production
  staging writer, generation check at connection
  handoff, least-privilege SSH handler or isolated per-grant signing. The guard
  checks snapshot syntax and boot, not whether the generation is authorized.
  Stage atomically under host serialization and drain prior connections before
  replacement; the current root-only synthetic socket is not admission.
- **Renewal:** no writer or renewal exists. A fresh, same-generation decision
  would need to extend only the soft deadline within the original hard limit,
  refuse stale/closed/mismatched decisions and fail closed on partitions.
  Restarting the guard is not renewal.
- **Receipt:** no authenticated per-generation host observation of listener
  closure and empty managed cgroups reaches Console or Wazuh. The integrated
  online End now, partition and process-deadline proofs remain outstanding.
