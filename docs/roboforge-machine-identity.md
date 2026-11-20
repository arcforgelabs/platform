# RoboForge machine identity (#1585)

**Source only; enrollment and live proof remain open.** No account activation,
device join, Agent installation, Gateway restart or Aegis enablement is performed.
Human support grants (#1534) remain separate.

## Source identity and custody

customers/c235hc.yaml names c235hc with build team-server.
tofu/customers/main.tf defaults its absent instance to 01;
tofu/modules/team-server/main.tf derives prod-gw-c235hc-01.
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

Independent default-off enable/revoke/public-CA settings control the locked
roboforge-operator account. Its sole sudo grant is
platform-customer-gateway health c0test SHA. Client and OS-account selector
separately enforce it, including detached starts. It receives none of Arc's
role/batch/mint/pickup/customer apply/check/restart/install menu. Account-private
job reads/lists retain attribution, bounded capture and reconciliation rules.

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
unit and states. Retain its detached job ID with the Deploy record.

## Activation order — parent owns live work

Every stage needs selected reviewed main, independent review, required CI and
its Deploy record. Dependencies below are not permission to bypass a refusal.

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
6. Use the installed client and root-owned config on c235hc. A new OpenClaw-user
   process must inherit the authorized supplementary token group; do not restart
   the Gateway to change an existing process's credentials.
7. From the actual team server request admit customer-health c0test SHA, then
   one job-start-as roboforge customer-health c0test SHA. Retain/read the job
   ID to done. Prove shell/plain-key/wrong-principal/forwarding/Arc-job denials.
   Unknown/lost means reconcile, never blind retry. Record real transport/account,
   source, sanitized state and receipt. Only that closes live proof; no #1515 replay.

## Fixed operations for the initial admitted operator

All wires take a full reviewed main SHA and have no caller-supplied target,
inventory or arbitrary command. They are Arc-only; the RoboForge account still
has only the read-only c0test health wire.

- `1585 roboforge-binding SHA` reads only `tofu/customers@box-c235hc` and
  reads the named gateways output using plan credentials, and returns only the
  box, account, provider server ID, hostname and source. It never
  opens SSH or echoes the state. An older state that does not have the
  `server_id` output refuses; this read does not refresh or apply state.
- `1585 roboforge-install SHA` is named-go. It requires a reviewed
  `hosts/prod-gw-c235hc-01/operator-enrollment.json` with the exact Vultr
  `server_id` and the trusted Ed25519 `gateway_host_key`. No such record is
  shipped here. The play connects through the existing build Access transport
  with its enrolled host pin, and checks the static hostname and cloud-init
  Vultr instance ID before any remote mutation. It verifies HTTPS to an unsealed
  voter and proves the operator SSH host key via a separate pinned OpenSSH
  handshake before the issuer runs. Neither proves route isolation or signed
  operation admission.
- `1585 roboforge-withdraw SHA` is named-go and uses the same instance and
  host pin, without requiring the OpenBao path. It stops the Agent and failover
  units and removes the fixed local key, token, and client files. It does not
  remove packages or touch OpenClaw Gateway.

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

The existing Team tunnel carries inbound build/support connections. Its
connector does not carry new connections originating on the Team server.
Publishing OpenBao or operator SSH as an Access TCP hostname would be a
new public entry point, even with an Access policy.

c235hc is Arc Forge’s internal team server, not a third-party customer.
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
- **Authority:** [Samuel’s decision for #1585](https://github.com/arcforgelabs/platform/issues/1585#issuecomment-7036483291) approves the standing grant for the verified c235hc instance only. The customer baseline is unchanged. Approval is not evidence of activation.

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
`vultr_bare_metal_server.gateway` for c235hc from its own customer stack
(`tofu/customers@box-c235hc`); reconcile against the Vultr bare-metal inventory
and the pinned host's cloud-init instance ID. If the output is not yet in
state, use the Vultr inventory through its owner; do not apply to obtain a
read-only observation. For the SSH public host pin, use the actual Ed25519
host key configured on prod-forge-gateway's operator listener (normally
`/etc/ssh/ssh_host_ed25519_key.pub`), verified by the gateway owner against an
existing owner-managed pin. It is not the SSH certificate CA, the c235hc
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
box. The gateway still limits that credential to the fixed c0test read;
there is no shell, deploy authority or customer fleet grant. Leave the allow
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
