# Tailscale identities (#758)

**Source-only, main class, encrypted state.** Depends on reviewed #771/#756
and HA #742/#743. No client, root credential, federation or cutover has been
created. The existing xforge-windows lookup failure in the tailnet stack is
not repaired/retried here. No Tailscale SSH or policy change.

## Ownership and exact provider/API contract

Pinned tailscale/tailscale **0.29.2** provides tailscale_oauth_client and
tailscale_federated_identity. Installed native schema confirms OAuth key is
Computed + Sensitive; Create stores it in state and import cannot recover it.
State AND saved plans enforce OpenTofu AES-GCM/PBKDF2 encryption. Sensitive
outputs are not a promise that values are absent from state. No PR code may
receive this stack's state/passphrase/credentials; gateway registration is
main only, never automatically applied. Protected plan.yml is unchanged.

The maintained API POST /api/v2/tailnet/{tailnet}/keys uses keyType=client
and requires oauth_keys for OAuth creation; keyType=federated requires
federated_keys. GET/PATCH/DELETE have the corresponding read/management
scopes. These are powerful credential-management privileges, not leaf
log/device permissions. The eventual ONE human-created root client holds
**oauth_keys and federated_keys only**, no all:read/all, log_streaming,
auth_keys or device management. Its place is
kv-platform/stacks/tailscale-identities/apply, directly through #756's
console-to-Bao mode; no envfile is a prerequisite. Do not create it now.

The API documents child scopes in the create request and requires tags for
auth_keys/devices:core. An auth key made by an OAuth client must use that
client's exact tags or tags owned by them. The API does not publish a
server-side parent-to-child *OAuth-client* scope/tag attenuation algorithm;
we do not invent one or claim the root is safe because it lacks leaf scopes.
The verified endpoint grants above define the minimal management request;
actual root grant/create/tag acceptance remains a separately approved live
preflight. Never widen automatically if rejected. Code-created child grants
are the exact source allowlist in clients.json, not caller-supplied scopes.

Sources (checked 4 Nov 2026):
- https://github.com/tailscale/terraform-provider-tailscale/tree/v0.29.2
  (resources/oauth_client and federated_identity docs; resource_oauth_client.go,
  resource_federated_identity.go, provider_framework.go).
- https://api.tailscale.com/api/v2?outputOpenapiSchema=true
  (keys POST/read/update/delete and tags contracts).
- https://tailscale.com/docs/reference/trust-credentials
- https://tailscale.com/docs/features/oauth-clients
- https://tailscale.com/docs/features/workload-identity-federation

## First consumer, then boxes

Default: two tailscale-logs clients, **plan log_streaming:read**, **apply
log_streaming**, with no tags; plus this stack's own metadata-only plan
client (oauth_keys:read/federated_keys:read). Its publisher adds
TF_VAR_identity_plan=true only to its own plan object, so provider access-token
requests explicitly use read scopes; apply explicitly requests only the two
management scopes. Missing/mismatched read configuration fails closed, not a
request for all granted scopes. Its own apply always uses the
one root client, not a second human key. Neither plan client gets a root
management credential. #759 owns the log resources and its SIX register
rows; they are reused by ID, not copied/duplicated in this PR. Their merge
is a prerequisite for activation.

Only after first-consumer proof, a reviewed enable_box_clients enables the
clients.json box set. Box plan = auth_keys:read with no tag; apply = auth_keys
with exactly the tags required by current stack source:
customers/customer, keycloak-host/keycloak, prod-forge-gateway/gateway,
prod-forge-openbao/openbao + openbao-unseal, staff-keycloak-host/staff-keycloak,
wazuh-host/wazuh (all tags have the tag: prefix). No generic client map or
arbitrary tag/scope input exists. Tag-owner relationships are not modified.

Every publication includes standard TAILSCALE_OAUTH_CLIENT_ID and SECRET.
Customers and keycloak-host additionally receive TF_VAR_tailscale_oauth_client
as a same-object alias for their current caller contract, not another key or
store. Their source/command sections are not rewritten here.

## Publication: no envfile or plaintext intermediary

After the approved stack apply, run the installed
**sudo -n tailscale-place-clients main**. The wrapper takes the existing
shared gateway-role lock and its own nonblocking publication lock, resolves
main once using the owned gateway source helpers, fetches only trusted source,
and reads only platform-tofu output tofu/tailscale-identities into memory.
The output is Sensitive and intentionally root-only. Source uses a private
/run temporary tree; credential/state output is never written there.

