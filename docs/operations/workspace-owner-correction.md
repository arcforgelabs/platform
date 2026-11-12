# Workspace project Owner correction (#1084)

Source support only. One fixed job under the existing gateway-runner role and
platform-tofu owner, not a general Google controller. #1084 is a **step**, not
a Deploy; its other discovery work remains open.

## Cut and human sign-in

After independent review, required CI and merge, install the selected full
main SHA through the existing admitted platform-role-self route under its own
host-install Deploy. This installs the pinned SDK and root-only job; it runs
no Google login or provider write. Verify installed SDK VERSION, checksum,
root ownership and the sudo rule. Never run the helper from a checkout.

Create a **separate open Deploy** for the access cut. Keep the existing queue,
authority and capacity admission. Its body must contain this exact line with
the selected full main SHA substituted:

    Workspace owner cut: project=arcforge-workspace-mail source=SHA step=1084

Include all three exact commands, substituting that SHA and the new Deploy's
number (DEPLOY is not 1084):

    sudo -n platform-tofu workspace-owner grant SHA DEPLOY
    sudo -n platform-tofu workspace-owner check SHA DEPLOY
    sudo -n platform-tofu workspace-owner remove SHA DEPLOY

The job verifies the open deploy-labelled issue, its source/project/step and
commands, main ancestry, installed-job byte identity and the journal binding.
It takes the existing shared gateway-role lock plus an exclusive fixed-project
lock. The record is a binding, not independent authority or review approval.

**Exact human login step, only after installation:** Samuel uses an existing
ordinary operator SSH connection from his private browser computer. For each
phase, replace PHASE, SHA and DEPLOY in this one command:

    ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8085:127.0.0.1:8085 -t samuel@prod-forge-gateway 'sudo -n platform-tofu workspace-owner PHASE SHA DEPLOY'

Open the private Google link displayed in that terminal on the same computer;
sign in as identity@arcforge.au and complete Google's sign-in/MFA/consent.
The browser's localhost callback travels over that existing SSH connection to
the official SDK listener on the gateway. No workstation Google credential,
auth code, refresh token or access token is copied or pasted. No browser or
SDK installation on the workstation is needed. Both local port 8085 and the
SDK's gateway port 8085 must be free; any SDK port fallback is refused before
the link is delivered. Use a private, unrecorded human terminal, not an agent
PTY, transcript, CI log or shared screen. Never paste its link into chat.

No certificate dispatcher, general stdin, SSH forwarding permission or shell
permission is added. The certificate route still uses DEVNULL. This human
route uses only existing ordinary operator SSH/forwarding; if that existing
connection disallows the fixed tunnel, stop: do not widen it. An actual
sign-in or denied inherited permission is a live gate, not missing source.

## Phase contract

- **grant:** fresh SDK login as identity only; verify project ancestry ends in
  arcforge.au organization 162490701549 and effective project setIamPolicy.
  Existing OrgAdmin may suffice; never add an organization role. Require
  Samuel's unconditional Owner and add only identity's unconditional Owner.
- **check:** a separate invocation/fresh login and read-only independent
  observation. Verify the exact post-grant policy, identity Owner, effective
  setIamPolicy and OAuth client list/get/update permissions. Have the
  independent reviewer inspect its result before running remove.
- **remove:** another fresh identity login, unchanged checked policy and
  effective authority again. Remove only user:samuel@arcforge.au from the
  unconditional roles/owner membership. Preserve Samuel's other roles,
  unrelated Owners, every condition, audit configuration and all other data.
  Re-read the complete policy after each write. No automatic phase chaining.

Google exposes no member-level write endpoint. The job plans one member delta
on a version-3 policy snapshot, includes its etag, and writes only bindings
and etag with optimistic concurrency. It never owns a whole authoritative IaC
policy/binding, overwrites a changed etag, retries a write or adopts drift.
It creates no service account, API key, organization role or ongoing controller.
It never calls OAuth-client, organization-policy, billing or other-project
mutation APIs. In particular, the active gog Desktop client, staff Keycloak
project and Gemini remain untouched.

After removal, the parent/operator verifies the existing gog integration with
a read-only application smoke check and independently records the live policy
result. Do not reauthorize/rotate gog just for an IAM ownership correction.
Only then close the access Deploy; do not claim all of #1084 is complete.

## Custody, cancellation and uncertain effects

