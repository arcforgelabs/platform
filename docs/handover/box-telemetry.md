# Handover: box health metrics for managed boxes

Status: design approved by Samuel, 18 November 2026. Source work has started. Live measurement and rollout remain pending. Tracking issue: [#1543](https://github.com/arcforgelabs/platform/issues/1543).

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
2. **One pull request** for #1543. Keep it as a draft while the measurement and collector proof remain incomplete.
   In-scope delivery follows [the decision framework](../decision-framework.md). No extra blanket "Merge N" wait applies.
   - `ansible/roles/openclaw-gateway`: install `@openclaw/diagnostics-otel` on every profile (use the same `plugins.yml` path as #1531). Set `diagnostics.otel` to `enabled: true`, `metrics: true`, `traces: false`, `logs: false`, `captureContent: false`, `protocol: "http/protobuf"`, `endpoint: "http://127.0.0.1:4318"`, `flushIntervalMs: 60000`. Add the golden test.
   - `ansible/roles/security-agent/files/alloy`: an OpenTelemetry receiver on 127.0.0.1 only, the allowlist, the `box` label and the 150-series limit.
   - `tofu/grafana`: the six rules (section 5), email only.
3. **Samuel's step 10 yes.** Customer hosts join `security_agents_customers` only with `security_agent_customer_approved: true` (`ansible/inventory/hosts.yml`). Ask with a decision card, then wait for his typed line.
4. **Go live.** Do the Grafana apply and the role runs with a Deploy record ([tracking.md](../tracking.md)). Prove the box silent rule by stopping the agent on a test box.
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

## 6. Source checkpoint — 18 November 2026

The branch prepares the plugin install and the metrics-only configuration.
The merged configuration replaces the old `diagnostics.otel` object whole.
This removes old remote endpoints, headers and content settings.
An explicit `metricsEndpoint` also overrides the signal-specific environment fallback.
The plugin version follows the reviewed host release, including its beta suffix.

The source proof uses synthetic configurations and a synthetic installer.
It does not start a Gateway or collect live metrics.
The privacy regression fails on base commit `49ac24b1` for customer, internal and team profiles.
It passes with the source change.

### Collector findings

The role pins Alloy `1.21.2-1`.
The stock components need these limits:

| Mechanism | Actual limit | Gap |
|---|---|---|
| `prometheus.relabel.max_cache_size` | Relabel cache entries | It does not limit output series. |
| `deltatocumulative.max_streams` | Tracked delta streams | Gauges and cumulative metrics bypass it. Histograms expand into multiple series. |
| `prometheus.scrape.sample_limit` | Samples in one scrape | The OTLP push path has no scrape target. This is not an active-series limit. |

Do not replace the required 150-series limit with one of these settings alone.
A closed set of metric names and label values could bound the output.
It needs measurement and proof first.
Remove attributes through aggregation where needed.
Label removal alone can combine distinct counter identities incorrectly.

The privacy boundary must also exclude resource labels, scope labels, `target_info` and exemplars.
The existing common relabel path adds host details.
The plugin stream must not use that path.
The current Alloy self-scrape keeps only `up`, so new budget signals need an explicit path.

Sources: [Alloy exporter](https://github.com/grafana/alloy/blob/v1.21.2/docs/sources/reference/components/otelcol/otelcol.exporter.prometheus.md),
[relabel](https://github.com/grafana/alloy/blob/v1.21.2/docs/sources/reference/components/prometheus/prometheus.relabel.md),
[delta processor](https://github.com/grafana/alloy/blob/v1.21.2/docs/sources/reference/components/otelcol/otelcol.processor.deltatocumulative.md),
[scrape](https://github.com/grafana/alloy/blob/v1.21.2/docs/sources/reference/components/prometheus/prometheus.scrape.md)
and [remote write](https://github.com/grafana/alloy/blob/v1.21.2/docs/sources/reference/components/prometheus/prometheus.remote_write.md).

### Measurement prerequisite

No free, approved target is verified.
The source-owned customer `check` mode runs Ansible `--check --diff`.
It cannot measure the live plugin series.
No inspected admitted mode performs this measurement.
A successful check is not measurement acceptance.

Recommended next step: reserve an existing test box through its current owner.
Then review a bounded measurement mode through the existing runner.
Keep raw metrics on the test box.
Return only series counts and privacy results.
Keep Grafana export off during the first measurement.
The alternative is to wait for an approved test target to become free.

Do not use Haven for live measurements.
Do not allocate a box or resume the held Crabbox work.
Customer enrollment still needs Samuel's separate step 10 approval.
The Alloy pipeline, six alert rules, live series counts and silent-box test remain pending.

## 7. Where things are

- Decision page with the diagrams and the cost model: https://claude.ai/artifact/BP123FqSfVfK3XRBhpAfvR (source in the project files at `diagnostics-plugins/`).
- Plugin docs: `vendor/openclaw/docs/gateway/opentelemetry/` and `vendor/openclaw/docs/gateway/prometheus.md`.
- Earlier plan: [monitoring-plan.md](../plans/monitoring-plan.md), which already named `diagnostics-otel`, by config only.
- Samuel's rules that apply here: no host-specific monitoring routes, only the platform route. Spend alerts go by email. No customer data on a phone lock screen.
