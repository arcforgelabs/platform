# Maintenance gateway: Aegis

Related: platform#848. This stack owns only prod-arc-maint-01.
It does not import, resize, delete or otherwise change Haven.

The shared gateway-host module creates a 4 GB Linode, its inbound firewall and a one-use join key.
The base price is US$24 per month. Enabled Linode Backups add US$5 per month.
Samuel approved this Linode spend at 19:58 Adelaide on 6 November 2026.
The host runs Aegis. Install the latest beta and keep the beta update channel.

## State and credentials

State and plans use enforced encryption in a separate R2 bucket.
No provider key belongs on this host.
Only prod-forge-gateway may run provider writes through the reviewed platform route.
Never run a local apply or supply real credentials to these tests.

Source registration is complete for the separate state bucket, main-only runner stack and maintenance tailnet tag.
The fixed deployment controller is installed through Deploy #850.
Deploy #855 installed the encrypted state key after its one-time generation.
Do not repeat key generation or installation. Decryption and recovery remain unproved.
No Aegis host exists yet. Provider keys and scoped backup credentials remain unissued.
The maintenance stack stays outside automatic apply.
Before activation, complete these prerequisites:

1. Land the reviewed source through the repository controls.
2. Create its scoped keys through the existing approved mint route.
3. Plan and apply the registered state, network and edge through the authorized gateway.
4. Apply the internal runtime profile through the fixed deployment entry point.
5. Enroll its separate machine identity and short-lived certificate principal.
6. Prove rejection of wrong targets, commands, source revisions and expired certificates.
7. Record each live change under the existing Linode spend approval.

Bootstrap must use the existing authorized operator. The new host cannot bootstrap its own access.
Samuel manages Daybreak. It must not block ordinary approved model access or capacity.

## Offline proof

Run OpenTofu 1.13.1:

- tofu init -backend=false -input=false -lockfile=readonly
- tofu validate
- tofu test

These tests use fake providers. They create no paid resource.
Production acceptance remains open on #848 and #846.

## Runtime source

The internal entry point is ansible/playbooks/maintenance-gateway.yml.
The host settings are hosts/prod-arc-maint-01/gateway.yml.
The profile creates Aegis rather than a customer identity.
It records the beta release and configures the supported beta channel.
Resolve the latest published beta before activation and update the recorded version if it differs.
An existing incompatible release makes the role stop; it does not silently upgrade a running service.

The controller must supply the reviewed staff IdP ID, staff allowlist and secrets file.
Missing inputs fail before host mutation.
This source does not grant Aegis host execution or repair privileges.
The fixed deployment adapter is installed. Scoped credentials, certificate identity and live acceptance remain prerequisites.

## Shared protected edge

This stack also owns the Aegis edge through ../modules/gateway-edge. Proposed
configuration defaults are aegis.arcforge.au and aegis-widgets.arcforge.au;
source and fake-provider tests do not create DNS, a tunnel or an Access app.
The tunnel is aegis-gw and the separate protected backup bucket is
arcforge-aegis-backups. It is not the encrypted root-state bucket.

Required inputs are staff = { emails = [...] }, support_email (already in
staff.emails), and staff_identity_provider_id. Supply the operator-reviewed ID
of the **existing Arc Forge application sign-in** connection. The blocking
precondition verifies OIDC, the exact accounts.arcforge.au/realms/arcforge
authorization/token/certs URLs, cloudflare-access client, PKCE, and the email
claim and scopes. A matching display name alone is not trusted. Missing IDs,
private infrastructure issuers, unrelated OIDC/SAML and one-time PIN fail closed.
No IdP, client or person is created here. The public application realm already
serves staff and customer organizations; registration is disabled and email
verification is required by tofu/keycloak. The powerful infrastructure-admin
realm stays tailnet-only and is not an application sign-in dependency.

The maintenance policy admits only explicit individual lowercase Arc Forge staff
emails, never a domain, wildcard, identity@, guest or login-method-only rule. The support operator is a subset, not extra admission.
Customer authentication and its nine retained state moves are unchanged.

