# ClawRouter Access stack

The Cloudflare Access locks in front of ClawRouter, the one shared model
router at `clawrouter.arcforge.au`. The router Worker itself stays
hand-deployed by upstream's wrangler route; this stack holds only its locks.
A read-only check of the live rules comes first.

```text
staff    -> staff Keycloak + security key -> prod-forge-gateway (tailnet)
gateway  -> Access app "ClawRouter Console" (adopted, same ID and audience)
           /dashboard/*, /v1/session*, /v1/playground/*, /v1/admin/*,
           /v1/oauth/callback
           gateway service token followed by the router admin token
Samuel   -> private Staff SAML + YubiKey -> same console -> Worker role check
box      -> no Access app: every other /v1 path; the router checks the box's
           own router key, policy and budget
```

Samuel, 13 November 2026: only the high-level admin sign-in (the staff
Keycloak) and its security gateways may reach router admin and ownership. The
team server is a customer account, with the same tooling as any customer and
no infrastructure access. Every owner role, and every admin role on a serious
server, needs a YubiKey. Model calls use one router key per box. No upstream
request for a smaller admin token now.

The browser policy requires the verified private Staff provider, the exact
approved email and the Staff username. Public customer sign-in is excluded. With the browser policy disabled, staff reach router admin only
through gateway jobs, after their staff Keycloak sign-in with a security key.

