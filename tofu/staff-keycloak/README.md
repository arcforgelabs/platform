# staff-keycloak

Realm `staff` on the staff Keycloak, as code: the YubiKey-only
sign-in for Linode Cloud Manager. Runbook:
[`security/runbooks/linode-sso-keycloak.md`](../../security/runbooks/linode-sso-keycloak.md). The host is `tofu/staff-keycloak-host`.

```text
Linode login (email) ──redirect──> Keycloak realm staff, flow linode-browser
  └─ YubiKey 5 passkey: PIN + touch, every time (no Cookie step)
Keycloak ──signed SAML assertion (Name ID = email), through the browser──> login.linode.com/saml/sp/login/acs
```

| File | What it holds |
|---|---|
| `realm.tf` | Realm `staff`: no registration, no "forgot password", sessions 15 min idle / 1 h max, login and admin events (90 days, to the journal), required actions (passkey registration on; password, time code, recovery codes off), the `saml-2026` RSA signing key, the people |
| `webauthn.tf` | The WebAuthn Passwordless Policy, flows `linode-browser` and `staff-browser` (one step: WebAuthn Passwordless, REQUIRED) |
| `linode.tf` | SAML client `https://login.linode.com/saml/sp`, from Linode's SP metadata |
| `master.tf` | Master realm (admin console): the same YubiKey policy and a passkey-only browser flow, events |
| `admin.tf` | Master admins (passkey only) and the public device sign-in client `tofu-admin` (15-minute tokens) |
| `yubikey5-aaguids.json` | Every FIDO-certified YubiKey 5 AAGUID, from the FIDO Alliance Metadata Service |
| `staff.auto.tfvars` | People, and master admins. Email = Linode user email, exactly |

## Policy

