# Workspace project Owner correction (#1084)

This is the smallest complete **Workspace-only source stage**: official SDK
login, one-member grant/check/remove, custody and uncertain-write reconciliation
under the existing gateway role/platform-tofu owner. Other #1084 discovery stays
open. No deployment or login occurs during installation.

## Reviewed cut

After independent review, required CI and merge, install the full main SHA with
the existing admitted platform-role-self route and its host-install Deploy.
Verify SDK VERSION/checksum/root ownership and the sudo rule. Then create a
**separate open access Deploy**; #1084 is a step, not that Deploy. Retain existing
authority, queue and capacity gates. Its body must contain (substitute SHA):

    Workspace owner cut: project=arcforge-workspace-mail source=SHA step=1084
    sudo -n platform-tofu workspace-owner grant SHA DEPLOY
    sudo -n platform-tofu workspace-owner check SHA DEPLOY
    sudo -n platform-tofu workspace-owner remove SHA DEPLOY

The job checks main ancestry, installed-source byte identity, the Deploy's label,
state/project/source/commands and its persistent journal binding. It takes the
exclusive fixed-project lock **before** the shared gateway-role lock. A Deploy
binding is not authority or independent approval.

## Exact human login step — only after installation

Samuel runs this through his existing ordinary operator SSH access from his
private browser computer; substitute PHASE, full SHA and the access Deploy:

    ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8085:127.0.0.1:8085 -t samuel@prod-forge-gateway 'sudo -n platform-tofu workspace-owner PHASE SHA DEPLOY'

Open the privately displayed Google link on that same computer, sign in as
identity@arcforge.au and complete sign-in/MFA/consent. The **official SDK on the
gateway** owns PKCE/state/exchange and receives its localhost callback over the
existing SSH tunnel. No Google credentials/code are copied or pasted; no local
SDK is needed. Both 8085 ports must be free; any SDK port fallback is refused.
Use an unrecorded human terminal, never an agent PTY/chat/CI/shared screen.
No certificate dispatcher, general stdin, shell or forwarding permission is
added. If existing ordinary SSH forbids this fixed tunnel, stop; do not widen it.

- **grant:** fresh identity login; require ancestry organization 162490701549,
  effective project setIamPolicy and Samuel's unconditional Owner; add only
  identity's unconditional Owner. Existing OrgAdmin may suffice; no org grant.
- **check:** separate fresh login/read-only observation of the exact post-grant
  policy, identity Owner and effective IAM plus OAuth client list/get/update
  permissions. Independent review inspects this result before removal.
- **remove:** separate fresh identity login, unchanged checked policy and
  authority recheck; remove only Samuel's unconditional Owner membership.

Google exposes no member-level write API. The job guards a single-member delta
on a version-3 snapshot with its etag and re-reads every write. It never owns an
authoritative IaC policy/binding, retries writes or adopts drift. All other
roles, members, conditions and audit configuration remain. No OAuth-client,
organization, billing, staff Keycloak or Gemini mutations exist. Parent/operator
then independently verifies the live policy and existing gog integration with a
read-only smoke check; never rotate/reauthorize gog for this correction.

## Cleanup and reconcile

Only a fresh root-only /run/platform-tofu directory holds SDK credentials; the
environment is rebuilt, file/usage logs and core dumps are disabled. Success,
failure, Ctrl-C and SIGTERM remove this local custody. **No remote SDK token or
account grant is revoked:** Google authorizations can cover shared scopes and
clients, so revocation could disrupt unrelated sessions. Access tokens remain
subject to Google's expiry; no refresh credential survives locally. No
credential/ADC/workstation/remote-bootstrap fallback exists.

The atomically fsynced root-only journal at
/var/lib/platform-workspace-owner/1084.json retains exact SHA/Deploy, before/after
policies and pending-write status before a request. It contains no tokens/codes.
Keep it for audit/reconciliation. Never delete it or restore policies as recovery.

    sudo -n platform-tofu workspace-owner cancel SHA DEPLOY

Cancel removes only that fixed local credential directory, including interrupted
custody; it performs no login, remote revocation or IAM write and resets no
pending result. A filesystem refusal leaves custody blocked; resolve it at its
owner. Reboot removes /run custody, not the persistent IAM receipt.

For grant-pending/remove-pending, use the same private tunnel command with
PHASE=reconcile. This only observes: planned result records the effect; original
policy records no effect. Neither submits a write. Other drift remains blocked
on that Deploy for independent reconciliation. A rollback needs reviewed source
and its own authorized cut. Reconcile outstanding jobs before replacing source.

## Dependency and proof

The role installs the full official versioned SDK 593.0.0 archive, generation
1794319788687061, without install.sh, shell rc changes or component activation.
versions.yaml pins its SHA-256; downloaded bytes matched published object MD5
4A67aYesmJczCfwzp4Sw0A== and inspected VERSION. Moving latest differs and is unused.

Official contracts: [login flags](https://docs.cloud.google.com/sdk/gcloud/reference/auth/login),
[archives](https://docs.cloud.google.com/sdk/docs/downloads-versioned-archives),
[object metadata](https://storage.googleapis.com/storage/v1/b/cloud-sdk-release/o/google-cloud-cli-593.0.0-linux-x86_64.tar.gz),
[ancestry](https://docs.cloud.google.com/resource-manager/reference/rest/v1/projects/getAncestry),
[permissions](https://docs.cloud.google.com/resource-manager/reference/rest/v1/projects/testIamPermissions),
[policy/Owner constraints](https://docs.cloud.google.com/resource-manager/reference/rest/v1/projects/setIamPolicy),
[OAuth permissions](https://docs.cloud.google.com/iam/docs/roles-permissions/oauthconfig),
[shared-scope revocation](https://developers.google.com/identity/protocols/oauth2/web-server#incrementalAuth).
Provider Owner-invitation restrictions may still refuse a grant; no console-edit
or wider-role fallback is authorized.

    python3 -I ansible/roles/gateway-runner/tests/test-platform-workspace-owner.py
    bash -n ansible/roles/gateway-runner/files/platform-tofu
    git diff --check

Offline HTTP/SDK/terminal contracts are not installed-role, live authentication,
provider acceptance or application runtime proof. No broad suite/held Crabbox.
