# Paired-workstation gateway operator route

**Design only; not implemented, installed, approved or runtime-proved.** Related: #781.
Cato selected this proposal for preparation, not use of the account/socket or queue execution.
Cato coordinates; Arc/RoboForge build and test; Claude Code reviews through the owning session.
Queue #775 stays paused. This document is not a go receipt or an execution recipe.

## Existing owners and why no transport code yet

Source inspected at main `35242f3f873bb70e15145e27b5032aac7927931b` (4 Nov 2026).
[Inventory](../ansible/inventory/hosts.yml) defines the existing `samuel` operator and
workstation-01 Bitwarden public key. [Operator tasks](../ansible/roles/gateway-runner/tasks/operators.yml)
and [sudoers](../ansible/roles/gateway-runner/templates/sudoers-operators.j2) own account installation
and fixed privileged commands. [queue-check](../scripts/gateway/queue-check) owns queue approval,
job fingerprints, changed paths and window expiry; it does not authenticate the human who supplied a go.
Installed [role-self](../ansible/roles/gateway-runner/files/platform-role-self) and
[Wazuh](../ansible/roles/gateway-runner/files/platform-wazuh) own privilege, source resolution and locks.
No workstation dispatcher was found in current source/open PRs. Reuse these owners, not another root executor.

The proposed chain is OpenClaw paired X Forge execution -> local existing Bitwarden SSH agent ->
existing gateway operator -> installed fixed command. X Forge connected metadata supports system.run,
but does not prove the OS user, socket, permitted key, gateway host key or account-use authority.
Haven -> workstation tcp:2222 is documented as a Crabbox lease grant, not a host-shell credential route.
Workstation -> gateway tcp:2222 is in the [tailnet policy](../tofu/tailscale/policy.hujson).
No direct Haven -> gateway grant or new credential is proposed.

