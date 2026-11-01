# Monitoring from scratch

Status: Samuel chose Grafana Cloud only (platform#155, 25 Oct 2026). `prod-monitoring` is marked for deletion in the estate register. This page is the plan. It does not say the old box is already gone.
Diagrams: [`monitoring-plan.html`](monitoring-plan.html). Tracking issue: #155.

## Recommendation

Grafana Cloud does all the watching. No monitoring box. Alerts become GitHub issues, as now, but a GitHub Actions workflow makes them, not code on the forge server.

## Rules that shape this plan (Samuel)

- One job per box (25 Oct). The old `prod-monitoring` box held monitoring, a RustDesk relay and a retired backup vault. RustDesk has no relay or ID server now ([remote desktop](../remote-desktop.md), pull requests #410 and #386). The box is marked for deletion.
- No custom alerting code on the forge server. Urgent alerts are GitHub issues assigned to Samuel (16 Oct). Today `alert-receiver` is custom code on the forge server.
- Start from zero (25 Oct). No old metrics, dashboards or rules come across.
- Fewer vendors. Grafana Cloud and GitHub are already in use. This plan adds none.
- Record state in GitHub, so the Cursor project reads the same plan.

## What runs today (read 25 Oct 2026)

| Part | Where | Fate |
|---|---|---|
| Prometheus (71 rules, 30-day data), Alertmanager, Grafana, blackbox, node-exporter, WUD | `prod-monitoring` Linode | Destroy the box |
| `prometheus-cloud-agent`: copy of every series to Grafana Cloud, since 21 Oct (infrastructure#428) | `prod-monitoring` | Goes with the box |
| RustDesk relay `rustdesk.rodda.xyz` (Samuel's remote desktop path) | `prod-monitoring` | Not rebuilt. RustDesk runs only over the tailnet by direct IP access, no relay box (Samuel, 26 Oct): [`docs/remote-desktop.md`](../remote-desktop.md) |
| Retired OpenClaw backup vault, 100 GB volume, holds the `forge-support-final` snapshots | `prod-monitoring` | Destroy (clean slate) |
| `alert-receiver` (custom code, GitHub App with issues write) | old `prod-forge-gateway` :9097 | Gone with the old host (Deploy record #292). A GitHub workflow replaces it. It is not on the host built from code |
| `customer-metrics-prometheus`, node-exporter, cAdvisor | old `prod-forge-gateway` :19090, :9100 | Gone with the old host, destroyed 27 Oct 2026 (Deploy record #292). The host built from code does not run them |
| `tag:monitoring` grants and tests (scrape of gateway, server, home, workstation, customer, canary) | `tofu/tailscale/policy.hujson` | Remove by pull request |
| Four "backup" rules that watch `prod-monitoring`, `samuel-email` contact point | Grafana Cloud | Delete after the new rules are live |
| Asserts app rules (automatic, `AssertsHealth` firing) | Grafana Cloud | Turn off if no one uses them |
| `arcforgelabs/alerts`, `security-alerts`, `alert-deadman.yml`, Barnacle | GitHub | Keep |
| Config and scripts: `configs/prometheus`, `alertmanager`, `grafana`, `customer-metrics-gateway`, `scripts/monitoring/`, `servers/prod-monitoring/`, `docs/automation/alert-triage.md` | arcforgelabs/infrastructure | Remove by pull request after the boxes are gone |

Data loss: Grafana Cloud holds only data since 21 Oct 2026 (about 5 days). The 30-day local data on `prod-monitoring` is not in Grafana Cloud. Samuel accepted this loss ("too bad if not", 25 Oct).

## Target

| Job | Part | Runs on | Replaces |
|---|---|---|---|
| Host metrics and logs | Grafana Alloy, push only, nothing listens | each internal box (fresh forge server, OpenBao, each new one-job box), from the golden build | node-exporter, cAdvisor, scrape tiers, `tag:monitoring` grants |
| Customer box metrics | Stock OpenClaw `diagnostics-otel`, config only, opt in (infrastructure#429) | customer box, sends straight to Grafana Cloud | node-exporter, cAdvisor, and the old gateway Prometheus (destroyed with the old host, Deploy record #292) |
| Outside checks | Grafana Cloud Synthetic Monitoring: `/readyz`, public sites, ping | Grafana probes (Sydney) | blackbox exporter |
| Store, dashboards, rules | Grafana Cloud stack `arcforgelabs`; stock integration dashboards; few rules | Grafana Cloud | Prometheus, Grafana, Alertmanager, 71 hand rules |
| Config as code | OpenTofu `grafana` provider: rules, checks, folders, tokens | `tofu/grafana` in this repo, applied by the forge server runner on merge | hand-made Cloud rules |
| Alert to issue | `alert-sync.yml`: every 5 min it reads firing alerts from Grafana (read-only token), opens, updates and closes issues, applies the urgent rule, refreshes the heartbeat | GitHub-hosted runners, `arcforgelabs/alerts` (a copy in `security-alerts` reads only `class=security`) | `alert-receiver` |
| Dead-man | `alert-deadman.yml`, unchanged: stale heartbeat opens an urgent issue | GitHub-hosted runners | kept |
| Tailnet audit (later) | Tailscale network flow logs (paid plan) | Tailscale | none |

Why pull and not a webhook: a Grafana webhook into GitHub needs a GitHub token stored in Grafana with write power. A pull needs only a Grafana read token, which an agent mints from the forge server. A missed pull also stops the heartbeat, so the dead-man check catches a broken path.

Known risk: GitHub can start scheduled runs late under load. The urgent rule waits 15 minutes for criticals, so a late run delays a page by minutes, not hours. The gate test measures it.

## Order of work

1. Samuel answers the decision cards. RustDesk: done (tailnet only, no relay). Plan and delete: open.
   Set up RustDesk on Samuel's devices (`docs/remote-desktop.md`) before `prod-monitoring` goes.
2. Code, one pull request each: `tofu/grafana` stack (rules, synthetic checks, read token); `alert-sync.yml` in `arcforgelabs/alerts`; Ansible role `monitoring-agent` (Alloy) for the golden build.
3. Apply `tofu/grafana` from the forge server. Synthetic checks and rules go live. No box is needed for this step.
4. Gate test: a test alert opens an issue; an urgent test alert is assigned to Samuel; a paused sync opens the stale-heartbeat issue. This closes the gate of platform#7.
5. Remove the old parts: `tag:monitoring` grants (pull request, merge applies), stop `alert-receiver` and the gateway metrics stack, delete the GitHub App, destroy `prod-monitoring` and its volume through the Linode API from the forge server with a deploy record, delete the old Cloud rules and revoke the old Cloud token.
6. The fresh forge server (platform#150) and each new box get Alloy from the golden build.
7. Remove the old config from arcforgelabs/infrastructure.

## Roadmap links

- infrastructure#292: monitoring review. Its 4 Oct answer (keep self-hosted Prometheus, Telegram bot, ops agent on Haven) is out of date: one job per box, no agent in the alert path and clean slate replace it. This plan is the new answer.
- infrastructure#429: customer OpenClaw metrics by `diagnostics-otel`. Kept as is.
- platform#7: alerts off the workstation. Its gate test moves to step 4.
- platform#58: "call me at any time" protocol. Not changed.
- platform#150 / #151: fresh forge server. Alloy joins its golden build; `alert-receiver` is not rebuilt.

## Not checked

- No host was logged in to. Today's parts come from the infrastructure repo at `5f380ee` and the Grafana Cloud connector.
- Free plan limits for the new setup (series count, synthetic check runs) are not measured yet.
- Whether Tailscale flow logs can stream to Grafana Cloud.
- The Sentry watcher on Haven belongs to the Cloud claws project and is not in this plan.