| Resource | What it is |
|---|---|
| `cloudflare_zero_trust_access_service_token.gateway`, `..._policy.gateway` | The one service token that `platform-clawrouter` on prod-forge-gateway sends (#1167). 90 days. |
| `cloudflare_zero_trust_access_application.console` | The hand-built app "ClawRouter Console" (`var.console_app_id`), imported on the first apply. It keeps its five paths, ID and audience. Gateway access stays first and the Samuel-only policy is second. |
| `data.cloudflare_zero_trust_access_applications.all` | Read only: every Access app on the host (output `access_apps_on_host`; check `no_hand_built_app_on_host`, by ID). |

## Adoption history

- The first plan (#1196, 14 Nov 2026) found one hand-built app on the host,
  "ClawRouter Console", on the five upstream paths, with three hand-made
  policies (people, service tokens, Samuel's security key). This stack
  imports it, so its audience tag does not change and the router needs no
  new audience setting. The three old policies stay in the account,
  unattached, until a later delete.
- `adopt_console` is false only in the tests: OpenTofu tests cannot import.
- Staff SAML uses a browser redirect and POST. Keep Staff reachable only on the private network.

## Apply

Class `main`, from prod-forge-gateway, with a journal and Samuel's order
line:

1. Use the existing stack state and tokens (register row `clawrouter-access-stack`).
   Do not bootstrap or replace them for this change.
2. `sudo -n platform-tofu plan tofu/clawrouter-access`; the plan must match
   the journal.
3. `sudo -n platform-tofu apply tofu/clawrouter-access <main commit>`.
4. No hand step for the service token: `platform-clawrouter` reads
   `gateway_access_client_id` and `gateway_access_client_secret` from this
   stack's outputs at each run. The gateway holds only the router's own
   admin token (`clawrouter/admin-token`, placed with `place-key`). A replaced token (`apply -replace`) is used at the next run.
5. Proof on each door: a box key is refused on `/v1/admin`; a browser with no
   token is refused on `/dashboard`; the gateway job reads
   `/v1/admin/policies`; a box model call still works.

## Test

```sh
tofu init -backend=false && tofu validate && tofu test
```

## Samuel's private Staff sign-in

The reviewed `staff.auto.tfvars` selects the verified provider. Require the
protected email in both environments before planning. For rollback, remove
the activation input in reviewed source and confirm no environment override
re-enables it. Keep the service-token path throughout. The change
covers all five console paths including admin and playground. It does not
change box model authentication or give customers an admin role.

1. Check the existing app ID, audience, account, team callback and all five
   destinations. Verify the Worker admin email list explicitly includes
   Samuel, the admin domain list is empty and the user is enabled. Report
   only yes/no for these checks. Stop on a mismatch. Inventory all Cloudflare applications,
   WARP enrollment and account login before adding this account-wide
   provider. Stop if any other browser allow rule could inherit it.
   A service-token-only or bypass-only policy set has no browser allow
   rule. Verify every attached policy and its action before recording that
   exception. Stop on missing evidence or mixed rules. Recheck after apply.
2. In a reviewed Staff realm change enable clawrouter_console_enabled.
   Use the attended Staff admin token procedure and run
   `platform-tofu apply tofu/staff-keycloak <installed commit> --clawrouter-console-only`.
   Inspect the saved plan for exactly the Console client, empty default
   scopes and username mapper. Keycloak 5.10.0 can hide empty scopes in
   the text plan. For creation only, the guard accepts a known JSON null
   when the saved configuration explicitly sets an empty list. Stop on
   missing or unknown scopes. Repeat the same command for a verified
   no-op. After an interrupted readback, use that same scoped command
   and decline any write. Clear the admin token on every exit.
   Never retry with a full realm apply.

   The only permitted refresh difference is null becoming an empty
   list on the same default scopes record. All three resources must
   match with no planned writes. Check the fixed verification message.
   Any other drift stops the check. Keep browser access closed on any
   failure. Review the cause before retrying. If removal is necessary,
   check for dependents and use a separate reviewed rollback to disable
   the Staff client. Verify denial and continued gateway service access.

   Only the verified no-op can print a public state candidate. Its
   certificate map uses SHA256 fingerprints instead of provider key IDs.
   Keep it in the private operator channel. State can be stale. Stop if
   the candidate is missing or disagrees with fresh Staff metadata.
   Confirm the Staff user's immutable username, email, enrolled YubiKey
   and passkey-only client flow. The
   browser must reach Staff privately. Never publish Staff discovery or
   copy a service credential into Chrome.
3. Verify the active Staff signing certificate via the Staff owner and
   pin its public PEM as staff_signing_certificate in tofu/keycloak,
   which already owns Cloudflare identity providers. Use only
   `platform-tofu apply tofu/keycloak <installed commit> --clawrouter-provider-only`.
   Inspect one Staff SAML provider creation and its public ID output.
   Decline other changes. Repeat for a no-op and matching public UUID.
   Never use a full stack apply to recover from a refusal. The isolated
   check leaves unrelated state untouched and cannot certify that state.
   Recheck the pinned PEM hash in the guard and test on rotation.
   Verify the issued provider ID, private issuer, SSO URL, certificate,
   force authentication and staff_username in Cloudflare. Test the sign-in
   with the Staff YubiKey. Recheck unrelated applications before proceeding.
4. Only after successful readback, pin that exact public ID in reviewed
   source as local.reviewed_staff_idp and supply clawrouter_staff_idp.
   Use the existing protected TF_VAR_samuel_email input for the verified
   Staff address in both plan/clawrouter-access.env and
   apply/clawrouter-access.env. Use place-key under the operator runbook.
   Never copy a different stack's login without verifying the address. It must match the Staff username
   and organisation domain. Never publish the address in plan evidence.
   Check both plans independently. A successful preview proves only
   the plan input. The saved plan before approval checks the apply input.
   A missing email means no effective value reached the stack. Empty and
   mismatched values are separate refusals. Stop on any refusal. Do not
   print or replace the protected value. Confirm the provider input is
   active by checking for the Samuel policy, even on a no-change run.
   Review the plan for one allow policy and one in-place app change.
   Refuse service-token, path, audience, provider or other resource drift.
   Retain gateway access first. Use the existing journal and operator gates
   for each stack. No credential, session, assertion or private URL in proof.
5. Test Samuel's private Staff YubiKey sign-in and verify the session role
   is admin with the intended email. Check gateway reads still work. Check
   anonymous, customer and other Staff sessions cannot obtain any admin
   data. Test an unauthenticated model request still reaches router auth.
   No paid calls. Do not mark success on an HTTP redirect or shell alone.

On failure, revoke affected sessions and restore the gateway-only policy
by removing the activation input under a reviewed plan. Verify denial of
browser access and a successful gateway read. Disable the new provider
and client in reverse order after checking for dependents. For certificate
rotation, disable browser admission until the replacement is verified.

## Workspace migration for the Console and staging status

Keep the gateway, private Staff policy and all five Console destinations. The Workspace administrator manages two private groups. Use direct members and restrict who can change membership. Google can also send inherited membership.

1. Map only clawrouter-admins and clawrouter-viewers to clawrouter_roles on the pinned Workspace SAML connection. Preserve email and verify the shared Linode login. Confirm actual signed values and the existing private Staff username claim before switching workers.
2. With prepare_workspace_console alone expect three additions from the original state. Create two distinct reusable policies and the /workspace staging app. Stop on any existing app change. Verify Gateway posture, Workspace login method and security key MFA.
3. Bind the dedicated staging audience per scripts/clawrouter/staging/README.md. Verify viewer access and denial after removal while retaining admin membership. Restore the viewer after proof. Keep Staff /status available.
4. Verify the Console Worker role patch and policy withdrawal and forward repair before attaching the admin policy via attach_workspace_console. Confirm the audience and gateway read stay unchanged. Verify Staff and Workspace separately. Remove admin membership with viewer retained and verify admin denial, then restore after proof. End affected test sessions and verify both current and fresh sign-ins. Membership changes alone do not invalidate issued sessions. Never record assertions or run paid inference.
5. To withdraw detach the Workspace Console policy first, end affected sessions and verify original Staff and gateway access. Repair the Console Worker forward without restoring an older Worker over newer state. Withdraw staging status before removing preparation. Preserve the shared provider.
