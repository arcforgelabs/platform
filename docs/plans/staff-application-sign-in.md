# Staff application sign-in

Related: #727, #848, #846. Source implementation of the approved identity design, 7 November 2026; not live acceptance.
Samuel selected this design and authorized implementation with all accepted fixes
at 00:50 Adelaide on 7 November ("impliment now with all the fixes").
This supersedes the earlier issuer-choice hold, not independent review, CI or
operator activation gates. Arc owns production delivery; this source records no
completed production mutation.

## Authentication is not authorization

Selected route: reuse the existing Arc Forge sign-in connection.
This uses Linode application identity, not Google privileged infrastructure identity.
Google staff Keycloak protects infrastructure and stays private.
Do not expose its endpoints to make Cloudflare OIDC work.
Keep existing samuel@ private staff/master accounts and breakglass/machine routes.
identity@ is not added to private Keycloak or the public staff roster. His NETWORK
login proposal does not identify a provider, enrollment scope or network grant;
leave network mappings/policies untouched until that bounded decision is made.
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
Public staff lifecycle is now owned by tofu/keycloak/staff.tf, through the existing
platform-keycloak realm operator route (see its README). The roster defaults empty;
source support is not completed enrollment. Access/origin grants remain separate.
The user profile makes email/username administrator-editable only. **The separate
Tier-0 infrastructure-admin realm remains private**, with no Cloudflare connection,
new public route, duplicated application-login client or Linode/OpenBao access change.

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
auth-server adapter is added; the internal runtime configuration is hardened below.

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
The internal recommended profile now configures an unassigned zero-scope default;
customer profiles retain their existing observer contract deliberately. Staff get
explicit WS identityScopes but require durable profile roles for HTTP and WS.
Thus neither a missing scope header nor an email allowlist establishes a role.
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
   existing profile and its explicitly provisioned member role (no other-session
   visibility), and only the reviewed support administrator profile. Verify
   WebSocket reconnect and the widget origin without
   opening UI or worker bypasses.
6. Prove no public host listener, forged/missing/expired/wrong-audience Access JWT
   rejection at the validating boundary, backup/restore and required memory plugin
   behavior. Record revision and redacted evidence in #848/#727. Full-build/Crabbox
   tests remain on the existing human hold; do not imply they ran.
7. RoboForge repeats this admission contract after its single-owner edge/runtime
   wiring lands. Aegis source proof is not RoboForge or staff-realm completion.

## Source evidence

The original issuer-guard red/green and unchanged-customer assembly evidence is
retained in PR856 history at d85df2b. This repair adds the focused owner tests
and release-only real Keycloak regression below. PR856 Evidence records the
exact repaired commit, commands, timings, failures and skipped live checks.

Run OpenTofu 1.13.1 init -backend=false -input=false -lockfile=readonly, validate
and test -json -verbose in tofu/keycloak and tofu/maintenance-gateway. Reuse the
unchanged shared-edge/customer proof only when its inputs match. Run the existing
maintenance assembly checker against the synthetic maintenance/customer JSONL.
Run the existing internal-profile and stock-beta schema checks, role-provisioning
regression, fixed-controller/wrapper tests, secret register, format and diff checks.
No production/Crabbox/full-build acceptance is implied.

## Rollback

Retain an authorized private operator path before any access change. On failure,
stop activation and remove/revert only new app routing or restore the last reviewed
application configuration through the same owner and Deploy route. Do not roll
back to private-realm integration, OTP, broad-domain or IdP-only admission. Preserve
customer sign-in and private Tier-0 access. A revert is reviewed code, not a console
workaround. No state, credential or database rewind; no implicit destroy. New staff
writes require current-generation backup/restore, not an old database snapshot.

## Accepted review findings and fail-closed boundaries

The fresh Claude source review at d85df2b was input, not a proof of a product
bypass. Each finding has this disposition in the repaired source:

