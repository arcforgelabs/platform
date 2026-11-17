# Handover: Wazuh and Grafana Cloud monitoring for Arc Forge

For: the next agent or engineer who builds this. Owner and approver: Samuel (GitHub `IAMSamuelRodda`).
Written: 26 Oct 2026. Updated for handover: 29 Oct 2026.
Plan file: `arcforgelabs/security` → `plans/wazuh-grafana-monitoring.md` (this file). Pull request: arcforgelabs/security#16.
Diagram page: https://claude.ai/artifact/HnrmA8fFSP6mzYs7ccNSKX (Samuel can share it; it is private by default).
Sister plans (build them to agree):
- OpenBao on `bao-1`: `plans/openbao-deployment.md` and `plans/openbao-handover.md` (merged in #15).
- Staff Keycloak and Linode SAML sign-in: arcforgelabs/security#14 (`runbooks/linode-sso-keycloak.md`).

## Where to pick up

Status on 29 Oct 2026: **plan only. Nothing is built. No live system was changed.**

| Item | State |
|---|---|
| This plan | Written. Waits for Samuel's step 1 GATE (six decisions, see the end of this file). |
| OpenBao key paths | Agreed with the OpenBao plan (merged in #15). Both plans list the same paths. |
| Keycloak clients | Planned: `wazuh` (OpenID Connect) and Grafana Cloud (SAML) in realm `staff`. Not built. |
| `wazuh-1` host | Not built. |
| Agents, Alloy, poller, rules | Not built. |
| Open question | Is "the forge server" the same box as `prod-forge-gateway`? Assumed yes. Ask Samuel. |

Next actions, in order:
1. Ask Samuel for the step 1 GATE: "go with the recommendations", or his changes to the six decisions.
2. Ask Samuel the forge-server question.
3. Re-read the Grafana Cloud stack before you build. The facts under "What already exists in Grafana Cloud" are from 26 Oct 2026 and can be out of date.
4. Check the state of #14 and of the OpenBao decisions in `plans/openbao-handover.md`. Follow the day order in "Order with OpenBao and Keycloak". Monitoring day 1 does not need OpenBao or Keycloak.
5. Start step 2.

Do not reopen these (already settled with the sister plans): Wazuh starts without OpenBao and Keycloak; `bao-1` uses hand-placed monitoring keys; active response and remote commands are off on every agent; Grafana Cloud is the one security pager.

## Your job

Build a self-hosted Wazuh manager, put a Wazuh agent and Grafana Alloy on every Arc Forge server, collect cloud audit logs, and make Grafana Cloud the one place that sends security alerts. Follow the steps in order. Stop at every **GATE** and ask Samuel. Do not change a live system that is not named here.

## Hard rules

1. Never print, log, commit or paste a secret value. Pass values through stdin or `0600` files. Record only fingerprints (first 16 hex of SHA-256), last 4 characters and length.
2. Infra is code: OpenTofu only. Pin Wazuh, Alloy and provider versions.
3. Wazuh must start without OpenBao and without Keycloak. It holds the evidence, so it must work when they are down. Keep the Wazuh manager, indexer and dashboard boot secrets in local runtime files on `wazuh-1`, the same as Keycloak.
4. Grafana Cloud is the one alert path to Samuel. Wazuh is for detection and investigation. Do not build a second pager.
5. Every Wazuh agent: active response off, remote commands off (`wazuh_command.remote_commands=0`, `logcollector.remote_commands=0`). A compromised manager must not run commands on any host.
6. One credential per host and per job. Write-only or read-only where possible.
7. Everything listens on Tailscale only. No public port on `wazuh-1`.
8. Monitoring comes first: `bao-1` and the Keycloak host get Alloy and a Wazuh agent at first boot, so their init and first-admin steps are recorded.
9. Customer hosts (`prod-arc-haven`, `prod-embark`, `prod-horizon`) are a separate wave with a separate approval.

## Context you need

- 24 Oct 2026: a Cloudflare account token leaked from a plaintext "secret card" on a shared box. See `incidents/2026-10-24-pwned-by-ark-cf-token.md`.
- 25 Oct 2026: Samuel deleted almost all Cloudflare tokens on purpose. Only `arc-forge-master` and the arcforge.au Tunnel token remain. The Global API Key was still active on 25 Oct.
- 26 Oct 2026: Samuel chose a separate staff Keycloak (Tailscale only, realm `staff`) and OpenBao on `bao-1`. Keycloak, OpenBao, Wazuh and Grafana Cloud monitoring come online at about the same time.
- Linode Cloud Manager access gives root on every Linode (Weblish, root password reset, rescue mode). Lish settings cannot close these paths. So Linode account events are top alerts.

### What already exists in Grafana Cloud (read on 26 Oct 2026, stack `arcforgelabs`)

- Data sources: `grafanacloud-prom` (default), `grafanacloud-logs` (Loki), traces, profiles. **Loki has no log streams.** No server logs reach Grafana Cloud today.
- `prod-monitoring` runs a local Prometheus, Alertmanager and an `alert-receiver` webhook (to ClickUp). It federates to Grafana Cloud. Doc: `servers/prod-monitoring/README.md` in the infrastructure repo.
- Scraped or probed now: `prod-forge-gateway` (node and cAdvisor), `prod-monitoring`, workstation `x-forge`, blackbox probes of `gateway.arcforge.au`, `arcforge.au` and three Control UIs, ping of customer hosts `prod-arc-haven`, `prod-embark`, `prod-horizon`.
- Not monitored at all: `prod-forge-work` (Vultr, Sydney).
- Grafana-managed rules in folder `arcforge-monitoring`, group `backup`: `ProdMonitoringAbsent`, `LocalWatchdogMissing`, `AlertReceiverDeliveryFailing`, `LocalCriticalUnhandled`. Keep them.
- On 26 Oct 2026 at 04:45 UTC, `ForgeGatewayDown` and `ForgeGatewayHealthzFailed` (critical) had fired for about 6 hours. This is not part of this job. It is tracked in arcforgelabs/security#23. Do not fix it here.

## Target

```text
            Linode API   Cloudflare API   Tailscale API
                 \            |             /
                  cloud-audit poller (wazuh-1, every 2 min)
                              │ JSON lines
                              ▼
 hosts ──Wazuh agent (1514/tcp, tailnet)──►  wazuh-1  (manager + indexer + dashboard)
   │                                           │ alerts.json
   │                                           ▼
   └──Grafana Alloy (HTTPS out)──────────►  Grafana Cloud  (Prometheus, Loki, alert rules)
         host metrics + journald +                 │
         app audit logs                            ▼
                                     Samuel: phone push + email (critical)
                                             ClickUp + email (high)
 wazuh-1 archives ──age──► B2 bucket arcforge-wazuh-archive (Object Lock, 365 days)
```

## Host list

| Host | Where | Wazuh agent | Alloy | Notes |
|---|---|---|---|---|
| `prod-forge-gateway` ("gateway", also called the forge server) | Linode, Sydney | wave 1 | wave 1 (node metrics already scraped) | Docker host. Add Docker listener. |
| `prod-forge-work` | Vultr, Sydney | wave 1 | wave 1 | Not monitored today. |
| `prod-monitoring` | ? (see infrastructure repo) | wave 1 | wave 1 | Keep its Prometheus and Alertmanager. |
| `wazuh-1` (new) | Vultr, Sydney (default) | itself | wave 1 | Manager. Watches itself too. |
| `bao-1` (new) | Linode | at first boot | at first boot | Keys are hand-placed files, not from OpenBao. |
| Keycloak host (new) | outside the Linode account | at first boot | at first boot | Keycloak login and admin events. |
| `prod-arc-haven`, `prod-embark`, `prod-horizon` | customer | wave 4, separate GATE | wave 4 | Customer data. Ask first. |
| `x-forge` workstation | home | optional | already scraped | Not a server. Samuel decides. |

If "the forge server" is a different box from `prod-forge-gateway`, ask Samuel and add it to wave 1.

## Steps

### 1. GATE: Samuel approves the plan

Ask Samuel to confirm the decisions at the end of this file. Defaults if he says "go with the recommendations": dedicated `wazuh-1` on Vultr Sydney, Grafana Cloud as the one pager, phone push plus email for critical, customer hosts later, B2 Object Lock archive for 365 days.

### 2. Host `wazuh-1` (OpenTofu stack `infra/wazuh`)

- Vultr, Sydney, 4 vCPU, 8 GB RAM, 100 GB disk (Wazuh all-in-one guide: 4 vCPU, 8 GB, 50 GB for up to 25 agents for 90 days; double the disk for archives). Debian 12 or Ubuntu 24.04 (a Wazuh-supported release). Provider backups on.
- Cloud firewall: inbound drop all. Outbound allow.
- cloud-init: unattended security upgrades, Tailscale join (one-use auth key from Samuel, tag `tag:wazuh`), install Wazuh all-in-one (pinned 4.x stable), Alloy (pinned).
- Tailscale ACL:
  - `tag:server` → `tag:wazuh` port 1514/tcp (agent events). Port 1515 stays closed (no password enrolment; see step 4).
  - Samuel's devices → `tag:wazuh` port 443 (dashboard) and 22 or 2222 (SSH).
  - Nothing else. Port 55000 (Wazuh API) listens on localhost only.
- TLS for the dashboard: `tailscale cert wazuh-1.<tailnet>.ts.net`, renewal timer.
- Change every default Wazuh internal password (`wazuh-passwords-tool`). Store the internal `admin` and `wazuh-wui` passwords in Bitwarden plus paper only (break-glass). Not in OpenBao.
- Manager config:
  - `<auth><disabled>yes</disabled></auth>` (no password enrolment).
  - `logall_json` on, so `archives.json` keeps every event.
  - Vulnerability detection on. Security Configuration Assessment (SCA) on with the CIS policy for each operating system.
  - Indexer retention: 90 days (index state policy).

**Check:** dashboard loads from Samuel's device on Tailscale. Ports 443, 1514, 1515, 9200 and 55000 are closed from the public internet. Every default password is changed.

### 3. Evidence archive

- B2 bucket `arcforge-wazuh-archive`, Object Lock compliance mode, 365 days. B2 key for that bucket only, `writeFiles` and `listFiles`, no `deleteFiles`.
- Daily timer: compress yesterday's `archives.json` and `alerts.json`, `age`-encrypt to Samuel's two age recipients (same as the OpenBao snapshots), upload.
- Key location: `kv/hosts/wazuh-1/b2-archive` once OpenBao is live. Before that, a root `0600` runtime file that Samuel places by stdin.

**Check:** one archive lands in B2. A delete attempt with the key fails. Samuel decrypts one archive.

### 4. Agents (one per host)

- Pre-register each host on the manager: `manage_agents -a <tailnet-ip> <host>`, then export its key. One key per host.
- Deliver the key:
  - Normal hosts: OpenBao path `kv/hosts/<host>/wazuh-agent-key`, AppRole `<host>-wazuh`, OpenBao Agent renders `/var/ossec/etc/client.keys` (root:wazuh `0640`). Before OpenBao is live: Samuel places the file by stdin, and you move it into OpenBao later.
  - `bao-1`: always a hand-placed file. It must not read its own monitoring keys from OpenBao.
- Agent `ossec.conf`: manager address `wazuh-1.<tailnet>.ts.net`, port 1514/tcp, `<active-response><disabled>yes</disabled></active-response>`.
- `local_internal_options.conf`: `wazuh_command.remote_commands=0`, `logcollector.remote_commands=0`, `sca.remote_commands=0`.
- File integrity monitoring (realtime, report changes off for secret paths):
  - `/etc/ssh`, `/root/.ssh`, `/home/*/.ssh`, `/etc/sudoers`, `/etc/sudoers.d`, `/etc/passwd`, `/etc/shadow`, `/etc/group`
  - `/etc/systemd/system`, `/etc/cron*`, `/etc/tailscale`, `/var/lib/tailscale/tailscaled.state` (who-data off)
  - `/etc/arcforge/secrets` (attributes only, `report_changes=no`, so no secret value reaches Wazuh)
  - `bao-1`: `/etc/openbao` (not the Raft data). Keycloak host: its config directory and its runtime secret file (attributes only).
- Log collection: journald (`sshd`, `sudo`, `systemd`, `tailscaled`), `/var/log/auth.log`, Docker events on Docker hosts, `/var/log/openbao/audit.log` on `bao-1`, Keycloak event log on the Keycloak host.

**Check:** each agent is "active" in the dashboard. A test `sudo -k; sudo true` on each host shows as an event. A touch on `/etc/ssh/sshd_config` raises a file integrity alert. On `bao-1`, a manager-pushed command test does nothing.

### 5. Grafana Alloy on every host

- One Grafana Cloud access policy token per host. Scopes: `metrics:write`, `logs:write` only. Name `alloy-<host>`.
- Location: `kv/hosts/<host>/grafana-push` via OpenBao Agent to `/etc/alloy/grafana.env` (root `0600`). `bao-1`: hand-placed file. Before OpenBao is live: hand-placed on every host, then move.
- Alloy config (in the infra repo, one module):
  - `prometheus.exporter.unix` (host metrics), labels `host`, `provider`, `role`.
  - `loki.source.journal` for `sshd`, `sudo`, `tailscaled`, `docker`.
  - `bao-1`: `loki.source.file` on `/var/log/openbao/audit.log` (the OpenBao handover asks for this).
  - Keycloak host: Keycloak event log.
  - `wazuh-1`: `loki.source.file` on `/var/ossec/logs/alerts/alerts.json`, label `source="wazuh"`. Keep fields `rule.id`, `rule.level`, `agent.name` as structured metadata, not labels.
- Do not change the existing `prod-monitoring` federation. Metrics from Alloy carry label `collector="alloy"` so they do not clash.

**Check:** Loki shows streams for every host. `up{collector="alloy"}` is 1 for every host.

### 6. Cloud audit poller (on `wazuh-1`)

A small, pinned script (Go or Python) run by a systemd timer every 2 minutes. It keeps a cursor file and writes JSON lines to `/var/log/cloud-audit/<source>.json`. The Wazuh agent on `wazuh-1` reads these files (`log_format json`). Custom rules (step 7) turn them into alerts.

| Source | API | Credential (OpenBao path) | Rights |
|---|---|---|---|
| Linode | `GET /v4/account/events`, `GET /v4/account/logins` | `kv/hosts/wazuh-1/linode-events` | Personal access token: `account:read_only`, `events:read_only`. 90 days. Samuel mints it by hand. |
| Cloudflare | account audit logs (`/accounts/{id}/logs/audit`, or `/audit_logs`) | `kv/hosts/wazuh-1/cloudflare-audit` | Account token: audit logs read only. OpenTofu mints it with the new minter. 90 days. |
| Tailscale | configuration audit log (`/api/v2/tailnet/-/logging/configuration`) | `kv/hosts/wazuh-1/tailscale-audit` | OAuth client: `logs:configuration:read` only. Samuel creates it by hand. |

- Before OpenBao and the new Cloudflare minter exist: run Linode only, with a hand-placed file. Add Cloudflare when `kv/hosts/wazuh-1/cloudflare-audit` exists (OpenBao handover step 8 or later).
- The poller writes a heartbeat metric `cloud_audit_last_success_timestamp{source}` to a textfile that Alloy ships.

**Check:** a test sign-in to Linode, a test DNS change by OpenTofu and a test Tailscale ACL comment change each appear in the dashboard and in Loki within 5 minutes.

### 7. Detection rules (Wazuh) and alert rules (Grafana Cloud)

- Write Wazuh custom rules in `/var/ossec/etc/rules/arcforge_*.xml` (from the infra repo). Rule ids 100100 to 100499.
- Write Grafana alert rules with the OpenTofu `grafana/grafana` provider, folder `arcforge-security`. Credential: `kv/infra/grafana/tofu` (Grafana service account token, alerting and folders only). Most rules read Loki: `{source="wazuh"} | json | rule_id="<id>"`.
- Severity: **critical** = page now (phone push plus email). **high** = ClickUp task plus email. **info** = dashboard only.

#### 7a. Linode account (poller → Wazuh → Grafana)

| Event | Severity |
|---|---|
| Sign-in by an emergency user (`breakglass-*`) | critical |
| Sign-in from an address not seen in 30 days | high |
| `password_reset` (root password reset on a Linode) | critical |
| Rescue boot (check the exact event name in a test) | critical |
| `linode_rebuild` | critical |
| `lish_boot` | high |
| `user_create`, `user_delete`, `user_update` (grants), `tfa_disabled` | critical |
| `token_create`, `oauth_client_create` | high |
| Firewall changes (`firewall_update`, `firewall_rules_update`, `firewall_device_remove`) | high |
| Single sign-on configuration change (event name: ?) | critical |

#### 7b. Cloudflare account

| Event | Severity |
|---|---|
| API token create, roll or permission change | high |
| Any use of `arc-forge-master` after its replacement date | critical |
| Global API Key view or use | critical |
| Member add, remove or role change | critical |
| Super administrator or owner sign-in | high |
| Zero Trust Access application or policy change | high |
| Tunnel create, delete or configuration change | high |
| DNS change by an actor that is not the OpenTofu token | high |

#### 7c. Tailscale

| Event | Severity |
|---|---|
| Access control list (policy file) change | high |
| New device approved, or key expiry turned off | high |
| Auth key or OAuth client created | high |
| Tailnet lock or admin role change | critical |

#### 7d. Break-glass use (each one is critical)

- Linode emergency user sign-in (7a).
- OpenBao: root token generated or used, seal or unseal, `generate-root` started (rules from the OpenBao handover step 4; keep them in Grafana).
- Keycloak: any sign-in to the master realm, the temporary admin used, a new WebAuthn credential registered, any admin event in realm `staff`.
- Wazuh: sign-in to the dashboard with the internal `admin` user (it skips Keycloak).
- Grafana Cloud: sign-in by the org admin break-glass user (from the Grafana Cloud audit log or usage insights).
- Cloudflare owner sign-in (7b).

#### 7e. Hosts (Wazuh)

| Event | Severity |
|---|---|
| SSH sign-in as root, or by a user that is not `arcforge` | critical |
| Change to `authorized_keys`, `sshd_config`, `sudoers` | high |
| New local user or group | high |
| Attribute change in `/etc/arcforge/secrets` outside an OpenBao Agent render | high |
| New listening port (Wazuh `netstat` command on the agent's own schedule, local only) | high |
| Vulnerability with a known exploit (CVSS 9 or more) | high |
| SCA score drops by 10 points | info |
| Privileged Docker container start | high |
| Wazuh rule level 12 or more (any other) | high |

#### 7f. The monitoring chain itself (Grafana, so it works when Wazuh is down)

| Event | Severity |
|---|---|
| No logs from a host in Loki for 15 minutes | high |
| No `{source="wazuh"}` logs for 15 minutes (manager or Alloy down) | critical |
| `cloud_audit_last_success_timestamp` older than 10 minutes, per source | high |
| Wazuh agent disconnected for 10 minutes (Wazuh event 504 or 506) | high |
| Existing `ProdMonitoringAbsent`, `LocalWatchdogMissing`, `AlertReceiverDeliveryFailing` | keep as now |

**Check:** for each row marked critical, cause a safe test event (or replay a recorded one) and show that Samuel's phone gets the push.

### 8. Notification routing (Grafana Cloud)

- Contact point `samuel-critical`: Grafana IRM mobile push plus email.
- Contact point `samuel-high`: email plus a ClickUp task (ClickUp email-in address, or the `alert-receiver` webhook if it is reachable from Grafana Cloud; it is local on `prod-monitoring` today).
- Policy: `severity="critical"` → `samuel-critical`, repeat every 1 hour until resolved. `severity="high"` → `samuel-high`, group by `alertname`, repeat every 12 hours.
- Silences need a comment and end in 24 hours or less.

### 9. Human sign-in (after the staff Keycloak is live)

- Wazuh dashboard: confidential OpenID Connect client `wazuh` in realm `staff`. Redirect URI `https://wazuh-1.<tailnet>.ts.net/auth/openid/login`. Groups mapper (claim `groups`). Groups `wazuh-admins` (Samuel) and `wazuh-readers`. Flow override `wazuh-browser`, a copy of `linode-browser` (no Cookie step, WebAuthn passwordless, YubiKey AAGUIDs only, user verification required). Map the groups to Wazuh indexer roles (`all_access`, `readall`) in `roles_mapping.yml`. Keep the internal `admin` user as break-glass only.
- Grafana Cloud: SAML with realm `staff` (SAML goes through the browser, so a Tailscale-only Keycloak works; OpenID Connect would need Grafana Cloud to reach Keycloak and does not work). Check that the Grafana Cloud plan includes SAML first. Keep one org admin break-glass user with a hardware key, in Bitwarden plus paper.
- Do not change the Linode client or the `openbao` client.

**Check:** Samuel signs in to the Wazuh dashboard with a YubiKey touch. A `wazuh-readers` user cannot change rules. The internal `admin` sign-in fires the break-glass alert.

### 10. GATE: wave 4, customer hosts

Ask Samuel before you install anything on `prod-arc-haven`, `prod-embark` or `prod-horizon`. Same agent and Alloy config. Do not collect application logs that hold customer content. Collect only system, SSH, sudo, Docker and file integrity events.

## Order with OpenBao and Keycloak

| Day | Monitoring | OpenBao | Keycloak |
|---|---|---|---|
| 1 | Steps 2 to 5 on gateway, prod-forge-work, prod-monitoring, wazuh-1. Keys hand-placed. Poller with Linode only. | Step 2: build `bao-1` with Alloy and Wazuh agent in cloud-init. | Host A: build with Alloy and Wazuh agent in cloud-init. |
| 2 | Rules 7a, 7d, 7e, 7f. Routing step 8. | Steps 3 to 4 (init ceremony is recorded). | Steps B to C. |
| 3 | Move keys into OpenBao (`kv/hosts/<host>/grafana-push`, `.../wazuh-agent-key`). | Steps 5 to 6. | OpenBao client added. |
| 4 | Cloudflare and Tailscale in the poller. Rules 7b, 7c. Step 9 sign-in. | Steps 7 to 8 (new minter, gateway DNS pilot). | Linode SAML (needs Samuel's go per gate). |
| Later | Step 10, customer hosts. | Waves 2 to 4. | Enforce. |

The rule: an alert must exist before the thing it watches goes live. For example, the Linode emergency-user alert must work before Linode `enforce` is set to true.

## OpenBao paths this plan adds

| Path | What | Consumer |
|---|---|---|
| `kv/hosts/<host>/grafana-push` | Grafana Cloud access policy token, metrics and logs write | Alloy on that host (not `bao-1`) |
| `kv/hosts/<host>/wazuh-agent-key` | Wazuh agent key for that host | Wazuh agent (not `bao-1`) |
| `kv/hosts/wazuh-1/linode-events` | Linode read-only token (replaces `kv/hosts/grafana/linode-events` in the OpenBao handover) | cloud audit poller |
| `kv/hosts/wazuh-1/cloudflare-audit` | Cloudflare audit log read token | cloud audit poller |
| `kv/hosts/wazuh-1/tailscale-audit` | Tailscale OAuth client, configuration logs read | cloud audit poller |
| `kv/hosts/wazuh-1/b2-archive` | B2 key, archive bucket, no delete | archive timer |
| `kv/infra/grafana/tofu` | Grafana service account token, alerting and folders | `tofu-apply` |

Every secret gets the same `custom_metadata` as in the OpenBao handover.

## Never put in OpenBao

The Wazuh internal `admin` and `wazuh-wui` passwords, the Grafana Cloud org admin break-glass login, and the `bao-1` monitoring keys. These stay in Bitwarden plus paper, or as hand-placed runtime files.

## Break-glass and failure

- `wazuh-1` down: Alloy still ships host logs and metrics. Grafana fires "no Wazuh logs". Rebuild from OpenTofu. Old evidence is in B2.
- `wazuh-1` compromised: agents cannot run its commands (rule 5). Remove all agent keys, rebuild, register new keys. Evidence in B2 cannot be deleted for 365 days.
- Grafana Cloud down: Wazuh dashboard still shows alerts. Local `prod-monitoring` Alertmanager still sends to ClickUp.
- Keycloak down: sign in to Wazuh with the internal `admin` (break-glass alert fires). Grafana Cloud: org admin break-glass user.
- A read token leaks: it can read audit logs only. Revoke it at the provider and mint a new one.

## Decisions for Samuel (step 1 GATE)

1. **Where `wazuh-1` runs.** Default: dedicated VM on Vultr, Sydney, outside the Linode account. Reason: a Linode account takeover (root reset, rescue, rebuild) must not let an attacker wipe the evidence. Other choices: a dedicated Linode, or the `prod-monitoring` box (too small for the indexer, and one box failure takes both).
2. **One pager.** Default: Grafana Cloud sends every security alert. Wazuh only detects.
3. **Critical alerts.** Default: Grafana IRM phone push plus email.
4. **Customer hosts.** Default: wave 4, after a separate yes.
5. **Archive.** Default: B2 Object Lock, 365 days.
6. **Workstation `x-forge`.** Default: no Wazuh agent now.

## Report back

When each step's check passes, comment on a follow-up issue that links `plans/wazuh-grafana-monitoring.md` (open one from the repo's issue forms when you start): the step number, what you checked, and evidence with fingerprints only. Open pull requests against the infra repo for every OpenTofu, Alloy or Wazuh rule change.
