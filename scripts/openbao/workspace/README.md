# Workspace sign-in pilot (#2847)

Source only. No command, active grant or credential ships here. Keep Staff login
and sign-in defaults unchanged. The jwt plugin runs an OIDC role.

The owner must supply an admitted exclusive operation and a private, authenticated
OpenBao client. Its read returns the data object and list returns keys. Reject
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