1. **Email ownership — fixed at the existing owner.** profile.tf installs stock
   Keycloak user-profile permissions: users can read but cannot edit email or
   username. Names remain user-editable. Registration/uniqueness/verification are
   retained, not substituted for ownership. All administrator email changes must
   re-establish ownership; never mark an outside address verified by assertion.
   A real isolated Keycloak 26.8.1 + provider 5.10.0 test reproduced the default
   account-API edit to an unused pre-allowlisted address, then applied unchanged
   production profile.tf and proved the edit could not change the verified email
   or a fresh token. This does NOT claim the old unverified address passed Access.
   Exact-head review then found that the initial full-profile PUT dropped stock
   validation/required/group fields and unknown extensions. The repaired owner
   requires a complete reviewed live schema as application_user_profile_json; no
   stock or empty fallback exists. It retains adopted stock rules, extensions and
   supported annotations, changing only email/username edit permissions. Missing
   adoption or unsupported JSON fails closed. See the Keycloak README for native
   provider representation limits and fresh-baseline/drift review gates. No live
   baseline was acquired here, so production realm plans/applies remain blocked.
2. **Staff lifecycle — code-owned, enrollment still an operator stage.** staff.tf
   creates only reviewed individual application staff identities, with no initial
   password, emailVerified override or infrastructure grant. The immutable email
   is the map key/username; prevent_destroy rejects rename/removal. Revoke by
   retaining the entry with enabled=false. Keycloak owns completed verification
   and required actions, so apply does not reset them. Never recreate an existing
   person to resolve a conflict; reconcile its original UUID with the owner.
3. **Origin role — hardened for internal hosts only.** Unknown profiles get no
   scopes, no agents and no other-session visibility. Members cannot see other
   sessions. Reviewed staff receive explicit identityScopes, not an invented
   email-to-role map. Stock users.setRole provisions the verified durable profile;
   the role installs a private loopback reconciler through the existing operator
   deployment. It maps exact unique email aliases from users.list to durable IDs,
   refuses missing/merged/shared/system profiles, grants roles via users.setRole
   and revokes stale roles before grants. No password is sent in argv. First
   sign-in establishes profiles; rerun the fixed apply, never broaden the default
   to bootstrap. Live acceptance remains required. Customer
   defaults/roles are intentionally unchanged. See the pinned schema/source proof.
4. **Guest expiry/revocation — safely disabled, NOT implemented guest passes.**
   No reliable existing absolute-expiry owner with active Access, Keycloak and
   origin WebSocket revocation was established. No timer/daemon was introduced.
   Aegis accepts only explicit individual Arc Forge staff addresses, excluding
   identity@; neither that suffix nor authentication itself admits anyone. No
   guest roster/grant/role is enabled. A future named collaboration surface must
   first demonstrate an absolute deadline that cannot renew, removal at Access
   AND origin, Access token/session revocation, Keycloak logout, live WS closure
   and denied reconnect. Repeating a plan, inert expires metadata, an 8h/24h
   session, or a manual reminder is not this mechanism. Until a reliable owner
   and those negative proofs exist, guest activation remains blocked.
5. **Group namespace — safe companion, legacy compatibility bounded.** group_paths
   carries full paths in ID/access/userinfo tokens and is available to Access.
   New consumers must compare the complete path, never a suffix/display name.
   The legacy flat groups claim remains solely to avoid an unapproved customer
   contract break. Source searches found no group-based admission in current
   gateway-edge/customers; console main c04ea6a uses explicit email/domain listing
   and merely declares an unused groups field. No group-grant caller was silently
   switched. Authenticated deployed policy inventory is still an operator gate;
   any live legacy group gate needs a separately reviewed full caller migration.
6. **Domain admission — internal denial, customer compatibility preserved.** The
   shared customer module/console still support their approved email-domain
   behavior; this is not removed or claimed globally safe. Maintenance has no
   domain input/grant and its assembly proof requires email-only rules. Customer
   status, tenant membership, flat groups or another account at the same domain
   never grants Aegis access. Prove denial with a non-allowlisted account.
7. **Bootstrap management — reviewed migration source, not live retirement.**
   Follow tofu/keycloak README through the fixed platform-keycloak operations.
   The durable client is realm-scoped; preserve private recovery before retiring
   the temporary master bootstrap. No live secret/client was removed in this PR.
