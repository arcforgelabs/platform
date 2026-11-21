# Security monitoring: Wazuh and Grafana Cloud

Source: Samuel's Security handover of 26 Oct 2026 ([`security/plans/wazuh-grafana-monitoring.md`](../../../security/plans/wazuh-grafana-monitoring.md)).

Wazuh detects. Grafana Cloud is the one pager. Everything is code in this repo.

```text
 Linode API  Cloudflare API  Tailscale API
        \         |          /
     cloud audit poller (wazuh-1, every 2 min)        tofu/wazuh-host   builds wazuh-1
                  | JSON lines                        tofu/bootstrap    R2 archive bucket + 365-day lock
                  v                                   tofu/tailscale    tag:wazuh and its grants
 hosts --Wazuh agent 1514/tcp, tailnet--> wazuh-1     tofu/grafana      alert rules, contact points, Alloy tokens
   |                                        | alerts.json      ansible: wazuh-manager (this role)
   |                                        v                  ansible: security-agent (agent + Alloy)
   +--Grafana Alloy (HTTPS out)-------> Grafana Cloud --> Samuel: email (critical), phone push
                                                          through Grafana IRM after the gate test
                                                          email (high), daily email (warning)
 wazuh-1 --age--> R2 bucket arcforge-wazuh-archive (lock rule, 365 days)
```

## Parts

| Part | Code | Applied by |
|---|---|---|
| `wazuh-1` box (Vultr Sydney, 4 vCPU, 8 GB, Ubuntu 24.04, no inbound) | `tofu/wazuh-host` | `platform-tofu apply` on the gateway, with Samuel's go |
| Wazuh install, default passwords changed | `tofu/wazuh-host/cloud-init.yaml.tftpl` | first boot |
| Rules, inputs, retention, poller, archive | this role | `ansible-playbook playbooks/security-monitoring.yml` on the gateway |
| Wazuh agent + Alloy on each server | `ansible/roles/security-agent` | same playbook |
| Agent keys | made on `wazuh-1` by `manage_agents`, moved in memory by the security-agent role | same playbook |
| Grafana Alloy tokens (one per host, metrics and logs write only) | `tofu/grafana/alloy.tf` | `platform-tofu apply tofu/grafana <main commit>` |
| Alert rules, contact points, notification tree | `tofu/grafana/security.tf` (routing tree and gate test: `tofu/grafana/README.md`) | same |
| Grafana IRM phone pager (off until `irm_enabled`) | `tofu/grafana/irm.tf` | same, after Samuel's phone steps |
| Archive bucket and lock | `tofu/bootstrap` | bootstrap apply (its token is revoked after) |
| Tailnet access | `tofu/tailscale/policy.hujson` | explicit gateway cut with a Deploy record |
| Poller and archive keys | `secrets/wazuh/*.sops.yaml` (SOPS: gateway + YubiKeys) | this role, from the gateway |

Severity is decided once, in the Wazuh rules: a critical rule has level 15 and group `arcforge_critical`; a high rule has level 12 or more. Grafana reads `{source="wazuh"}` in Loki and pages on those marks.

## Access: Tailscale, Keycloak and OpenBao

Rule: Wazuh and the alert path start and keep working with Tailscale down to its last known state, and with OpenBao and Keycloak down. So no part of this build reads a secret from OpenBao or signs in through Keycloak to do its job.