| Setting | Value |
|---|---|
| Relying party ID | `prod-staff-keycloak.tail652898.ts.net` (never change it) |
| Signature algorithms | ES256, Ed25519 (Keycloak's name for EdDSA) |
| Attestation conveyance | direct; the host's trust store holds Yubico's attestation certificates |
| Authenticator attachment | cross-platform |
| Discoverable credential | required |
| User verification | required (PIN) |
| Acceptable AAGUIDs | the 42 YubiKey 5 AAGUIDs |

Proven on Keycloak 26.8.1: a key with
attestation `none` is refused when AAGUIDs are set, and a key whose
attestation chain is not Yubico's is refused ("invalid cert path").

## Apply

prod-forge-gateway holds nothing that opens this Keycloak between applies
(Samuel, 26 Oct 2026). Class `main`.

**First apply**, on the gateway, from a copy of a merged commit, inside the
host's SSH window (2 hours after the host plan):

1. `sudo staff-keycloak-fetch-client` puts `KEYCLOAK_CLIENT_ID`
   and `KEYCLOAK_CLIENT_SECRET` (the bootstrap admin client) into
   `apply/staff-keycloak.env`. After a rebuild (a new tailnet device), it
   first drops the old box's host keys and its old bootstrap client, so the
   new box is trusted on first contact (#385).
2. `platform-tofu apply` this stack (it shows the plan first; the client
   is only in the apply keys, so a plan alone cannot sign in). Then apply
   again: the first apply reads the signing keys before the new key exists,
   so the `saml_signing_certificates` output is complete only after the
   second run.
3. `sudo staff-keycloak-admin --realm master enrol samuel`, twice (YubiKey 1 and the
   spare). Samuel signs in once at `https://<fqdn>:8443/admin/master/console/`
   to prove it.
4. `sudo staff-keycloak-lock-down`: deletes the bootstrap client
   (only if a master admin has a passkey), removes it from both env files,
   and shreds the gateway's SSH key.
5. A journal.

**Every later apply or `kc_admin.py` job:**

1. `sudo staff-keycloak-admin-token`. A master admin opens the link,
   checks the code and signs in with the YubiKey. The token works 15
   minutes.
2. `sudo -n platform-tofu apply tofu/staff-keycloak <main commit>`. It runs
   that commit of main, not the checkout. It shows the plan and asks yes or no; answer yes only if the plan
   matches the journal. A separate `platform-tofu plan` cannot sign
   in: the token goes only to `apply/staff-keycloak.env`, and no plan key
   for this Keycloak exists. To check for no changes afterwards, run the
   apply again and expect "No changes".
3. `sudo staff-keycloak-admin-token --clear`, and a journal.

## Enrol a person

1. Add them to `staff.auto.tfvars` and apply. The user gets the required
   action "register passkey".
2. `scripts/staff-keycloak/kc_admin.py enrol <username>` sends a 15-minute
   link to their email. They open it in a browser on the tailnet, insert
   YubiKey 1, enter the PIN and touch it.
3. Run it again for YubiKey 2 (the spare). `kc_admin.py keys <username>`
   must list two passkeys.

Mail goes through the Google Workspace SMTP relay, for both realms. The
relay must accept the host's external address (identity@, Workspace admin
console, once).

## Rotate the signing key

1. Add a new `keycloak_realm_keystore_rsa_generated` with `active = false`
   and a higher priority. Apply.
2. `linode_sso.py add-cert` with the new certificate (Samuel's order).
3. Set the new key `active = true`. Apply. Prove a Linode sign-in.
4. Remove the old key here, and its certificate at Linode.

## Lost YubiKey

Sign in with the spare. `kc_admin.py keys <username>`, then
`kc_admin.py delete-key <username> <id>`. Enrol a new spare.

## OpenBao sign-in

### Attended support eligibility

For single-team support, `support_request_client_enabled` stages one Staff
device client, `staff-support-deep-request`. Creating a customer VPS never
changes this client. Its role only makes Samuel eligible to request support.
It is distinct from the OpenBao saved-plan approval client below. Neither
a customer login nor the request token is an SSH credential.

Both module switches default off. This private stack selects the shared
request client through `support-request.auto.tfvars`. Removing this setting
returns to the disabled default. Before removal, stop new requests, confirm
all sessions are closed and review the plan for only the eight dedicated
resources. Verify removal in Staff and check the next plan is clean.

The legacy `support_deep_identity_enabled`
pilot is mutually exclusive. Never switch an installed pilot in place.
Review retirement separately after closing sessions and verifying removal.

Use the [attended procedure](#apply) with the following command for both
the first plan and verification. This keeps other pending clients on their
own release schedules. Confirm the pilot is absent before using the selector.
A targeted plan cannot verify unrelated clients.

```sh
sudo platform-tofu apply tofu/staff-keycloak "$installed_commit" --support-request-only
```

Keep the consumer off during enrollment. The attended Staff apply must show
only the eight new resources from `support-deep.tf`, with no replacements,
deletions or changes to existing assignments. Check for a clean second plan.

Before admitting a session, verify the Staff issuer and signature, the
dedicated audience and authorized party, the enrolled subject and a single
`support-deep` entry in `support_roles`. Check that another Staff member and
the gateway role client cannot satisfy this contract. Verify removal with a
fresh sign-in. A device code or role alone never authorizes a session.
Require a fresh human decision for the exact job and instance, an active
host lease, alerts and verified closure as described in
[Staff support access](../../docs/support-access.md). End any active job and
verify closure before removing the client. Role removal alone does not end
an existing SSH connection.

### Native support SSH approval

The client and both ends of the private connection default to off. The
deployment steps below turn on `support_ssh_approval_client_enabled`,
`staff_keycloak_support_oidc_backchannel_enabled`, and
`openbao_support_oidc_backchannel_enabled` after review. The existing Staff
sign-in keeps its current listener and client.
Pass the OpenBao flag as the boolean `true` in the reviewed inventory.

The support client uses the Staff passkey-only browser flow and the exact
direct callback on the five OpenBao voters. Its dedicated OpenBao role must bind the
approver's Staff subject and the support client's audience. Give this role
only the permissions needed to approve the waiting request and end its own
session. Place the client credential through the approved secret handoff.
Keep it out of output, logs, and the PR.

The private listener serves only Staff discovery, signing keys, and token
exchange. The token endpoint is shared by the Staff realm. Keycloak checks
the client and its grant. The proxy verifies Keycloak's existing TLS name.
The five approved OpenBao voters keep that name and issuer while routing
the OpenBao process's connection to the separate listener. Tailnet policy
keeps both ports closed to the voters until the separate grant for port 8445
is applied. The original port stays closed to them throughout.

Review the deployment in this order.

1. Install only the endpoint filter and private listener on `prod-staff-keycloak`.
   The Staff host role checks discovery, signing keys, and that Keycloak
   rejects a token POST with no grant or credentials. It also checks that
   the proxy denies admin, other realms, browser sign-in, and unsupported
   methods. Before the proxy starts, the role checks for other routes to its
   backend across Serve and Services, and refuses any Funnel on this host.
   The final check requires the exact foreground listener. A failed check
   stops and disables the support units started or replaced by that run.
   The Staff host role needs the normal host SSH door window and a separately
   approved `platform-staff-keycloak` run. Keep the other two flags off for
   this cut. See [Staff host access](../staff-keycloak-host/README.md#door).
2. Compare the exact peer identities and addresses to the live Tailnet
   before applying the separate grant. Prove the installed rule allows
   only the five voters and keeps the original port closed to them.
3. Enable the private route on the five voters. Verify discovery and TLS
   from the OpenBao service identity on each voter through the admitted
   read-only check. Recheck sign-in after leadership moves.
4. Enable the Keycloak client and the separate OpenBao role through their
   owning deployments. Make two fresh sign-ins in the same browser. Verify
   a wrong account, another job, an expired request, and reuse are refused.
   The gateway must show and bind the operation, stable box ID, source commit,
   job ID, saved-plan checksum, and deadline. The support client serves this
   workflow across boxes. Reef is the pilot. Each approval applies
   to one saved plan for one box. The box's display name can change.

If the support route needs to be closed, disable its approver role, remove its
Tailnet grant, then stop its listener and remove its egress rule with the
same owning deployment paths. Keep the existing Staff and gateway routes.

### Current Staff device sign-in

`openbao.tf` (build #220). OpenBao never calls this box: its JWT
mount `auth/jwt-staff` pins `bound_issuer`, `bound_audiences` and the ES256
public keys from the `openbao_jwt` output. No OIDC role, no discovery.

- Client `openbao-cli`: public, device sign-in only, 5-minute access token,
  flow `openbao-browser` (a copy of `linode-browser`: YubiKey, every time).
- Its tokens carry `sub`, `aud = openbao` and `groups` only. The groups in
  `openbao_groups` map to OpenBao groups and policies of the same name (#220):
  `staff-write` puts keys and never reads them back; `staff-approve` approves
  a gateway read of a vendor parent key (5-minute control group).
- Key `openbao-2026` (ES256) signs only these tokens, so it rotates apart from
  the Linode key. To rotate: add a new ES256 key with `active = false` and a
  higher priority, apply, pin both public keys in OpenBao (reviewed pull
  request to `scripts/openbao/staff-jwt.json`, then the OpenBao `staff` step), set the new key active, prove a sign-in, then remove the old key
  here and in OpenBao.
- None of this changes `keycloak_saml_client.linode` or `linode-browser`.

### Isolated vendor-parent approval client (#781)

Reviewed source also defines public device-only openbao-mint, reusing the same
passkey flow and pinned ES256 key but a distinct openbao-mint audience. The
client display names the vendor-parent approval and asks for code comparison.
It is not general staff sign-in: OpenBao configure-staff creates separate
jwt-mint/mint-parent auth/identity binding. A person in staff-approve gets only
mint-parent-approve there, not the general jwt-staff group/handoff/write grants.
This group satisfies only exact Cloudflare-master/Linode-parent control groups.
Ordinary minters retain outside batch approval; --job-approval is explicit.
No client secret/new signing key or live Keycloak change is introduced by source.
Activation follows docs/gateway-operator-route-acceptance.md in a reviewed Deploy.

### Fixed team server Git action

Use the pinned team server ID from private inventory for `TEAM_ID`.

The separate public device client `openbao-git-repair` uses the existing
passkey-only flow and ES256 key. It has no group mapper or generic staff policy.
Its signed configured holder comes from `keycloak_user.staff["samuel"].id`.
The gateway requires the authenticated subject to equal that holder.
The only action is `TEAM_ID/git-repair`; no email or customer identity mapping applies.
The nonsecret `fixed_git_repair_entitlement` output records this contract.
See [the support runbook](../../docs/support-access.md#one-fixed-team-server-git-repair-source-only).

### Temporary Console approval for release 53078342034 (#2059)

Use the attended [apply procedure](#apply) with the reviewed installed
commit. Reserve the Staff stack with Gateway Deploy through cleanup.
A full Staff apply would remove this disabled-by-default client.
For setup and its readback use the first command. For removal and its
readback use the second command in a separate attended window.

```sh
sudo -n platform-tofu apply tofu/staff-keycloak "$installed_commit" --console-2059-enable
sudo -n platform-tofu apply tofu/staff-keycloak "$installed_commit" --console-2059-remove
```

Check the saved plan summary and record its digest. Expect only one
device client, two scope assignments, one audience and five claims.
Confirm only the correct direction. The tool checks a fresh plan after
the write. Reconcile a partial result before another operation. Clear
the temporary admin session even on failure and record the result.

The configured holder claim alone proves no identity. Independently
verify the authenticated subject, release, order and fresh approval.
Remove the OpenBao grant and verify denial before retiring the client.
Verify the client is absent in Staff. Never record tokens or private IDs.

### One-box runner approval (#2059)

The production variables select the dedicated confidential client
`openbao-runner-canary`. Use the attended [apply procedure](#apply).
For the pilot, use this command at the apply and readback steps.

```sh
sudo platform-tofu apply tofu/staff-keycloak "$installed_commit" --runner-approval-only
```

Use the reviewed installed commit. Confirm only the runner client and its
default and optional scope assignments. Other clients have separate schedules.
The saved plan check rejects extra writes, partial creation, drift, changed
outputs and replacements. A repeat check with all three unchanged returns
without an apply prompt. This verifies only the pilot. Clear the short Staff
session even if the check fails.
Keep the generated secret in encrypted state and the approved private
handoff to the dedicated OpenBao auth mount. Never print it or add an output.
Record the issue and rotation dates in the credential register.

The client uses a fresh passkey, PKCE and five exact voter callbacks.
A separate OpenBao owner must bind the approved subject and approver group.
Creating this client alone cannot release provider credentials or create a box.
Before retiring the client, remove its pilot bindings and end active approvals.
