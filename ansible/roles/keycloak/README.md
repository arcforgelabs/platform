# keycloak

The inside of `prod-keycloak` (platform#170): the Arc Forge sign-in.
`tofu/keycloak-host` builds the box first; `tofu/keycloak` configures the
realm after this role has run.

Run it on prod-forge-gateway from a copy of a merged commit. It reaches the
box over the tailnet as `arcforge`, port 2222 (grant `tag:gateway` to
`tag:keycloak` tcp:2222):

```bash
cd ansible
ansible-playbook playbooks/keycloak.yml --check --diff
ansible-playbook playbooks/keycloak.yml --diff
```

| Tasks | What |
|---|---|
| `base.yml` | Docker and Compose from Ubuntu, age, unattended upgrades, 2 GB swap. |
| `secrets.yml` | Reads the gateway's root-only key file (`keycloak_controller_secrets`; `platform-keycloak playbook` makes it from OpenBao for the run only) with `no_log`. Makes the database password on the box, once; it never leaves the box. Writes `keycloak.env`, `postgres.env` and `r2.env` in `/etc/arcforge/secrets/keycloak/`, root 0600. |
| `keycloak.yml` | `/opt/keycloak/compose.yaml`: Keycloak 26.8.1 and PostgreSQL 18.4, both by digest, on Ubuntu 26.04. PostgreSQL is on an internal network with no route out. Keycloak listens on 127.0.0.1 only, with `KC_HOSTNAME=https://accounts.arcforge.au`, `KC_HOSTNAME_ADMIN` on the tailnet name and `KC_PROXY_HEADERS=xforwarded`. `keycloak.service` runs `docker compose up -d --wait`. Monitoring settings from platform#185: health and metrics on 9000 (loopback), `user-event-metrics` by realm and client, `http-metrics-slos=250`, success events at info, logs to the journal (tag `keycloak`). The Arc Forge theme JAR (sign-in pages and sign-in emails) is checked against `keycloak_theme_sha256` and mounted read-only in `/opt/keycloak/providers`; Keycloak rebuilds at start. With `keycloak_theme_version` set it comes from the private platform release `accounts-theme-v<version>`: `platform-keycloak playbook` fetches it on the gateway with a `contents=read` App token (`scripts/keycloak/fetch-theme.py`) and the role copies it. Until then the box downloads v0.3.0 from the public console release (`keycloak_theme_release`). `tofu/keycloak` sets `login_theme` and `email_theme` to `"arcforge"`; the account console keeps Keycloak's own. |
| `tailnet.yml` | `tailscale serve --bg --https=443 http://127.0.0.1:8080`: the admin console and admin API on the tailnet only. |
| `cloudflared.yml` | `/etc/cloudflared/token` (root only), `cloudflared.service` with `tunnel run --token-file`. |
| `backups.yml` | `keycloak-backup.timer`, nightly: `pg_dump --format=custom`, encrypted with age to the gateway's SOPS recipient, uploaded to `arcforge-keycloak-backups` (made by `tofu/bootstrap`) with `curl --aws-sigv4` (the key pair goes in on stdin), last 7 kept on the box. After a good upload it writes `keycloak_backup_last_success_timestamp_seconds` to `/var/lib/arcforge/metrics/keycloak_backup.prom` for the 26-hour alert. The Alloy scrape and the alert rules belong to the Wazuh thread. |
| `checks.yml` | `/health/ready` on 127.0.0.1:9000; no listener outside loopback and the tailnet except sshd on 2222; from the gateway, the master realm and `/admin/` are a 404 on accounts.arcforge.au. |

## Restore drill

A backup counts only once a restore has proved it. Before the first customer
account: on the gateway, download the newest dump from R2, `age -d` it with
the gateway key, start a scratch PostgreSQL 18.4, `pg_restore` into it, and
check that the realm `arcforge` and its clients are there. Record it on the
Deploy record.

## Patching

Community Keycloak fixes often come after Red Hat discloses the flaw
(platform#175: 15 of 40 fixes in 2026 came 2 to 70 days late). Watch the
Keycloak security advisories, and bump the digest in `defaults/main.yml` by
pull request within 72 hours of a fixed release.
