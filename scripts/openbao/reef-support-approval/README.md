# Reef support plan approval

This directory prepares a separate native OpenBao approval for the saved
Reef plan. The setup owner must review and activate the settings before
the gateway enables the command. The files outside this directory continue
to own ordinary Staff sign-in and gateway role approval.

1. Enable the reviewed private Staff connection and verify discovery and
   token exchange from the named OpenBao voters. Use the dedicated Staff
   client `openbao-support-ssh-approval`. Its exact callback URLs are
   listed in the client and [OIDC role](oidc-role.json).
2. Use the approved OpenBao setup session. Create the separate
   `oidc-support-ssh` mount for the Staff issuer and ES256 signing key.
   Supply the client secret through its approved handoff. In the
   `support-ssh-approver` role, replace `UNCONFIGURED` with the approved
   Staff account's signed Keycloak subject. Keep the passwordless passkey
   flow, fresh login, and OpenBao browser confirmation enabled. Bind the
   subject on this mount to a dedicated OpenBao entity with no inherited
   permissions. Add only this entity to `reef-support-approvers`.
3. Install the ACLs as `reef-support-approver` and `reef-support-requester`.
   Use KV v2 at `reef-support` for non-secret job markers. Use a short-lived
   gateway requester with the requester ACL only. Keep its token in the
   root-only file `/run/openbao-reef-request/token`. Use the supported
   Agent file sink if it is qualified for this role. The gateway's
   root-only `/etc/arcforge/platform/reef-support-approval.json` contains
   only `staff_entity_id`, from the approved OpenBao entity. Both files
   need mode `0600`. Ordinary Staff tokens cannot use this approval.
4. Qualify the role with `sudo -n platform-role-direct
   reef-support-approval-check <main-commit> <journal> <plan-sha256>` from
   Samuel's hardware-key SSH session on the pinned production gateway.
   Keep `platform_reef_support_apply_enabled` off during qualification.
   The check verifies the saved Reef file and state and uses the same
   Staff flow and policy checks as the apply. It proves that OpenBao
   refuses a second unwrap of the approval. Its approval record names the
   check operation, and the command stops before loading provider write
   keys or applying the plan.
5. Use two different journals and require a fresh YubiKey touch for each
   in the same browser. Keep the two `checked` receipts and verify that
   their request hashes differ and both record `spent_wrap_refused`.
   In another journal, sign in with the authorized test account that
   lacks the approval role. Record the browser's account rejection and
   the matching gateway request ending without approval. OpenBao 2.7.3
   can leave the gateway polling until expiry after a browser rejection.
   For the separate expiry check, let an unopened request reach its
   printed deadline and retain its `expired` receipt. Only then use the
   separate reviewed gateway cut to enable
   `platform_reef_support_apply_enabled` for the named pilot.

## Operator flow

The gateway rechecks the saved file and shared state before opening a
prompt. It shows the target, reviewed commit, job, plan checksum, and
deadline in the pinned terminal. Open the fresh Staff sign-in link from
that terminal. Check the OpenBao callback confirmation and use the
YubiKey when Keycloak asks for it.

The gateway starts a new built-in direct callback flow after it creates
the waiting request. It accepts only the token from that flow and uses
it for the exact waiting OpenBao accessor. It revokes the Staff token,
then verifies and unwraps the matching OpenBao approval. The provider
job rechecks custody and current shared state under the Customers lock.
It consumes the plan in durable custody before loading write keys, and
uses the saved file with the OpenTofu backend lock.

If the result is uncertain after the durable claim, keep the claim and
use a read-only reconciliation before reviewing another plan.

[OpenBao direct callback mode](https://openbao.org/docs/auth/jwt/#redirect-uris) ·
[OpenBao role settings](https://openbao.org/docs/api/auth/jwt/)