| Who | Reaches | How | Where it is set |
|---|---|---|---|
| Agents on `tag:gateway`, `tag:staff-keycloak`, `tag:openbao`, `tag:keycloak` | `wazuh-1` tcp:1514 | Tailscale grant | `tofu/tailscale/policy.hujson` (with tests) |
| Customer hosts `tag:customer` | nothing on `wazuh-1` | grant comes at step 10 only | same (deny test) |
| `prod-forge-gateway` | `wazuh-1` tcp:22 (OpenSSH, deploy key) | Tailscale grant | same |
| Operators' browsers | Wazuh dashboard tcp:443 | Tailscale grant | same |
| `wazuh-1` | nothing on the tailnet (OpenBao, Keycloak, gateway and servers denied in tests) | outbound to the internet only: Grafana Cloud, R2, provider audit APIs | same |
| `wazuh-1` joins the tailnet | `tag:wazuh` auth key | Tailscale OAuth client, `auth_keys` scope, tag `tag:wazuh` only | step 4 |
| Alloy on each box | Grafana Cloud | outbound push, one write-only token per box | `tofu/grafana/alloy.tf` |
| Alloy on the OpenBao box | OpenBao metrics | loopback 127.0.0.1:8200, no tailnet grant | `security-agent` `openbao.alloy` |
| Alloy on a Keycloak box | Keycloak management port 9000 | loopback or the box's own tailnet name | inventory |
| Person-device list (rule 100417) | Tailscale device list | `tailscale status` on the gateway, no extra key | `tasks/main.yml` |
| Operator-device list (rules 100302, 100304, 100305: untagged nodes and `tag:workstation`) | Tailscale device list | same read | `tasks/main.yml` |
| Cloud audit poller | Linode, Cloudflare, Tailscale audit logs; Linode open support tickets and host restarts (rules 100127, 100128: a one-host fault shows only as a Linode ticket, 17 Nov 2026) | one read-only token each, in SOPS (gateway + YubiKeys) | `secrets/wazuh/cloud-audit*.sops.yaml` |
| Tailscale token mints with no alert (rule 100266) | the cloud audit's own client and `wazuh_manager_tailscale_known_token_clients` | client ids, not secrets | `defaults/main.yml` |
| Archive | R2 bucket `arcforge-wazuh-archive` | write-only key, bucket only, `wazuh-1`'s address only, in SOPS | `secrets/wazuh/r2-archive.sops.yaml` |

Keycloak: people sign in to the Wazuh dashboard and Grafana with local accounts now. When the staff Keycloak is live, both move to it (Wazuh dashboard OpenID Connect, Grafana Generic OAuth on the stack), and the local `admin` and Grafana break-glass logins stay as the way in when Keycloak is down. Keycloak boxes are watched: rules 100410-100437 and 100301, 18 Grafana rules.

OpenBao: the Wazuh `admin` and `wazuh-wui` passwords, the Grafana break-glass login and the OpenBao box's own monitoring keys never go in OpenBao (handover rule). The poller and archive keys stay in SOPS, so Wazuh starts without OpenBao. The OpenBao box gets its agent and Alloy at first boot, with its Grafana token placed by hand. OpenBao is watched: rules 100400-100408 and 4 Grafana rules.

## Order (each line waits for the one above)