Internal origin roles default to unassigned (zero scopes/agents and no visibility
of other sessions); customer role defaults are not changed. The existing runtime
role installs a private loopback users.setRole reconciler. After each allowlisted
staff member first attempts sign-in, rerun the fixed operator apply to map exact
unique email aliases to durable profile IDs. Missing/ambiguous/merged/system
profiles fail closed, never gain a default role. Only the reviewed support
profile receives administrator; staff receive member, and stale roles are revoked.
The private local owner credential is not sent in argv or exposed publicly.
Real HTTP/WS acceptance still gates activation; no role/bootstrap bypass is added.

Guests remain disabled: there is no reliable absolute-expiry/active-session
revocation owner in this slice. A date or short session is not a guest pass.
Aegis stays permanently guest-free; a future named collaboration surface needs
the complete expiry and active-session negative proof in the sign-in plan.
See [staff application sign-in](../../docs/plans/staff-application-sign-in.md)
for ownership, RoboForge reuse and rollout/rollback/acceptance gates.

The UI requires valid Access JWTs at cloudflared for this app and team.
The separate widget origin serves only the upstream empty sandbox renderer;
it remains outside the UI Access app. Both host listeners stay loopback-only.
There is no public join, worker or API bypass and no new inbound firewall grant.

The controller consumes only these new stack outputs:

- gateway_config = { hostname, widget_hostname, staff = { emails }, support_email }
- host_secrets = { tunnel_token }, marked sensitive

Existing hostname still names the Linode/tailnet host, prod-arc-maint-01;
gateway_config.hostname is the HTTPS UI hostname. The internal profile owns
Aegis identity and backup-bucket selection. The controller combines the connector
token with separately minted, bucket-scoped backup credentials through the
existing protected secret handoff. No secret belongs in Git; only the scoped
backup writer and recovery passphrase reach the target, never provider parents.

### Independent internal backup custody (#848 / #846)

The shared platform-customer-gateway owner retains main ancestry and per-target
locks. It uses the existing root gateway certificate identity, not a target or
Haven identity. No new wrapper/service or auth policy is introduced. The existing
mint-token --openbao-path owner writes each independently bucket-scoped S3 pair
(fields r2_access_key_id and r2_secret_access_key) directly to KV-v2:

- Aegis: secret/platform/maintenance/host-backup, arcforge-aegis-backups only.
- Team: secret/platform/team/host-backup, arcforge-team-backups only.

Before first runtime deployment, platform-maintenance-gateway keys main or
platform-team-gateway keys main reads that writer and initializes the matching
secret/platform/maintenance/backup-recovery or secret/platform/team/backup-recovery
field passphrase, only if absent, using KV-v2 CAS=0. It never overwrites existing
custody, including deleted versions. This operation does not mint provider keys,
run Ansible, or contact the target. Check/apply refuse absent custody; check does
not create or update it. Denied, unreachable, malformed and failed-token-revoke
responses refuse delivery. Temporary certificate-login tokens are revoked.

Internal runtime inputs are carried in a root-owned 0600 temporary file on /run,
removed after success, Ansible failure, launch failure or serialization failure.
The old maintenance-backup.env and team-backup.env paths are no longer read;
remove any legacy copies through a separately reviewed activation cleanup.
Customer env-file and target-generated passphrase behavior are unchanged.
merge-secrets.py receives the authoritative backup_passphrase and refuses an
existing different target passphrase before writing anything: never replace
custody to force a deploy. If a target already has backups without this custody,
stop and arrange an approved recovery-secret adoption; keys must not be used as
an implicit migration or recovery-key rotation.

Source proof does not establish independent recovery. A same-host restore-test
only proves the existing runtime gate. Activation still needs an isolated restore
using the OpenBao-held passphrase and scoped writer after loss/unavailability of
the original host, with protected OpenBao recovery itself available. Keep the
register planned until the actual custody, credentials and Deploy receipts exist.