8. **Aegis effects/recovery — closed boundary retained.** The existing operator
   wrapper refuses dispatch, repair-public-identity and approve operations. It
   grants no new Aegis principal or dispatcher rights. Before admitting any
   effectful operation, its existing dispatcher/mint owner must obtain private
   staff/OpenBao approval at the point of each effect, not merely at app sign-in.
   Private Tier-0 AND public-realm recovery must permanently work without an
   arcforge login. No general dispatch framework or recovery dependency is added.
9. **Ownership/state — this plan, owner READMEs and PR856 are the source record.**
   Private staff/master and public application subjects sharing an email remain
   distinct. No rename/identity merge, identity@ enrollment, network mapping,
   customer self-service invitation product or third identity service is implied.

### New focused proof

Use the pinned OpenTofu init/validate/test commands above in tofu/keycloak too.
The existing deployment-controller test covers the closed maintenance command
boundary. The separate real-runtime regression is release-only, not a broad CI
build: initialize tofu/keycloak with the locked providers, then run
KEYCLOAK_HOME=<existing Keycloak 26.8.1 distribution> JAVA_HOME=<existing Java 21>
TOFU=<OpenTofu 1.13.1> python3 -I scripts/keycloak/test-profile-local.py.
It copies the runtime into temporary isolated storage, binds loopback, uses only
synthetic users and cleans up the process/state. Its startup cost is justified
by exercising the actual account API and production user-profile provider, not
a mock permission implementation. No production/Crabbox test is implied.

Local repaired-source results (synthetic data only): Keycloak mock owner 17 pass
(9.53s, including missing-adoption/unknown-extension/unsupported-shape guards); maintenance 18 pass (13.42s with GOMAXPROCS=2, GOMEMLIMIT=128MiB);
customers 6 pass (8.38s); maintenance assembly and nine retained state moves pass.
The new guest-denial test against unchanged d85df2b variables fails specifically
with Missing expected failure (15 prior runs pass), not a setup error.
Internal profile 5 pass (21.78s, actual Ansible tasks/merge); private role mapping
and credential-containment 3 pass (0.21s). Two rendered variants pass the existing
stock beta core schema; invented email-role assignment is rejected (3.50s).
Fixed Keycloak wrapper tests: 30 shell checks (1.47s), 5 controller tests (0.04s).
Maintenance controller: 10 pass (0.035s). Secret register: 54 rows; 12 expiry tests;
box policy: 32 directories, zero problems; 33 policy and 2 retired-IP tests pass.

The final real Keycloak regression passes in 65.10s, including enrollment/repeat apply,
UUID-preserving disable, prevent_destroy denial, durable realm-client audit writes
and denial of master access/realm creation. Its additional preservation check
compares the complete actual stock+synthetic-extension profile before/after PUT
and after repeated applies: only the two identity edit permissions change
(validator scalar string normalization and group set ordering are canonicalized).
Username length/IDN-homograph validators, first/last required rules, metadata
group, extra attribute/group, nested annotations and unmanaged policy survive.
That check fails against 013b23a at the intended preservation assertion (60.42s),
not setup. The initial management proof exposed a real missing manage-events
grant in the first management candidate; that candidate fails at the actual audit
API, and the four-role candidate passes. An earlier isolated Keycloak setup timed
out at 90s; retaining the same deadline while using a fresh private H2 file and
bounding JVM CPU threads resolved that setup cost. No test assertion was weakened.

A separate attempted isolated stock Gateway HTTP/WS proof was stopped by the
host memory bound (1636 MiB observed); all its processes were confirmed gone and
the existing host Gateway was untouched. It is NOT a passing RPC, login or role
revocation proof. One later unconstrained provider test also hit the host memory
bound; the final Go-memory-bounded owner run above passes unchanged assertions.
Production mail/enrollment, live role RPC/HTTP/WS and recovery remain explicit
activation gates. The new head still needs independent review and required CI.

Simplification: this is the smallest coherent staff-security stage across the
accepted ownership/lifecycle/role/management findings. It reuses the two identity
services, one stack and existing operator/runtime owners. No guest-pass engine,
expiry daemon, new realm, customer invitation product or broad dispatcher is added.
