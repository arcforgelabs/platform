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
cd ansible
ansible-playbook playbooks/openclaw-gateway.yml --check --diff
ansible-playbook playbooks/openclaw-gateway.yml --diff
ansible-playbook playbooks/openclaw-gateway.yml -e customer=acme --tags restore-check
```

| Tasks | What |
|---|---|
| `base.yml` | `arcforge` admin (key only, passwordless sudo), `openclaw` service user (docker group, linger), Docker from Ubuntu, 2 GB swap, unattended upgrades, sshd on 2222 only with root login off (`ssh.socket` drop-in, daemon-reload and socket restart) |
| `openclaw.yml` | Node 24 from NodeSource as root (key checked by fingerprint), then as `openclaw`: `install.sh --no-onboard --version 2026.10.9 --verify`, `openclaw onboard --non-interactive --accept-risk --auth-choice skip --install-daemon --agent-name <agent>`, and the upstream sandbox image `openclaw-sandbox:bookworm-slim` from its inline Dockerfile (`files/sandbox.Dockerfile`) |
| `desktop.yml` | Packaged managed XFCE/Plank/Chrome Stable/private-audio prerequisites and once-only per-user defaults; safe `--tags desktop` maintenance path. See [desktop baseline](DESKTOP.md), including unproven clean-VM/visual/update/rollback gates (#496). |
| `secrets.yml` | `~/.openclaw/secrets.json`, mode 600: the Gateway password and backup passphrase (made once on the host), the R2 key pair (from the gateway's store). Values go in on stdin with `no_log`, never in argv |
| `golden.yml` | The golden settings (`templates/golden.json.j2`) merged into the config in one write with the Gateway stopped, then `config validate` and mode 600. Memory search is added once a person has put the OpenAI key in the secrets file |
| `backups.yml` | `storage init offsite`, `storage test offsite`, then once `backup enable --to offsite --every 6h --keep-daily 7 --keep-weekly 4 --keep-monthly 12` |
| `cloudflared.yml` | `/etc/cloudflared/token` (root only), `cloudflared.service` with `tunnel run --token-file` |
| `checks.yml` | `gateway status --deep`; `security audit --json` with no critical finding and at most three warnings; no listener outside loopback except sshd and tailscaled. With `--tags restore-check`: `backup create --verify`, then `backup restore --from offsite --namespace <host> latest --target <spare folder>` |

The playbook also checks from the gateway that the address answers 302 to
the Access login.

## Inputs

- `customers/<name>.yaml` (the playbook loads every file, or one with
  `-e customer=<name>`).
- `/etc/arcforge/secrets/customers/<name>.json` on the gateway, root only:
  `tunnel_token`, `r2_access_key_id`, `r2_secret_access_key`. **Not made yet.**
  It comes from the customers stack's sensitive `host_secrets` output; the
  runner step that writes it is open in platform#117.

## Check mode

Every command that changes the host is skipped in check mode; the config
write shows its diff. A clean nightly `--check` means the host matches the
code. The nightly job itself is open in platform#117 (#21).

Desktop changes and their exact ownership/trigger limitations are documented in [DESKTOP.md](DESKTOP.md). No automatic customer Ansible dispatcher or Google unattended-upgrade policy is implied.

## Not proven yet

Before the desktop addition this role had passed `ansible-lint` (production
profile) and a syntax check only. The new desktop source has local Python,
YAML/Jinja and isolated configuration/startup proof, not a full Ansible apply.
Ansible/ansible-lint are unavailable on the development host; the hosted syntax
check has been added but not run here. The role has not run on a host. Upstream names it relies on and the first
live run must confirm: `openclaw gateway stop` and `start`, the
`dreaming.timezone` key, the config file being plain JSON, and the
`security audit --json` finding shape.

## Stays manual

The model OAuth sign-in (`openclaw models auth login --provider openai
--method device-code`), the customer's OpenAI embeddings key, copying the
backup passphrase to Bitwarden, and each person's first sign-in and role
(`users.setRole`).
