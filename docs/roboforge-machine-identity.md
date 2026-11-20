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
   platform-openbao staff SHA owner with Samuel's YubiKey approval. It installs
   this policy/CN/signer without replacing the CA. Record only verified public
   CA fingerprint/source, no leaf keys.
3. Resolve the network enrollment gap below first. The existing Tailscale
   owner documents the missing route; no speculative tag, grant or device is
   added. Proposed least-privilege egress is only OpenBao TCP 8200 and gateway
   OpenSSH TCP 2222. It needs independent review of the current no-customer-
   tailnet contract; do not widen tag:customer or alias Haven/Aegis. Infrastructure
   reaches c235hc through existing Access; no inbound team SSH grant is needed.
4. Supply the missing exact-instance Agent installer below in reviewed source.
   Use it to install the stock Agent and deliver a NEW first certificate through
   the existing issuer, using no_log in-memory custody. Admit CN/key/policy before
   Agent activation; verify token ownership and the openclaw reader. Starting or
   restarting that Agent is a separate admitted effect; no Gateway restart.
5. A reviewed activation PR sets only RoboForge enable/public CA. Existing Arc
   role-run SHA installs account/selector/sudo/owner shelf on prod-forge-gateway;
   tools-run alone is insufficient. Keep Aegis disabled. Verify complete effective
   sshd/sudo restrictions, fingerprints, public CA and ordinary operator access.
6. Install/use the same reviewed client with owner-controlled non-secret config
   on c235hc: exact identity, gateway host, pinned known_hosts, HTTPS OpenBao
   voter origins and /run/openbao-agent/token. The stock sink stays
   openbao-agent:openbao-token 0640; no token in config or copied elsewhere.
7. From the actual team server request admit customer-health c0test SHA, then
   one job-start-as roboforge customer-health c0test SHA. Retain/read the job
   ID to done. Prove shell/plain-key/wrong-principal/forwarding/Arc-job denials.
   Unknown/lost means reconcile, never blind retry. Record real transport/account,
   source, sanitized state and receipt. Only that closes live proof; no #1515 replay.

## Concrete missing routes — not a solved access blocker

**No current team tailnet enrollment:** tofu/modules/team-server README, main.tf
and cloud-init explicitly provide NO tailnet; Access is its only inbound route.
This tuple cannot reach private OpenBao/gateway origins without enrollment.
The existing #986 isolation contract actively removes customer tailnet
enrollment, so neither an ad-hoc join nor an inert policy-only grant solves it.
No public OpenBao listener or alternate denied route is introduced. Smallest proposed next
route: an exact-instance gateway-owned installation over existing Access/build
transport, using stock Tailscale and an admitted controlled enrollment owner,
with quarantine/tag contract and existing plan limits verified. Never invent a
join credential, copy Haven enrollment or broaden customer-wide egress.

**No first-Agent installer targets c235hc:** platform-openbao agent runs
playbooks/openbao-agent.yml on openbao_agents (currently Haven), not the pending
group. Customer lifecycle has no Agent-only mode. Enabling the pending row alone
does nothing. Smallest proposed source follow-up: fixed c235hc/instance-bound
Agent-only mode on platform-customer-gateway, retaining reviewed-main,
account/state, strict-pin Access transport and no_log issuer delegation, without
customer role/apply or Gateway restart. Also install reviewed client/non-secret
owner-controlled config. A generic shell/playbook override is not a substitute.

These owners need implementation and independent review before live activation.
This PR intentionally does not claim #1585 is delivered.
