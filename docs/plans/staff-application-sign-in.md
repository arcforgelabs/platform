# Staff application sign-in

Related: #727, #848, #846. Source design, 6 November 2026; not live acceptance.
Samuel approved completion work at 22:56 Adelaide on 6 November.
The identity choice remains open after his clarification at 23:48 Adelaide.
Astra reviewed head 8712f7e and found that this plan treated that choice as settled.
Keep merge and deployment held until Samuel selects the application identity route.
The earlier bootstrap audit did not approve this exact issuer choice.

## Authentication is not authorization

Proposed route: reuse the existing Arc Forge sign-in connection.
This proposal uses Linode application identity, not Google staff identity.
Google staff Keycloak protects infrastructure and stays private.
Do not expose its endpoints to make Cloudflare OIDC work.
If Samuel requires Google staff identity for Gateway login, review that different design first.
The source below implements only the proposed application route.
Its owner is tofu/keycloak: the public application realm serves both staff and
customer organizations, disables registration and requires verified email. The
confidential cloudflare-access client uses authorization code and PKCE S256.
The selected connection must have these exact endpoints:

- Authorization: https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/auth
- Token: https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/token
- Signing keys: https://accounts.arcforge.au/realms/arcforge/protocol/openid-connect/certs
- client_id = cloudflare-access, pkce_enabled = true, email_claim_name = email,
  scopes including openid and email.

The operator passes the reviewed connection ID. A mutable display name is not
identity. tofu/maintenance-gateway/edge.tf blocks a plan unless that ID matches
this contract, including rejection of the private infrastructure issuer.
No staff accounts or privileges are invented by this change. Enrollment uses the
existing application-realm owner and verified email process. **The separate
Tier-0 infrastructure-admin realm remains private**, with no Cloudflare connection,
new public route, client duplication or Linode/OpenBao access change.

Aegis authorization is a non-empty list of individual staff email addresses.
The support email must already be in that list. Both Access policies refer to
email groups, not an IdP-only allow or a whole domain. Using the same issuer as
customers does not admit customers to an internal app.

## One edge and one runtime owner

The shared tofu/modules/gateway-edge owns tunnels, DNS, Access and backup buckets.
The maintenance root composes that owner for Aegis and verifies the application
connection. Existing customer callers and all nine customer state moves remain
unchanged; do not impose new guards on their working login paths.

The work-gateway stack remains the only bare-metal owner. Later RoboForge wiring
must call the same edge module and enforce the same selected-ID/OIDC and explicit
staff-email contract at its root. Reuse the existing role and internal-host
handoff; do not create a second server stack or put an internal host in customers/.
RoboForge edge/runtime/controller registration remains a deployment prerequisite,
not completed by this Aegis identity repair. No Vultr, disk or spend change.

The runtime owner stays ansible/roles/openclaw-gateway. Preserve loopback binding,
strict trusted-proxy with explicit loopback opt-in, Access assertion presence,
matching allowUsers, support identityScopes and scoped native device auto-approval
(read/write/approvals/questions, not administrator). Cloudflared verifies the
Access JWT for the configured team and application audience. Header presence
alone is not cryptographic JWT validation. This role has no Caddy validator;
do not treat a validator installed elsewhere as proof for a fresh Aegis host.
The widget origin remains the separate public empty renderer shell. No runtime
code changes in this slice.

## Supported upstream route

Checked 6 November 2026 against current upstream docs:

