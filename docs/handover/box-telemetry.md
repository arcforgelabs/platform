# Handover: box health metrics for managed boxes

Status: approved by Samuel, 18 November 2026; stats on every box approved 25 November 2026. Built 26 November 2026 (section 7). Live after the Grafana apply and a role run on each box. Tracking issue: [#1543](https://github.com/arcforgelabs/platform/issues/1543).

This page is for the agent that builds and runs box health metrics on managed customer boxes. It stands alone. Read the root `AGENTS.md` and [README.md](README.md) first.

## 1. The decision

Samuel picked **"OpenTelemetry only, filtered"** on 18 November 2026. He also approved **one Grafana stack with a box label** as the tenant model.

| Part | Decision |
|---|---|
| `diagnostics-otel` (stock OpenClaw plugin) | On for every managed box. Metrics only. |
| Traces, logs, content capture | Off and locked. A golden test fails if one turns on. |
| Plugin target | The Alloy agent on the same box, at `http://127.0.0.1:4318`. It is not Grafana Cloud. |
| Alloy | Keeps an allowlist of plugin metrics and drops all others. Adds one `box` label with the opaque box id and never a customer name. Stops at 150 plugin series for each box. |
| `diagnostics-prometheus` | Not in the default install. Support can turn it on for a short check on one box and read it on that box. |
| Grafana | Our one stack, `arcforgelabs`. There is no stack for each customer. |
| Alerts | Six rules that send email to support. There is no phone page for customer boxes. |
| Console | Version 2 only: a health page that reads Grafana with a read-only token, filtered by box id. The console stays out of the alert path. |
| Enterprise | Version 2: Alloy sends a second copy of the filtered metrics to a collector that the customer owns. |

## 2. Why

- **Cost.** `diagnostics-prometheus` keeps up to 16,384 series on each gateway (`prometheus-family-budget.ts`). One busy gateway measured 38,779 rows (`extensions/diagnostics-prometheus/benchmarks`). Its scrape route also needs a gateway `operator.read` token on the box.
- **Privacy.** Content capture is off, so no prompt, answer, tool input, tool output or log body leaves the box. With traces off, tool names, skill names and skill hashes stay on the box too.
- **No secret in the plugin config.** The plugin only pushes to Alloy on the box. Alloy holds the only Grafana push token.
- **Support.** Today no customer box sends health data. The Sydney page check sees Cloudflare Access only, not the gateway.

## 3. Cost model

The figures come from the Grafana usage feed (`grafanacloud-usage`), read on 18 November 2026.

- Price: US$6.50 for each 1,000 active series a month, at one data point a minute (Pro plan). Grafana Pro has no self-serve spend cap.
- Our own boxes use 9,715 of the 10,000 included series, so a customer series costs money from the first one.
- Host agent series for each box: 433 to 529 were measured. The model uses 480.
- Plugin series for each box: up to the 150 limit. The real count is **not measured yet**.
- One box: 480 + 150 = 630 series. 630 × US$6.50 / 1,000 = **US$4.10 a month**.

| Fleet | Recommended | Host agent only | Prometheus at its cap |
|---|---|---|---|
| 10 boxes | US$41 | US$31 | US$1,096 |
| 100 boxes | US$410 | US$312 | US$10,962 |
| 500 boxes | US$2,048 | US$1,560 | US$54,808 |

Logs and traces cost US$0 because they are off. The model sets no volume discount. Check grafana.com/pricing again before you change a price. The bill guards already live are in `tofu/grafana` (#1468, #1477, #1493).

## 4. Next steps

1. **Measure.** Install the plugin on a test box with the settings below. Count the real plugin series before the allowlist and after it. Pick the allowlist and the alert limits from that count.
2. **One pull request** for #1543, merged by the agent when CI is green:
   - `ansible/roles/openclaw-gateway`: install `@openclaw/diagnostics-otel` on every profile (use the same `plugins.yml` path as #1531). Set `diagnostics.otel` to `enabled: true`, `metrics: true`, `traces: false`, `logs: false`, `captureContent: false`, `protocol: "http/protobuf"`, `endpoint: "http://127.0.0.1:4318"`, `flushIntervalMs: 60000`. Add the golden test.
   - `ansible/roles/security-agent/files/alloy`: an OpenTelemetry receiver on 127.0.0.1 only, the allowlist, the `box` label and the 150-series limit.
   - `tofu/grafana`: the six rules (section 5), email only.
3. **Samuel's step 10 yes.** Customer hosts join `security_agents_customers` only with `security_agent_customer_approved: true` (`ansible/inventory/hosts.yml`). Ask with a decision card, then wait for his typed line.
4. **Go live.** Do the Grafana apply and the role runs with a journal ([tracking.md](../tracking.md)). Prove the box silent rule by stopping the agent on a test box.
5. **Version 2:** the console health page, then the Enterprise collector.

## 5. Support alerts

| Rule | Fires when | Goes to |
|---|---|---|
| Box silent | No data from a box for 10 minutes | Support email |
| Model calls failing | More than 1 in 5 model calls fail for 15 minutes | Support email |
| Work stuck | Queue wait or event loop delay stays high | Support email |
| Memory pressure | Gateway heap used ratio stays near its limit | Support email |
| Disk almost full | The existing rule, now on customer boxes | Support email |
| Series over budget | One box sends more than 150 plugin series | Platform team email |

Each rule names the box id only and never shows customer content. Set the work stuck and memory limits after one week of real data.

## 6. Where things are

- Decision page with the diagrams and the cost model: https://claude.ai/artifact/BP123FqSfVfK3XRBhpAfvR (source in the project files at `diagnostics-plugins/`).
- Plugin docs: `vendor/openclaw/docs/gateway/opentelemetry/` and `vendor/openclaw/docs/gateway/prometheus.md`.
- Earlier plan: [monitoring-plan.md](../plans/monitoring-plan.md), which already named `diagnostics-otel`, by config only.
- Samuel's rules that apply here: no host-specific monitoring routes, only the platform route. Spend alerts go by email. No customer data on a phone lock screen.

## 7. Built, 26 November 2026

### Measured

On 26 November 2026 we ran OpenClaw 2026.11.10 with the stock `diagnostics-otel` 2026.11.10 and Alloy 1.21.2 in a throwaway container, with a synthetic model that answers or fails. No live box was used.

| Stream | Series |
|---|---|
| Plugin, raw, idle Gateway | 531 |
| Plugin, raw, after 7 chats and 3 failed calls | 2,187 (88 names) |
| Kept by `box-stats.alloy` | 19 plugin + 6 host + 2 status = 27 |
| Most the file can send | 25 plugin + 6 host + 2 status = 33 |

The raw stream also carries `target_info` with the host name, the process command line and paths, and model and provider labels on every model metric. None of this is kept.

### What changed from the plan

- **A closed list, not a 150-series limit.** Alloy has no active-series limit for an OTLP push. `box-stats.alloy` keeps 12 metric names, removes every attribute except `outcome` (ok or error) and `openclaw_token` (six types), sums the points that then match, keeps only `_count` and `_sum` of histograms, and keeps only six label names. The count is fixed by the file.
- **Host metrics are six series, not 480.** Load (1 and 5 minutes), memory available and total, root disk free and size.
- **Cost.** 33 series × US$6.50 / 1,000 = **about US$0.21 a box a month** (US$21 for 100 boxes), against US$4.10 in section 3.
- **Series over budget** fires above 50 series a box (warning, daily email), because the measured list allows at most 33.

### Where it is

| Part | File |
|---|---|
| Plugin install and settings | `ansible/roles/openclaw-gateway` (`openclaw_gateway_box_stats`, template, `tasks/plugins.yml`) |
| Lock | `openclaw_gateway_enforced_settings`: `diagnostics.enabled`, `diagnostics.otel`, `plugins.entries.diagnostics-otel.enabled` |
| Alloy | `ansible/roles/security-agent/files/alloy/box-stats.alloy`, label `collector="alloy-box"` |
| Alerts | `tofu/grafana/box.tf`, folder `arcforge-box`, six rules, high or warning (email only) |
| Opt out | customer file `box_stats: false` ([customers/README.md](../../customers/README.md)) |
| Tests | `tests/test-box-stats.py`, `tests/test-box-settings.py`, `tests/test-recommended-setup.sh`, security-agent `tests/test-check.py`, `tofu/grafana/tests/box-status.tftest.hcl`, the CI Alloy validate step |

All six rule queries were run against the measured series in a local Prometheus. "Model calls failing" fired on 6 failed calls out of 8; "Box silent" fired 700 seconds after the last point.

### Go live

1. `tofu/grafana` apply: one new folder and one new rule group (`box`).
2. Customer gateway role run for each box (tag `config` is enough after the first full run). The run installs the plugin, writes the settings and adds `box-stats.alloy`.
3. Check Grafana: `count by (box) ({collector="alloy-box"})` is 31 or less for each box.
4. Set the "Work stuck" and "Memory pressure" limits again after one week of real data.


## Long outages and inventory freshness

The gateway user sync reads the current customer files every two minutes after its previous run completes. After a complete read it atomically replaces the local Alloy text file. The file contains one timestamp and one expected signal per opaque monitored box ID. It excludes deleted, archived and opted-out boxes. The user sync still runs when monitoring cannot publish. The existing ten-minute alarm stays in place.

Before enabling the two fleet rules, verify the gateway collector, its sample budget, the inventory timestamp and the active box count. Allow two hours for historical samples. Use only a plan for the new fleet group. Never apply unrelated Grafana changes. The new rules use support email only.

- **Box offline for a day.** The box is expected now and was expected between two and four hours ago. It has sent no status in 23 hours and 45 minutes. Confirm an outage using the console and lifecycle record before intervening. A recently restored box may already have earlier inventory samples. A box that never reported can also match.
- **Box inventory stale.** The list is missing, dated in the future or at least 130 minutes old. Check the box users sync timer, its GitHub read and the gateway host scrape. The job may take up to two hours. The long-outage rule suppresses stale membership until a fresh read succeeds.

A partial read, a truncated listing or more than 100 expected boxes leaves the previous file in place. Plan a separate collector before reaching the limit. Do not raise the host scrape limit as part of this rollout.