Stock OpenClaw [exec](https://docs.openclaw.ai/tools/exec) and
[approvals](https://docs.openclaw.ai/tools/exec-approvals) were read from the installed package:
node execution is synchronous system.run, returns no process session, and remains subject to both host
and tool policy. Pairing/command approval is not a per-user filesystem or credential boundary.
An explicit node ID is required; no active-node, sole-node, localhost or alternate-host fallback.
Use a direct, absolute, installed dispatcher invocation when an implementation is approved, not shell -c,
inline scripts, env assignments, mutable checkout execution or changes to approval settings.

## Proposed input and admitted jobs

The future dispatcher accepts exactly three positional arguments: queue (the literal 775), job (one
identifier below), head (exactly 40 lowercase hexadecimal characters). Each is one argument in a direct
absolute-executable invocation through stock node exec; no JSON/stdin transport extension is required.
Its stdin and SSH stdin are closed. Refuse extra/missing arguments, options, whitespace/control characters
and malformed identifiers before touching the agent or invoking SSH. No command, hostname, username, path,
env, socket, SSH option, timeout, approval text or stdin payload is accepted. Selection never grants authority.

| queue/job | Fixed remote command sequence |
|---|---|
| 775/role-run | sudo -n /usr/local/sbin/platform-role-self HEAD |
| 775/wazuh-manager | sudo -n /usr/local/sbin/platform-wazuh manager HEAD; then sudo -n /usr/local/sbin/platform-wazuh status |
| 775/wazuh-agent-gateway | sudo -n /usr/local/sbin/platform-wazuh agents prod-forge-gateway HEAD |
| 775/wazuh-agent-keycloak | sudo -n /usr/local/sbin/platform-wazuh agents prod-keycloak HEAD |

HEAD means the validated request's full SHA, never the literal word HEAD, a prefix or moving main.
Semicolons in this table describe sequencing only: each row command is a separate fixed SSH invocation,
not a shell chain. Every argument is either a fixed literal or validated SHA; generate no remote bash/sh.
The literal SHA avoids accepting main's movement between the queue check and installed wrapper resolution.
Current queue #775 lists main, not these exact SHA command strings. Changing that job table changes its
fingerprint and requires a fresh go; do not rewrite an approved table or silently reuse its old approval.
This proposal does not expand admission to other queues, statuses, arbitrary Wazuh hosts, mints or recovery.

## State, approval and source binding

No caller-supplied record/approval paths. A future installed dispatcher must have one owner-protected
location for the exact canonical queue record plus posted queue-check approval JSON and a verified source
checkout. These contain no credential values. Do not invent a second approval database or mint a go.
An authorized coordinator supplies those artifacts through a separately reviewed publication path.
Existence of JSON or a claimed author string does not authenticate Samuel's approval.

Before the first SSH call, the dispatcher must refuse until all activation gates below have receipts.
The coordinator provides the one-job slot and freezes merges that could invalidate the checked head;
a queue-check pass is not a reservation and does not enforce predecessor completion or single execution.
The dispatcher serializes its own invocations and reports already-started/completed attempts from existing
queue results; it must not claim a transactional cross-process exactly-once execution guarantee.

Then obtain fresh canonical main through the existing approved repository read route; do not create a
new authentication helper. Require request.head == observed main and trusted checkout HEAD, clean tracked
source, matching origin, exact record job sequence and installed mapping. Fail closed if those reads or
the approval provenance cannot be verified. Invoke the existing queue-check job against the same artifacts
and full head; preserve exit 0 (eligible), 3 (pause/new go), 4 (stop), never reinterpret a failure as approval.
Use its canonical implementation for fingerprints/diff/expiry, not a copied reimplementation.

Immediately before each remote command recheck head, coordinator slot and queue-check. If main changes,
stop and return to Cato; never advance HEAD automatically. If the manager command fails or is ambiguous,
do not launch status or another job. A previously successful role run is not implicitly repeated.
Installed wrappers retain their main-ancestry and gateway locks; refusal is terminal for this attempt.
Accepted limit: coordinator freeze and SHA pinning prevent mixed-source execution, not a distributed lock
against an uncoordinated merge. Any observed violation stops subsequent work for reconciliation.

## Fixed SSH and local identity boundary

Canonical destination is samuel@prod-forge-gateway.tail652898.ts.net, port 2222 (public hostname only;
its current name/address/host-key association still needs independently authorized runtime verification).
No SSH config alias expansion, ProxyCommand, ProxyJump, local forwarding, remote forwarding or agent forwarding.
Use an absolute approved ssh binary, -F /dev/null, BatchMode=yes, StrictHostKeyChecking=yes,
GlobalKnownHostsFile=/dev/null, KnownHostsCommand=none and an owner-controlled public known_hosts file.
Set ForwardAgent=no, ClearAllForwardings=yes, RequestTTY=no, PermitLocalCommand=no,
ControlMaster=no, ControlPath=none and ControlPersist=no. Do not use accept-new or keyscan trust-on-first-use.
Unknown/changed host keys stop; updating them is a separate owner action, never an automatic repair.

An activation receipt must bind the workstation node ID, OS UID, existing agent socket location/ownership,
sole selected public key and gateway account. These values are not caller inputs and are NOT assumed here.
Use an approved public identity selector with IdentitiesOnly=yes, IdentityFile pointing only to that public
selector, IdentityAgent bound to the approved local socket, and no password/interactive/file-key fallback.
The dispatcher must not enumerate keys, export keys, ask for a password, copy a credential, unlock Bitwarden,
read credential files or forward the socket. SSH's normal signing protocol may use the local agent only
after separate account/socket-use authority; that permission is explicitly absent today.

Do not inherit arbitrary caller env. Build the child environment from fixed system paths/locale and the
approved local identity binding; do not forward OpenClaw/provider tokens, proxies or shell startup state.
The no-environment-override request contract does not claim same-UID model tools cannot access a socket.
If the node runs as another UID or its key isolation is inadequate, stop for the human identity decision.
No chmod/chown, account creation, service environment or approval allowlist change is part of this proposal.

## Timeouts, output and interrupted runs

Proposed fixed limits: connect 15 seconds, server-alive interval 15/count 2, each SSH command 600 seconds,
whole job 660 seconds; outer paired-node call 720 seconds, no background/PTY. Refuse approval expiry or
insufficient execution budget before launch. Timeout/cancellation/connection loss means UNKNOWN remotely:
terminating SSH is not proof the root wrapper stopped. Cato reconciles queue result/locks before retry.
Do not auto-retry, retry on another host, or deliberately detach a local operation after the originating
call ends. A remote command may survive a lost connection; it stays UNKNOWN until independently reconciled.

Remote output stays in bounded local capture (1 MiB ceiling), never raw chat logs. An overflow stops later
commands and returns UNKNOWN; do not treat partial output or transport exit 0 alone as job verification.
Return only fixed reason codes, queue/job/SHA, command ordinal, exit/signal/timeout and an evidence locator;
no env/socket/key values, raw stderr or terminal control text. Existing task-specific runtime acceptance
still decides success. Queue/result publication is Cato's existing tracker path, not a new sender/database.

## Activation decisions and review custody

Human choice before implementation/activation:
1. Attended reuse of existing samuel/Bitwarden identity on verified paired X Forge (smallest change;
   shared attribution is explicit). Recommended for this bounded route, only if Samuel authorizes it.
2. Separate attributable operator identity with independently approved custody/lifetime and source-coded
   installation. Better attribution; new trust/grants/deployment are separate work, not inferred here.
3. Defer transport and keep queue paused until an approved runner-local dispatch design replaces it.

After choosing, separately authorize non-mutating runtime identity/host-trust acceptance, source review,
installation and exact queue/go/Deploy steps. Source preparation is not any of these approvals.
Do not make Samuel investigate repository facts; builders resolve them, he decides identity custody/use.
ArcHome #722/#723 remains the recovery owner. #790 launcher/CI roles, #764 OpenBao, protected plan.yml,
CODEOWNERS, tofu/github, all settings/timers and recovery files remain untouched.

[Acceptance contract](gateway-operator-route-acceptance.md) defines the future implementation's synthetic gate.
Claude Code reviews the exact proposal commit through the existing owning-agent review route; record the
reviewed SHA, findings, resolutions and verdict on the eventual PR. No existing review clears this new SHA.
Publishing even a docs-only PR triggers the current gateway Plan workflow (no paths filter, including drafts).
Under the present no-host-operation scope, deliver a local commit/patch and prepared review request first;
Cato owns that publication-effect decision. Local Claude Code review is currently BLOCKED: the available
ACP route is not an approved Claude route and no local Claude setup has been authorized. Do not substitute
another harness, inherit a builder runtime, change CI, publish to wake a reviewer or claim a review PASS.
