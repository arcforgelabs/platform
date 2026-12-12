# keycloak

The role runs Customer Keycloak on `prod-keycloak` and `prod-keycloak-2`.
Both nodes use the Sydney PlanetScale writer. `tofu/keycloak-host` builds
the nodes and `tofu/keycloak` configures the realm. See the
[current and historical architecture](../../../docs/architecture/maps/customer-keycloak.html).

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
| `secrets.yml` | Reads the gateway's root-only `keycloak_controller_secrets` file with `no_log`. The gateway gets the dedicated PlanetScale login from OpenBao for the deployment. The role writes root-only environment files for Keycloak and R2. The original local mode generated its own PostgreSQL password on the host. |
| `keycloak.yml` | `/opt/keycloak/compose.yaml` runs Keycloak 26.8.1 by digest on Ubuntu 26.04. The two live hosts connect to PlanetScale PostgreSQL 18.7 over TLS with certificate and hostname verification. The original design ran PostgreSQL 18.4 on a private Docker network. Keycloak listens on 127.0.0.1 with `KC_HOSTNAME=https://accounts.arcforge.au`, `KC_HOSTNAME_ADMIN` on the tailnet name and `KC_PROXY_HEADERS=xforwarded`. `keycloak.service` runs `docker compose up -d --wait`. Monitoring settings: health and metrics on 9000 (loopback), `user-event-metrics` by realm and client, `http-metrics-slos=250`, success events at info, logs to the journal (tag `keycloak`). The Arc Forge theme JAR (sign-in pages and sign-in emails) is checked against `keycloak_theme_sha256` and baked, with the build options (`keycloak_build_env`), into an optimized image `arcforge-keycloak:<base digest>-theme-<version>` that the role builds on the box (`build/Containerfile`, `kc.sh build`) while the old container still serves. The container starts with `start --optimized`, so it does not rebuild at start. It comes from the private platform release `accounts-theme-v<version>` (`keycloak_theme_version`, now 0.5.3): `platform-keycloak playbook` fetches it on the gateway with a `contents=read` App token (`scripts/keycloak/fetch-theme.py`) and the role copies it. `tofu/keycloak` sets `login_theme` and `email_theme` to `"arcforge"`; the account console keeps Keycloak's own. |
| `tailnet.yml` | `tailscale serve --bg --https=443 http://127.0.0.1:8080`: the admin console and admin API on the tailnet only. |
| `cloudflared.yml` | `/etc/cloudflared/token` (root only), `cloudflared.service` with `tunnel run --token-file`. |
| `backups.yml` | `keycloak-backup.timer`, nightly: `pg_dump --format=custom`, encrypted with age to the gateway's SOPS recipient, uploaded to `arcforge-keycloak-backups` (made by `tofu/bootstrap`) with `curl --aws-sigv4` (the key pair goes in on stdin), last 7 kept on the box. After a good upload it writes `keycloak_backup_last_success_timestamp_seconds` to `/var/lib/arcforge/metrics/keycloak_backup.prom` for the 26-hour alert. The Alloy scrape and the alert rules belong to the Wazuh thread. |
| `checks.yml` | `/health/ready` on 127.0.0.1:9000; no listener outside loopback and the tailnet except sshd on 2222; from the gateway, the master realm and `/admin/` are a 404 on accounts.arcforge.au. |

## Sydney PlanetScale cutover

Run the owner-approved Customer Keycloak gateway jobs at the exact merged
commit after CI passes and the gateway role is installed. Use the reviewed
Tailscale apply to grant the two Keycloak nodes TCP 7800 and 57800 for
encrypted cluster traffic.

Open a fresh native gateway SSH session from an enrolled workstation for
each PostgreSQL job. The launcher shows the operation and full commit
before the YubiKey touch. The gateway checks that same command against
the live SSH and sudo process and the tagged workstation. The local
recovery job can run with OpenBao unavailable.

