# OpenClaw certificate-only gateway operator (#781)

**Source implementation; not installed or live-proved.** Stage A (tailnet grant,
CA ceremony, inventory enable, role run, Haven test) turns it on; see
[Stage A](#stage-a-activation-order).
Samuel's 5 Nov direction supersedes the paired-workstation/Bitwarden proposal at local commit
672b73a. Preserve that history; do not activate it. OpenClaw gets its own gateway login, short-lived
OpenBao-signed SSH certificates, fixed sudo/commands and reviewed main. No shared samuel account,
workstation hop, static private SSH key distribution or GitHub Environment approval substitute.

## Shared WARP hostname repair

The fixed profile mode uses the existing #1118 shared-customers lane.
It does not change c0test, a box state, or Windows.

```text
1118 warp-profile-plan <full reviewed main SHA>
1118 warp-profile-apply <full reviewed main SHA>
```

The plan uses only read-only keys in the existing sandbox.
It shows the full shared plan and the selected profile plan.
Only installed code selects `cloudflare_zero_trust_device_default_profile.warp[0]`.
The caller cannot select a stack, workspace, target, count or option.

Record both plans in the Deploy journal.
Require independent review of the selected plan before the apply.
The apply requires the exact-wire YubiKey approval in `reviewed-apply.apply-customers`.
Admission is Arc-only.
Install reviewed source through the normal role route before this cut.
Both owners compare installed bytes with selected source before provider credentials.

The apply holds the shared state lock across all phases.
It validates the full plan, then saves and validates the selected plan.
The selected plan may only replace the retired Access hostname with `arcforgelabs.cloudflareaccess.com`.
All other Include entries and writable profile settings must stay unchanged.
Only the provider-computed `policy_id` may be unknown.
Imports, moves, outputs, creates, deletes, replacements and other changes stop the apply.

The full plan may retain the recorded c0test tunnel rename from #1966.
The owner reports that change as deferred and never applies its saved full plan.
Any other residual change stops the cut.
After the apply, fresh plans must show the new Include hostname and the same deferred residual.
The receipt distinguishes a computed-only `policy_id` difference from a clean plan.
It never reports the full stack as clean while c0test remains deferred.

The reconnect session owns Windows verification and normal WARP sign-in.
No pairing reset, CLI install, Access relaxation or network fallback change belongs to this cut.

## Implemented certificate-login slice

[configure-staff.sh](../scripts/openbao/configure-staff.sh) invokes
[configure-operator-ssh.sh](../scripts/openbao/configure-operator-ssh.sh) under the existing temporary
staff-setup root token. A separate ssh-operators engine holds a generated Ed25519 CA private key;
it never leaves OpenBao. Setup reuses the existing CA and refuses a partial/wrong-type mount rather
than regenerating trust. [The role](../scripts/openbao/operator-ssh-role.json) signs user certificates
for only arc-platform-operator, maximum five minutes, with no host certificates, caller-selected
extensions or critical options. The certificate expires at most five minutes after signing;
OpenBao's default `not_before_duration` (30 seconds, for clock skew) starts its window 30 seconds
earlier, so `ssh-keygen -L` shows 330 seconds. The backdate adds no time after signing. No svc-* mount or gateway self-administration grant is introduced.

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
active jobs. Ordinary batch approval, consent and the YubiKey gate are unchanged.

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

**Delivery gate:** Merge does not apply the Tailscale policy. The delivery
coordinator must bind review, exact-head checks, selected main source and the
admitted gateway Deploy before a separate explicit [manual cut](gateway-access.md#manual-deployment-cuts).
Do not treat source publication as live network acceptance or bypass admission.
Local tests/mock plans do not prove live policy acceptance, host enrollment,
certificate login or native private delivery.
Merged reviewed source, required checks, the staff-setup YubiKey ceremony,
controller installation, separate first enrollment and live private-route
acceptance remain activation gates owned by the delivery coordinator.

## RoboForge current team-server source (#1585)

See [RoboForge machine identity](roboforge-machine-identity.md) for the independent
CN/signer/account, activation order and the missing private route. Since
26 Nov 2026 RoboForge is the deploy operator (Arc is the backup): the account
has the source-bound team server repair menu with required YubiKey approval at the
installed privileged owners (2 December 2026), not a blanket own-server ban.
The unrelated 846 team-* host and Arc-only custody targets remain excluded.
It works only after
the private route, the enrolment record and the staff signer step.

## Stage A activation order

Stage A gives Arc on Haven a working route to the fixed commands below. Each
live step has its own journal and runs from reviewed main.

1. **Tailnet grant.** `tag:openclaw-gateway` to `tag:gateway` TCP 2222 only
   ([policy](../tofu/tailscale/policy.hujson)). Operator apply of `tofu/tailscale`.
2. **CA ceremony.** `scripts/openbao/staff-ceremony.sh <main SHA>` on
   an admitted trusted staff client with Samuel's YubiKey runs configure-staff.sh, which makes
   the ssh-operators CA and role once. Record the public CA fingerprint.
3. **Enable.** A pull request sets `platform_openclaw_operator_enabled: true`
   and the verified PUBLIC CA in inventory. One `platform-role-self` run at
   that main installs the account.
4. **Haven test.** Arc signs a five-minute certificate and runs one read-only
   job (`wazuh-status`). Check that plain keys, other principals, a shell, a
   PTY and forwarding are refused, and that ordinary operators still sign in.

Stage A does not turn on `--job-approval` (the phone sign-in for new
credentials). That waits for Samuel's decision on the residual risk on #781.

## Fixed command protocol

[platform-operator-command](../ansible/roles/gateway-runner/files/platform-operator-command) accepts
SHA-bound execution only when SSH_ORIGINAL_COMMAND matches exactly two space-separated identifiers:
one job below, then a full lowercase 40-character reviewed main SHA. The job is not tied to a queue
number; its gate is reviewed main. No main alias,
options, shell syntax, extra whitespace, paths, env or SSH arguments are admitted.

| Job | Installed owner invoked with the validated literal SHA |
|---|---|
| role-run | platform-role-self SHA |
| wazuh-manager | platform-wazuh manager SHA; only after success, platform-wazuh status |
| wazuh-agent-gateway | platform-wazuh agents prod-forge-gateway SHA |
| wazuh-agent-keycloak | platform-wazuh agents prod-keycloak SHA |
| wazuh-agent-staff-keycloak | platform-wazuh agents prod-staff-keycloak SHA, only inside a door window (tofu/staff-keycloak-host README) |
| wazuh-agent-openbao, wazuh-agent-openbao-2, wazuh-agent-openbao-3, wazuh-agent-openbao-unseal | platform-wazuh agents prod-forge-openbao[-2\|-3\|-unseal] SHA |

### Read-only many-boxes checks (#1066)

The same route adds `tofu-plan-customers SHA` and `tofu-plan-estate SHA`
(`platform-reviewed-plan tofu/(customers|estate) SHA`, the same sandbox and
locks as below), and `1066 customer-check-c0test SHA`, which runs only
`platform-customer-gateway check c0test SHA`: the test box, check mode, a full
SHA. Haven/Arc only; Aegis is refused. No apply, `users`, `restore-test`,
other box, `main` alias or option is admitted. Activation is the checklist
below: a journal, `role-run SHA`, then the three read-only requests.
They change nothing; a plan that shows a change for `c0test` is reported, not
applied.

### c0test Gateway service state (#1515)

`customer-health c0test SHA` is an Arc/Haven-only, no-stop job bound to a full
reviewed main SHA. It uses the existing customer deploy identity and strict
host-key pin without updating it. The root-only transport lookup uses plan keys
and reads only the shared state's c0test binding and build token. The route
does not depend on RoboForge enrollment. The fixed worker
reads only the Gateway's systemd user-unit state, even when OpenClaw config is
invalid. The receipt contains a UTC observation timestamp, source SHA and the
enumerated load, active, substate and result fields. It proves service state,
not application readiness, CLI/plugin health, shell isolation or restore.

After review, required CI and merge, open a separate journal to install
the reviewed gateway role on prod-forge-gateway. The admitted Arc operator runs
`role-run SHA` because both the forced selector and its sudo rule change
(`tools-run` cannot install them). With the matching client on Haven, run
`admit customer-health c0test SHA` first. Submit `job-start customer-health
c0test SHA` once, retain its ID, and read it with `job-read ID 0` (continue from
`next` as needed). Record the job ID and sanitized result on #1515. Reconcile a failed or
uncertain job by its existing ID before any new attempt. This does not run the
customer role or authorize a c0test apply or restart.

### Clean c0test rebuild

Samuel selected replacement of the whole c0test VPS on 2 December 2026.
The replacement deletes local data, not the offsite backup bucket.
The fresh role uses the current reviewed OpenClaw release pin.
The reset install pin is 2026.12.1. Recheck the official stable release before installation.

The newer order, "delete the backups and the c0test. fresh box" (2 December
2026), is a separate Arc-only operation, not a change to the preserving
commands below:

- `c0test-reset-plan SHA` (one-sitting) reads the fixed host replacement
  and a refresh-only plan targeted at the complete `module.gateway["c0test"]`.
  It prints the exact non-no-op address/actions, fixed shape, source and saved
  random opaque saved ID; no values, artifact hashes or secrets. It never mints, purges, writes a floor,
  applies a plan or changes a host pin. An unknown check needs separate,
  exact-source proof. Failed or incomplete checks always stop the reset.
  Unapproved dependency drift, output/type/sensitivity changes and extra actions
  also stop it. Missing proof does not permit a full shared refresh.
  The [reset proof contract](gateway-access.md#separate-c0test-fresh-reset)
  binds actual inputs, source, state and exact dynamic check instances.
- `c0test-reset SHA ID` requires its exact YubiKey wire (including inside a
  sitting). Box exclusive → shared-customers state exclusive → role shared
  locks remain held throughout; source floors and installed owner byte equality
  precede provider credentials. A root-only exclusive attempt reservation is
  durable before the first same-body writer authority PUT. Unknown effects
  retain that receipt and job; no automatic retry, purge or replacement.

The coordinator must first record Samuel's independent actual-plan verdict for
this SHA and opaque ID in the Deploy journal, then request the exact-wire
hardware sitting. Root consent binds the wire, not inspection; no new machine
attestation or caller boolean substitutes for the recorded human review. See
[retained reset integration](gateway-access.md#retained-reset-source-integration-not-live-acceptance).
The downstream sequence applies only the retained delete-then-create host plan for
Linode `110786270`, at its existing address and approved shape. The old host
is gone before the purge; the fresh stock image has no backup timer, and no
customer role runs before the purge verifies empty. Thus the old timer cannot
race the final empty proof. The fixed root helper is exactly
`/TOOLS/sbin/mint-token c0test-backups-purge` (no options): the parent
requires JSON `c0test_backups_purge="verified"`, a nonnegative integer
`deleted` count, `empty=true` and
`token_revoked=true`. Failure after replacement preserves the new provider
ID and phase and stops; another request must not replace it again.

A separate target-bound refresh-only saved plan reconciles stale root outputs
before any customer role reads them. Only the c0test ID/public IP delta is
allowed; all other outputs, types and sensitivity remain unchanged. Resource
actions may only be no-op/read. Only this tunnel's computed connection fields
`connections`, `conns_active_at`, `conns_inactive_at` and
`status` may drift; identities, name, configuration, secrets and every
other field remain identical. No WARP/domain/shared-setting drift is admitted.
The equivalent old-ID/IP preview proof must pass before the authority PUT.
The old global `c0test_output_check` remains unchanged and strict.

After verified purge, the existing writer is rebound to the new public host
addresses only, and the existing first-boot checks replace the old SSH pin.
There is no restore, own-state migration, tunnel rename, bucket resource delete,
WARP write or change to another box. The reset ends with a fresh role still
pending; a role failure must not restart this reset. The new Deploy is
`2026-12-02-c0test-fresh-reset`. Source tests do not establish a live plan,
provider response, installed shelf or completed deletion.

The Arc-only commands are:

- `c0test-rebuild-plan SHA` checks the saved replacement plan with the apply keys.
  Its lane is one-sitting, not the ordinary read-only plan sandbox.
  It does not apply, change a floor, remove a host pin or enroll a host.
- `c0test-rebuild SHA` requires the exact YubiKey wire.
  It replaces only Linode instance `110786270` at the existing resource address.
  The provider must delete the old VPS before it creates the replacement.

Both commands hold the box lock, the shared state lock and the shared role lock.
The running owner and OpenTofu wrapper must match the selected source bytes.
Source floors, recovery custody and the old host pin are checked before deletion.
Every other resource change stops the saved plan before apply.
The existing tunnel, firewall, backups and shared WARP settings stay unchanged.

A full refresh-only plan checks all outputs before deletion.
After replacement, a saved refresh-only plan updates only the c0test ID and public addresses in `gateways`.
It refuses resource drift or any other output change.
A second refresh-only plan and a direct saved-output read prove convergence.
These plans do not apply the unrelated WARP or SSH configuration changes.

The root-only receipt records the old ID, source, public host pins and each phase.
An existing receipt or a different provider ID stops another rebuild request.
A failed or uncertain request keeps its job ID for reconciliation.

The first SSH contact uses the existing customer policy: trust on first use
through the unchanged tunnel, then strict host-key checks.
This is not independent cryptographic proof of the provider instance identity.
The owner disables SSH multiplexing and waits for successful cloud-init completion.
It checks the new instance ID, hostname, metadata guard, tunnel and SSH settings.
A later failure never resets the host pin again.

Before VPS deletion, the owner proves permission to update the existing backup writer.
It sends the same token body and verifies readback without changing the access rule or secret.
After replacement, it changes only the writer address rule to the new public host addresses.
The existing credential file, token secret, expiry, bucket policy and archive objects stay unchanged.
A refusal or uncertain token update stops the rebuild.

After the rebuild releases its locks, use the separately admitted customer jobs.
Run the customer check and apply at the same reviewed source.
Do not run the customer owner while the rebuild holds the box lock.
A fresh backup prefix preserves old archives without restoring their contents.
The final acceptance requires the selected OpenClaw version, Knowledge and browser access.

### ClawRouter snapshot and admin token (#1287)

`1287 clawrouter-snapshot` and `1287 clawrouter-rotate-admin-token` let
Haven/Arc run `platform-clawrouter` (on the tool shelf in
`/usr/local/libexec/platform-runner`) with no commit, option or target.
The tool reads main itself.

- `snapshot` (no-stop) reads the router's policies, tenants and sanitized
  grants through Access and the admin token, and writes them root-only under
  `/var/lib/platform-clawrouter/snapshots/`. It prints counts only. Run it
  before a router upgrade.
- `rotate-admin-token` (YubiKey) makes a new admin token and sends only its
  SHA-256 to the Worker secret `CLAWROUTER_ADMIN_TOKEN_SHA256`. It writes
  the token to `clawrouter/admin-token`, and then an admin read through
  Access must answer. One approval on Samuel's device covers the listed steps:
  the mint and the revoke of a 1 hour Workers Scripts Write token, bound to
  the gateway's address. If an earlier run left a token name, its revoke
  comes first. A run that stops leaves the token name or `admin-token.new`,
  and the next run deals with it (`platform-clawrouter`, docstring).

### First set-up of a stack (#1196)

`1196 stack-state-key-<stack> SHA` and `1196 stack-keys-<stack> SHA` let
Haven/Arc run `platform-stack-setup` for one stack of that tool's own table.
Today the table holds `clawrouter-access` and `clawrouter-router`. The caller gives no scope,
token name, file or option; they are fixed in the tool.

- `state-key` makes the state passphrase once and prints only its SOPS
  ciphertext, for a reviewed pull request to
  `secrets/tofu-state/<stack>.sops.yaml` and a role run. A second run prints
  the same bytes.
- `keys` mints the plan token (read) and the apply token (write) into
  `plan/<stack>.env` and `apply/<stack>.env`, under one approval on Samuel's
  device for the listed steps (the batch protocol of `1166 order-state-setup`).
  For each missing file the list is: revoke a token of that name that is
  bound to the gateway's address (`--missing-ok`), then mint it. A token whose
  file is missing has no key that anyone holds, and its name would block the
  mint. Each token works only from the gateway's address and ends after 90
  days. It never writes over a file or adds to one. A stop prints the step
  and mint-token's exit code, as `platform-order-setup` does (#1225).

The order for a new stack is: state bucket, `state-key`, the ciphertext pull
request and a role run, `keys`, `tofu-plan-<stack> SHA`, then the bounded
apply at the journal's exact counts. To add a stack, add it to the
table, the sudo row and both wire checks in one pull request.

### Tools-only run (#1193)

`tools-run SHA` runs `platform-role-self tools SHA` for both certificate
accounts. It fills the tool shelf of that commit beside other jobs, and
refuses with nothing done if the rest of the role would change; that commit
then needs a full `role-run SHA`. `role-check SHA` runs
`platform-role-self check SHA`: the whole role in check mode with its diff.
It changes nothing. Read its diff, then run `role-run SHA`. Each of the
three takes a release tag (`vYYYY.M.N` or `vYYYY.M.N-beta.K`) in place of
the commit.

### Team server stock Bubblewrap profile repair

Replace `TEAM_ID` in the following examples with the pinned team server ID from the private inventory. No other target is allowed.

The fixed Arc/Haven operation is `customer-bubblewrap-profile TEAM_ID SHA`.
It does not extend the package-only operation. Each repair consumes one exact
reviewed-source YubiKey approval through the installed customer owner.
RoboForge, Aegis, other targets, caller-selected profiles and extra flags are
not admitted, including nested sittings.

This route is for the observed ordinary-user Bubblewrap loopback refusal.
The error alone does not establish AppArmor as its cause. Before any write,
the worker checks the fixed host/provider, supported Ubuntu and AppArmor,
package-owned system Bubblewrap, the ordinary user's executable selection,
namespace settings, profile custody and conflicts. Activation requires the
existing restricted-namespace settings and a fresh relevant AppArmor rejection
during the same bounded probe. Missing evidence refuses before writes.
It refuses unsupported or ambiguous state instead of changing global policy.
The stock Ubuntu profile attaches only to `/usr/bin/bwrap`; its child policy denies capabilities.

Only the exact reviewed stock profile may be created and loaded. The worker
must preserve existing differing content, local overrides, disabled profiles
and unrelated loaded policy. No package transaction, global sysctl change,
customer role deployment, Gateway restart or AppArmor service reload occurs.
It retains a bounded ordinary-user read-only Codex probe and exports only a
fixed receipt, refusal stage and profile digest, never raw diagnostics.
Loaded-policy refusal stages distinguish metadata, limits, duplicate names,
stock conflicts/hashes, attachments, listing, partial stock policy and opaque
source scan/closure/names/hash/missing-source failures. Closure labels further
distinguish limits, custody, directory entries, reads, decoding, active aliases,
include syntax, include paths and optional-include parent custody. Name labels
distinguish parser command failure, output decoding, empty output and singleton
mismatch. The pinned stock inventory still has its own refusal. Generic
multi-profile sources use the complete-source proof below. Its fixed labels
are inventory, member, preprocess, structure, equivalence, binding and hash.
The structure stage has these exact fixed suffixes:

- decode, directive, charset, escape, quote, tokens and pattern.
- header, name, attachment, duplicate, limit and end.
- body_abi, body_construct, body_terminator and body_brace.

Each suffix extends loaded_policy_complete_structure_ in the receipt.
The generic loaded_policy_complete_structure label remains for unexpected failures.
Nested structural failures retain only exact fixed labels. The controller rejects other labels.
These labels are diagnostic only. They change no accepted map, command or effect order.
The body_abi label distinguishes an existing rejection; ABI declarations inside bodies still refuse.
These labels do not export names, paths, line numbers, counts, source text, hashes,
command output or exceptions. The existing fixed stock profile digest remains unchanged.
They do not identify the denying control.

For generic sources with more than one parser name, the worker retains the
trusted include closure, root custody, alias rejection and input/output bounds.
It preprocesses the complete original source with kernel loading disabled.
It reads every expanded line and builds one unique map of top-level headers.
Both original and expanded parser inventories must be unique and exactly match
that map. The requested name must occur once. A discovery regex is not an
attachment proof, including when it finds a nested declaration first.
Includes can introduce headers, but those headers must pass the same map check.

The bounded grammar accepts these forms:

- Literal normalized absolute path attachments, with no pattern or variable.
  Each attachment must differ from /usr/bin/bwrap. Stock profile names refuse.
- Explicit profile NAME /absolute/path declarations and path-named declarations.
  A simple named helper can use profile NAME without an attachment.
- No flags, or only flags=(attach_disconnected).
- Each opening header brace ends its code line. Each closing brace stands alone.
- ABI declarations and @{NAME}= or @{NAME}+= assignments before the first profile.
  Assignment values use restricted quoted or unquoted pattern/variable tokens.
- Comma-ended body rules, with quotes and comments handled separately.
  Balanced path/AARE/variable tokens can contain braces. An AARE is an AppArmor
  path pattern. Other body braces refuse.

Nested profiles, hats, namespaces, qualified names, conditional blocks,
qualifier blocks, late assignments, leftover includes, escapes and uncertain
lexical forms refuse. This subset can reject valid AppArmor policy.
Existing token and comment limits remain unchanged. Quoted spaces in body or
assignment tokens refuse. Non-ASCII text refuses even inside comments.
A comment that starts with # include also refuses as a leftover directive.
These diagnostic labels do not repair those known false refusals.
The real parser must compile the complete original and expanded text to equal,
nonempty bytes. SHA-256 of that complete buffer must equal the requested
profile's loaded raw_sha256. A member hash, split section or name match cannot
replace that equality. This proves only the requested row's source binding.
It does not establish atomic group state or the state of other loaded rows.
The existing singleton and pinned stock-man proofs retain their own behavior.
Candidate discovery is conservative and closure-first. An include-only candidate
with a unique inventory that lacks the requested name is skipped. A conflicting
lexical target declaration still refuses. An unsupported earlier candidate can
refuse before a later matching source. No fallback bypasses a matching refusal.
Local fixtures and no-load parser experiments are not live kernel acceptance.

The non-attaching child profile loads first. A partial load returns `uncertain`
and retains its receipt; it does not unload policy or retry automatically.

The new fixed selector and Arc-only sudo grant require a normal reviewed
`role-check SHA` and gateway `role-run SHA`. A tools-only run cannot install
these admission changes; do not weaken its non-shelf drift guard. Check the
role diff and reconcile current jobs before the separately approved role run.
This installs the permission owner on the admin gateway, not the customer role.

After installation, verify custody, record the fresh lane fingerprint on
[Deploy #1628](https://github.com/arcforgelabs/platform/issues/1628), and use
non-writing admission before the exact repair approval. Retain the detached
job ID and reconcile interrupted or uncertain effects before another attempt.
A reversal may remove only file/profile state this operation created; never
unload pre-existing or unidentified policy. The ordinary-user probe must pass,
then the actual ClawSweeper flow must pass. Profile activation alone does not
complete restoration.

### Team server read-only Bubblewrap diagnostic

The proposed Haven/Arc job `customer-bubblewrap-audit TEAM_ID SHA` requires a
one-time YubiKey admission for the exact reviewed wire. It uses the same
box lock, pinned SSH host and reviewed-worker comparison as the package job
below, but never calls APT or changes sandbox settings. The worker itself
first runs the read-only Codex sandbox probe as the ordinary gateway user
`openclaw` (`codex sandbox --permission-profile :read-only -- /usr/bin/true`)
and reports only its exit code and a fixed diagnostic category, not raw output.
The login shell first changes to the ordinary user's home directory. `sudo -H`
sets HOME but does not select a working directory; an inherited removed or
unreadable admin directory must not become the sandbox test directory.
This fixes the probe setup, not a proven customer sandbox failure.
The worker captures at most 16 KiB of stderr privately for at most 60 seconds.
Timeout or excess output kills and reaps the probe process group.
`probe_status` is `ok`, `loopback_setup_denied`, `namespace_setup_denied`,
`cli_usage`, `directory_error`, `configuration_error`, `launcher_error`,
`sandbox_start_error`, `other_failure`, `timeout`, `unavailable` or `output_limit`.
Startup categories match fixed directory, configuration, launcher or sandbox-construction
diagnostics. They do not report a policy denial. Generic permission errors stay
`other_failure`. These categories describe observed error text, not the control that caused it.
Unknown text stays `other_failure`; no stderr, path or exception text is emitted.
No second route to that user is needed. The worker reads at most 128 kernel journal records from the
preceding two minutes and emits counts, not messages. Zero matches do not
rule out a denial; matches are not proof of which process caused this probe
to fail. No local runner or policy change is authorized by the result.

### Team server bubblewrap package repair (Deploy #1574)

`customer-bubblewrap-only TEAM_ID SHA` is a YubiKey job on Haven/Arc only.
`SHA` is a full reviewed main commit. There are no caller-selected packages,
flags, shell commands or inputs. The owner takes `customer-TEAM_ID` exclusively,
then `gateway-role` shared, validates the reviewed manifest and built account,
and checks that the running worker matches the literal worker in that commit. The existing
customer deploy identity connects through the box's Access tunnel with strict
host-key checking. A missing pin is a stop, not permission to enroll a key here.

The fixed worker uses the box's Ubuntu `python3-apt` and existing APT lists;
it does not refresh them or bootstrap dependencies. Under the APT frontend lock,
it refuses a dirty dpkg state or a transaction other than one new `bubblewrap`
advertised only by trusted Ubuntu sources. An installed package is left alone. Success prints
`bwrap --version` and whether the package was installed or already present. APT
runs the distro package's normal maintainer scripts; automatic `needrestart`
is suspended for this transaction. The job has no Gateway restart path and does
not run the customer role, change its drift guard, or touch any plugin or Homebrew
configuration.

The `Bubblewrap worker proof` PR workflow runs the literal worker bytes through
`/usr/bin/python3 -I -` in two disposable Ubuntu 24.04 containers on GitHub-hosted
runners, including on drafts. The install case uses the signed Ubuntu archive and
checks that `bubblewrap` is the only package change. The refusal case uses a local
synthetic candidate that requires one absent dependency, then checks that dpkg
inventory and journal and APT automatic marks are unchanged. The logs identify
the checkout, worker digest, package plan, outcome and duration. This is package
transaction evidence only: it does not exercise the gateway admission, Access
SSH, the live box's APT lists, or sandbox startup.

1. After independent review, required CI and merge, admit a **separate gateway
   role installation Deploy** at the reviewed main SHA. `tools-run` alone is
   insufficient: the unprivileged selector and Arc-only sudo template are role
   tasks outside `shelf`. Use the existing admitted `role-run SHA` to install
   these and the new customer owner shelf. Do not weaken the tools-only guard.
   Verify the installed selector, sudo rule and current owner/shelf against the
   chosen source; use the reviewed client from the same source.
2. On #1574 record the fresh fingerprint for `customer-gateway.bubblewrap-only`
   and the exact wire. There is no
   separate package dry-run wire: record that the exact transaction is checked
   under lock immediately before commit. The old customer check is not a plan
   for this job. Run `admit customer-bubblewrap-only TEAM_ID SHA` without writes;
   verify it names the expected owner and passes the sudo check. Reuse the
   target order and obtain the exact-wire native device approval before the job.
   Do not ask for another go line.
3. Retain the detached job ID, reviewed SHA and sanitized package/version result.
   An unsuccessful or unknown outcome requires reconciliation with the same job
   ID before any new approval or attempt. No customer apply or restart follows
   from this approval.

### Bounded reviewed apply (#1118)

`1118 tofu-apply-<stack> SHA <add> <change>` lets Haven/Arc apply one named
stack: `tofu/prod-forge-openbao`, `tofu/grafana`, `tofu/stripe`,
`tofu/console`, `tofu/clawrouter-access`, `tofu/clawrouter-router` (#1279, the router upgrade), `tofu/keycloak`, `tofu/keycloak-host` (#1191; the customer
sign-in and its box, lane YubiKey) or `tofu/vultr-identities` (#1166; it has an apply key only
while the one-time Vultr owner key is placed, its README steps 2 and 6). The journal names the stack, the SHA and the counts, and
Samuel's order on that record is the approval. Aegis and ordinary requests are
refused on this certificate route (ordinary operators already have
`platform-tofu apply`). Dedicated sudo grants only
`platform-reviewed-apply tofu/<named stack> SHA <add> <change>`, never
platform-tofu itself. `0 0` is an output-only apply (#1415): it runs only
when the plan changes an output and no resource, for example after an apply
whose provider erred once its changes were made.

The root helper takes the source as `platform-reviewed-plan` does (main
ancestry, fresh private tree, shared role lock). It then runs platform-tofu
root mode as `PLATFORM_TOFU_JOB=reviewed-apply`, which admits only init, a plan
saved to `reviewed.tfplan`, `show -json` of that file and apply of that saved
file, on the named stacks. Before the apply, the saved plan must be exactly
`<add>` creates and `<change>` updates. Any delete, replace, move or
forget, any other count, or a check block of the stack that fails, stops the
run with nothing applied. An import also stops it, unless its address is on
the fixed `IMPORTS` list of that stack in the helper (today only
`cloudflare_zero_trust_access_application.console` of tofu/clawrouter-access,
#1196, and `cloudflare_workers_script.edge` of tofu/clawrouter-router, #1279). A listed import counts in `<change>` when it also updates, and the job
prints its address. In the same way, a delete, forget or move passes only when
its exact address and action are on the fixed `RETIRED` or `MOVES` list of that
stack (today none: the six tofu/keycloak rows of #1191 were listed for one
apply, Deploy #1301, and taken off after it). They do not count in `<add>` or
`<change>`; the journal names them and the job prints each one. A replace never passes. Other deletes
stay with a person (`platform-tofu destroy-target`). An in-place update can still
lose data (a resize, a rule removed, a price made inactive), and any SHA on
main is accepted, so an older SHA is a rollback: the journal must name
each update and the SHA. After the apply, a second plan must show no changes. Values are never printed; errors print their type.

[Server retirement](operations/server-retirement.md) will use a dedicated reviewed handler with one hardware approval. This grants no additional generic apply, destroy or agent permission. Existing routes remain unchanged.

To add a stack: one pull request changes the four lists together
(`platform-reviewed-apply`, platform-tofu `reviewed_apply_args`, the sudoers
template and both operator command checks), then a role run. A stack that
needs a terminal or a YubiKey during apply cannot be added.

### First team server order jobs (#1166)

Handover #1166 needs gateway steps that the certificate route did not have.
Each one is a fixed job at a full reviewed main SHA. Haven/Arc only; Aegis
and ordinary requests are refused. No `main` alias, stack, path, target,
identity or option is admitted. The forced command gives every job an
empty input, but the key input job.

| Wire | Installed owner | What it does |
|---|---|---|
| `1166 console-migrate SHA` | `platform-console migrate SHA` | Applies the reviewed order database migrations in their pinned order |
| `1166 console-stripe-values SHA` | `platform-console stripe-values SHA` | Root reads tofu/stripe's outputs and places the webhook secret, price IDs, credit packs and coupons in the console env files |
| `1580 console-local-pilot-handoff PAIRING SHA` | `platform-console local-pilot-handoff PAIRING SHA` | Arc/Haven only. One exact YubiKey approval, then root seals the selected Local pairing's Console output to the registered keychain YubiKey |
| `1166 console-runner-token SHA` | `platform-console runner-token SHA` | Root reads tofu/console's order runner token and places it as `order-runner/runner-api-token.json` |
| `1166 console-account-values SHA` | `platform-console account-values SHA` | Root reads the console-accounts client secret and the Keycloak admin API service token from OpenBao (the gateway's certificate sign-in), and the admin API address from tofu/keycloak-host's outputs, and places the four values in `apply/console.env` |
| `1166 console-metronome-values SHA` | `platform-console metronome-values SHA` | Root reads the console Metronome key in `apply/console.env`, finds or makes (by fixed name) the `router_usage` metric, the products AI use, Prepaid credit and Plan AI allowance, and the AUD rate card with AI use at our cost (`catalogue/router.json` `router_aud_per_usd`), and places the five IDs as `TF_VAR_metronome_config` in both console env files |
| `1118 tofu-apply-vultr-identities SHA <add> <change>` | `platform-reviewed-apply` | The bounded apply above, for the two `tofu/customers` service users |
| `1166 order-vultr-keys SHA` | `platform-order-setup vultr-keys SHA` | Root runs `vultr-place-keys --only customers-read` and `--only customers` (a dry run of both first) |
| `1166 order-stripe-state-key SHA` | `platform-order-setup stripe-state-key SHA` | Makes the tofu/stripe state passphrase once and prints its SOPS ciphertext for a reviewed pull request (`secrets/tofu-state/stripe.sops.yaml`); a second run prints the same ciphertext |
| `1166 order-state-buckets SHA` | `platform-order-setup state-buckets SHA` | Makes the `stripe`, `clawrouter-access` and `clawrouter-router` state buckets through tofu/bootstrap, and nothing else |
| `1166 order-stripe-state-keys SHA` | `platform-order-setup stripe-state-keys SHA` | Mints the two R2 state keys of tofu/stripe into `plan/stripe.env` and `apply/stripe.env` |
| `1166 order-state-setup SHA` | `platform-order-setup state-setup SHA` | The two jobs above in one job, with one device approval for the listed steps |
| `1166 order-console-key-scopes SHA` | `platform-order-setup console-key-scopes SHA` | First set-up (a key file is not there): mints the Cloudflare token and state key of `plan/console.env` and `apply/console.env` with all their permission groups; one device approval for the two. With both files there: replaces the two tokens with copies that also hold the permission groups of the order database, the order runner API and the checkout; one device approval |
| `1166 order-backup-key-<box id> SHA` | `platform-order-setup backup-key <box id> SHA` | Stage 7: mints the backup key of one box into the file the order runner waits for |
| `1166 order-place-key-<slot>` | `platform-order-setup place-key <slot>` | Key input job: takes one console-made key on the session's input and gives it to the installed `place-key` for the one fixed target of the slot. Refused when the slot holds a key |
| `1166 order-replace-key-<slot>` | `platform-order-setup replace-key <slot>` | The same, and writes over the key of the slot |
| `1166 order-remove-key-vultr-owner` | `platform-order-setup remove-key vultr-owner` | Takes the one-time Vultr owner key out of `apply/vultr-identities.env` (tofu/vultr-identities README, step 6) |

These jobs give Arc one more apply stack, four jobs that move a secret
inside the gateway, one job that uses a secret there without moving it
(`console-metronome-values`: the key stays in the job's process), five jobs that mint a key with a person's approval and
the key input job. In three copy jobs (`console-stripe-values`,
`console-runner-token`, `order-vultr-keys`), root copies the value from
OpenTofu state to its fixed file; in `console-account-values`, root copies
it from OpenBao, which only root can sign in to with the gateway's
certificate. A value is never printed, never in argv
and never leaves the gateway. The key input job is the one job that takes a
value from outside the gateway ([Key input job](#key-input-job)). Arc gets
no general `platform-tofu`, `place-key`, `vultr-place-keys` or `mint-token`.

The five mint jobs (`order-state-buckets`, `order-stripe-state-keys`,
`order-state-setup`, `order-console-key-scopes`, `order-backup-key-<box id>`) use
`mint-token --job-approval`: each approval prints `approval process <pid>`,
Arc sends the private link from `781 device-pickup <pid>` to Samuel, and
nothing is minted until he approves on his own device. Start them with
`job-start`, so the link can be read while the job waits. Run
`781 device-pickup <pid>` as soon as each `approval process <pid>` line
shows: an approval that waits 300 seconds times out and the job fails.

- `order-state-buckets` needs R2 write on the account to make a bucket. Its
  token has a new random name, lives 1 hour at most, stays in the job's own
  root-only file and is revoked when the job ends (a second approval).
  platform-tofu admits only four commands for it
  (`PLATFORM_TOFU_JOB=order-setup`, tofu/bootstrap). The plan leaves out the
  `gateway-widgets` bucket, which the #1184 job makes. The saved plan may
  hold only creates of the two named buckets with their exact names; any
  other change stops the job with nothing applied, and a second plan must be
  empty. If the revoke is not approved, `state-buckets.pending` stays and
  the next run does only that revoke. The marker also stays when the mint
  stopped after it asked for the token and wrote no key file (mint-token
  exit code 3): the token can exist, nobody holds its value, and the next run
  ends it. That revoke uses `--missing-ok`, so a marker whose token was never
  made is cleared by one approved read and never blocks the job. The receipt
  (`made`, `applied`) prints before the revoke, so a stop after the apply
  still shows what was made.
  A tofu step that stops names its cause in a fixed text of the job
  (`tofu init stopped: the state bucket refused the new key (403)`, for
  example), with OpenTofu's headline in letters only; tofu's own output, which
  can hold provider text, never reaches the job log. init alone tries again,
  up to 6 times 15 s apart, on a 401, a 403 or a network error, because R2
  can take some seconds to take the S3 keys of a new token (Deploy #1219).
  A mint or revoke that stops names its action (`mint` or `revoke`) and
  mint-token's exit code. 1 is every stop of mint-token's own: a refusal,
  no approval in time, or an OpenBao, network or file error. 2 is refused
  arguments. A mint with 1 or 2 left no new token. 3 is a mint whose token
  can exist with no key file. Any other code (a kill, for example) has no
  known cause, and a token can exist. After a revoke that stops, the token
  can still exist. `order-state-setup` also names the place: the approval,
  or the step of its list. mint-token's own output never shows: it can
  hold the approval link.
- `order-state-setup` is `order-state-buckets`, then
  `order-stripe-state-keys`, with one approval (Samuel chose "Yes, one
  approval for a list" on 14 November 2026). It uses
  `mint-token --job-approval batch`: the job gives the whole list first (the
  1 hour token, its revoke, each missing state key; at most 4 steps), every
  step is checked and printed before the sign-in, and the parent key is read
  once. The job prints one `approval process <pid>` line and one
  `this one approval covers step <n> of <m>: <mint|revoke> <token name>`
  line for each step; Arc reads them with `approval_steps(output)` and gives
  them to `deliver_approval(..., covers=[...])`, so Samuel's private message
  lists every step. The client refuses a list that is not steps 1 to m in
  order. The list in the message is the job's output as Arc read it: the
  gateway does not check the message. What one approval can do is fixed by
  the job's code, not by the message. Each step must be the next listed one,
  or nothing runs for it. mint-token runs a step only when the job asks for
  it, the first one too, so a job that ended while Samuel signed in leaves
  no token. A plan that is refused still ends the token and mints no state
  key. A marker that is not whole (a run that was killed while it wrote it)
  is removed first, in both jobs. With this job the
  order needs 2 approvals (this one and the backup key), not 5. The two
  single jobs stay for a run that must go step by step.
- `order-console-key-scopes` runs `mint-token --job-approval rotate` for two
  fixed env files (`--only-file plan/console.env` and `apply/console.env`).
  The groups are the `[add_perms_file]` rows of
  `docs/secrets/cloudflare-rotation.toml` at the job's commit; the job stops
  before the approval if that commit has no row for a file. Also before the
  approval it runs `mint-token rotate --preflight`: every env file under the
  secrets folder passes its check and each `CLOUDFLARE_API_TOKEN` line is a
  live token, so a stale file that a stopped job left does not use up an
  approval ("the checks before the approval stopped", with the file). It needs no
  token name: the token is the one behind the file's `CLOUDFLARE_API_TOKEN`
  line. For each token that lacks a group, mint-token makes a copy with the
  group added (the same policies and address rule, 90 days), proves it,
  swaps its lines in the env file and deletes the old token. A token that
  holds its groups, and does not expire in the next 30 days, is left as it
  is, so a second run changes nothing. The
  job holds the console stack's lock, so no console plan or apply holds a
  token while it changes. Its output names each new and old token, the
  groups added and the expiry date; record them in the register. A stop
  after the approval began says which of three it is: at the checks that
  need the master (nothing changed, with the check's own cause: a wrong
  group name, a token that is not a platform- token, a token made today),
  before any change (no approval in time, for example), or after
  the change began (a token can be replaced, and a new or an old token can
  be left at Cloudflare with no env file; a second run is safe). If this
  job's own process ends, mint-token keeps the job's locks until it ends.
  A token whose copy did not pass its check keeps its old token and is
  named. Samuel approved this job on
  14 November 2026 ("Yes, add the job (named go)"); it is a YubiKey row.
- `order-stripe-state-keys` and `order-backup-key-<box id>` never write over
  a file, and mint-token never makes a second token with a name in use, so a
  job that stopped can run again.
- `order-backup-key-<box id>` takes the box ID only. The bucket
  (`<box id>-gw-backups`) and the host address come from the box's own state
  (`tofu/customers@box-<box id>`); an address that is not public stops the
  job.

The lane of each job is in [lanes.toml](../scripts/gateway/lanes.toml).
Source support is not a live go.

#### Key input job

A key that a person makes in a provider console cannot come from OpenTofu
state. Samuel, 14 November 2026, for this order: "you can do it in the jobs
for this order of root. That's fine with me, so long as the result means that
we get the team server up running today." The move of these keys to OpenBao
is separate work, after the order. The two Metronome slots (#1257) were
added on Samuel's card of 14 November 2026 ("Add two Arc key slots for the
Metronome live keys?": "Add the two slots"): one key placement per record,
with the key made in the Metronome dashboard by `/desktop` in the same
sitting.

| Slot | Target of `place-key` |
|---|---|
| `stripe-plan` | `plan/stripe.env` `TF_VAR_stripe_api_key` |
| `stripe-apply` | `apply/stripe.env` `TF_VAR_stripe_api_key` |
| `console-checkout` | `apply/console.env` `TF_VAR_stripe_secret_key` |
| `runner-stripe` | `order-runner/stripe-restricted-key` |
| `vultr-owner` | `apply/vultr-identities.env` `VULTR_API_KEY` (one-time; removed after `order-vultr-keys`) |
| `metronome-console` | `apply/console.env` `TF_VAR_metronome_api_key` (live; `replace-key` over the sandbox key, in the record that turns live credits on) |
| `metronome-gateway` | `clawrouter/metronome-key` (live; `replace-key` over the sandbox key, in the ClawRouter activation record) |
| `openai-boxes` | `clawrouter/openai-boxes-key` (the OpenAI project "arcforge boxes" API key; `place-key` in the ClawRouter activation record, `replace-key` at a rotation; Samuel's card 15 Nov 2026 09:04 UTC: everyday infra, no key step) |
| `baseten-boxes` | `clawrouter/baseten-boxes-key` (Arc Forge's Baseten API key, for DeepSeek V4.1 Flash with zero data retention; `place-key` in the Baseten journal, `replace-key` at a rotation; same class as `openai-boxes`, Samuel 24 Nov 2026) |
| `meta-boxes` | `clawrouter/meta-boxes-key` (Arc Forge's Meta Model API key from the organization account, Standard mode, for Muse Ember; `place-key` in the ClawRouter models journal, `replace-key` at a rotation; same class as `baseten-boxes`, Samuel 24 Nov 2026) |
| `boat` | `boat-console/api-key` (the Boat key of the staging island, #1645; `platform-island` reads it; it never reaches a sandbox; `place-key` in the island journal, `replace-key` at a rotation) |
| `website-sendgrid-plan` | `plan/website.env` `TF_VAR_sendgrid_api_key` (the Twilio SendGrid key `arcforge-website-contacts`, #1385; Arc makes it in the SendGrid console and places it in the same sitting; never in Bitwarden) |
| `website-sendgrid-apply` | `apply/website.env` `TF_VAR_sendgrid_api_key` (the same key) |

- The caller names a slot only. The file and the env name are fixed in
  `platform-order-setup`; `place-key` checks the form of the key and writes
  it (a new file renamed into place, root, 0600).
- The key is on the input only: never in argv, a log, the job list or the
  output. The forced command does not read it; the root owner reads at most
  8192 bytes and gives them to `place-key`. Only `place-key`'s own lines are
  shown; they name the file and the env name. The input must end with a
  new line (the client adds it), so a key that was cut off is refused.
- It is not a detached job: `job-start` refuses it, because a job has no
  session input. It takes no commit, because it runs the installed
  `place-key` and reads no source. So it uses the `place-key` and the slot
  table of the last role run: a merged change to a slot does nothing until
  the next role run.
- Arc's client: `place_key(slot, config, read_secret)` in
  `scripts/gateway/operator-client.py`. `read_secret` is an adapter of the
  owning turn that gives the key from a private source (for example the
  clipboard of the browser that showed it), never from chat text or model
  input. The client checks the form before it sends.
- An env file must be there first: the state key job makes `plan/stripe.env`
  and `apply/stripe.env`. The form cannot tell a read key from a write key,
  so the `tofu/stripe` plan is the proof of `stripe-plan`.

Not on this route: the `tofu/customers` shared-state apply. The GitHub App
step of #1166 is a permission click in the browser and places no key.

### Bounded read-only Console and Keycloak plans (#1020)

Source adds exactly `tofu-plan-console SHA` and `tofu-plan-keycloak SHA`
for Haven/Arc only, using the existing openclaw / arc-platform-operator /
arc-operator tuple. The client refuses other machine identities before reading
credentials. The selector independently requires the OS account arc-operator;
Aegis's trust, sudo and existing jobs are unchanged. Dedicated sudo grants only
`platform-reviewed-plan tofu/(console|keycloak) SHA`, not platform-tofu.
Every SHA is full lowercase hexadecimal; no main alias, mode, target, path,
option, shell or caller checkout is accepted.

The installed root helper reuses platform-role-self's main-ancestry check,
platform-plan-source's repository/commit-bound tarball and data-filtered unpack.
The repository must be arcforgelabs/platform. A fresh private tree under the
validated root-only /run/platform-tofu directory cannot reuse a dirty checkout.
The shared gateway-role lock spans source preparation and the entire plan, so
an exclusive role installation refuses to overlap. It invokes only the installed
`platform-tofu plan tofu/<fixed stack>` with closed stdin and a fixed environment.
No fetched script executes as root. Existing DynamicUser isolation, network
denials, plan-only credentials, per-stack encrypted state passphrase custody and
`-lock=false` read-only backend behavior remain unchanged. There is no apply,
output, mint, new-state-key or secret-grant route. Main ancestry is not proof of
review or approval: the coordinator still owns those gates and the journal.

**Activation checklist (not executed by this source change):**

1. Independently review the exact source and pass required CI, then merge.
   Select the reviewed main SHA and open a journal for the bounded role
   installation on prod-forge-gateway. Preserve current queue/admission gates.
2. Through the existing Arc certificate route, request `role-run SHA`
   (existing owner: `platform-role-self SHA`). Record the installed helper,
   selector and Arc-only sudo fingerprints and the result. Use the reviewed
   client library from that same source on Haven; preserve owner-installed
   config, host pin and machine-token custody. Do not copy credentials or
   introduce a signing role. Merge alone installs neither endpoint.
3. Under #1020's read-only authority, request `tofu-plan-console SHA` and
   `tofu-plan-keycloak SHA` through operator-client.request with the existing
   trusted config. Preserve private capture; record only sanitized source,
   result, add/change/delete counts and replacement/delete addresses. Nonzero
   or uncertain transport outcomes require reconciliation, not blind retry.
4. Plan credential files, encrypted state-key files, gateway decryption ability,
   actual remote state existence and provider reachability are **unknown** until
   live evidence establishes them. No credentials are created by this change.
   Missing inputs, a read-only credential refusal, or existing sandbox network
   denial is a blocker, not permission to mint, copy apply keys or widen access.
   Confirm a refreshed live plan: PLAN_REFRESH=false cannot establish live drift.
5. #1020's gate remains open until both stacks' actual backend/state existence
   and live differences, replacements and deletes are evidenced. Defaults,
   mock plans or an all-create/empty plan do not prove state absence. If the
   existing read-only evidence does not establish state existence, report that
   gap separately; do not infer it or add a state/write route. No apply follows
   from this approval. Keep the existing journal open until verified.

### Detached jobs and live output (#1170)

Before this, a request held one SSH connection for the whole job, the client
dropped the job's stderr (so the lock `waiting:` and `got` lines never
showed), and Arc saw the output only when the job ended. A dropped connection
made the outcome UNKNOWN. So one Arc session ran one job at a time.

That was a limit of the old client, not a rule. Arc can run in many sessions
at the same time. The [code locks](gateway-access.md) are the only rule for
which jobs run together: jobs with different locks run side by side, a job on
the same box or stack waits in line, and a role run takes the gateway alone.
A line for Arc says if it can start now or must wait.

#### One bundle for each package of work

Samuel, 14 November 2026: Arc can start child sessions or subagents that work
in parallel. So a thread gives Arc one prompt for a whole package of work,
not one line for each job. The bundle has this shape:

1. **Order.** Link the existing target instruction and journal, with each
   full commit. A bundle records that scope; it does not require another paste
   or go line. Ask only when the order lacks a material target, effect or risk decision.
2. **Parts.** Each part is small and has one scope, so one child session can
   do it in its own context: the record, the commit, the exact wires in
   order, the check numbers, and where to post the result.
3. **Order.** Each part says `parallel` (different locks; start it now) or
   `after <part>` (it needs that part's result, the same box or stack, or a
   role run, which takes the gateway alone).
4. **Approvals.** One list of every hardware-key approval in the bundle, in
   the order they show, so Samuel does them in one sitting. A child session
   starts `781 device-pickup <pid>` as soon as its approval line shows.
5. **Stop rule.** A part that fails stops only the parts that are `after` it.
   The parent session posts one summary with the result of each part.

A bundle gives no new authority. Each part still needs its journal, its
lane and the code locks, and a part that the bundle does not name does not run.

#### Sign-in and browser steps go through `/desktop`

Samuel, 14 November 2026: every sign-in step and every browser task in a
handover to Arc uses Arc's `/desktop` skill. `/desktop` is a skill on Arc's
gateway, not in this repository. It works on Samuel's virtual desktops on his
own machine, where Samuel can sign in and touch his YubiKey.

- A handover or bundle part with a sign-in or browser step says
  `/desktop` at that step. Examples: a provider console click, a permission
  click, making or copying a key in a provider page, and a sign-in to a
  provider account.
- Arc does the browser work. Samuel only signs in and touches his YubiKey
  when the page asks. He does not do the clicks by hand.
- The rule changes no gate. The step still needs its journal, its lane
  and Samuel's order. A key that a page shows still goes to its vault or key
  input job only, never to chat, a log or model input.
- The gateway jobs on this route (the SSH wires) are not browser work. They
  do not change.

##### Which OpenClaw tool drives the browser on a seat

Samuel's rule, 15 November 2026: Arc never uses a Chrome user profile on a
seat, not even the seat's own signed-in Chrome. Chrome with user profiles on
the virtual desktops does not work well. Arc uses a separate, managed browser
that OpenClaw starts with its own data folder.

| The page needs | Use | Samuel's hand step |
|---|---|---|
| Any web page on a seat (staff console, GitHub, provider consoles) | The `browser` tool with the managed profile (`driver: "openclaw"`, built-in name `openclaw`), sent to the seat's node | Sign in once in that browser and touch the YubiKey when the page asks |
| A native window that is not a web page | The `computer` tool, window actions | None |

- Do not use `profile="user"`, an `existing-session` profile, or an
  attach-only CDP profile on a seat. Do not use the `computer` tool's
  `get_browser_state` or `browser_prepare` on a seat's own Chrome. That route
  refuses with `browser_consent_required` by upstream design (#1166, 15
  November). Do not retry it.
- The managed browser keeps its sign-ins in its own data folder, so one
  sign-in lasts across sittings until it expires.
- The seat's node must have the approved `browser.proxy` command. When the
  node sets `nodeHost.browserProxy.allowProfiles`, the managed profile must
  be on that list, or the node refuses with `browser profile not allowed`.
  A change to that list or to the node's `browser.profiles` is a seat config
  change: it needs a journal and Samuel's order.
- Sources: upstream `docs/tools/browser/profiles.md`,
  `docs/tools/browser/remote.md` ("Node browser proxy") and
  `docs/nodes/computer-use.md` ("Browser profiles").

More wire forms on the same certificate route. None adds a sudo rule:

| Wire form | What it does |
|---|---|
| `job-start <fixed command>` | Checks the command exactly as the plain form does (same jobs, same SHA rules, same Haven-only routes), then starts it in a new session that does not end with the SSH connection. Answers `{"job": "<id>", "command": ...}` at once. `781 device-pickup` is refused: its private link must never go to a file. |
| `job-read <id> <offset>` | Answers the job's state (`starting`, `running`, `done` or `lost`), its exit code when done, and up to 64 KiB of new output from `offset`, in whole lines. `next` is the offset for the next read. |
| `job-start-as <caller> <fixed command>` | The same as `job-start`, and the job record keeps `<caller>`: a short name (`[a-z0-9][a-z0-9._-]`, at most 40) that the agent or sub-agent gives itself. |
| `job-list` | The newest 50 jobs of this account: id, command, who started it, state, exit code. |
| `job-journal-open <name> <https link>` | Opens a deploy journal on disk (`/var/lib/platform-operator-journal/<account>/journal.jsonl`, `0600`, owned by the account) with the link to Samuel's order and the certificate's key id. A name (`[a-z0-9][a-z0-9-]`, 3 to 64) is used once. It replaces the GitHub deploy issue. |
| `job-start[-as <caller>] in <name> <fixed command>` | The same as `job-start`, in an open journal. The journal gets the job's start (command and who), then its exit code and the last 40 lines of its output (the receipt). A closed or unknown journal is refused. |
| `job-journal-read <name>` | The journal's state and its entries (at most the last 500). |
| `job-journal-list` | The newest 50 journals: name, order, state, jobs, failed jobs. |
| `job-journal-close <name> done\|stopped` | Closes it. A closed journal takes no more jobs. |

Rules:

- The job's stdout and stderr both go to one file, so a reader sees the lock
  lines as they happen. The exit codes are the same as the plain form: the
  first nonzero owner stops the job, and 124 means the owner's outcome is
  unknown.
- Each account has its own folder, `/run/platform-operator-jobs/<account>`,
  made by the role at boot (tmpfs, `0700`, owned by that account). arc-operator
  cannot read aegis-operator jobs, and the other way. Root can read both.
- Each job records who started it, and `job-read` and `job-list` show it:
  `caller`, `key_id` and `serial`. `caller` is the caller's own word. It is a
  label for people who read the list, never a permission, and the account
  bounds do not change with it. `key_id` and `serial` come from the SSH
  certificate that opened the session: sshd writes them (`ExposeAuthInfo yes`
  in the account's `Match` block), so a caller cannot choose them. OpenBao
  sets the key id from the machine login and a hash of the public key. The
  OpenBao audit log does not show it in plain text (responses are hashed by
  default), so match a job to a login by its time and account, not by
  searching the audit log for the key id. `serial` is a string, so no JSON
  reader rounds it. All three are `null` on a job from before this record,
  or when sshd gave no certificate file.
- Keep `key_id` out of issues, pull requests and chat: it holds a key hash,
  and the [secret rules](secrets/README.md) keep key ids out of public text.
  Quote the job id and the caller label instead.
- A disconnect no longer makes the outcome UNKNOWN: read the job again by its
  id. `lost` means the job's process ended without an exit code (for example a
  reboot); reconcile it, never start it again blindly.
- One job keeps at most 8 MiB of output; after that the job runs on and its
  output is drained, not kept, so an owner never fails a write. The selector
  refuses a new start when 500 jobs or 64 MiB of output are kept, because
  `/run` also holds the gateway locks. It removes only finished jobs older than
  seven days; running and lost jobs stay.
- `job-read` gives whole lines while a job runs; the last part of a line comes
  in a later read. `follow` raises `FollowBroken` with the offset to read again
  from when a read fails.
- A refusal (bad command, other account, limits) exits 2. The client error
  names the side that ended it (#1676): `ssh exit 255` means no SSH session
  reached the gateway or it was cut; `the gateway command ended with exit N`
  is the remote command's own code. The client never shows the raw diagnostics. Check `job-list`
  before you start the same job again.
- `read`, `jobs` and `window_status` only read, so the client tries a lost line
  (ssh exit 255, or no answer from the certificate signing) three times in all,
  after 5 and 15 seconds. A refusal from the gateway is not tried again, and no
  route that starts or changes anything is ever tried again.
- To test the route by hand, use port 2222. Port 22 is closed on the tailnet:
  a probe there is dropped ("no rules matched") even when the gateway is well.
- Revoke: jobs now outlive the connection. Before an explicit revoke, read
  `job-list` and reconcile every `running` job.
- An owner already never prints a secret value (each owner's own rule). The job
  file holds only what the plain form already sent to Arc over SSH.
- Many sessions of one machine can start and read jobs at the same time. The
  code locks still decide which jobs run together (gateway-access.md, Locks and
  merges). A job id is not an approval: the journal and Samuel's order still
  come first.

The client library has `start(command, config)`, `read(job, offset, config)`,
`jobs(config)` and `follow(job, config, on_output)`. `follow` reads every 10
seconds (a new five-minute certificate each read) and gives each new piece of
output to the caller, so Arc can post it to the thread or issue as it comes.

Live acceptance, after the role run that installs this: start
`job-start wazuh-status`, read it to `done`, then start a check job (for
example `wazuh-manager-check SHA`), close the connection at once, and read the
job to `done` from a new connection. Check that logind does not kill the
detached job when the SSH session closes (`KillUserProcesses=no`, the Debian
default).

### Batch run (piece E)

Many agents merge; one batch run deploys what they merged
([gateway access](gateway-access.md), The batch run). Samuel approved these
menu rows on 14 November 2026, 02:53 UTC. Both accounts (arc-operator and
aegis-operator) have them; none is Haven only.

| Wire form | Runs | Lane |
|---|---|---|
| `batch-plan SHA` | `platform-batch plan SHA`: the dry run, changes nothing | no-stop |
| `batch-run RECORD SHA` | `platform-batch run RECORD SHA`: the role run, the security manager check and the security manager, as the batch map asks | no-stop |
| `batch-status` | `platform-batch status`: last good run, timer, what a run at main would do | no-stop |
| `batch-timer-off` | `platform-batch timer off` | no-stop |
| `batch-timer-on RECORD` | `platform-batch timer on RECORD`: unattended runs every 6 hours, each under RECORD | YubiKey |

- `RECORD` is the name of the order's journal on the gateway
  (`[a-z0-9][a-z0-9-]`, 3 to 64); the receipt keeps it.
  `SHA` is a full commit on main. No `main`, no option.
- `batch-timer-on` is in the YubiKey lane: Samuel's order must be on the journal it
  names. The code checks only that a journal name is given, and every timer
  run names that journal in its receipt. A timer that was on before this
  change still names an old issue number: turn it off and on again.
- Start a run as a job, so it outlives the connection:
  `job-start-as <caller> batch-run RECORD SHA`, then `job-read`.
- A run refuses with nothing done when a changed file has no rule in
  `scripts/gateway/batch-map.toml`, or when a step is not no-stop or deletes
  at that commit.

### Final Wazuh status

The separate literal request is `wazuh-status`.
It invokes only `sudo -n /usr/local/sbin/platform-wazuh status`.
It accepts no SHA, host, query, option or extra whitespace.
The existing dedicated sudo rule already permits this command.
It adds no credential, principal or sudo grant.

### Alloy pause for the phone gate test

The literal request `wazuh-alloy-pause` invokes only
`sudo -n /usr/local/sbin/platform-wazuh alloy-pause`: Alloy on wazuh-1 stops
for a fixed 20 minutes, and wazuh-1's own timer starts it again (gate test 6,
[tofu/grafana README](../tofu/grafana/README.md#gate-test)). It accepts no SHA,
time, host or option. It pages Samuel ("No Wazuh alerts in Loki"), so run it
only on the journal of the gate test.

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
selector does not enforce approval: queue-check must first admit
the actual queue/job, fresh fingerprint, reviewed source, private effect approval,
worker-owned Deploy, and the job's code locks apply. A syntactically valid request can run
without an approval artifact at this boundary; never advertise this as an
approval verifier. Source merge is not activation. Reviewed controller/account
installation, default-off CA trust activation, actual queue/private admission
and live certificate acceptance remain gates. UNKNOWN means reconcile, not retry.
Provider provisioning for work-gateway remains with the existing authorized
gateway operator; this certificate lifecycle slice does not complete RoboForge
host delivery. Haven/Arc/Cato
remain in place, and the separate Aegis host stays off. Installing these source
changes is a reviewed main/Deploy stage, not a new human approval hold.

Each owner runs as a separate absolute sudo -n argv invocation, with closed stdin (the one
exception is the key input job of #1166, which gets the session input) and sanitized
environment. No shell evaluation.
SHA-bound owners verify source on main and take their existing locks.
The status route uses installed code and retains its existing lock behavior.
This selector does not duplicate privileged implementation.
It does not attempt to kill privileged children from its unprivileged UID.
Nonzero stops follow-ups; caller timeout/disconnect is an UNKNOWN remote outcome requiring
reconciliation, never automatic retry. An SSH certificate's expiry does not terminate an established job.

This server-side admission is NOT a queue approval verifier or exactly-once scheduler. The existing
queue-check still binds the existing target order, job fingerprint, latest-main/changed-path check, predecessor
results where a queue is used; the code locks decide what runs together. Do not infer a go
from a successful SSH login.

## Remaining approved work, not new permission questions

[operator-client.py](../scripts/gateway/operator-client.py) now provides the Haven-side transport:
ephemeral Ed25519 key/cert on /dev/shm, five-minute OpenBao signing with the existing explicit machine
token file, strict pinned known_hosts, no SSH agent/config/forwarding/multiplexing/password fallback,
and bounded private capture. It is a library, not a raw-output CLI; its one front end, arc-operator-deliver, prints only receipts. Owner-installed config supplies
gateway_host, openbao_addr (one origin, or a list of every Raft voter: the next voter is tried only when one is down, times out or answers 5xx; after a timeout the next voter may sign a second five-minute certificate), openbao_ca (if private trust), known_hosts, machine_token_file, staff_issuer
and samuel_private_audience. These are trusted deployment settings, never chat overrides.
On Haven the owner install is the play "Arc operator client config" in
[openbao-agent.yml](../ansible/playbooks/openbao-agent.yml) (#1676), run by
`openbao-agent <commit>`. It runs on the gateway, so the host pin is the gateway's own
Ed25519 host key, read on the gateway (no scan, no first-use trust). It writes
`/etc/arcforge/arc-operator.json`, `/etc/arcforge/arc-operator-known-hosts` and
`/usr/local/libexec/arc-operator-client.py` (root, 0644) and
`/usr/local/libexec/arc-operator-deliver` (root, 0755), then proves the pin from Haven
with an SSH key exchange that signs in as nobody. The private audience is the inventory
value `arc_operator_private_audience` of prod-arc-haven. Arc loads that JSON file as the
config; it never builds one in memory.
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

The client deliver_approval adapter takes a private messaging function and the
verified exact private audience, checks PID/issuer, sends only there and returns receipt metadata,
never the URI/code. Missing or uncertain receipt is not success and must be reconciled without blind
retry/new flow.

On Haven the sender is `telegram_sender` (#1676), used when `send_private` is None. A native
OpenClaw send puts the text in the agent's tool call and can mirror it into the chat's session
transcript, so the link and the code would enter model input. `telegram_sender` posts from the
client's own process to `samuel_private_audience` (`telegram:<chat id>`) through Arc's own bot,
with `protect_content`, and returns only `{accepted, id}` (`telegram:<chat>:<message id>`). It
finds the bot token as OpenClaw does for the default Telegram account: `tokenFile`, then
`botToken` (a value, `${VAR}`, or an env or file SecretRef), then `TELEGRAM_BOT_TOKEN`. An exec
or store ref is refused by name; then give the bot a `tokenFile`. The token never leaves the
process, and a failed call never shows the address (it holds the token).

The front end is `/usr/local/libexec/arc-operator-deliver`, installed by the same play:

- `arc-operator-deliver --check`: Telegram `getMe` as Arc's bot. It sends nothing and prints the
  bot name, the token's form (never the value) and the audience.
- `arc-operator-deliver --job <job id> --path <parent path>`: reads the job's output for its
  approval process and step list (a batch job or a key window), picks up the link and sends it.
- `arc-operator-deliver --pid <process> --path <parent path>`: the same for a job with one step.

It prints one JSON line: the receipt, the check, or `{"refused": ...}` with exit 2. A refusal
after the pickup says to reconcile; never start the flow again blindly.
`scripts/gateway/test-arc-operator-deliver.py` proves this offline with a fake Bot API; it is not
a real delivery receipt. The first live send is the first real proof.

Phone Keycloak reachability and NFC success remain real acceptance tests; terminal PIN ceremonies
remain computer-bound. Preserve exact expected-path matching, one unwrap, staff-token revocation and
the vendor-parent control group. Never substitute a GitHub Environment click or send raw links/tokens
to public CI logs. All remaining transport/delivery work stays within the approved full goal.

[Offline acceptance](gateway-operator-route-acceptance.md) separates real source checks from live proof.
An ordinary PR triggers credentialed gateway plans. The maintenance freeze was released for the
approved goal's normal delivery stages; an older coordinator-derived source-only statement is not
an independent human publication hold. A distinct hold requires its actual human source. Publication
still requires working supported publisher binding, required checks, and the gateway's code locks. Source/review alone does not constitute installation or live acceptance.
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


### Fixed Haven operator-client refresh

After installation/activation of the reviewed source through the existing role
owner, Arc alone may use openbao-operator-client-haven-check SHA and
openbao-operator-client-haven SHA. Both require full main SHA and a distinct
exact-wire YubiKey turn consumed by installed platform-openbao BEFORE auth.
The selector delegates; it does not spend the same turn first. RoboForge and
Aegis, including nested sittings/jobs, are not admitted.

The installed owner copies only the successfully installed immutable snapshot
and binds its whole executable tree to a Job. The source checksum task alone
uses a controller-local delegated context; the managed-file tasks retain the
fixed Haven SSH context. Before Ansible can exec, the existing installed Job
helper waits on an inherited startup pipe. Only guardian readiness plus a
fresh owner/source check releases it; EOF or owner death before release aborts.
Kernel parent-death signaling protects the narrow release-to-exec window.
The existing pidfd/group guardian continues to own post-release lifetime. Its fixed Ansible method runs
only inventory/hosts.yml, playbooks/openbao-operator-client-haven.yml and
--limit prod-arc-haven (plus --check --diff in the check lane). No global
Ansible child menu, raw Popen fallback, tarball or caller checkout is admitted.
The reviewed play changes ONLY existing /usr/local/libexec/arc-operator-client.py
(root:root0644), with SHA-256/metadata readback. It has no Agent role, handlers,
restart, credential, host-pin, config or front-end changes. It preserves strict
host-key checking, no host-key updates, CheckHostIP=no and no ControlMaster.
Check mode makes no managed client update, not zero filesystem writes: source
copies/Ansible staging and normal SSH/sudo bookkeeping still occur.

#### First client update after owner activation

An old Haven client can reject the refresh wire even when the fixed owner is
already installed and activated. For this case only, Samuel's verified existing
FIDO session on `prod-forge-gateway` may invoke the installed owner below. This
is a fixed first-client entry, not permission for an agent to borrow his
identity, open another SSH route, patch the parser or execute candidate code.
The existing recovery owner retains live serialization and the order's journal.

Before any approval window, verify the selected full main SHA's successful
installation and activation receipt, installed owner custody and the existing
hardware operator's exact sudo admission. If any check fails, stop and repair
its owner; do not install the broad Agent role or repeat the gateway role.
Retain the current Haven client hash and metadata in the journal.

From that verified FIDO session, use only these fixed operations, replacing
`SHA` with the selected full reviewed, installed and activated main commit:

```sh
sudo -n /usr/local/sbin/platform-openbao operator-client-haven-check SHA
sudo -n /usr/local/sbin/platform-openbao operator-client-haven SHA
```

Each operation still requires its distinct exact-wire YubiKey turn through
the existing private approval route. Run the check first, inspect its result,
then run the update. Preserve terminal receipts in the existing journal. A
sitting only opens an approval window; it does not execute either operation.
Never replay a failed or uncertain operation without reconciling its receipt.

The update must read back the selected source hash and root:root0644 metadata
for the one managed file. Then test the installed parser without credentials
or network calls. A refresh from `729428aec294faa35d6bd00f0fc326ce535700d5`
admits the refresh commands but does not add `role-status`; record that limit.
No source downgrade, manual file restore or credential reset follows from a
failed check; any recovery remains with the same installed owner.

If the fixed owner is not yet installed and activated, the original first
installation through the fixed sudo role owner in gateway-access.md still
applies, including new-owner same-SHA activation. This exception cannot install
its own permission or source. Report installation, access, WARP and audit
separately. This file refresh proves none of the latter three and does not
authorize an unrelated rollout.

### Pinned stock multi-profile provenance

The Bubblewrap worker also recognizes the unmodified Noble man-db 2.12.0-4build2
usr.bin.man conffile (SHA-256
6411519f3019def6856034162aab6bec49c125b542f2be0dcdab5a59b18e3da1).
Its reviewed fixed sections declare one disjoint /usr/bin/man attachment and
non-attaching man_filter and man_groff helpers. This is not a general splitter.
Trusted closure, alias refusal, exact full and singleton parser names, nonempty
compiled sections, complete binary recombination in parser order, and each
requested profile's loaded hash remain required. The digest must equal its exact
section bytes or the exact complete load bytes, never another section's bytes.
Linux v6.8 assigns the original load buffer to each profile (policy.c
aa_replace_profiles; policy_unpack.c aa_unpack). This is exact byte proof, not
an assumption about the customer kernel. Different source bytes refuse.
The fixture is the stock man-db conffile; fake-parser tests prove worker contracts
only. Local AppArmor 4.0.1 no-load compilation proves recombination on that host,
not customer state or restoration. No target source identity is inferred from a
name-count refusal.