SDK config/credential state lives only in a fresh root-owned 0700 directory
under /run/platform-tofu. The environment is rebuilt, file/usage logging is
disabled and core dumps are disabled. No ADC, credential-file, remote-bootstrap
or ambient-account fallback exists. SDK and provider diagnostics are captured
and suppressed; ordinary output contains only source, phase, Deploy and status.
SDK revoke runs on normal success, failure, Ctrl-C and SIGTERM, then local
credential state is removed. Revocation concerns the Google Cloud SDK grant,
not the separate gog OAuth client; check any other SDK sessions independently.

A root-only, atomically fsynced journal at
/var/lib/platform-workspace-owner/1084.json binds the real Deploy and SHA and
retains the before/after policies and write-pending state **before** a request.
It contains no tokens or codes. Keep it for reconcile/audit, including after a
reboot. A lost response is not permission to repeat the phase.

- Interrupted auth custody: run the same SHA/Deploy's fixed cancel phase.
  This only revokes/removes that fixed SDK config, never resets pending IAM:

      sudo -n platform-tofu workspace-owner cancel SHA DEPLOY

- If remote revocation is unconfirmed, local credentials are still removed
  and later phases block. Revoke Google Cloud SDK access in identity's Google
  Account Security / third-party connections. Run cancel again and attest
  REVOKED in the private terminal. No token/code or arbitrary input is taken.
  The same applies to a reboot after the link was issued but before cleanup.
- For grant-pending/remove-pending, after auth cleanup use the same private
  SSH-tunnel login command with PHASE=reconcile. It only reads. If the actual
  policy equals the planned result it records the effect; if it equals the
  original it records no effect. Neither outcome submits another write.
  Other drift stays blocked for independent reconciliation on that Deploy.
- Never delete the journal, adopt another SHA/Deploy, restore Samuel access,
  rotate credentials or edit policies as recovery. A later rollback needs
  reviewed source and its own explicitly authorized deployment cut.

## Dependency and proof

Existing solution preflight selected the official Google Cloud CLI's supported
browser/loopback flow instead of a custom OAuth implementation. The role
installs only the complete versioned 593.0.0 archive from Google's retained
object at generation 1794319788687061, without running install.sh, changing
shell rc files, adding a repository or enabling components. versions.yaml pins
SHA-256 42c32b7553c712f71fcf6f124546c0519437f53755f47f9bd0c957998cd6b826.
The downloaded bytes matched Google's published object MD5
4A67aYesmJczCfwzp4Sw0A==; the archive VERSION was inspected. The moving latest
archive has a different digest and is deliberately not used.

Official references:

- [Login flags and browser behavior](https://docs.cloud.google.com/sdk/gcloud/reference/auth/login)
- [Versioned archives](https://docs.cloud.google.com/sdk/docs/downloads-versioned-archives)
- [Retained object's integrity metadata](https://storage.googleapis.com/storage/v1/b/cloud-sdk-release/o/google-cloud-cli-593.0.0-linux-x86_64.tar.gz)
- [Project ancestry](https://docs.cloud.google.com/resource-manager/reference/rest/v1/projects/getAncestry)
- [Effective permissions](https://docs.cloud.google.com/resource-manager/reference/rest/v1/projects/testIamPermissions)
- [Policy replacement, update mask and Owner constraints](https://docs.cloud.google.com/resource-manager/reference/rest/v1/projects/setIamPolicy)
- [OAuth client permissions](https://docs.cloud.google.com/iam/docs/roles-permissions/oauthconfig)

The pinned SDK's core/credentials/flow.py selects localhost ports starting at
8085 and owns the listener, PKCE, state, callback and exchange. No protocol is
reimplemented here. Google's Owner-invitation restrictions can still refuse a
grant: same-organization ancestry is checked, but source tests cannot prove
provider acceptance. Do not substitute a console IAM edit or wider role.

Focused offline proof:

    python3 -I ansible/roles/gateway-runner/tests/test-platform-workspace-owner.py
    bash -n ansible/roles/gateway-runner/files/platform-tofu
    git diff --check

These synthetic HTTP/SDK/terminal cases prove admission, exact member deltas,
conditions/audit preservation, independent check, fixed loopback target,
account/refusal/redaction, cleanup and unknown-outcome reconciliation. They
are not live login, installed-role, provider acceptance or gog runtime proof.
No broad suite or held Crabbox work is needed for this source cut.
