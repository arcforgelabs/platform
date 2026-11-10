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
does not activate trust at an unrelated role run. False alone does not revoke an installed account. Explicit source-coded
platform_openclaw_operator_revoke=true with enabled=false denies new sessions
and removes trust, sudo and dispatch; see the acceptance runbook.

The public CA is trusted only in that account's root-owned authorized-keys file with cert-authority,
restrict and the sole principal. No global TrustedUserCAKeys broadens other accounts. User-specific
sshd configuration accepts only Ed25519 user certificates, disables password/interactive login,
forwarding, PTY and user rc, and forces the root-owned unprivileged selector. Home is root-owned.
[Dedicated sudoers](../ansible/roles/gateway-runner/templates/openclaw-operator-sudoers.j2) names only
the existing role/Wazuh owners and bounded team lifecycle below. Ordinary
operator accounts and root-login denial remain unchanged.

## Retained Aegis machine enrollment source (#848)

The revised delivery uses Haven for maintenance and keeps the separate Aegis
host off. The following independent Aegis source is retained, not a current
enrollment/build prerequisite.

Source enrolls `prod-arc-maint-01` as a separate machine in the existing
`configure-staff.sh` owner. Its cert-auth role attaches only `aegis-machine`,
without the default policy. That policy permits its own name-bounded X.509
certificate issuance and self-token lookup/renew/revoke, not `secret/arc`, any
other secret store, vendor parents, or auth/policy/CA administration. Its SSH
signing permission is limited to ssh-operators/sign/aegis.
Haven keeps its existing identity and grants. No token or certificate is copied.
The existing `issue-machine-cert.sh` issues the first certificate; the existing
OpenBao Agent template can maintain it without a new identity service.

The distinct SSH source prerequisite now uses stock OpenBao/OpenSSH primitives:
configure-operator-ssh.sh derives role aegis from the existing five-minute
constraint file, changing only its sole principal to aegis-platform-operator.
Aegis cannot use Haven's openclaw role; Haven cannot use Aegis's role. No CA
replacement, new credential store, secret read or policy-management grant exists.

The existing client selects an inseparable role/principal/account tuple from
owner-installed machine_identity: omitted or prod-arc-haven retains Haven;
explicit prod-arc-maint-01 selects aegis / aegis-platform-operator /
aegis-operator. Unknown identities fail before credential/transport use. These
settings are not chat overrides and do not confer queue or staff approval.

The existing account owner now runs once per fixed allowlisted identity. Aegis's
platform_aegis_operator_enabled, _revoke, and _ca are independent of Arc's
existing settings and default false/false/empty. Each account has root-owned home,
its own root-owned principal-restricted trust file and sudo file, and a user-only
sshd match. Same CA does not mean interchangeable principals. The selector derives
account attribution from the OS UID, rejects other accounts and emits only the
account name; no environment-selected identity is trusted. Commands/jobs are
unchanged. Revocation removes only that identity's trust/sudo, retaining shared
root-owned inert helpers so it cannot break an enabled sibling. It never kills
active jobs. Ordinary batch approval, consent and queue/go gates are unchanged.

**Source only: neither account nor private route is activated by this slice.**
Do not point Aegis at Haven's token or grant it arc-read as a shortcut.

