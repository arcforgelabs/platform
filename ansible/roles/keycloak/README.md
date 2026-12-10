# keycloak

The inside of `prod-keycloak`: the Arc Forge sign-in.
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
| `keycloak.yml` | `/opt/keycloak/compose.yaml`: Keycloak 26.8.1 and PostgreSQL 18.4, both by digest, on Ubuntu 26.04. PostgreSQL is on an internal network with no route out. Keycloak listens on 127.0.0.1 only, with `KC_HOSTNAME=https://accounts.arcforge.au`, `KC_HOSTNAME_ADMIN` on the tailnet name and `KC_PROXY_HEADERS=xforwarded`. `keycloak.service` runs `docker compose up -d --wait`. Monitoring settings: health and metrics on 9000 (loopback), `user-event-metrics` by realm and client, `http-metrics-slos=250`, success events at info, logs to the journal (tag `keycloak`). The Arc Forge theme JAR (sign-in pages and sign-in emails) is checked against `keycloak_theme_sha256` and baked, with the build options (`keycloak_build_env`), into an optimized image `arcforge-keycloak:<base digest>-theme-<version>` that the role builds on the box (`build/Containerfile`, `kc.sh build`) while the old container still serves. The container starts with `start --optimized`, so it does not rebuild at start. It comes from the private platform release `accounts-theme-v<version>` (`keycloak_theme_version`, now 0.5.3): `platform-keycloak playbook` fetches it on the gateway with a `contents=read` App token (`scripts/keycloak/fetch-theme.py`) and the role copies it. `tofu/keycloak` sets `login_theme` and `email_theme` to `"arcforge"`; the account console keeps Keycloak's own. |
| `tailnet.yml` | `tailscale serve --bg --https=443 http://127.0.0.1:8080`: the admin console and admin API on the tailnet only. |
| `cloudflared.yml` | `/etc/cloudflared/token` (root only), `cloudflared.service` with `tunnel run --token-file`. |
| `backups.yml` | `keycloak-backup.timer`, nightly: `pg_dump --format=custom`, encrypted with age to the gateway's SOPS recipient, uploaded to `arcforge-keycloak-backups` (made by `tofu/bootstrap`) with `curl --aws-sigv4` (the key pair goes in on stdin), last 7 kept on the box. After a good upload it writes `keycloak_backup_last_success_timestamp_seconds` to `/var/lib/arcforge/metrics/keycloak_backup.prom` for the 26-hour alert. The Alloy scrape and the alert rules belong to the Wazuh thread. |
| `checks.yml` | `/health/ready` on 127.0.0.1:9000; no listener outside loopback and the tailnet except sshd on 2222; from the gateway, the master realm and `/admin/` are a 404 on accounts.arcforge.au. |

## Tunnel connector drill

The second connector protects against a connector process stopping. Both
connectors use the same Keycloak host and the existing tunnel token. The
second connector runs in its own container and reaches the loopback origin.

1. Run `keycloak-connector-install SHA` through the gateway and verify two
   distinct healthy connectors in Cloudflare. The original unit stays running.
2. Run `keycloak-connector-failover SHA` with both connectors healthy. It
   checks the public discovery address throughout the drill and checks it
   again with each connector running alone. It restores the paused unit in
   the job and arms a host timer to start the unit if the job is interrupted.
3. Confirm that Cloudflare shows both connectors healthy again. Check Grafana
   for sign-in errors during the drill. Use the approved test account to check
   sign-in and its return to the console before booking a token rotation.

These commands use the existing host token file and do not change DNS or
Keycloak settings. A future token rotation must update the connectors one
at a time. Recreate the container after the token file is replaced so its bind
mount reads the new file.

## Restarts

A change to the theme, the Keycloak image, the compose file or an env file
swaps only the Keycloak container (`docker compose up -d --wait`, a task that
runs every time and does nothing when nothing changed); PostgreSQL keeps
running, and sign-in sessions stay in the database. `--wait` waits for the
Keycloak healthcheck (HTTP 200 from `/health/ready`). The image is built
only on the box (`pull_policy: never`): if it is lost, for example after a
manual `docker image prune -a`, run the playbook again to build it. New sign-ins stop
only for the swap: about 9 seconds in a local proof (25 November 2026), down
from about 29 seconds with the old in-place rebuild and a full
`compose down`; production measured 57 and 68 seconds the old way. Built
images of earlier pins are removed after the swap. Realm settings change
through `tofu/keycloak` with no restart at all.

## Restore drill

A backup counts only once a restore has proved it. Before the first customer
account: on the gateway, download the newest dump from R2, `age -d` it with
the gateway key, start a scratch PostgreSQL 18.4, `pg_restore` into it, and
check that the realm `arcforge` and its clients are there. Record it on the
Deploy record.

## Patching

Community Keycloak fixes often come after Red Hat discloses the flaw
(15 of 40 fixes in 2026 came 2 to 70 days late). Watch the
Keycloak security advisories, and bump the digest in `defaults/main.yml` by
pull request within 72 hours of a fixed release.
