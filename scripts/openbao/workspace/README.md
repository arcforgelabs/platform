# Workspace sign-in pilot (#2847)

No command, active grant or credential ships here. Keep Staff login
and sign-in defaults unchanged. The jwt plugin runs an OIDC role.

The owner must supply an admitted exclusive operation and an authenticated
OpenBao session. The production adapter supplies the fixed client. Its read returns the data object and list returns keys. Reject
non-success, incomplete replies and redirects. Never log bodies or credentials.
Limit reads to sys/auth and the pilot config and role, plus listing pilot roles.
Allow writes only to sys/auth/oidc-workspace, its config and workspace-check role.
Limit deletion to that mount. No policy, alias or existing mount writes.

The owner journal must bind the reviewed client, Google subject, reader, direct group, service
account and its key ID to a single attempt. Verify the original Google credentials
before entry. Reject any mismatch with these independent pins in begin
before the first write. Persist begin before creation and record_mount before configuration.
Keep the exclusive lock through readback. After any error, stop and reconcile
the journal and server audit before another attempt. If creation lacks a receipt,
require independent ownership evidence before any removal. A label is insufficient.

Use the internal Google web client with only http://localhost:8250/oidc/callback.
Permit only admin.directory.group.readonly and admin.directory.user.readonly
for the directory service. Confirm the dedicated reader exists with minimal
directory rights before issuance. Never substitute the super administrator.
Check direct membership in the pinned pilot group and verify group identity
before opening the window. No existing aliases, mapped policies or nested groups.

Check Google sign-in from the installed CLI without storing its token. Verify
the intended entity, no inherited policies, no business rights and a five-minute
ceiling. Verify nonmembership denial, loss of membership and directory failure.
Verify Staff sign-in remains usable. Keep privileged operations on Staff with
fresh PIN and touch. No promotion under this change.

For withdrawal, stop sign-ins at the client, revoke and verify issued accessors
and leases, and check for unrelated roles or ownership drift. The independent
owner must authorize_removal only against the stored accessor and UUID for
this attempt under lock. Verify mount absence, reconcile test identity remnants,
remove dedicated Google resources and verify the original Staff path. The
removed receipt covers mount readback only.

## Production owner adapter

Call workspace_owner.execute only inside the admitted owner process under
the shared Platform OpenBao operation lock in exclusive mode. The caller must
verify and consume the independent action approval, release and digest before
entry. Obtain the session and private payload from the protected owner channel.
No CLI, recovery action, account provisioning or credential issuance is included.
Suppress all tracebacks and HTTP debug output in the owner process. Close and
verify the owner session on every exit. Never put secrets in arguments or logs.

Bind the original Google group ID and address in group_record, the approved
cluster ID in cluster, and the immutable release in source. Use the module
digest function for commitments. The order also identifies issue 2847, action,
node number and the start and end in Unix seconds, at most five minutes apart.
For install, bind package to the complete private input object and pins to the
ordered begin arguments. Verify all Google inputs independently. Use a root-only
0700 workspace-2847 directory under /var/lib/platform-openbao on the single
authorised gateway. Preserve it between operations. Never recreate an empty
directory to repeat a failed operation.

For withdrawal, the independent owner verifies the recorded mount, group,
current roles, configuration and any remaining access first. Pin installation to
the original order digest and identity to the digest of the accessor and UUID.
Submit no Google inputs. Use separate explicit withdrawal admission. Stop on
lost receipts, an expired window, partial writes or leadership changes. Never
infer successful sign-in or session cleanup from the configuration receipt.

### Workstation delivery and independent closure

Use private2847.install inside the attended owner process. Supply the verified
Google web client object and directory credential in memory. Independently
confirm their IDs, the immutable user subject, the Google group ID, cluster,
leader and private review digest before the five-minute order. Deliver the
packet once to the private input pipe of the approved non-PTY launcher after
the exact Staff approval. The owner supplies the separate ceremony input.
Never use a terminal, file, clipboard or shell argument for either line.
Packet preparation does not open the kit, launch SSH or grant authority.

Keep the returned rollback fingerprint with the installation order digest in
the private Deploy record. This is a commitment to the accessor and UUID.
Failure or lost output requires reconciliation, never a second installation.
Independent withdrawal still compares the live identity to both the order
and the original root-only journal. The receipt does not prove removal.

After the window closes, use audit2847.checks with the original UTC epoch
seconds and elected voter. Run both instant queries against the named
Grafana datasource at the returned end time. Use complete aggregate responses
keyed by query name for verified(). Keep token labels in Loki. Require an
exactly matching gateway success receipt and a single exclusive installation.
Check the three successful writes and subsequent self-revoke and denied lookup
in order for the same masked session. An empty, incomplete, ambiguous or
unavailable result leaves the mount on hold. Do not infer login or effective
permissions from this check. Do not repeat an operation to get evidence.

The Windows owner calls private2847.send_once with the previously confirmed
release and digest, the action and its authenticated private continuation.
The sender selects the matching installed command only after checking the
sealed order against this action. The default is install. Keep the workstation
attended until exit. A local timeout cannot confirm a remote stop.

For a separate withdrawal, first stop sign-ins, reconcile issued tokens,
and verify that the dedicated mount still has no unrelated roles or grants.
Call withdraw2847.prepare with the original install order (without inputs),
its digest, the private two-item receipt [installation digest, fingerprint],
the current independently verified accessor and UUID, original cluster and
group, and a fresh owner review, leader, release and time window. Never derive
the current identity from the receipt. Check action withdraw and the exact
new digest under a separate approval. Pass action="withdraw" to send_once,
audit2847.checks and audit2847.verified. Expect one deletion at the dedicated
mount followed by self-revocation and denial. Check absence and Staff access
independently. Do not pass a client or directory credential for removal.

Both actions require the supervised owner's original private input provider.
The sender cannot supply or grant this authority. No other job may provide
a fallback. A missing receipt, unverified provider or failed audit requires
reconciliation before proceeding.
