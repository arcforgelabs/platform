# openclaw-gateway

The inside of one customer OpenClaw Gateway host (platform#117): stock
OpenClaw from upstream, set to the golden standard, behind Cloudflare Access.
It copies the hand-built reference, prod-golden (18 October 2026, New
Customer Gateway page, phases 2 to 6). `tofu/customers` builds the host
first.

Run it on prod-forge-gateway from a copy of a merged commit. It reaches each
host over the tailnet as `arcforge`, port 2222 (tailnet grant `tag:gateway`
to `tag:customer` tcp:2222):

```bash
sudo -n platform-customer-gateway check <client id> <merged commit>
sudo -n platform-customer-gateway apply <client id> <merged commit>
```

This is the existing root owner, not a new wrapper (platform#744, #623).
It joins the stack's sensitive `host_secrets` with the host-only
`/etc/arcforge/secrets/customers/<client id>-backup.env` into a root-only
`<client id>.json` in its private per-customer work folder. The file is mode
0600 and removed on success and failure. Never assemble it by hand or invoke
Ansible from an operator checkout. The playbook uses the existing
`/root/.ssh/customers-deploy` key (#620). Restore proof is owned by #747:
`platform-customer-gateway restore-test <client id> <merged commit>` after
that interface lands; do not substitute an apply or a manual restore.

| Tasks | What |
|---|---|
| `base.yml` | `arcforge` admin (key only, passwordless sudo), `openclaw` service user (docker group, linger), Docker from Ubuntu, 2 GB swap, unattended upgrades, sshd on 2222 only with root login off (`ssh.socket` drop-in, daemon-reload and socket restart) |
| `openclaw.yml` | Node 24 from NodeSource as root (key checked by fingerprint), then as `openclaw`: `install.sh --no-onboard --version 2026.10.9 --verify`, `openclaw onboard --non-interactive --accept-risk --auth-choice skip --install-daemon --agent-name <agent>`, and the upstream sandbox image `openclaw-sandbox:bookworm-slim` from its inline Dockerfile (`files/sandbox.Dockerfile`) |
| `secrets.yml` | `~/.openclaw/secrets.json`, mode 600: the Gateway password and backup passphrase (made once on the host), the R2 key pair (from the gateway's store). Values go in on stdin with `no_log`, never in argv |
| `golden.yml` | The golden settings (`templates/golden.json.j2`) merged into the config in one write with the Gateway stopped, then `config validate` and mode 600. Every chat runs its shell in its own Docker sandbox with the agent folder writable and no network; the Gateway-side tools that sandboxed chats may call are in `tools.sandbox.tools.alsoAllow` (platform#569). Memory search is added once a person has put the OpenAI key in the secrets file |
| `backups.yml` | `storage init offsite`, `storage test offsite`, then once `backup enable --to offsite --every 6h --keep-daily 7 --keep-weekly 4 --keep-monthly 12` |
| `cloudflared.yml` | `/etc/cloudflared/token` (root only), `cloudflared.service` with `tunnel run --token-file` |
| `checks.yml` | `gateway status --deep --require-rpc`; `security audit --json` with no critical finding and at most three warnings; `sandbox explain` for the main chat, a new chat and a scheduled job's run (platform#569); no listener outside loopback except sshd and tailscaled. With `openclaw_gateway_sandbox_test` (`platform-customer-gateway sandbox-test`): a Gateway restart so it applies the saved model sign-in, then a real chat turn through the signed-in model: a shell probe that must see no secrets file and no network. With `--tags restore-check`: `backup create --verify`, then `backup restore --from offsite --namespace <host> latest --target <spare folder>` |

The playbook also checks from the gateway that the address answers 302 to
the Access login.

## Inputs

- `customers/<client id>.yaml` (the playbook loads every file, or one with
  `-e customer=<client id>`).
- `openclaw_gateway_controller_secrets`: a JSON file on the gateway, root
  only, with `tunnel_token`, `r2_access_key_id`, `r2_secret_access_key`.
  `sudo -n platform-customer-gateway check|apply|sandbox-test|model-login <client id> <commit>`
  (gateway-runner role) writes it for one run and deletes it after: the
  tunnel token from the customers stack's sensitive `host_secrets` output,
  the R2 key pair from `/etc/arcforge/secrets/customers/<client id>-backup.env`
  (tofu/customers README, Backup key). Run the playbook that way; the
  operator account has no root shell and no key to a customer host.

## Check mode

`check` passes `--check --diff`, but is not an offline or automatically
read-only operation: the role gathers host facts and runs selected commands
with `check_mode: false`, including validation and the front-door request.
It reads live secrets and needs the same Deploy/queue authority and host-access
approval as other live jobs. Secret-bearing config reads, writes, validation
and provider-token tasks suppress logs; config values never appear in a diff.
The nightly job itself is open in platform#117 (#21).

## Not proven yet

This role has passed `ansible-lint` (production profile) and a syntax check.
`tests/test-golden-config.sh` checks the golden config with `openclaw config
validate` on the pinned release. The role has not run on a host. Upstream
names the first live run must confirm: `openclaw gateway stop` and `start`,
the config file being plain JSON, and the `security audit --json` finding
shape.

## Stays manual

The model OAuth sign-in: a person approves OpenAI's one-time code that
`sudo -n platform-customer-gateway model-login <client id> <commit>` shows
(stock `openclaw models auth login --provider openai --method device-code`).
The customer's OpenAI embeddings key, copying the
backup passphrase to Bitwarden, and each person's first sign-in and role
(`users.setRole`).
