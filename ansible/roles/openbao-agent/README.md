# openbao-agent

The stock OpenBao Agent on a machine that signs in to OpenBao with a
certificate (platform#220). People sign in with the staff Keycloak; machines
sign in this way. The installed machine is Arc's Gateway, prod-arc-haven.
Source also defines a separate Aegis machine (`prod-arc-maint-01`, policy
`aegis-machine`); its Agent inventory, private route and installation remain
follow-up work. It must never reuse Haven's certificate, token or Arc environment
templates. See [the enrollment boundary](../../../docs/gateway-operator-route.md#aegis-machine-enrollment-prerequisite-848).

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
| Check | The token file appears, and its token holds the machine's policy, never root |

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
  `token_file = /run/openbao-agent/token`.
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
