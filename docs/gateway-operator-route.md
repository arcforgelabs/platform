# OpenClaw certificate-only gateway operator (#781)

**Source implementation; not installed or live-proved. Queue #775 remains paused.**
Samuel's 5 Nov direction supersedes the paired-workstation/Bitwarden proposal at local commit
672b73a. Preserve that history; do not activate it. OpenClaw gets its own gateway login, short-lived
OpenBao-signed SSH certificates, fixed sudo/commands and reviewed main. No shared samuel account,
workstation hop, static private SSH key distribution or GitHub Environment approval substitute.

## Implemented certificate-login slice

[configure-staff.sh](../scripts/openbao/configure-staff.sh) invokes
[configure-operator-ssh.sh](../scripts/openbao/configure-operator-ssh.sh) under the existing temporary
staff-setup root token. A separate ssh-operators engine holds a generated Ed25519 CA private key;
it never leaves OpenBao. Setup reuses the existing CA and refuses a partial/wrong-type mount rather
than regenerating trust. [The role](../scripts/openbao/operator-ssh-role.json) signs user certificates
for only arc-platform-operator, maximum five minutes, with no host certificates, caller-selected
extensions or critical options. No svc-* mount or gateway self-administration grant is introduced.

[arc-read](../scripts/openbao/policies/arc-read.hcl) permits Haven's existing machine identity to
submit a PUBLIC key to only ssh-operators/sign/openclaw and read the public CA. It cannot administer
the CA/role, sign other roles, or directly read vendor parents. Existing machine X.509 authentication
is reused, not confused with OpenSSH certificates. The SSH CA has a planned row in the secret register;
short-lived leaf certificates need no long-lived-secret row.

[operator-cert.yml](../ansible/roles/gateway-runner/tasks/operator-cert.yml) installs a locked,
dedicated arc-operator account when platform_openclaw_operator_enabled is explicitly true and the
verified PUBLIC CA is supplied as platform_openclaw_operator_ca. Both default off/empty: this source
does not activate trust at an unrelated role run. False does not revoke an already installed account;
revocation needs an explicit approved change, not an accidental empty default.

The public CA is trusted only in that account's root-owned authorized-keys file with cert-authority,
restrict and the sole principal. No global TrustedUserCAKeys broadens other accounts. User-specific
sshd configuration accepts only Ed25519 user certificates, disables password/interactive login,
forwarding, PTY and user rc, and forces the root-owned unprivileged selector. Home is root-owned.
[Dedicated sudoers](../ansible/roles/gateway-runner/templates/openclaw-operator-sudoers.j2) names only
the existing role/Wazuh owners. Existing operator accounts and root-login denial remain unchanged.

## Fixed command protocol

[platform-operator-command](../ansible/roles/gateway-runner/files/platform-operator-command) accepts
only SSH_ORIGINAL_COMMAND matching exactly three space-separated identifiers. The first is literal
775, the second one job below, the third a full lowercase 40-character main SHA. No main alias,
options, shell syntax, extra whitespace, paths, env or SSH arguments are admitted.

| Job | Installed owner invoked with the validated literal SHA |
|---|---|
| role-run | platform-role-self SHA |
| wazuh-manager | platform-wazuh manager SHA; only after success, platform-wazuh status |
| wazuh-agent-gateway | platform-wazuh agents prod-forge-gateway SHA |
| wazuh-agent-keycloak | platform-wazuh agents prod-keycloak SHA |

Each owner runs as a separate absolute sudo -n argv invocation, with closed stdin and sanitized
environment. No shell evaluation. The installed owners verify source on main and take their existing
locks; this selector does not duplicate privileged implementation. The selector does not attempt to kill privileged children from its unprivileged UID.
Nonzero stops follow-ups; caller timeout/disconnect is an UNKNOWN remote outcome requiring
reconciliation, never automatic retry. An SSH certificate's expiry does not terminate an established job.

This server-side admission is NOT a queue approval verifier or exactly-once scheduler. The existing
coordinator/queue-check still owns fresh go, job fingerprint, latest-main/changed-path check, predecessor
results and one-job slot. SHA-pinned command text differs from queue #775's existing main text and
requires a fresh fingerprinted record/go before use. Do not infer queue go from successful SSH login.

## Remaining approved work, not new permission questions

The separate Haven owner must integrate ephemeral local key generation/signing/use and cleanup, strict
server-host verification, no forwarding, and the direct network path. No client transport is claimed by
this Platform server slice; no actual machine token, cert, account or network path was inspected/tested.

The shared Cloudflare/Linode parent-read owner now starts the existing Keycloak device flow INSIDE
the mint job, before creating its guarded read. The staff token stays in memory: no token-helper write.
The verification link is in a root-owned 0600 signin.json inside a temporary 0700 device-* directory
under /run/arcforge-mint; only its pickup directory, never the link/code, appears in stderr. Its exact
read is checked before staff authorization; wrapping, gateway and staff tokens are revoked. Existing
attended/test show adapters remain supported without weakening the OpenBao control group.

**Private delivery integration is still an activation gate, not implemented messaging:** the owning
operator must privately relay that ephemeral link to Samuel through the approved messaging tool.
The current forced queue protocol does not expose arbitrary file reads or this root-only pickup; a
narrow reviewed pickup/transport integration is needed with the Haven client before unattended use.
Do not relax permissions, expose root shell or add CLI/curl messaging to bridge it. A file pickup is
not proof a message was delivered. No sign-in link was created or sent in these offline tests.

Phone Keycloak reachability and NFC success remain real acceptance tests; terminal PIN ceremonies
remain computer-bound. Preserve exact expected-path matching, one unwrap, staff-token revocation and
the vendor-parent control group. Never substitute a GitHub Environment click or send raw links/tokens
to public CI logs. All remaining transport/delivery work stays within the approved full goal.

[Offline acceptance](gateway-operator-route-acceptance.md) separates real source checks from live proof.
Publication is still held: an ordinary PR triggers credentialed gateway plans. No push, PR, merge,
installation, signing on production, vendor read, queue job, Haven update or restart follows from this source.
One Platform owner continues sequentially after this checkpoint; #804 and customer refreshes retain their
existing owners/order. Do not fan out or repeat the superseded Bitwarden-account approval question.