- [Cloudflare Tunnel and Access](https://docs.openclaw.ai/gateway/cloudflare-access):
  supported loopback + Access + trusted-proxy topology. OIDC identity is verified
  through Access and its email must match the authenticated user header; existing
  profiles resolve by verified email/linked alias. Failed verification must not
  fall back to unverified email matching. Keep email ownership with the IdP.
- [Trusted-proxy auth](https://docs.openclaw.ai/gateway/trusted-proxy-auth):
  the proxy and private listener are the trust boundary; trusted local workloads only.
- [Production multiplayer](https://docs.openclaw.ai/start/multiplayer#production-deployment):
  profile/role provisioning is distinct from Access admission.
- [Dashboard architecture](https://docs.openclaw.ai/web/dashboard-architecture):
  separate public empty widget renderer shell, not a public UI/API bypass.

The published beta was 2026.11.5-beta.1 at the source check. Its strict schema
has no general Gateway OIDC mode. Use the existing trusted-proxy route.
Optional cloudflareAccessOidc serves personal GitHub identity mapping, not staff
admission. Leave it unset for ordinary staff email sign-in.
Pinned evidence: [Cloudflare identity](https://github.com/openclaw/openclaw/blob/v2026.11.5-beta.1/docs/gateway/cloudflare-access.md)
and [trusted proxy](https://github.com/openclaw/openclaw/blob/v2026.11.5-beta.1/docs/gateway/trusted-proxy-auth.md).
Resolve the beta again before installation. Record the installed version.

Device enrollment limits and identityScopes do not govern all HTTP access.
The beta starts with trusted-client scopes when x-openclaw-scopes is absent.
It then applies applyHttpOperatorRoleScopeCeiling to those scopes.
The internal golden profile configures observer as the default role.
Thus the missing header alone does not establish observer-to-administrator access.
Verify the profile assignment, role ceiling and each enabled HTTP route before activation.
Missing role rules, owner authority and shared-secret access need separate checks.
Client-supplied scope headers must not increase access.
Pinned source: [HTTP role ceiling](https://github.com/openclaw/openclaw/blob/v2026.11.5-beta.1/src/gateway/http-auth-utils.ts#L682-L718).
Browser sign-in also does not prove native Linux sign-in through Access.
Test the native client separately. Do not open an Access bypass to make it work.

## Rollout and acceptance gates

1. Independent exact-head review, focused proof and required CI; protected merge.
   Arc owns publication/deployment through the existing protected route.
2. Deploy #855 already installed the encrypted maintenance state key. Do not
   generate or install it again. Prove decryption through the authorized
   prod-forge-gateway route. Mint/place scoped credentials with a Deploy record. Confirm the
   existing connection ID and non-secret config against the endpoints above.
   Never print its secret. Verify intended staff already have verified application
   identities; a customer organization does not grant staff access.
3. Supply that ID, reviewed staff emails and support subset through protected inputs.
   Require a scoped plan with only intended maintenance resources and exactly that
   IdP. No IdP/client creation, private realm exposure, customer policy change or
   Haven ingress migration. Before applying to existing customer state, require an
   authenticated no-change customer plan.
4. Apply the reviewed plan through platform-tofu. Complete host/runtime install,
   tunnel/scoped backup handoff, certificate/dispatcher enrollment and beta checks.
   Keep operator bootstrap available until acceptance.
5. In fresh sessions prove intended staff can sign in through OIDC; an authenticated
   non-allowlisted application account is denied; OTP/other providers cannot enter.
   Unknown/wrong issuer/client/no-PKCE IDs fail planning. Confirm the intended
   existing profile, observer/member non-admin status and only reviewed support
   administrator scope. Verify WebSocket reconnect and the widget origin without
   opening UI or worker bypasses.
6. Prove no public host listener, forged/missing/expired/wrong-audience Access JWT
   rejection at the validating boundary, backup/restore and required memory plugin
   behavior. Record revision and redacted evidence in #848/#727. Full-build/Crabbox
   tests remain on the existing human hold; do not imply they ran.
7. RoboForge repeats this admission contract after its single-owner edge/runtime
   wiring lands. Aegis source proof is not RoboForge or staff-realm completion.

## Source evidence

At base 760fd27193a6d0294e19b3e1de1e705b7ae29f81, the original six
maintenance mock plans passed while admitting arbitrary OIDC/SAML configurations.
The new owner regression with unchanged base production source fails at
wrong_issuer_is_refused: Missing expected failure. This is a guard failure,
not setup failure. The repaired owner passes all 15 plan runs (9.72 seconds).
The complete mock plan is needed to exercise the actual provider-schema root
precondition; this is security configuration proof, not a test-only surrogate.

With OpenTofu 1.13.1, run init -backend=false -input=false -lockfile=readonly,
validate and test -json -verbose in tofu/maintenance-gateway,
tofu/modules/gateway-edge and tofu/customers. The latter suites pass 3 and 6
runs (1.52 and 4.58 seconds). Then run:

    python3 -I tofu/maintenance-gateway/tests/edge-contract.py MAINTENANCE_JSONL CUSTOMER_JSONL

Assembly proof passes: exactly the chosen IdP, two explicit staff emails, the
support subset, group-only allow policies, narrow sensitive handoff and nine
retained customer state moves. Injecting a login-method grant into the synthetic
plan makes the assembly assertion fail at Only the email group grants admission.
Shared module/customer source was not changed.
Format and diff checks pass; box-policy reads 32 directories with zero problems.
All 33 policy tests and two retired-gateway-IP tests pass. pr-simplify retained
one decision owner: no new module, service, client, provider resource or runtime
adapter. Required growth is the exact root guard, denial cases and rollout gates.

No authenticated provider plan/apply, live sign-in, host build, JWT runtime test,
full-build/Crabbox test or production acceptance was run. Required CI, independent
review, credentials and live acceptance remain separate delivery work. The tests
contain synthetic identity/provider data only, never customer details or secrets.

## Rollback

Retain an authorized private operator path before any access change. On failure,
stop activation and remove/revert only new app routing or restore the last reviewed
application configuration through the same owner and Deploy route. Do not roll
back to private-realm integration, OTP, broad-domain or IdP-only admission. Preserve
customer sign-in and private Tier-0 access. A revert is reviewed code, not a console
workaround. No state, credential or database rewind; no implicit destroy. New staff
writes require current-generation backup/restore, not an old database snapshot.