| # | Who | What |
|---|---|---|
| 1 | Samuel | Step 1 gate card (plan and the four changes) |
| 2 | Samuel | Merge the pull request. `tofu/tailscale` applies on merge: `tag:wazuh` and its grants go live |
| 3 | Agent | Gateway: `platform-tofu new-state-key` for `tofu/wazuh-host` and `tofu/grafana`; apply `tofu/bootstrap` (state buckets, archive bucket and lock); mint R2 state keys |
| 4 | Samuel | Tailscale console: OAuth client, scope `auth_keys`, tag `tag:wazuh`. Placed from the clipboard with `scripts/gateway/place-copied --scopes auth_keys apply/wazuh-host.env TAILSCALE_OAUTH_CLIENT_SECRET` (the operator account cannot run `place-oauth-client`'s root shell on prod-forge-gateway) |
| 5 | Agent | Gateway: the gateway-runner role makes `/root/.ssh/wazuh-deploy` once and writes its public half as `TF_VAR_gateway_ssh_public_key` into `plan/` and `apply/wazuh-host.env` (`platform_deploy_keys`; run with `sudo platform-role-self <main commit>`). Vultr key: its own service user (`tofu/vultr-identities`, placed in 2.2) |
| 6 | Samuel | Go for the `tofu/wazuh-host` apply (decision card). Agent applies, writes a Deploy record |
| 7 | Agent | `sudo platform-wazuh seal <main commit>` encrypts `admin` and `wazuh-wui` from `/root/wazuh-install/wazuh-passwords.txt` on `wazuh-1` to the three YubiKeys (`secrets/wazuh/break-glass/dashboard.sops.yaml`); the agent opens the pull request, then runs `sudo platform-wazuh shred`. Samuel copies nothing. `sudo platform-wazuh status` shows the first-boot state with no secrets; `sudo platform-wazuh report` shows the password tool's output with each password hidden. If first boot stopped at the password step, `sudo platform-wazuh finish <main commit>` runs `tofu/wazuh-host/wazuh-finish.sh` again |
| 8 | Samuel | Grafana: a service account token (alerting and folders, plus the three IRM roles in [`tofu/grafana/README.md`](../../../tofu/grafana/README.md#permissions) before `irm_enabled` is true) and a Cloud access policy token (stacks read, access policies write). Each is placed from the clipboard with `scripts/gateway/place-copied apply/grafana.env GRAFANA_AUTH` and `... GRAFANA_CLOUD_ACCESS_POLICY_TOKEN`. The alert address (not secret, kept out of git) goes into both `plan/grafana.env` and `apply/grafana.env` with `place-copied <file> TF_VAR_samuel_email` |
| 9 | Agent | Apply `tofu/grafana`; run the playbook on `wazuh-1` (`sudo platform-wazuh manager <main commit>`) and wave 1 hosts |
| 10 | Samuel | Linode token (`account:read_only`, `events:read_only`, 90 days). Agent encrypts it into `secrets/wazuh/cloud-audit.sops.yaml` by pull request (done, #246). Tailscale client, scope `logs:configuration:read` only: `scripts/wazuh/encrypt-tailscale-audit-client` writes `secrets/wazuh/cloud-audit-tailscale.sops.yaml`, then a pull request |
| 11 | Agent | Mint the R2 archive writer (`mint-token`, bucket only, object write, wazuh-1's address) into `secrets/wazuh/r2-archive.sops.yaml` |
| 12 | Samuel | Phone steps for the Grafana IRM app (`tofu/grafana/README.md`). Then a pull request sets `irm_enabled`, an apply with a Deploy record, and the phone gate test |
| Later | | Cloudflare and Tailscale poller sources (handover day 4), Keycloak sign-in (step 9), customer hosts (step 10, separate yes) |

## arcforge.au DNS

arcforge.au is Tier 0: its records can prove domain ownership to recover Google identity@.

| Event | Where | Severity |
|---|---|---|
| Record change on arcforge.au not by the OpenTofu token | rule 100219 (Cloudflare audit log, poller) | critical |
| Zone, DNSSEC or name-server setting change on arcforge.au not by OpenTofu | rule 100220 | critical |
| DNSSEC turned off or deleted, by anyone | rule 100221 | critical |
| Record or zone change by OpenTofu | rule 100222 | evidence (8) |
| Name servers at the registrar no longer Cloudflare's two | `tofu/grafana/synthetic.tf` DNS check | critical |

The poller reads the zone from each record's `metadata.zone_name`; check it against a real record. Only one path reads the Cloudflare audit log. The API poller reads it until `arcforge-edge-logs` (#192) is applied and `audit_logs_v2/` has objects. Then the poller's Cloudflare source moves to that R2 prefix, through the IP-limited read-only reader key, and the poller's Cloudflare API token is revoked (#203 token cut).

## Keycloak boxes

Standard check set, on both boxes: `prod-staff-keycloak` (staff sign-in) and `prod-keycloak` (customer sign-in).

| Part | Code |
|---|---|
| Sign-in and admin event decoder (Wazuh 4.14 has none) | `files/decoders/arcforge_keycloak.xml` |
| Event rules 100410-100437: master realm or admin console sign-in, bootstrap admin, OpenTofu's client from elsewhere, staff sign-in from a server, new staff security key, lockouts, failed sign-in bursts, admin changes not by OpenTofu, Keycloak files | `files/rules/arcforge_keycloak.xml` |
| Person-device list for rule 100417 (untagged tailnet nodes, from the gateway) | `tasks/main.yml` |
| Journal, file watch, management-port scrape, readiness and certificate probe, backup age, unit state | `ansible/roles/security-agent` (role `keycloak`) |
| 17 metric rules (down, not ready, server errors, slow sign-in, failed sign-in spike, certificate, heap, pool, database, services, backup, memory, disk, processor, out of memory, event log stopped) and Keycloak's two dashboards | `tofu/grafana/keycloak.tf` |
| Release watch | None now. `keycloak-release-watch.yml` was deleted in #967 (10 Nov 2026), so no Keycloak security-release signal exists. A new one needs Samuel's decision |

An admin event names the actor's realm and client, not the realm that changed. OpenTofu's changes (client `platform-tofu`) are level 8: evidence beside the Deploy record, not a page.

Staff box after lock-down (PR #204: no standing path from `prod-forge-gateway`):

| Event | Rule | Severity |
|---|---|---|
| Any SSH sign-in on `prod-staff-keycloak` (the gateway key expires 2 hours after the build) | 100301 | critical |
| SSH sign-in on any box, not `arcforge`, not from the gateway | 100300 | critical |
| Gateway operator path: `forge-agent` (the workstation-01 agents) from an operator device, `samuel` from an operator device with a key that is not his YubiKey key, or `arc-operator` with the OpenBao `ssh-operators` certificate (Samuel, 12 Nov 2026; #1106) | 100304, 100302, 100303 | high (12): email, no phone page |
| Gateway operator path: `samuel` from an operator device with his YubiKey-held key (the rule pins the fingerprint of the `samuel` key in the inventory; PIN and touch for each new sign-in, #1106) | 100305 | record only (10): no email, no phone page |
| User or client created or deleted, role or group granted, by anyone, `tofu-admin` included | 100425 | critical |
| Sign-in flow, identity provider or realm change | 100424 | critical |
| Other admin change by a master admin's `tofu-admin` session | 100426 | evidence (8) |
| `tofu-admin` sign-in from a person's device; device-flow token granted | 100428, 100427 | info (5), one record per admin session |
| `tofu-admin` sign-in from a server | 100417 | critical |

Wazuh tries sibling child rules from the highest level down, so each page names what it leaves out; a quiet rule cannot shadow a page. The security-agent role reaches the staff box only inside the build window; after it, a role change there needs a new build or the Vultr console.

## Refinements (proposed 26 Oct 2026, built as draft)

| # | Refinement | Code | Needs |
|---|---|---|---|
| 1 | OpenBao change rules 100403, 100405-100408: audit device change, policy/auth/engine/settings change not from the gateway, permission-denied bursts | `files/rules/arcforge_hosts.xml` | the OpenBao box |
| 2 | OpenBao canary secret, rule 100404: any request under `secret/data/break-glass/` or `secret/metadata/break-glass/` | same | the openbao role's init writes the canary and every job policy denies that prefix (#198) |
| 3 | OpenBao health: down, sealed, audit write failure, snapshot older than 2 hours | `security-agent` `files/alloy/openbao.alloy`, `tofu/grafana/security.tf` | the openbao role's telemetry stanza and snapshot age metric (#198); Alloy joins group `openbao-audit` only, never `openbao` (that group reads the seal key) |
| 6 | Public sign-in check of accounts.arcforge.au from Sydney | `tofu/grafana/synthetic.tf` | `public_signin_check = true` once the customer Keycloak is live |

Refinements 4 and 5 (Bitwarden event log and canary item) wait on Samuel: they need a Teams or Enterprise organisation.

## Checks (handover)

| Step | Check |
|---|---|
| 2 | Dashboard loads on the tailnet; 443, 1514, 1515, 9200, 55000 closed from the internet; every default password changed |
| 3 | One archive lands in R2; a delete of it fails (lock); Samuel decrypts one |
| 4 | Each agent "active"; `sudo -k; sudo true` shows; a touch on `/etc/ssh/sshd_config` alerts |
| 5 | Loki has streams for each host; `up{collector="alloy"}` is 1 for each host |
| 6 | A Linode sign-in, an OpenTofu DNS change and a Tailscale ACL comment show within 5 minutes |
| 7 | Each critical rule: a safe test event reaches Samuel's phone |

## Tests in this repo

- `tests/test-rules.py`: 126 synthetic events through a real Wazuh 4.14.9 manager, after a check of the gateway operator keys in the inventory (logtest socket; file integrity events through analysisd's queue socket, because logtest does not decode them).
- `tests/test-cloud-audit.py`: the poller against fake provider replies.
- The `checks-security-monitoring` job in `.github/workflows/ci.yml` runs both, validates the Alloy configs and the two stacks, runs the `tofu/grafana` tests, and lints both roles.

## Known gaps

- Provider event names marked "check in a test" in the rules (Linode rescue boot and sign-in settings, some Cloudflare and Tailscale names) are from docs; step 7 replays a real record for each.
- Privileged Docker container start is not in Docker events. Not detected yet.
- "Secret file changed outside an OpenBao Agent render" alerts on every change until who-data is on.
- The Wazuh dashboard `admin` sign-in alert needs the indexer audit log (step 9).
- Keycloak: the customer box sees OpenTofu through `tailscale serve`. Rule 100416 needs the caller's tailnet address in the event: check in a test.
- Keycloak: the staff box needs `event-metrics-user-enabled`, `http-metrics-slos=250` and brute force protection (staff Keycloak stacks) for the failed sign-in spike and lockout checks. The customer box has them.
- Keycloak: "sign-in from a new address" is covered on the staff box (a server is not a person's device). The customer box has no rule for it yet.
- Keycloak's dashboards read Kubernetes metrics for the processor panels; those panels stay empty.
- An R2 lock rule can be removed by a token with account R2 write. Rule 100213 pages on any R2 lock or bucket change.