Offline source proof: run gateway-runner/tests/test-platform-customer-gateway.py
and test-internal-backup-custody.py under ansible/roles/, then
ansible/roles/openclaw-gateway/tests/test-merge-secrets.py. The filesystem recovery
regression fails on the pre-repair merge owner because it ignores authoritative
custody; the customer continuity case passes there. Internal/team profile suites
retain the real Ansible preflight boundary. These synthetic checks do not read
credentials or establish operational restore acceptance.

For the assembly and retained customer state-address proof, run from this stack:

- tofu test -json -verbose > /tmp/maintenance-mock-plan.jsonl
- tofu -chdir=../customers test -json -verbose > /tmp/customer-mock-plan.jsonl
- python3 tests/edge-contract.py /tmp/maintenance-mock-plan.jsonl /tmp/customer-mock-plan.jsonl

The JSON is synthetic mock output only. Never use verbose renders with real
credentials or write real secrets to a log. Run the shared edge and customer
module suites too. The customer suite retains six caller cases; its two edge
boundary cases moved to the shared owner's suite, which also rejects a shared
UI/widget origin. Synthetic render comparison is not a live migration rehearsal.

Activation still requires scoped credentials, reviewed application OIDC
selection and explicit staff enrollment, a scoped
Cloudflare plan from
prod-forge-gateway, host/runtime installation, bounded dispatch and certificate
acceptance, and a Deploy record. Require an authenticated no-change customer
plan before applying the extraction to existing customers. No Haven, Arc, Cato
or customer ingress migration, new bare-metal stack, destroy, or provider action
is authorized by this source slice. Parent Arc owns actual approved deployment
through the gateway after review and checks; local source completion does not
complete the team-server delivery goal.

## Required memory setup

The internal recommended setup selects Lossless for context and Knowledge for memory.
The role installs the reviewed Lossless package through OpenClaw before the recommended setup write.
Knowledge ships with the pinned OpenClaw release.
The template enables both plugins and grants the Lossless conversation hook.
It disables memory-core for these internal hosts.
Customer defaults do not change in this slice.

Acceptance needs more than a package inventory.
Verify active plugin registrations, the two slots and the Lossless recall hook.
Use a synthetic conversation to test Lossless recall.
Save and retrieve a synthetic Knowledge claim through the deployed agent.
Back up the Lossless database and the complete Knowledge store with consistent state.
Restore both to an isolated target before acceptance.
Do not copy Haven history, credentials or private vaults into the fresh hosts.
Model sign-in and these live checks remain open until deployment.

## Console-driven access (account_access)

Aegis is box `bhkbde` of the Arc Forge account `c235hc` (tofu/keycloak
internal.tf). The Platform console lists it under that account
(tofu/console internal.tf), and the account's Owner and Admins set its user
list there: Keycloak groups `/boxes/bhkbde/operate` and `/administer`.

`account_access` (default `false`) moves this box from the explicit staff
list to that list:

| | `account_access = false` | `account_access = true` |
|---|---|---|
| Cloudflare Access admits | each address in `staff.emails` | members of account `c235hc`, by the `organization` claim |
| OpenClaw `allowUsers` | `staff.emails` | the box's Keycloak groups, read by `platform-customer-gateway` at each run |
| Administrator role | `support_email` | `support_email` and the `administer` group |
| `gateway_config` | `staff = { emails }` | `staff = { emails = [] }` and `box = { account, id }` |

The run fails closed: no Keycloak answer, an empty list, an address outside
arcforge.au, or `support_email` not on the list means no write. So set the
box's user list in the console first, with `support_email` on it, then turn
`account_access` on in a pull request and apply this stack, then run the
Gateway. `staff` stays a required input until that change is live and proven;
it is not used while `account_access` is on. A change of the list in the
console reaches the box with no operator step: the gateway's box user sync
(`platform-box-users-sync`, every 2 minutes) sees `account_access` on at the
last role-run commit and runs `platform-maintenance-gateway apply` at that commit.
