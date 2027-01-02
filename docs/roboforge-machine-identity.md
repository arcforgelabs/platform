# RoboForge machine identity (#1585)

**Account on in source (26 Nov 2026); enrollment and live proof remain open.** No
device join, Agent installation, Gateway restart or Aegis enablement is performed.
Human support grants (#1534) remain separate.

## Source identity and custody

Use the private inventory to identify the team server (build `team-server`).
Here `TEAM_ID` means its exact ID and `PILOT_ID` means the approved Reef box ID.
tofu/customers/main.tf defaults its absent instance to 01;
tofu/modules/team-server/main.tf derives prod-gw-TEAM_ID-01.
That is the machine CN and owner-installed client machine_identity, not the
retained old prod-arc-haven-02/work-gateway profile, Haven or Aegis. Compare the
live own-state host/server ID and OS hostname before enrolling. A replacement
instance requires reviewed identity source; never silently reuse this CN.

The existing staff setup creates its name-bounded PKI/cert-auth role with only
roboforge-machine, no default policy and a hard one-hour token cap. It permits
its own renewal/self-token lifecycle, public SSH CA read and only
ssh-operators/sign/roboforge. Existing issue-machine-cert.sh and the gateway
issuer policy need no new credential or grant. The SSH role keeps the stock
five-minute limits with only roboforge-platform-operator as principal.

Agent admission requires exact inventory/CN/key and policies, with no secret
environment templates. Its pending inventory is disabled, excluded from
openbao_agents, and has no invented deploy credential. The future token reader
is the existing openclaw service user; the loopback proxy is off. Never copy,
chmod or re-own Haven/Aegis credentials for this client.

Enable/revoke/public-CA settings control the locked roboforge-operator account.
**Samuel, 26 Nov 2026: RoboForge is the deploy operator, with Arc as the
backup.** The account is on in inventory, with the same `ssh-operators/` CA
as Arc. Samuel's 2 December 2026 direction replaces the blanket own-server
ban: RoboForge can troubleshoot the team server, change its configuration/code and widen
its permissions, but every privileged source-code installation requires an exact-SHA YubiKey
sitting, not source review alone. Re-running already-installed approved code does
not require a fresh touch for each operation. Its own identity signs its operator certificate; no Arc
credential is borrowed.

The installed privileged owners, not candidate lane metadata, enforce the gate:

- All gateway role invocations (including tools and check mode) claim their exact
  full-commit wire once. Ansible check mode executes selected code as root and
  cannot declare itself safe. Resolve a release/channel to its reviewed commit
  before opening the sitting; moving names and tags are not owner claim wires.
- The existing team server role/config modes, enrollment/withdrawal, group recovery,
  Bubblewrap jobs, own-state SSH activation, output repair, hooks and WARP apply
  claim the exact existing source-bound wire when installing candidate source at
  their installed owner. Already-installed approved source retains bounded normal
  operation; root/nested callers have no environment-variable exception. Paired
  data/point automation selects only successfully installed source.
- Fixed binding and group inspection remain available without a turn; provider
  comparison keeps its existing hardware gate. Sibling candidate execution is hardware gated too. Paid orders and users sync
  use verified retained source snapshots with separately validated customer data,
  not candidate-code exceptions.
- The dispatcher reports admission but does not consume an owner-owned turn.
  The window accepts that claim only from the immediate trusted installed root
  owner with matching argv/source; a raw root child or batch cannot impersonate it.
- Role-containing unattended batches are held in installed code even when the
  candidate lane says no-stop. Run the exact role and Wazuh wires in attended
  sittings; exact post-success receipts let a batch recover without rerunning them.

This source repair does not cover every downloaded OS/npm/plugin/runtime byte;
artifact and updater owners remain separate.

Source review, required CI, reviewed-source checks, code locks, credential custody
and withdrawal/issuance latches still apply. The unrelated 846 team-* host
(prod-arc-haven-02), public-guard/leak-guard environment operations and shared WARP
profile remain Arc-only. The separate team server backup-key custody route remains
outside RoboForge's repair menu; no generic shell or approval token is added.

This is source policy only. Installing it requires the normal reviewed gateway
cut; reconcile already-running/old-shelf jobs first. Live proof still needs a real
RoboForge certificate/account, absent/wrong/source-mismatched/replayed sitting
refusals, one successful exact-wire turn, unchanged Arc-only refusals and ordinary
customer automation, plus physical YubiKey approval and installed sudo checks.

It also keeps the read of the one support receipt (#1534). Nothing can sign
its principal until the staff step makes the `roboforge` signer role, which
needs the enrolment record below.

## Health, not lifecycle acceptance

The existing customer-check runs a playbook whose checks first validate saved
config/memory scope and invoke OpenClaw CLI probes. Invalid config can prevent
service observation. It is not the required failure-independent operation.

customer-health c0test SHA reuses the customer owner, shared customer-c0test
then shared gateway-role locks, main ancestry, exact Platform repository and
reviewed manifest/account binding. The installed worker literal must match the
reviewed SHA even across a shelf switch. Existing root-custodied customers-deploy
and build service token reach c0test through Access, with strict existing host
pin, no agent/forwarding/multiplexing/password fallback. A missing pin/token or
denied transport stops; it never enrolls a host key or changes routes.

The fixed Python worker asks stock systemctl --user show openclaw-gateway.service
as openclaw for only LoadState, ActiveState, SubState and Result. It reads no
OpenClaw config/CLI/chat/logs/environment/ExecStart/secrets and has no write path.
Worker and gateway both enumerate accepted states; raw stdout/stderr cannot
become receipts. A stopped/failed unit is a successful observation, not a healthy
Gateway. Missing user manager or unknown state means unavailable, not stopped.
No RPC/config-validity claim is made. SSH timeout is 45 seconds, systemctl 10;
the response is at most 4096 bytes. The sanitized receipt names box, full source,
unit and states. Retain its detached job ID with the journal.

## Activation order — parent owns live work

Every stage needs selected reviewed main, independent review, required CI and
its journal. Dependencies below are not permission to bypass a refusal.

1. Read-only verify current live instance, existing enrollment, gateway host
   pins and openclaw service identity. A human support grant is not an agent
   credential.
2. Through the existing admitted gateway staff ceremony, run the reviewed
   platform-openbao staff SHA owner with Samuel's YubiKey approval and the
   separately reviewed exact-instance record. Without that record the staff
   setup does not grant RoboForge issuance, auth or signing. Record only verified public
   CA fingerprint/source, no leaf keys.
3. Resolve the private path below without adding a tailnet join or a public
   hostname for OpenBao. Validate allow and deny at the actual connection owner.
4. Once the connection is ready, the fixed Agent-only wire below installs the
   stock Agent and client. The pinned operator handshake and client staging
   precede first issuance. The host-local activation checks the actual Agent
   token before making it readable. It never restarts the OpenClaw Gateway.
5. A reviewed activation PR sets only RoboForge enable/public CA. Existing Arc
   role-run SHA installs account/selector/sudo/owner shelf on prod-forge-gateway;
   tools-run alone is insufficient. Keep Aegis disabled. Verify complete effective
   sshd/sudo restrictions, fingerprints, public CA and ordinary operator access.
6. Use the installed client and root-owned config on the team server. A new OpenClaw-user
   process must inherit the authorized supplementary token group. If its user
   manager is stale, a Gateway-only restart inherits the same stale groups.
   Use only the fixed, separately reviewed drained-window recovery below; it
   interrupts all UID1002 services, including browser scopes.
7. From the actual team server request admit customer-check PILOT_ID SHA, then
   one job-start-as roboforge customer-check PILOT_ID SHA (read-only; c0test is
   out of scope from 27 Nov 2026 and goes away). Retain/read the job
   ID to done. Prove shell/plain-key/wrong-principal/forwarding/Arc-job denials.
   Unknown/lost means reconcile, never blind retry. Record real transport/account,
   source, sanitized state and receipt. Only that closes live proof; no #1515 replay.

## Fixed operations for the initial admitted operator

All wires take a full reviewed main SHA and have no caller-supplied target,
inventory or arbitrary command. They admit Arc and RoboForge; installed owners retain the hardware gate for writes.

### Fixed stale user-manager group recovery (team server only)

Source preparation is not live authority or proof. Review and required CI precede
the ordinary gateway role installation at the selected full main SHA. This adds
no generic lifecycle API and does not install anything on the team server persistently.
The client, forced selector and sudo admit Arc and RoboForge, not Aegis.
Each uses its own independent machine identity; no Arc credential is copied.

- `1585 roboforge-groups-inspect SHA` is no-stop. It never stops or starts a
  user service. It checks the active manager/Gateway PIDs and group membership,
  UID1002 database mappings, openbao-token GID986, Agent activity, and existing
  token/directory owner/mode plus fresh openclaw DAC access. A failure is refused,
  not an assertion that a missing or inactive service is healthy.
- `1585 roboforge-groups-recover-drained SHA` is YubiKey-gated and runs only as
  a detached job in an open journal. The **exact wire's drained suffix is an
  operator attestation**, not automatic workload discovery. Before approving the
  sitting, explicitly agree the interruption window, drain/finish all RoboForge
  runs, browser use and other UID1002 services, and keep new work held. This
  worker cannot discover agent queues or prove a drain; do not treat a touch as
  permission to interrupt an undrained host.

Both require the full reviewed main SHA, team server manifest, its #1585 own-state
binding, matching live provider UUID and reviewed operator-enrollment.json.
The installed owner bytes captured at import must equal that SHA's complete
owner file; a shelf switch cannot substitute newer payload bytes. Transport is
the existing root-custodied customers-deploy/build Access route with the already
enrolled team server SSH host pin, strict verification, no passwords, agent,
forwarding or multiplexed session. The enrollment's gateway_host_key is the
operator destination pin, **not** a team server host-key discovery mechanism. The
remote worker independently checks static hostname and cloud-init instance ID.
No machine token/certificate bytes are read, issued, copied or rotated;
transport credentials stay with their existing root owner and no permission is widened.

The exclusive customer-TEAM_ID lock and shared gateway-role lock cover the
controller/SSH lifetime (inherited descriptors). A fixed root system transient
unit, roboforge-groups.service in system.slice, owns the remote Python payload
and a root-only exclusive /run/lock/roboforge-groups.lock. It is outside the
UID1002 manager and survives that manager's restart. Only the fixed installed
program and reviewed UUID travel on stdin: no mutable remote executable,
operator-supplied path or shell command. systemd-run --pipe --wait binds stdin
to the fixed program; Python reads it completely before execution. The service
has RuntimeMaxSec=180, TimeoutStopSec=60 and LimitCORE=0; SSH waits at most 270s.
The fixed unit/remote lock prevent overlapping recovery after a disconnected
controller releases its own lock. They do not replace reconciliation after a
lost receipt or prevent unrelated host administrators from acting.

Recovery refuses an inactive/unloaded/masked/unexpected service or incorrect
mapping/custody. It restarts only a manager missing GID986, once; verifies a new
manager PID with the group; explicitly systemctl --user start's the **existing**
openclaw-gateway.service even when disabled; and verifies new Gateway PID/group,
active state, original enablement and custody. A manager and Gateway already
current cause no restart. A current manager with stale Gateway, or the reverse,
is unexpected and refused. It never enables/disables a unit, changes permissions,
restarts the Agent, edits config or starts OpenClaw outside systemd. It does not
restore other user services/browser scopes; their interruption must be accepted
and their owners resume them after the window.

After an attempted restart fails/times out, it does **not** retry that restart.
It first refuses a still-pending systemd manager transaction (a timed-out
systemctl client does not cancel that job). When the manager is idle it makes
one best-effort start of the existing supervised Gateway and reports
partial-uncertain with service_recovery active/uncertain. A timeout, signal,
hard kill or disconnected transport can leave no final receipt. Never infer
rollback or safety from a nonzero exit. Keep the job ID, read it through the
existing journal route, and inspect before any newly approved operation; no
blind retry or wider repair. SIGTERM permits best-effort recovery but a hard
kill/host failure cannot guarantee it.

Proposed wire sequence (SHA is the same selected full reviewed main commit;
JOURNAL is the actual Deploy journal already opened through job-journal-open):

```text
job-start-as arc in JOURNAL 1585 roboforge-groups-inspect SHA
admit 1585 roboforge-groups-recover-drained SHA
sitting - - | 1585 roboforge-groups-recover-drained SHA
job-start-as arc in JOURNAL 1585 roboforge-groups-recover-drained SHA
job-read JOB_ID 0
```

Record drain/window agreement before the sitting. Retain each returned job ID.
Read subsequent offsets until done. Source publication does not authorize a live
installation, sitting or recovery window.

**Acceptance has two separate boundaries.** recovered-host-only proves host
systemd/PID/group/custody checks, and every receipt says
gateway_exec_acceptance=not-tested. runuser/systemctl and a fresh DAC subprocess
cannot prove the actual Gateway's exec path. After host recovery, separately
verify RPC health and a newly Gateway-launched exec's UID/groups and os.access
without token bytes. Then use the installed RoboForge client for
`admit customer-check PILOT_ID SHA` only. Record the sanitized account and
allow/refuse result. Do not start a workload or clear stored retirement state.
Admission proves route access, not workload acceptance. Local synthetic tests
prove neither live systemd behavior nor RPC/signing/admission.

- `1585 roboforge-binding SHA` reads only `tofu/customers@box-TEAM_ID` and
  reads the named gateways output using plan credentials, and returns only the
  box, account, provider server ID, hostname and source. It never
  opens SSH or echoes the state. An older state that does not have the
  `server_id` output refuses; this read does not refresh or apply state.
- `1585 roboforge-install SHA` is in the YubiKey lane. It requires a reviewed
  `hosts/prod-gw-TEAM_ID-01/operator-enrollment.json` with the exact Vultr
  `server_id` and the trusted Ed25519 `gateway_host_key`. The record comes
  from binding job `20261127T062152Z-b2cee897` at `8f18a639` and the
  prod-forge-gateway pin in Haven's `/etc/arcforge/arc-operator-known-hosts`
  (journal `2026-11-27-roboforge-enrolment`, #1585). The staff ceremony makes the
  RoboForge signing role only when this record exists. The play connects through the existing build Access transport
  with its enrolled host pin, and checks the static hostname and cloud-init
  Vultr instance ID before any remote mutation. It verifies HTTPS to an unsealed
  voter and proves the operator SSH host key via a separate pinned OpenSSH
  handshake before the issuer runs. Neither proves route isolation or signed
  operation admission.
- `1585 roboforge-withdraw SHA` is in the YubiKey lane and uses the same instance and
  host pin, without requiring the OpenBao path. It stops the Agent and failover
  units and removes the fixed local key, token, and client files. It does not
  remove packages or touch OpenClaw Gateway.

### File-only client refresh for #1950

This cut is for the already-enrolled team server instance, not initial
enrollment. Select an independently reviewed full main commit that includes
the refresh route. Use the existing role check and role run to install the
matching selector, sudo rule and controller on prod-forge-gateway. Use the
owner-installed Arc client on Haven that recognizes the refresh wire (see
[gateway operator route](gateway-operator-route.md)). If it needs an update,
use its owner procedure in a separate authorized cut.

Arc checks admission for `1585 roboforge-client-refresh SHA`. Use the order's
open journal, list only that exact wire in the YubiKey sitting, then start it
as a detached journal job. The hash of the code that runs the job and the
commit for the bytes it installs are separate: the controller accepts only
the #1950 merge's client, SHA-256
`454e149c5d2c99477248fec650a376e7d2208b605c83a5706cef9d7a1393fdc5`.
On the pinned host it verifies the instance ID and settled enrollment, then
replaces only the root-owned client if it has the exact pre-fix hash. It
refuses missing files, drift, or unknown versions. The same fixed bytes are
a no-op if already installed. There is no restart, sign-in as RoboForge for
this job, new certificate issuance, or change to configuration or trust.

Read the detached receipt and verify the installed hash and file metadata.
If the result is uncertain, reconcile the installed file before retrying.
Then use the installed RoboForge client for admission-only checks: Reef
(`customer-check PILOT_ID SHA`) is allowed; `customer-check TEAM_ID SHA` is
refused locally. The local refusal does not test the server; verify the
deployed selector and sudo scope separately. Do not start either workload,
run the Codex audit, or apply WARP changes in this cut.

### Failed or interrupted first issuance

The controller records the attempt time and, when returned, the public leaf
serial in root-only /var/lib/platform-customer-gateway/roboforge-issue.receipt.
The issuer itself holds a dedicated lock through the request and logout;
staff cutoff and host withdrawal take the same lock. A missing serial means
the issuer result is unknown, not that it issued nothing.
The 15-minute bootstrap leaf goes through pipelined SSH stdin, not Ansible
copy-content staging. The target receives it in root-only volatile storage and
writes only the Agent's final mode-0600 PEM to disk. The shared Haven/Aegis
role still uses the stock no-log Ansible copy and is not covered by this claim.

The target systemd transaction runs independently of the SSH caller. Pending
custody cannot expose a token to OpenClaw. A failed or timed-out activation
stops the Agent, attempts self-revocation and removes its uncommitted PEM; on
a power loss the boot guard refuses startup and clears pending custody.
An absent sink, unconfirmed revocation or stop failure leaves a separate
issuer reconciliation marker; local cleanup alone does not prove revocation. A lost
reply can instead mean activation committed: check host state rather than
repeat issuance or overwrite healthy custody. If only token directory
publication or timer enablement failed, reconcile the committed service and
its startup guard through the admitted owner, without issuing another key.
Staff reconciles the issuer
receipt, outstanding certs and accessors before any separately reviewed
decision to restore enrollment. No receipt is cleared automatically.

## Remaining private connection

**Chosen route (Samuel, 26 Nov 2026): the tailnet, locked by ACL.** The box
joins with the one tag `tag:deploy-lane` from `deploy_lane: true` in its
customer file (role task `deploy-lane.yml`); an Owner signs it in from the
printed link, so no join key exists. `tofu/tailscale/policy.hujson` lets the
tag reach only `tag:openbao:8200` and `tag:gateway:2222`, and nothing reaches
the box. It is a dated exception to #986 in
[tag exceptions](tag-exceptions.md), ending when a separate agent owns deploys.
The Cloudflare candidate below is not built.

The existing Team tunnel carries inbound build/support connections. Its
connector does not carry new connections originating on the Team server.
Publishing OpenBao or operator SSH as an Access TCP hostname would be a
new public entry point, even with an Access policy.

The team server belongs to Arc Forge.
Its network baseline still comes from the [Team module](../tofu/modules/team-server/README.md):
the customer order runner selects the bare-metal build, which has customer
Access ingress and no tailnet. [#986](https://github.com/arcforgelabs/platform/issues/986)
says “No customer box is on our tailnet, so a stolen customer box cannot
reach our machines.” Keep that default for the shared build. Internal
ownership is a reason to authorize one workload separately, not a reason to
trust the whole box as a deploy runner or to change every Team order.

- **Not implemented in this source:** the outbound client, route, allow
  policy, and exact-instance enrollment record. The enrollment and
  withdrawal mechanisms are present; the RoboForge operator is default-off.
- **Not verified live:** authoritative Vultr instance binding, operator SSH
  host key, a policy that distinguishes this registration from another
  registration, and effective allow, deny and withdrawal behavior.
  [Deploy #1597](https://github.com/arcforgelabs/platform/issues/1597) proves
  the health helper through Arc, not this route or the RoboForge identity.
- **Authority:** [Samuel’s decision for #1585](https://github.com/arcforgelabs/platform/issues/1585#issuecomment-7036483291) approves the standing grant for the verified team server instance only. The customer baseline is unchanged. Approval is not evidence of activation.

**Candidate:** an outbound [Cloudflare One Client on headless Linux](https://developers.cloudflare.com/cloudflare-one/tutorials/deploy-client-headless-linux/),
with [private routing](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/private-net/)
at the infrastructure side and Gateway policies that default-deny this device
outside the exact OpenBao voters (TCP 8200) and operator SSH (TCP 2222). Preserve
the origin TLS names and certificates and the pinned native SSH host key; do
not enable TLS interception, advertise customer routes, or grant access to
a whole subnet. A split-tunnel profile chooses traffic to send, not traffic
the provider authorizes. Confirm routes and DNS with the origin owners.

- A unique, short-lived enrollment token narrows initial custody. It is still
  reusable while valid, and service-token devices do not have per-user policy
  selectors. Do not grant access on token identity or a self-reported hostname.
  Bind the one enrolled device to the verified Vultr instance during bootstrap;
  require a policy selector tied to that registration, such as its exclusive
  virtual source IP with reassignment handled, or a [Linux client certificate
  posture check](https://developers.cloudflare.com/cloudflare-one/reusable-components/posture-checks/client-checks/client-certificate/)
  backed by an issuance scope exclusive to that instance. Posture alone is not
  hardware attestation. If the grant cannot distinguish a second registration,
  or the organization requires non-copyable machine identity and cannot prove
  it, keep the route disabled.
- Remove the instance's allow rule before deleting its exact
  [Cloudflare registration](https://developers.cloudflare.com/api/resources/zero_trust/subresources/devices/subresources/registrations/methods/revoke/);
  retire the dedicated bootstrap token to prevent re-enrollment. Prove a new
  connection fails, check existing sessions explicitly, and show that sibling
  devices and existing customer ingress still work. Keep this withdrawal
  separate from OpenBao and SSH trust withdrawal.
- [Cloudflare Mesh node](https://developers.cloudflare.com/mesh/concepts/) is
  bidirectional and supports multiple replicas under one node identity. Its
  node token and stable Mesh IP are not an exact-server binding. Do not use a
  replicated node or a subnet connector on this customer box.

For the Vultr UUID, obtain the ID of
`vultr_bare_metal_server.gateway` for the team server from its own customer stack
(`tofu/customers@box-TEAM_ID`); reconcile against the Vultr bare-metal inventory
and the pinned host's cloud-init instance ID. If the output is not yet in
state, use the Vultr inventory through its owner; do not apply to obtain a
read-only observation. For the SSH public host pin, use the actual Ed25519
host key configured on prod-forge-gateway's operator listener (normally
`/etc/ssh/ssh_host_ed25519_key.pub`), verified by the gateway owner against an
existing owner-managed pin. It is not the SSH certificate CA, the team server
build-transport pin, or the result of an untrusted network key scan.

**Recommendation: one standing workload grant.** Persist the registration,
not an SSH session or a deploy credential. Scope an infrastructure-side
connector to host routes for the five configured voters (the stock Agent
fails over between them) and the operator listener. In the [network policy](https://developers.cloudflare.com/cloudflare-one/traffic-controls/network-policies/),
pair each destination with its port: TCP 8200 for the voters, TCP 2222
only for the gateway. Do not allow both ports across all six hosts. Deny
other private traffic for this registration, and ensure no broader rule
allows another registration to use these routes. Keep existing ingress
and ordinary customer policies unchanged.

Bind the registration to the verified instance via the pinned build path.
Record the registration ID for withdrawal; do not assume that an ID in logs
is an enforceable traffic selector. Qualify the selector and effective policy
order against a second registration. Neither a hostname nor a shared token
is sufficient. On rebuild, registration replacement or address reassignment,
remove the old allow before the identifier can be reused; do not inherit it.
Prove a fresh connection after a client restart without issuing a new grant.
On withdrawal, verify a previously allowed fresh request fails, independently
of token expiry, and confirm sibling identities and customer ingress still
work. A completed withdrawal must not silently re-enable the grant; any
later enrollment is a separate forward change, not rollback.

**Approved destinations:** `prod-forge-openbao`, `prod-forge-openbao-2`,
`prod-forge-openbao-3`, `prod-forge-openbao-4`, and `prod-forge-openbao-5`
on TCP 8200 only; `prod-forge-gateway` on TCP 2222 only. Compromise while
enrolled exposes the listeners and any usable RoboForge credential on the
box. Since 26 Nov 2026 that credential carries Arc's deploy menu (no shell,
no job on the team server). YubiKey jobs still need Samuel's touch in a sitting. Leave the allow
off until registration exclusivity and independent cutoff are demonstrated.

### Private route design (source only)

Use an infrastructure-side connector in a dedicated virtual network. Select
its host through the infrastructure deployment owner, not from the fact that
Haven can see the peers. The c235hc client advertises no routes. Route only
the verified host addresses (/32 or /128); privately resolve the original
TLS names to those routes. Do not change zone ingress, the customer baseline,
or the operator host pin. An address family with no verified mapping stays
unrouted and denied.

Order the Gateway network rules ahead of any broader permit: two TCP allows
in that virtual network for the exclusive registration (voters:8200 and
operator:2222), then block all remaining traffic in that virtual network.
Deny other private paths for that registration without changing sibling
policies. Check route overlap, policy precedence, DNS and both address
families; split-tunnel includes do not enforce access.

A device ID in a redirect or log is not a network-policy matcher. Gateway's
[Source IP selector](https://developers.cloudflare.com/cloudflare-one/traffic-controls/network-policies/#source-ip)
alone does not say the value is an exclusive per-registration address. Do
not render either permit until the selector is documented for that traffic
plane and the address or identity cannot be shared or reused while allowed.

The [pinned v5.27.0 provider schema](https://github.com/cloudflare/terraform-provider-cloudflare/blob/v5.27.0/docs/resources/zero_trust_gateway_policy.md)
accepts expression strings for traffic, identity and posture. It has no
typed registration-ID matcher; an arbitrary field name in a string is not
evidence that Gateway supports it. The [network selector catalog](https://developers.cloudflare.com/cloudflare-one/traffic-controls/network-policies/)
does not document a registration UUID field. Source Internal IP identifies a
local-network address, not a registration. [Device IPs](https://developers.cloudflare.com/cloudflare-one/team-and-resources/devices/cloudflare-one-client/configure/device-ips/)
are assigned to registrations: revocation retains the addresses; deletion
releases them. That allocation contract does not establish what Source IP
sees on this path. Remove any old permit before releasing the address.
No production permit follows from the synthetic registration predicate in
[scripts/gateway/test-roboforge-network-contract.py](../scripts/gateway/test-roboforge-network-contract.py).

Offline acceptance cases: allowed voter and operator pairs; swapped ports,
UDP, unknown destinations, another registration on the same device, missing
binding, and reassigned identifiers must be denied. Withdrawal removes the
allows before the identifier is released. Verify fresh denial and separately
account for established SSH and TLS flows: policy removal alone is not proof
of session termination. Preserve sibling access and retain no private mapping
in the repository.

## Withdrawal

Reconcile retained jobs first; denial does not cancel running jobs. For the
separate SSH account, normal role reconciliation requires both
`enabled=false` and `revoke=true`. For OpenBao, put the exact hostname in the
reviewed `scripts/openbao/roboforge-withdrawn` marker and run the existing
staff ceremony at that reviewed SHA. It removes only the RoboForge cert-auth,
issuance and signer roles and policy, revokes matching token accessors and PKI
leaves, and preserves both shared CAs and sibling identities. Cutoff runs
before JWT pin validation and other staff writes and is reported separately
from cleanup. If later staff validation fails, the cutoff is not undone. The installed
staff launcher refuses revisions older than its installed source floor. Once
withdrawal is declared or the fixed host withdrawal is requested, a root-owned
latch outside source survives later checkouts; staff source without the
withdrawal declaration cannot run and install always refuses. The host also
latches withdrawal before removing local custody and refuses a queued
activation or service start independently of the controller. No clear or
re-enrollment operation is provided. Already-signed SSH certificates are handled by removing account
trust, not by rotating the shared CA. Use the fixed host withdrawal operation
and the eventual network owner's exact-instance withdrawal separately.
