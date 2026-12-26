# openbao-agent

The stock OpenBao Agent on a machine that signs in to OpenBao with a
certificate. People sign in with the staff Keycloak; machines
sign in this way. The installed machine is Arc's Gateway, prod-arc-haven.
Source also defines a separate Aegis machine (`prod-arc-maint-01`, policy
`aegis-machine`); its dormant inventory is in `openbao_agents_pending`, excluded from the
playbook target `openbao_agents`, with installation disabled. Its private
route and installation remain follow-up work. It must never reuse Haven's certificate, token or Arc environment
templates. See [the enrollment boundary](../../../docs/gateway-operator-route.md#aegis-machine-enrollment-prerequisite-848).

The gateway can use one dedicated certificate identity at a time. The
shared reader is `prod-forge-gateway-stacks` (policy `stack-key-reader`).
For an inactive Staff preview the alternative is
`prod-forge-gateway-preview` (policy `staff-preview-reader`). Both are
restricted to prod-forge-gateway with no extra token readers or templates.
The limited reader also requires the proxy to be disabled. Both are off
by default. See [stack keys](../../../docs/stack-keys.md).

Run it on prod-forge-gateway from a copy of a merged commit:

```bash
sudo platform-openbao agent <commit>
```

| Step | What |
|---|---|
| Package | OpenBao from the `openbao` role's pinned package (one owner of the version). The server unit stays off |
| Users | `openbao-agent` reads the certificate key. Group `openbao-token` reads the token file; `openbao_agent_token_readers` (on Haven: `deploy`) join it |
| First certificate | Only when the machine has none valid for one more day: the gateway runs `scripts/openbao/issue-machine-cert.sh <name>` with its own OpenBao sign-in, and the key goes to the host in a `no_log` task |
| Agent | `templates/agent.hcl.j2`: cert sign-in with `reload = true`, a file sink at `/run/openbao-agent/token` (mode 0640), one template per `openbao_agent_env_files` item, and a `pkiCert` template that renews the 30-day certificate before it ends. The certificate and its key share one file, `machine.pem`, because pkiCert reads the pair back from it after a restart |
| Admission | Inventory target, certificate CN and key must agree before changes. Real cert login must carry exactly Haven's `arc-read, default`, Aegis's `aegis-machine` or the selected gateway policy (`stack-key-reader` or `staff-preview-reader`), including identity policies; admission tokens are self-revoked when authorized, otherwise installation fails with an expiry/reconciliation record |
| Voter | `openbao-agent-pick start` (ExecStartPre) writes `BAO_ADDR` for a healthy voter from `openbao_agent_addrs` (active, else an unsealed standby) to `/run/openbao-agent/addr.env`; that value overrides the address in `agent.hcl`. `openbao-agent-failover.timer` checks it every minute and restarts the Agent on another voter when its voter is down or sealed |
| Proxy | A loopback listener on `127.0.0.1:<openbao_agent_proxy_port>` (default 8100) with `api_proxy`, so apps follow the Agent to a healthy voter. The app's own token goes with each request; the proxy never adds the Agent's token. 0 turns it off |
| Check | The token file appears, and its token has exactly the authorized policies |

## Before the first run on a machine

1. The machine is in `machines=` in `scripts/openbao/configure-staff.sh`, and
   `platform-openbao staff` has run since (a YubiKey ceremony).
2. The tailnet lets the machine reach `tag:openbao` tcp:8200, and the gateway
   reach the machine on 2222 (`tofu/tailscale/policy.hujson`).
3. Inventory `openbao_agents` names the machine, its SSH user, and the token
   readers.

Then point the app at its keys. That setting belongs to the Gateway's own
config, not this role:

- A setting that takes a SecretRef: OpenClaw's stock vault plugin with
  `token_file = /run/openbao-agent/token` and the address
  `http://127.0.0.1:8100` (the Agent's proxy), not one voter.
- A setting that does not (A2A peer tokens, Crabbox's coordinator and Access
  values): `openbao_agent_env_files`. The Agent writes the file from KV fields
  (mode 0640, group `openbao-token`) and writes it again when a key changes;
  the Gateway unit reads it with `EnvironmentFile=` and the config names the
  variable, such as `"${A2A_CLAUDE_TOKEN}"`. A changed key needs a Gateway
  restart.

## If the Agent stops

The token ends within 24 hours and the app cannot read new secrets until the
Agent runs again. If it was off past the certificate's end date, run the
playbook again: the gateway issues a new certificate.

## Test

`scripts/openbao/test-local.sh` renders this role's `agent.hcl.j2` and runs the
real Agent against a throwaway OpenBao: sign-in, token file, environment file, Arc's reads and
refusals, renewal with a 40-second certificate, and a fresh sign-in with the
renewed one.

## Admission and activation boundary (#848)

This reuses stock OpenSSL, Ansible TLS client authentication and OpenBao cert
roles. No extra identity service or access grant is introduced. Wrong CN/key
pairs are refused, not silently replaced. Correctly bound expired certificates
retain the existing gateway reissue flow. Newly delivered pairs are admitted
before Agent templates, start or restart; first package/user/directory setup
and certificate delivery still precede that first login. Installing a previously
unreachable host is therefore a separate reviewed activation, not claimed here.

For an already enrolled host, run the same guard alone (certificate login and
self-revocation, no installation):

    cd ansible
    ansible-playbook playbooks/openbao-agent.yml --tags admission --limit prod-arc-haven

A missing/expired certificate is left for the ordinary reissue flow. Aegis is
not in the active playbook group and defaults disabled; activating it requires
reviewed inventory admission and explicit openbao_agent_enabled=true, private
route acceptance and installation. No deploy key, route, SSH signing, dispatch
or secret access is added. Aegis refuses all environment templates.

Focused proof:

    python3 scripts/openbao/test-agent-admission.py
    scripts/openbao/test-local.sh

The admission matrix uses real disposable loopback TLS OpenBao and Ansible role
execution. It checks cross-host CN/key, inventory substitution and exact-policy
refusal. The existing local proof owns Haven's real-Agent renewal/restart flow.
The matrix takes more than five seconds because fresh Ansible processes exercise
real TLS authentication; mocks cannot prove attached token/identity policies.

## Admission token cleanup

Stock cert login accepts a role name, not a per-login TTL. The source-owned
machine roles now encode a hard one-hour token lifetime, preserving their
existing initial one-hour lease. Stock Agent reauthenticates at the hard cap;
certificate renewal and the authorized policy sets are unchanged. Apply the
reviewed staff-setup role configuration before Agent installation admission.
No token-management permission is added to a wrong policy to make cleanup pass.

Admission always attempts revoke-self. A policy without that permission can
leave one residual token: this is bounded expiry, not claimed immediate cleanup.
Installation remains failed; the error records only its accessor, login HTTP
date and observed lease. Staff must revoke that accessor or confirm expiry before
retrying. Admission never renews, retries login or persists the token. A returned
lease outside 1..3600 seconds also refuses installation and requires staff
revocation rather than relying on an unverified expiry bound. The hard cap is
encoded on the token, so later role changes or renewal cannot extend it.

The disposable TLS matrix executes the actual configuration owner and checks
both encoded one-hour caps. With a shortened ten-second fixture cap, it observes
one live wrong-policy token, verifies the reported accessor, then proves that
root accessor lookup becomes invalid at expiry. It also refuses an oversized
admission lease and runs the stock Haven Agent through a shortened hard token
cap to prove automatic certificate reauthentication. Real time is intentional
here: server token expiry is the protected behavior, not a mocked clock assertion.