PR #883 implements the Agent inventory and admission guards in source.
They require its own common name, key pair and exact token-policy set, without
Arc environment templates or credential copies. Installation remains pending.
With Agent admission (#883) and the distinct operator consumer (#884) merged,
the existing [tailnet policy](../tofu/tailscale/policy.hujson) now defines exactly
two Aegis outbound routes: `tag:maint-gateway` to `tag:openbao` TCP 8200 for
machine authentication/renewal/signing, and to `tag:gateway` TCP 2222 for the
certificate-only `aegis-operator` consumer. The client fixes SSH to port 2222;
this is ordinary OpenSSH, not Tailscale SSH or a customer/workstation route.
No other maintenance egress, device tag, account activation or privilege is added.
Customer/workstation isolation and unrelated-admin denials remain.

**Delivery gate:** Tailscale is already in automatic `APPLY_STACKS`; merging
this policy is a live network change, not inert source publication. The delivery
coordinator must bind review, exact-head checks and the admitted gateway Deploy
before merge. Do not merge it as a source-only no-op or change the shared apply
workflow to bypass that gate. Local tests/mock plans do not prove live policy
acceptance, host enrollment, certificate login or native private delivery.
Merged reviewed source, required checks, the staff-setup YubiKey ceremony,
controller installation, separate first enrollment and live private-route
acceptance remain activation gates owned by the delivery coordinator.

## Fixed command protocol

[platform-operator-command](../ansible/roles/gateway-runner/files/platform-operator-command) accepts
SHA-bound queue execution only when SSH_ORIGINAL_COMMAND matches exactly three space-separated identifiers.
The first is literal 775, the second one job below, the third a full lowercase 40-character main SHA. No main alias,
options, shell syntax, extra whitespace, paths, env or SSH arguments are admitted.

| Job | Installed owner invoked with the validated literal SHA |
|---|---|
| role-run | platform-role-self SHA |
| wazuh-manager | platform-wazuh manager SHA; only after success, platform-wazuh status |
| wazuh-agent-gateway | platform-wazuh agents prod-forge-gateway SHA |
| wazuh-agent-keycloak | platform-wazuh agents prod-keycloak SHA |

### Final Wazuh status

The separate literal request is `775 wazuh-status`.
It invokes only `sudo -n /usr/local/sbin/platform-wazuh status`.
It accepts no SHA, host, query, option or extra whitespace.
The existing dedicated sudo rule already permits this command.
It adds no credential, principal or sudo grant.

This reads installed code, not a caller-selected source commit.
Record the installed helper fingerprints with the shared role installation.
The coordinator must separately admit final status after both agent jobs.
Do not rerun manager configuration to obtain status.

The existing helper calls trust_rebuilt_host before status.
A rebuilt device can change its local marker and root known_hosts.
SSH can also add a new host key through the existing accept-new policy.
This route preserves that behavior; it is not a zero-effect operation.
Runtime admission must cover it and existing diagnostic output handling.
No status call or trust change ran as part of this source correction.
Grafana evidence uses a separately authorized viewer; this command grants no query access.

### Team lifecycle scope (#846)

Exact wire form: `846 team-MODE SHA`, where MODE is only `check`, `layout`,
`apply`, `sandbox-test` or `restore-test`, and SHA is a full 40-character
lowercase reviewed main commit. Both installed machine identities may request
it, each through its existing inseparable signing-role/principal/account tuple:
Haven uses openclaw / arc-platform-operator / arc-operator; Aegis retains
aegis / aegis-platform-operator / aegis-operator. The server independently
requires either OS account from that fixed allowlist, never an environment
claim. Sudo grants the same five lifecycle modes to each account. The fixed argv is
`platform-team-gateway MODE SHA`: its existing owner fixes prod-arc-haven-02,
team-deploy, main ancestry, locks and transient secret cleanup. No caller host,
path, shell, flags or hops; no keys/model-login, Tofu provisioning, mint or destroy.
The separate fixed `tunnel-proof` and `tunnel-proof-cleanup` modes use this same
transport and admission for the [disposable Cloudflare drill](plans/team-tunnel-proof.md).
They are not lifecycle operations on the team host or authority over existing
production tunnels, DNS, Access, customers or paid compute.

**846 is a linked protocol scope, not a queue approval or Deploy ID.** This
selector does not enforce approval: the existing coordinator must first admit
the actual queue/job, fresh fingerprint, reviewed source, private effect approval,
worker-owned Deploy and exclusive slot. A syntactically valid request can run
without an approval artifact at this boundary; never advertise this as an
approval verifier. Source merge is not activation. Reviewed controller/account
installation, default-off CA trust activation, actual queue/private admission
and live certificate acceptance remain gates. UNKNOWN means reconcile, not retry.
Provider provisioning for work-gateway remains with the existing authorized
gateway operator; this certificate lifecycle slice does not complete RoboForge
host delivery. Haven/Arc/Cato
remain in place, and the separate Aegis host stays off. Installing these source
changes is a reviewed main/Deploy stage, not a new human approval hold.

Each owner runs as a separate absolute sudo -n argv invocation, with closed stdin and sanitized
environment. No shell evaluation.
SHA-bound owners verify source on main and take their existing locks.
The status route uses installed code and retains its existing lock behavior.
This selector does not duplicate privileged implementation.
It does not attempt to kill privileged children from its unprivileged UID.
Nonzero stops follow-ups; caller timeout/disconnect is an UNKNOWN remote outcome requiring
reconciliation, never automatic retry. An SSH certificate's expiry does not terminate an established job.

This server-side admission is NOT a queue approval verifier or exactly-once scheduler. The existing
coordinator/queue-check still owns fresh go, job fingerprint, latest-main/changed-path check, predecessor
results and one-job slot. SHA-pinned command text differs from queue #775's existing main text and
requires a fresh fingerprinted record/go before use. Do not infer queue go from successful SSH login.

## Remaining approved work, not new permission questions

[operator-client.py](../scripts/gateway/operator-client.py) now provides the Haven-side transport:
ephemeral Ed25519 key/cert on /dev/shm, five-minute OpenBao signing with the existing explicit machine
token file, strict pinned known_hosts, no SSH agent/config/forwarding/multiplexing/password fallback,
and bounded private capture. It is a library, not a raw-output CLI. Owner-installed config supplies
gateway_host, openbao_addr, openbao_ca (if private trust), known_hosts, machine_token_file, staff_issuer
and samuel_private_audience. These are trusted deployment settings, never chat overrides.
The stock token sink is /run/openbao-agent/token, owned by openbao-agent:openbao-token mode 0640;
the client accepts only that exact service owner/group/mode or a root/current-user owner-only file.
Do not chmod, copy or re-own the Agent credential to accommodate the client. No actual
machine token, trust file, host login or network route was read/tested in this source work.

The shared Cloudflare/Linode parent-read owner retains outside staff-approve.sh batch approval by
default. Explicit --job-approval alone starts dedicated Keycloak openbao-mint device flow INSIDE
a single mint job, before creating its guarded read. The restricted jwt-mint/mint-parent token stays in memory: no token-helper write. Its separate
identity mount/group grants no general staff/handoff/secret-write access and can satisfy only the
two exact vendor-parent control groups. The private message names expected read and user code
to compare on the Keycloak page; a PID alone is not approval context.
The code comparison detects stale links and typing errors, not job origin: the
agent controls both displayed values. The isolated client requests consent,
not an every-job guarantee: Keycloak can reuse a persisted grant or skip
consent when no attached scope is displayed. Synthetic end-to-end proof must
show the named client, Grant/Deny behavior before token release, an attached
consent-displayed scope, and a second sign-in by the same user. One first-grant
screenshot is insufficient. General openbao-cli link substitution is outside
the isolated-client guarantee and is not prevented by comparing the code. A false link can obtain an approve-only token
able to authorize a waiting Cloudflare/Linode parent read, but cannot read a
key or start that read. Origin binding needs a trusted display outside the
agent-writable channel. Samuel must explicitly decide this residual risk on
#781 before enabling the job route; this source does not accept it.
The verification link is in a root-owned 0600 signin.json inside a temporary 0700 device-* directory
under /run/arcforge-mint; only its pickup directory, never the link/code, appears in stderr. Its exact
read is checked before staff authorization; wrapping, gateway and staff tokens are revoked. Existing
attended/test show adapters remain supported without weakening the OpenBao control group.

The fixed protocol now also admits only 781 device-pickup PID. Its root-owned helper reads only one
live mint PID's root-owned 0600 signin.json under its 0700 device directory, with no symlink following,
size/capacity limits, process-start binding (PID-reuse protection), ten-minute age bound and pinned
issuer. No other file/path or shell is accepted. Only this helper's encrypted SSH response contains the
link; normal job stderr still carries non-secret PID/pickup metadata only.

The client deliver_approval adapter takes a caller-supplied NATIVE private messaging function and
verified exact private audience, checks PID/issuer, sends only there and returns receipt metadata,
never the URI/code. Missing or uncertain receipt is not success and must be reconciled without blind
retry/new flow. No CLI/curl/RPC sender fallback exists. Synthetic tests execute the real root pickup
and client adapter with a recorded native-message boundary; this is not a real delivery receipt.

The owning OpenClaw runtime has a native sender in the current direct WebChat. Its recorded-transcript
result is not established to be the adapter fixture's {accepted, id} contract: do not fabricate a
receipt or treat child tool absence as a project blocker. The owner must use the native tool's actual
success/error semantics, preserve the current direct audience, and retain its real delivery evidence.
No external destination has been verified. Native binding remains unproved, not impossible. Do not
activate unattended use until native delivery is bound and live-proved.

Phone Keycloak reachability and NFC success remain real acceptance tests; terminal PIN ceremonies
remain computer-bound. Preserve exact expected-path matching, one unwrap, staff-token revocation and
the vendor-parent control group. Never substitute a GitHub Environment click or send raw links/tokens
to public CI logs. All remaining transport/delivery work stays within the approved full goal.

[Offline acceptance](gateway-operator-route-acceptance.md) separates real source checks from live proof.
An ordinary PR triggers credentialed gateway plans. The maintenance freeze was released for the
approved goal's normal delivery stages; an older coordinator-derived source-only statement is not
an independent human publication hold. A distinct hold requires its actual human source. Publication
still requires working supported publisher binding, required checks, and coordination with the active
gateway slot. Source/review alone does not constitute installation or live acceptance.
One Platform owner continues sequentially after this checkpoint; #804 and customer refreshes retain their
existing owners/order. Do not fan out or repeat the superseded Bitwarden-account approval question.

## Review repair and publication identity (6 November2026)

Exact-head Claude review5795415512 on be20ae75 requires changes despite COMMENTED.
Default-batch, privilege documentation, isolated mint approval, explicit
revocation, sudo argument and full-config repairs must pass independent review,
checks and revised-head Claude GitHub review before ready/merge. No stale verdict.

Samuel's direct WebChat correction relayed by Cato at15:19Adelaide was
"why cant you just use my github account?". For this existing approved827goal
only, use existing managed IAMSamuelRodda. This supersedes bot-App-only hold,
not separate custody, grants, credential handling or runtime gates. Managed
publisher only; preserve completed request92ff6f7e and837, no raw push/extraction.
Separate812/813/S6/S4 contributions need their own supported source binding.