1. Create a dedicated PlanetScale login on the Sydney PostgreSQL 18 branch.
   Enter its direct TLS connection fields at the attended
   `platform-keycloak postgres-intake SHA` prompt. Use a separate temporary
   admin login at the `postgres-grant SHA` prompt to grant only CREATE on
   the public schema. Revoke that temporary login once the grant succeeds.
   The dedicated login owns the objects it restores and can run Keycloak
   schema updates.
2. Run `postgres-prepare SHA`. It builds the idle peer and checks that both
   hosts can reach the empty database with certificate verification.
3. Keep an existing Customer Keycloak test session open. Run
   `postgres-cutover SHA`. Sign-in pauses while the job takes the last
   encrypted local backup, restores its frozen data, and compares table
   fingerprints and sequences. The job stops local PostgreSQL, starts both
   Keycloak nodes and verifies the cluster before resuming the Cloudflare
   tunnel on both hosts. It then checks the public issuer and uploads an
   encrypted backup from the new writer to R2.
4. Run `postgres-verify SHA`. The job stops each Keycloak service in turn
   and waits for its connector to withdraw automatically. Check a fresh
   sign-in and the existing session through the public hostname during
   both checks.

If `postgres-cutover` fails, it attempts local recovery. That recovery
requires the original hold and only runs before the managed-writer marker.
Use `postgres-recover SHA` if this recovery was interrupted. Reconcile
any objects already restored to PlanetScale before a second attempt.
After the managed-writer marker, run the same cutover job again to recover
against PlanetScale and preserve later database writes.

After a successful cutover, `platform-keycloak playbook` rolls the two
managed nodes one at a time. On 11 December 2026 the attended
`platform-keycloak postgres-retire SHA` job checked both live Keycloak
origins, both Cloudflare connectors, and the public issuer. It then
removed the original stopped PostgreSQL container and its Docker volume
on `prod-keycloak`. The retirement receipt confirms both were gone and
records 97.7 MiB allocated to the former volume. The public issuer returned
HTTP 200 after cleanup.

Before removal, the team restored PlanetScale backup `tipia01ml4dt` to a
temporary Sydney branch and used a read-only login to verify the expected
realm, user, and client tables. The temporary login and branch were
deleted. The owner waived the pre-cutover recovery point after the gateway
could not decrypt its R2 archive. See [#1877](https://github.com/arcforgelabs/platform/issues/1877)
and [the retirement playbook](https://github.com/arcforgelabs/platform/blob/a71e971011ee43532ff6e3dddd91fb356901f288/ansible/playbooks/keycloak-postgres-retire.yml).

The managed-writer fence remains in force. The cutover and failover checks
recognize the retirement receipt.

## Historical single-host connector drill

Before the PlanetScale cutover, a second connector protected against a
connector process stopping. The live two-host deployment uses the
`postgres-verify` procedure above. The gateway fences the old connector jobs
once the PlanetScale writer is live.

The original drill used two connectors on one host. Both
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

For a change to the theme, image, compose file or environment, the gateway
rolls one Keycloak host at a time. It waits for `/health/ready` before the
host's connector returns. Requests continue through the other host, and
persistent sessions stay in PlanetScale. The image is built on the host
and the role can rebuild it if it was pruned. Realm settings go through
`tofu/keycloak` without a service restart.

## Restore drill

Download the intended encrypted R2 archive on the gateway. Decrypt it
with the gateway age key and restore it into an isolated PostgreSQL 18
database with `pg_restore`. Check the `arcforge` realm and its clients.
Record which archive passed on the Deploy record. With production on
PlanetScale, use a separate database for the drill to keep the live
writer available.

## Patching

Community Keycloak fixes often come after Red Hat discloses the flaw
(15 of 40 fixes in 2026 came 2 to 70 days late). Watch the
Keycloak security advisories, and bump the digest in `defaults/main.yml` by
pull request within 72 hours of a fixed release.