Before any write it validates ALL destinations, scopes, tags, generation,
ID/secret alignment and complete plan/apply pairs against main's clients.json.
Each child's own OAuth token request must grant exactly its intended scopes;
no access token/body is printed. This is a future live verification, not
performed by tests. Tags are checked against refreshed provider state;
actual tag authorization/readback remains a recorded live gate.

One existing staff-approve read on kv-admin/data/platform/stack-write gates
the whole CAS-merge publication batch. The #756 mint owner writes directly
to the reviewed kv-platform/stacks/<stack>/<plan|apply> objects while retaining
unrelated R2/provider fields. No credential file, CLI secret or PR artifact.
A partial/uncertain write is a reconciliation blocker, never a rollback or
reason to revoke either client. Rerun only after inspecting named destinations
under fresh authority. Queue coordination prevents apply/publication overlap;
the output read's stack lock does not itself span every later KV CAS write.

--preflight main checks invocation only: no key/state/API read. It is not
provider permission proof. Installing this exact new wrapper entry adds no
root shell or generic command, does not broaden an existing saved allow rule,
and requires its own reviewed role-install step. Main is still the command word.

## Rotation: existing owner, retained generations

The existing secret-expiry owner opens the due issue from actual register
dates (code-mint rotation at most 92 days); no job/timer is added. Its approved
queue opens a PR adding a generation and selecting active_generation, then
applies, publishes and proves consumers. **Old generation resources remain.**
prevent_destroy deliberately blocks automatic replacement/removal; old clients
are revoked only by a later explicitly named delete with separately reviewed
source/guard removal. No current resource is revoked by rotation here.

## Future first federation acceptance contract — held gate only

GitHub Actions is a documented supported HTTPS OIDC issuer. Public discovery
at https://token.actions.githubusercontent.com/.well-known/openid-configuration
advertises that issuer and its public JWKS. A machine certificate authenticating
to OpenBao is NOT an OIDC issuer, signed identity token or Tailscale acceptance.

The opt-in tailscale_federated_identity.logs_plan candidate is disabled. It
binds issuer, exact repository/main subject, workflow_ref to this repo's main
plan.yml, event_name=push, runner_environment=self-hosted and only
log_streaming:read. Audience is service-generated, not a wildcard. Enabling
the candidate does not remove OAuth or switch the consumer automatically.

Version 0.29.2 natively supports oauth_client_id + identity_token, or audience
with runtime discovery. But the current throwaway gateway unit does NOT
receive trusted GitHub OIDC acquisition credentials or these new consumer
inputs. GitHub documents job_workflow_ref as reusable-workflow-only; this
non-reusable workflow candidate deliberately does not require that absent
claim (https://docs.github.com/en/actions/reference/security/oidc).
Consumer changes and any protected workflow change need their own
review/authority. No widening of #756 ALLOWED or plan.yml is done here.

Before a future first-consumer secretless cutover, record:
1. Reviewed integration acquires an actual signed GitHub main-job token for
   the generated audience; never forward an unrestricted OIDC-request bearer
   into PR code. Check issuer/signature/expiry and every exact claim above.
2. An approved token exchange against Tailscale succeeds in the exact unit;
   mocks, decoded JWT claims and public discovery do NOT prove this.
3. With only the exchanged log_streaming:read grant, both existing streaming
   configuration/status GETs succeed; out-of-scope device/credential reads
   fail. No destructive write is used as a negative control.
4. Record main head, public identity/audience references, grant names,
   timestamps and status assertions only—no JWT/access token or log values.
5. Prove the real logging consumer, then separately approve removal of the
   stored secret fields/old OAuth client. Until then the OAuth path remains.

All five are UNRUN. Only this federation integration/acceptance gate is held;
the feasible client stack, encrypted state, publisher and offline tests exist.

## Source proof

OpenTofu init -backend=false -lockfile=readonly, validate, fmt and test use no
backend/account. Four mock runs protect first-consumer scopes, retained
rotation/box tags, invalid generation and issuer/workflow binding; they do
not fake live identity acceptance. scripts/tailscale/test-place-clients owns
publication admission, grant failure, fixed CLI and no-revoke-on-uncertainty.
See docs/deploy-drafts/tailscale-identities-758.md for the NOT-approved live draft.
