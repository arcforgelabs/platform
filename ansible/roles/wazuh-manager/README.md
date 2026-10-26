# Security monitoring: Wazuh and Grafana Cloud

Tracking issue: platform#185. Source: Samuel's Security handover of 26 Oct 2026 (`arcforgelabs/security`, `plans/wazuh-grafana-monitoring.md`).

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
   +--Grafana Alloy (HTTPS out)-------> Grafana Cloud --> Samuel: phone push + email (critical)
                                                          email + GitHub issue by alert-sync (high)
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
| Grafana Alloy tokens (one per host, metrics and logs write only) | `tofu/grafana/alloy.tf` | `platform-tofu apply tofu/grafana` |
| Alert rules, contact points, notification tree | `tofu/grafana/security.tf` | same |
| Archive bucket and lock | `tofu/bootstrap` | bootstrap apply (its token is revoked after) |
| Tailnet access | `tofu/tailscale/policy.hujson` | merge (auto-apply) |
| Poller and archive keys | `secrets/wazuh/*.sops.yaml` (SOPS: gateway + YubiKeys) | this role, from the gateway |

Severity is decided once, in the Wazuh rules: a critical rule has level 15 and group `arcforge_critical`; a high rule has level 12 or more. Grafana reads `{source="wazuh"}` in Loki and pages on those marks.

## Order (each line waits for the one above)

| # | Who | What |
|---|---|---|
| 1 | Samuel | Step 1 gate card (plan and the four changes) |
| 2 | Samuel | Merge the pull request. `tofu/tailscale` applies on merge: `tag:wazuh` and its grants go live |
| 3 | Agent | Gateway: `platform-tofu new-state-key` for `tofu/wazuh-host` and `tofu/grafana`; apply `tofu/bootstrap` (state buckets, archive bucket and lock); mint R2 state keys |
| 4 | Samuel | Tailscale console: OAuth client, scope `auth_keys`, tag `tag:wazuh` (placed with `scripts/tailscale/place-oauth-client --stack wazuh-host`) |
| 5 | Agent | Gateway: `/root/.ssh/wazuh-deploy` key; set `gateway_ssh_public_key`; Vultr key: the same sub-user key as `staff-keycloak-host` |
| 6 | Samuel | Go for the `tofu/wazuh-host` apply (decision card). Agent applies, writes a Deploy record |
| 7 | Samuel | Copy `admin` and `wazuh-wui` from `/root/wazuh-install/wazuh-passwords.txt` on `wazuh-1` into Bitwarden and paper (agent opens it for him); agent shreds the file |
| 8 | Samuel | Grafana: a service account token (alerting and folders) and a Cloud access policy token (stacks read, access policies write). Agent places them in `apply/grafana.env` |
| 9 | Agent | Apply `tofu/grafana`; run the playbook on `wazuh-1` and wave 1 hosts |
| 10 | Samuel | Linode token (`account:read_only`, `events:read_only`, 90 days). Agent encrypts it into `secrets/wazuh/cloud-audit.sops.yaml` by pull request |
| 11 | Agent | Mint the R2 archive writer (`mint-token`, bucket only, object write, wazuh-1's address) into `secrets/wazuh/r2-archive.sops.yaml` |
| 12 | Samuel | Grafana IRM app on his phone; agent sets `irm_integration_url` |
| Later | | Cloudflare and Tailscale poller sources (handover day 4), Keycloak sign-in (step 9), customer hosts (step 10, separate yes) |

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

- `tests/test-rules.py`: 36 synthetic events through a real Wazuh 4.14.9 manager (logtest socket).
- `tests/test-cloud-audit.py`: the poller against fake provider replies.
- `.github/workflows/security-monitoring-test.yml` runs both, validates the Alloy configs and the two stacks, and lints both roles.

## Known gaps

- Provider event names marked "check in a test" in the rules (Linode rescue boot and sign-in settings, some Cloudflare and Tailscale names) are from docs; step 7 replays a real record for each.
- Privileged Docker container start is not in Docker events. Not detected yet.
- "Secret file changed outside an OpenBao Agent render" alerts on every change until who-data is on.
- The Wazuh dashboard `admin` sign-in alert needs the indexer audit log (step 9).
- Every OpenTofu realm apply makes Keycloak admin events (rule 100413): each page must match a Deploy record.
- An R2 lock rule can be removed by a token with account R2 write (a B2 compliance lock cannot). Rule 100213 pages on any R2 lock or bucket change.
