# Grafana Cloud alerts

## Private fleet dashboard creation

Use `sudo -n platform-tofu apply tofu/grafana <installed commit> --fleet-dashboard-only`
for #2338. Verify the reviewed source, CI and the active gateway tools first.
Do not activate a shelf with unrelated changes. The console health endpoint
must be live before activating the new order runner.

Confirm that the private folder already exists and `managed-box-health` does
not. Inspect the saved plan before approving. The only permitted action is
creating `grafana_dashboard.fleet` in `arcforge-box`. No replacement, import,
output change or full stack marker update is allowed. Afterward read the
dashboard by UID, confirm its private folder and nine panels, and compare
with the existing measurements. If the outcome is uncertain, inspect the
dashboard and state before any retry. Never fall back to a full stack apply.

## Retire one fleet snapshot entry (#2338)

The installed, attended Samuel command is
`sudo -n platform-tofu apply tofu/grafana <installed commit> --fleet-retire-snapshot`.
Use the journal and source checks above. Verify inventory sync, the private
folder, permissions and the exact panel 9 A change independently before
confirmation. Never activate unrelated tool changes for this cut.

Compare the plan with the classic API response from `GET /api/dashboards/uid/:uid`
(schema 39 for revision 1). The viewer can render that same revision as schema
42 with extra defaults. Stop if the plan includes that migration.

Check the root folder and dashboard together. The connector may show only
the built-in admin on the folder. Check its direct editor and viewer grants
and verify the inherited service account against its folder-scoped permissions.
The gateway must match the complete reviewed roster, including the exact
service account and inheritance flags. Never accept counts alone.

The provider drops panel IDs and forces overwrite on update. The wrapper
checks a targeted plan against the complete revision 1 dashboard, checks
sharing and permissions, then repeats the checks after confirmation. It
sends one versioned save with overwrite disabled, checks revision 2 and
permissions, and applies only a targeted refresh-only plan matching that
change. The final target plan must be empty. The full stack marker stays
unchanged. On any refusal or uncertain response, inspect state, sharing,
revision and query before any further action. Never retry a write blindly.

## Long outage support alerts

After the same source checks, confirm the gateway inventory timestamp is
fresh, all expected IDs match the active managed list and two hours of
history are available. Check that the fleet group does not already exist.
Use `sudo -n platform-tofu apply tofu/grafana <installed commit> --fleet-alerts-only`.
Approve only a single new `grafana_rule_group.group["fleet"]` in
`arcforge-box`. Review both queries and the email route before approval.
Check both evaluations afterwards. This leaves the full stack marker alone.

## Key-date-only deployment

Use the fixed installed route when unrelated stack changes prevent a full apply:

- `2117 grafana-key-dates SHA` changes the severity of **Key past its date** so only recorded expiries page.
- `2117 grafana-key-dates-reconcile SHA` reads the retained attempt and live group. It never repeats a write.

For Samuel on the enrolled workstation, use the pinned hardware SSH profile
and the existing Staff Keycloak approval directly on the gateway:

- `sudo -n platform-role-direct grafana-key-dates SHA JOURNAL` asks for a fresh
  approval showing Grafana expiry paging, the gateway, the exact commit and journal.
- `sudo -n platform-role-direct grafana-key-dates-reconcile SHA JOURNAL` reads
  the existing provider receipt and live rules without starting another write.
- `sudo -n platform-role-direct status JOURNAL` reads the direct approval receipt.

Replace `SHA` with the full reviewed, CI-passing main commit installed on the
gateway and `JOURNAL` with the recorded deployment journal. Direct approval
uses the same fixed provider owner as the Arc/Haven commands. An interrupted
Grafana write is reconciled through the Grafana owner, never through a full
gateway role recovery.
First install the reviewed source with the attended full gateway role. This
installs both the register exporter and timer and the scoped Grafana writer.
Refresh the Haven client through its existing `openbao-operator-client-haven` owner.
Keep the Deploy record and independent review. A merge installs nothing.

The owner is `platform-reviewed-apply` with its shelf module `platform-grafana-key-dates`.
It uses the existing Grafana apply credential through its current custody owner.
It takes the existing `grafana` stack lock and shared gateway role lock.
It verifies the installed owner bytes, activated source receipt, and exact audited `secrets.tf` hash.
Before making a new change, it matches the two live key-date rules to the verified warning-only receipt from #2211.
It never changes Tofu state or advances the whole-stack applied floor.

The provider at 4.47.0 writes an entire rule group, not one nested label.
A targeted group plan would also carry an unrelated annotation change.
The maintained [provider source](https://github.com/grafana/terraform-provider-grafana/blob/v4.47.0/internal/resources/grafana/resource_alerting_rule_group.go)
uses Grafana's legacy provisioning API. This route reads that API for
comparison and uses the [versioned alert rules API](https://grafana.com/docs/grafana-cloud/learn-and-build/developer-resources/api-reference/http-api/alert-rules/)
to merge-patch the overdue rule's severity with its observed resource version.
It checks the fixed stack, folder, group, unique rule names and live UIDs.
It checks each target with an individual GET because group GET does not return stored provenance.
Both targets must have `api` provenance. A different value stops before any write.
It compares the individual rules with the group and the verified warning
receipt. The patch sends only the resource version and the severity template
of **Key past its date**.
It sends no provenance override and never writes the group, tokens, policy or IRM.
The two rules must use the existing policy tree, not rule-level notification settings.

The owner syncs the receipt directory and its parent before the first provider write.
The owner saves and syncs a root-only receipt before its single PATCH at
`/var/lib/platform-grafana-key-dates/expiry-paging-receipt.json`. It preserves
the previous `receipt.json` and reads the full group before and after changing
the severity template. Only the target label and server update timestamps may
differ. A lost response or mismatched readback requires reconciliation with the
original source. The receipt prevents further provider writes through this operation.

The owner saves the receipt and then sends a metadata-only patch with a
stale resource version. It requires the same live endpoint to reject it
as a stale write before sending any rule fields. It accepts the Kubernetes
stale-object response or Grafana's database conflict for the same rule and
the two exact versions. An accepted or uncertain probe leaves the receipt in
place for reconciliation. Storage that ignores the version stops here.

For [#2295](https://github.com/arcforgelabs/platform/issues/2295), the original
receipt on source `bfd585aac3a6f1c50f00af028871fabcb2f804f6` reached only
`version-probe`. The write requires that receipt and fresh direct Staff
Keycloak approval. The new reviewed source can make one recovery
attempt if both key-date rules and the versioned overdue rule still match
that receipt. The recovery probe uses `dryRun=All` and requires Grafana's
database conflict with both exact versions before the live severity patch.
The original receipt stays in place. The recovery has its own receipt
at `/var/lib/platform-grafana-key-dates/expiry-paging-2295-receipt.json`.
After that receipt exists, use the reconcile command with the recovery source.

The owner also
checks the full group around the write and reports unrelated drift separately
from a verified severity change.
After deployment, check live routing for a recorded expiry and a maintenance
reminder. Confirm that other critical rules retain their severity and that
only the expiry uses the phone route.

Focused proof: `python3 -I ansible/roles/gateway-runner/tests/test-platform-grafana-key-dates.py`.
The existing reviewed-apply test entrypoint also runs these cases in CI.


This stack is the rule engine and the router for Arc Forge's own alerts, on
Grafana Cloud stack `arcforgelabs`. Some hand-made parts are still outside it
(Not in this stack yet). Wazuh only detects. Grafana IRM pages
Samuel's phone for critical alerts, after the phone gate test below.

Design: "Grafana phone pager" (12 Nov 2026). It supersedes
[`docs/plans/monitoring-plan.md`](../../docs/plans/monitoring-plan.md).

The state is encrypted and the stack is class main: plan and apply only on
prod-forge-gateway with `sudo -n platform-tofu plan tofu/grafana` and
`sudo -n platform-tofu apply tofu/grafana <main commit>`, with a
journal ([tracking](../../docs/tracking.md)).

| File | What it holds |
|---|---|
| `security.tf` | Contact points, the notification tree, the security rules and the rule group for all folders |
| `irm.tf` | Grafana IRM: integration and escalation chain (Samuel's personal rules are hand-set, Phone hand steps). Off until `irm_enabled` |
| `sentry.tf` | Sentry data source and the console rules (Sentry gate below). Off until `sentry_enabled` |
| `keycloak.tf`, `health.tf`, `synthetic.tf` | Keycloak, host health and Synthetic Monitoring rules |
| `secrets.tf` | Key expiry rules from the secret register (Key expiry family below) |
| `alloy.tf` | One write-only push token per host for Grafana Alloy |
| `tests/irm.tftest.hcl`, `tests/secrets.tftest.hcl`, `tests/sentry.tftest.hcl` | Plan tests against a fake provider (`tofu test`, no credential) |

## Routing tree

```text
Grafana alert rule (label severity)
  |
  +-- severity=critical --> samuel-critical --> email
  |     group by alertname, rule_id, agent_name    + (irm_enabled) Grafana IRM integration
  |     wait 0s, group 1m, repeat 1h                 arcforge-critical
  |                                                    --> chain samuel-critical
  |                                                        0: notify Samuel, important
  |                                                        1: wait 15 min
  |                                                        2: repeat until acknowledged
  |                                                    --> his important rules:
  |                                                        critical push, wait 5 min, phone call
  +-- severity=high ------> samuel-high --> email "[high]"
  |     group by alertname, wait 30s, group 5m, repeat 12h
  +-- severity=warning ---> samuel-high --> email "[warning]"
  |     group by alertname, wait 5m, group 1d, repeat 1d
  +-- no severity label --> root route: samuel-high
        (severity=info, "New purchase", falls here: email "[info]")
```

## Grafana Cloud spend

Grafana Cloud Pro includes 10,000 metric series. Each 1,000 more cost US$6.50
a month. At one included sample per minute, the higher monthly 95th
percentile of active series and samples per minute sets the bill. Grafana Cloud has no
self-serve spend cap, so two guards stand in for one:

- Alerts in `security.tf`. High alerts go to email.
  "Grafana Cloud live usage near allowance" checks active series and the
  15-minute average samples per minute against `var.series_budget` for
  15 minutes. A missing feed also warns. Aim to stay below 9,000 on both.
  "Grafana Cloud allowance exceeded" warns on any month-to-date overage
  across products or missing overage data. It can persist after recovery.
  The other email alerts are
  "Grafana Cloud series near allowance" (billed series over
  `var.series_budget`) and "Grafana Cloud overage growing" (the month's
  overage is over `var.overage_warn_usd` and rose more than US$1 in 6 hours).
  One is critical (phone), at Samuel's request (17 Nov 2026):
  "Grafana Cloud spend over limit" (plan `var.plan_usd` plus overage is over
  `var.spend_page_usd`, US$120). Acknowledge it in IRM after you act; it
  stays above the limit until the month resets.
- A `sample_limit` on every Alloy scrape
  (`ansible/roles/security-agent/files/alloy`). A scrape over its limit
  fails, and "Alloy scrape failing" names the box and the job.

When one fires:

1. Find the source: in Explore, `sort_desc(count by (job, host) ({collector="alloy"}))`
   on `grafanacloud-prom`. Check `count_over_time(up[1h])` for extra scrapes.
   On `grafanacloud-usage`, compare `grafanacloud_instance_active_series`
   and `grafanacloud_instance_samples_per_second * 60` with the month's
   `grafanacloud_org_metrics_billable_series`. Check the last 72 hours
   and the next full invoice before counting savings.
2. Cut it at the source in the Alloy files (a keep rule or a longer scrape
   interval), by pull request, then a security-agent role run.
3. Adaptive Metrics recommendations are a second step, reviewed against the
   alert rules. Do not use "Apply all".

## Severities

| Severity | Means | Reaches | Set where |
|---|---|---|---|
| critical | Act now: a possible break-in, the alert path is down, or secrets are not served | Email now; phone push and call through IRM after the gate test | Wazuh: level 15 and group `arcforge_critical` (`ansible/roles/wazuh-manager/files/rules`). Other rules: the `severity` label in this stack |
| high | Look today | Email, repeat every 12 hours | Wazuh: level 12 or more. Other rules: the label |
| warning | Look this week (bill, swap, CPU) | One email a day | The label |

Example: a change to `/etc/sudoers`, `/etc/sudoers.d/` or an operator trust file
(`*.authorized_keys` under `/etc/arcforge/platform`) on prod-forge-gateway is
Wazuh rule 100314, critical. The same change on another host is rule 100310,
high. Every reviewed sudoers change on the gateway also pages, so batch those
role runs with Samuel.

## Key expiry family

Upcoming key dates and overdue maintenance dates send daily warning email.
A recorded expiry that has passed uses the critical phone route. The source is
[`docs/secrets/register.toml`](../../docs/secrets/register.toml). A daily
timer on prod-forge-gateway (gateway-runner role) writes
`/var/lib/arcforge/metrics/secret_register.prom`, and Alloy sends it. See
[the secret register](../../docs/secrets/README.md#alerts).

| Rule (folder `arcforge-security`) | Severity | Fires when |
|---|---|---|
| Key due within 30 days | warning: email once a day, no page | A row's next date is 30 days away or less, and has not come |
| Key past its date | Critical pager for `expires`; daily warning email for other fields | The reported date has come (00:00 UTC on that date) |
| Key register not read | high | The last complete read is more than 2 days old, or the gateway's Alloy reports and no register series exists |

The alert text holds labels only: key id, vendor, owner, why (the date
field) and date. The runbook is the secret register README.

"Key register not read" has the no-data state OK. Its query finds a timer
that never started. The second half of the query is 1 while the gateway's
Alloy sends `up`. A no-data state of Alerting would also fire each time the
gateway's Alloy is silent. "Host silent" (high, 15 minutes) and "Gateway
silent" (critical, 5 minutes, security.tf) already cover that. It would
also fire before Alloy runs on the gateway (Deploy #728). So a silent
gateway pages once, and this rule waits for Alloy.

A row changes in Grafana only after a gateway-runner role run copies the new
register. At UTC midnight the exporter reports a recorded expiry ahead of
any earlier maintenance date. It still publishes one series per dated row.
The source alert clears after an updated register reaches Grafana. Existing
IRM groups may still need acknowledgement and closure.

The `old-gateway-keys` retirement review remains open in #231 with no reminder
date. The `linode-stack-tokens` reminder tracks the verified expiry of the old tokens.

## OpenBao family

Each live OpenBao host pushes its own `up{job="openbao"}` series through
Alloy, so a box that is off loses the series instead of reporting `up = 0`.
A rule over that series alone then has no row for the missing host and
stays Normal. "OpenBao host silent" (`security.tf`) keeps an expected row
for each of the six live hosts, taken from `var.alloy_hosts`, and pages
when a host has sent no `up` sample for 5 minutes, naming the host. The
restore-drill host is not in `var.alloy_hosts`, so it never pages here.
A host that still reports with `up = 0` is "OpenBao down" (critical,
3 minutes), not this rule. "Host silent" (high, 15 minutes) is the
generic backstop email for any host that goes quiet; the 5-minute
critical page here fires first for an OpenBao host, as "Gateway silent"
does for the gateway.

| Rule (folder `arcforge-security`) | Severity | Fires when |
|---|---|---|
| OpenBao host silent | critical | A live OpenBao host has sent no `up{job="openbao"}` sample for 5 minutes |
| OpenBao down | critical | A host reports `up = 0` for 3 minutes |
| OpenBao sealed | critical | A host reports `vault_core_unsealed = 0` for 2 minutes |
| OpenBao no active node | critical | No production voter reports `vault_core_active = 1` for 2 minutes |

## IRM gate

| Variable | Default | Use |
|---|---|---|
| `irm_enabled` | `true` (since Order step 10) | False: the plan creates no IRM resource and adds no `oncall` block. `samuel-critical` sends email only. Set it false to turn the pager off. |
| `irm_username` | `""` | Samuel's Grafana login. It is not secret, but it stays out of git like `samuel_email`. The plan stops when `irm_enabled` is true and this is empty. |

Samuel places `TF_VAR_irm_username` from his workstation, as for
`TF_VAR_samuel_email`. He copies his login, then runs
`scripts/gateway/place-copied plan/grafana.env TF_VAR_irm_username`. He runs it
again for `apply/grafana.env`. `place-key` accepts this name only in those two
files. The gateway takes the new name only after a gateway-runner role run
installs the new `place-key` (Order, step 6).

The first plan after this change merges is not empty, even with the gate off.
It has two expected changes, and no other:

- `grafana_notification_policy.root`: a new route for `severity=warning`.
- `grafana_contact_point.samuel_high`: the email subject shows the alert's own
  severity.

Put both on the journal. If the key expiry family (`secrets.tf`) merged
before that plan, `grafana_rule_group.group["security"]` also gets its three
new rules, and the other rules do not change. Any other change is drift: stop
and ask Samuel.

`irm_integration_url` is removed. The `oncall` block of `samuel-critical` now
reads the link of the `arcforge-critical` integration. The link stays in the
encrypted state. A plan shows it as sensitive. An old
`TF_VAR_irm_integration_url` line in `grafana.env` does nothing.

### Auto-resolve and grouping

An event rule such as "Wazuh critical event" counts lines in a 5-minute
window. So Grafana sends "resolved" about 5 minutes after a one-off event. If
IRM resolved the page on that, the chain would stop before Samuel saw it.

Two stock settings keep the page open until Samuel acknowledges:

- The `oncall` block of `samuel-critical` sends IRM no resolved message
  (`disable_resolve_message`).
- The resolve template of the integration is never true.

The email still shows "resolved". Nothing resolves an IRM alert group from the
source. Samuel resolves each group by hand when he has dealt with it.

The grouping key is the Grafana group key plus the earliest `startsAt` of the
alerts in the notification. So:

- Repeat notifications of one firing go to one IRM group. They do not page
  again.
- A new firing after Grafana resolved the old one opens a new group. It pages,
  also when Samuel acknowledged the old group and did not resolve it.
- A new event while the Grafana alert still fires joins the open group. It
  does not page again. The email shows it.

Cost: a state rule (for example "OpenBao down") that recovers before Samuel
acknowledges keeps paging until he acknowledges. The email shows "resolved".
This is on purpose: a missed page costs more than a page for a fault that has
gone.

The phone push, SMS and call titles hold labels only: alert name, rule id and
agent. `rule_description` can hold user names, addresses and customer account
ids. A push goes through the phone vendor's push service. The full text stays
in Grafana, the IRM app and the email.

### Triage gateway SSH and admin-access changes

In signed-in IRM, open the alert group and read **triage** in its annotations.
For `prod-forge-gateway` rules `100300` and `100314`, **Open Wazuh evidence**
opens Grafana Explore filtered to the rule and host. It starts with the last
hour; for an older page, use the alert's firing time to select the five minutes
before it fired and check each event in the group.

- **100300 — operator SSH sign-in:** Compare the accepted `sshd` connection to
  the originating order and the gateway job receipt. A matching account,
  address or time does not prove authorization.
- **100314 — admin-access file change:** Compare the observed path, change
  type and available hashes with the file changes expected from the reviewed
  source or plan and the gateway receipt. Leave the match unverified if the
  evidence does not identify the exact change.

The [gateway journal guide](../../docs/gateway-operator-route.md) lists
`job-journal-read` and `job-read` for an authorized operator. Use the journal's
order link and the receipt's reviewed commit to locate the request and
reviewed changes. The current alert does not authenticate that association and
does not attach an individual job receipt. Treat each event separately.

This context changes no severity, routing, grouping or escalation. It is not
included in the phone push, SMS or call template. After deployment, check a
test payload for both rules in signed-in IRM on a phone: verify the annotation
and evidence link, including a group with distinct descriptions. Check that
the lock screen shows no added event details.

## Permissions

IRM resources need IRM roles on the existing Grafana service account `tofu-grafana-apply`
(`grafana-tokens` in [`docs/secrets/register.toml`](../../docs/secrets/register.toml)).
No new key. Do not give it more than this list:

| Role | For |
|---|---|
| Integrations Editor | `grafana_oncall_integration` and its default route |
| Escalation Chains Editor | `grafana_oncall_escalation_chain`, `grafana_oncall_escalation` |
| User Settings Admin | `data.grafana_oncall_user` (the chain pages Samuel by this user) |

Samuel adds these roles in the Grafana console before the first plan with
`irm_enabled = true`. A missing role can show at plan (the user lookup, and
the refresh after the first apply) or at apply (create). If a plan or apply
asks for a role not in this list, stop and ask Samuel. Do not widen the
account to get past the refusal.

### Read-only plan login

`plan/grafana.env` holds its own Grafana Cloud access policy token
(`grafana-plan-cloud-read` in the register). Without it, `tofu-plan-grafana`
stops at `data.grafana_cloud_stack.this`. The apply token in
`apply/grafana.env` never goes into the plan file (`place-key --copy`
refuses it).

The plan file has no stack service account token yet
(`grafana-plan-stack-read` in the register). Without it, the plan stops at
`data.grafana_oncall_user.samuel` ("missing a configuration for the OnCall
API", #1867) and cannot read any stack resource. Until that token is made,
a journal takes its `tofu/grafana` counts from `1191 tofu-count-grafana SHA`
(apply keys, addresses and counts only, never an apply), then runs
`1118 tofu-apply-grafana SHA <add> <change>` on those counts.

### Read-only stack login

Not made yet (`grafana-plan-stack-read`). Before anyone makes it, an agent
finds by pull request the narrowest stack roles that read alerting, folders
and the IRM user, integration and chain. Permissions above names User
Settings Admin for the user lookup; a reader role that is enough replaces
it. Then: a stack service account `tofu-grafana-plan` with those roles, a
token that expires in 12 months, `place-key plan/grafana.env GRAFANA_AUTH`,
the register row to `live`, and `tofu-plan-grafana <main commit>` in
place of the count.

| # | Who | Step |
|---|---|---|
| 1 | Arc (browser, `/desktop` on a seat where Samuel is signed in to Grafana Cloud) | Grafana Cloud portal, Administration, Access policies: new policy `tofu-grafana-plan`, realm the organization (the Cloud API reads the stack and its access policies there), scopes `stacks:read`, `accesspolicies:read` and `stack-plugins:read` only. Add a token `tofu-grafana-plan` that expires in 12 months |
| 2 | Arc | From the seat clipboard: `xclip -o -selection clipboard \| ssh prod-forge-gateway sudo -n place-key plan/grafana.env GRAFANA_CLOUD_ACCESS_POLICY_TOKEN`. Then clear the clipboard |
| 3 | Agent | A pull request moves the register row to `live`, with `made` and `expires` |
| 4 | Arc | `tofu-plan-grafana <main commit>` reads the stack. If the plan asks for a scope not in step 1, stop and ask Samuel. Do not widen the policy |

## Order

| # | Who | What |
|---|---|---|
| 1 | Samuel | Silence "No Wazuh alerts in Loki" in the Grafana app, with a fixed expiry of about 7 days. The rule stays. |
| 2 | Agent | Close Deploy #975. Then finish Deploy #728 (Wazuh manager, agents and Alloy). Run #728 on a commit that contains this change, or do step 3 after it. Accept #728 only when both agents are active, Loki has `{source="wazuh"}` lines and Alloy metrics come from 3 hosts. Samuel then removes the silence. |
| 3 | Agent | After this change merges: `sudo -n platform-wazuh manager <merge commit>`, then `sudo -n platform-wazuh agents prod-forge-gateway <merge commit>`, with a journal. This puts rule 100314 on wazuh-1 and the gateway file watch on the gateway. Skip it if #728 ran on a commit that contains this change. |
| 4 | Agent | The code is in: the OpenBao boxes are in `security_agents` and `var.alloy_hosts`, and the tailnet lets the unseal box send agent events to wazuh-1. One journal, in this order: `tofu/tailscale` apply (one grant change), `tofu/grafana` apply (new Alloy tokens only), a gateway role run (the new operator jobs), then `wazuh-agent-openbao SHA` and `wazuh-agent-openbao-unseal SHA`. Voters `-2` and `-3` get their agents run after Deploy #1118 builds them. Accept when each box shows in `agent_control -l`, `up{job="openbao"}` is 1 for it, and `free -m` on the unseal box (1 GB, no swap) leaves at least 200 MB available. Until then, 3 of the 9 critical rules are blind: "OpenBao down", "OpenBao sealed" and "OpenBao audit write failure". |
| 5 | Agent | Done in code: `platform-wazuh alloy-pause` (Arc: `wazuh-alloy-pause`) stops Alloy on wazuh-1 for a fixed 20 minutes. wazuh-1's own timer starts it again. 20, not 15: the rule counts 15 minutes of lines, and Alloy sends the missed lines when it starts, so a 15-minute pause can end before the rule fires. Gate test 6 uses it. |
| 6 | Agent | Run the gateway-runner role on the merge commit (`sudo -n platform-role-self <merge commit>`), with a journal. This installs the new `place-key`, which accepts `TF_VAR_irm_username`. |
| 7 | Agent | Watch the Wazuh high and critical volume by email for 24 hours. Include the gateway file watch (see below). |
| 8 | Samuel | On the billing page of the stack, confirm that the IRM users included in Pro cover him. Add the IRM roles above. Done 12 Nov 2026: Cloud Pro includes 3 Grafana and IRM users (US$0 extra for him), and the roles are on `tofu-grafana-apply`. |
| 9 | Samuel | Phone hand steps below. Then place `TF_VAR_irm_username` (IRM gate above). |
| 10 | Agent | A pull request sets `irm_enabled = true`. Plan by hand, then apply, with a journal. |
| 11 | Samuel and agent | Gate tests 1 to 14 below, on the same journal. Do not call the pager live before each of these lines passes, the OpenBao lines too. Gate tests 15 to 17 are for the key family (step 15). |
| 12 | Agent | Key expiry family. Before its first apply: the rows past their date (Key expiry family above) get their work and new dates by pull request. The current register may already contain expired dates. Those reminders use the critical pager when IRM is enabled. |
| 13 | Agent | Needs Alloy on the gateway (Deploy #728, step 2). Without it, the register series never reach Grafana and no key rule fires. |
| 14 | Agent | After the key expiry change merges, run the gateway-runner role on the merge commit (`sudo -n platform-role-self <merge commit>`), with a journal. It installs the reader, the register copy and the timer, and the timer refreshes the register within minutes. Do this before step 15, or "Key register not read" fires. Each later register change also needs a role run before Grafana sees it. If Alloy's folder came after the role run, the reader skips until the next role run: that run sees no output file and restarts the timer. |
| 15 | Agent | Plan `tofu/grafana` by hand, then apply, with a journal. The plan adds the three key rules. If no `tofu/grafana` apply ran since #1101, it also has the two IRM gate changes. Any other change is drift. Then gate tests 15 to 17. |

Expected high emails from the gateway file watch (rule 100312):

- A gateway role run on a new commit rewrites
  `/etc/arcforge/platform/box-users-sync.ref`.
- A role run that changes any gateway tool adds a new tool shelf, one file
  for each tool (about 35), under `/opt/platform-tools/releases/<id>`, and
  moves `/opt/platform-tools/current`. A run with no tool change adds none.
- To turn the order runner on or off changes
  `/etc/arcforge/platform/order-runner.enabled`.
- A role run that brings a register change rewrites
  `/etc/arcforge/platform/secret-register.toml`. The first one (step 14)
  also adds `platform-secret-register`, its two units and the
  `timers.target.wants` link under `/etc/systemd/system`.

These files are watched on purpose. Do not ignore them.

Not watched: the daily register read writes only
`/var/lib/arcforge/metrics/secret_register.prom`. No file watch covers
`/var/lib/arcforge`, so the daily read sends no email. Its service runs as a
dynamic user, so it adds no line to `/etc/passwd` or `/etc/group`.

## Phone hand steps (Samuel, about 10 minutes)

1. Install the Grafana IRM app from the App Store or Google Play.
2. Sign in to stack `arcforgelabs` with your own Grafana login.
3. Allow notifications. On iPhone, also allow Critical Alerts.
4. In the app settings, turn on "Override Do Not Disturb" for important notifications.
5. In your IRM profile, add your phone number and verify it (for the phone call step).
6. Send the in-app test notification, with Do Not Disturb on. It must arrive.
7. Set your important notification rules on the IRM web page (your user page, Important notifications): critical push ("Mobile push important"), wait 5 minutes, phone call. They are not code: the provider manages personal rules only with a separate IRM API token, and Samuel chose no new key for them (17 Nov 2026). The phone app cannot delete a step; use the web page.
8. After the apply, check the important list again. It must be exactly: critical push, wait 5 minutes, phone call (gate test 2).
9. After each page: acknowledge it to stop the chain. When you have dealt with it, resolve the alert group in the app. Nothing resolves it for you.

## Gate test

Record each line on one journal.

| # | Test | Pass when |
|---|---|---|
| 1 | `tofu test`, and a plan with `irm_enabled = false` | No IRM resource and no `oncall` block. Only the two expected changes (IRM gate), and the three key rules if `secrets.tf` merged first |
| 2 | After the apply with `irm_enabled = true`, read the chain `samuel-critical` and Samuel's important rules in IRM | Chain: notify Samuel (important), wait 15 minutes, repeat. Rules: critical push, wait 5 minutes, phone call. Exactly this order |
| 3 | List the Grafana Alerting contact points, then plan again | The only receiver with an `oncall` block is `samuel-critical`, and the plan is empty. If IRM made a contact point or route of its own, import it and remove it by pull request, like `samuel-email` |
| 4 | In-app test notification, with Do Not Disturb on | It arrives and makes a sound |
| 5 | One safe Wazuh critical event: a reviewed sudoers change on the gateway (rule 100314) | Push in about 1 minute. Email too |
| 6 | Stop Alloy on wazuh-1 with the job from Order step 5 (`wazuh-alloy-pause`, 20 minutes). Do not do it by hand | "No Wazuh alerts in Loki": push and email, 10 to 17 minutes after the stop. "Host silent" for wazuh-1 also sends a high email. Both resolve after Alloy starts again |
| 7 | Leave the page from test 5 unacknowledged | Phone call at about 5 minutes. Still escalating after 15 minutes, after Grafana sent "resolved". Record how many rounds the repeat step makes before IRM stops it |
| 8 | Acknowledge in the app | The chain stops. No more push or call |
| 9 | Do not resolve the group from test 8. Wait until the email shows "resolved". Then send the same event again | A new page arrives in a new alert group |
| 10 | Acknowledge and resolve the group from test 9. Send the same event again | A new page arrives |
| 11 | Read the lock screen | Labels only: alert name, rule id, agent. No user name or address |
| 12 | A warning rule fires | One email marked `[warning]`, not `[high]` |
| 13 | The OpenBao family, after Order step 4: one safe OpenBao critical alert. Samuel approves the method first. Never seal or stop the live OpenBao | Push and email |
| 14 | Phone call to Samuel's Australian number (test 7) | The call arrives. If not, IRM does not cover his number: record it and ask Samuel |
| 15 | Key family: the first register read after the role run (Order step 14). In Grafana Explore, query `arcforge_secret_register_rows` and `arcforge_secret_register_last_run_timestamp_seconds` for host `prod-forge-gateway` | The rows equal the count from `expiry-watch --check` at that commit. The last run is less than 1 hour old. `arcforge_secret_next_date_timestamp_seconds` has only the labels id, vendor, owner, kind, state, why and date (and the Alloy labels) |
| 16 | A real row with a next date 30 days away or less. If none exists at test time, do test 17 with a date 10 days ahead first | One `[warning] Key due within 30 days` email that names the key id, owner, why and date |
| 17 | A forced near date: a pull request adds `check_by` with the day before the test to one live row that Samuel chooses (an early check of that key), then a role run. Then revert it by pull request and run the role again | "Key past its date" about 10 minutes after the first read: warning email only, even with IRM on. Confirm severity warning and no new IRM group. Expect warning email once a day until the second role run. Then the alert resolves in Grafana |

## Sentry gate

Samuel chose on 14 November 2026: console errors go to Sentry, and Grafana
reads Sentry and sends the alerts. The console side is `ui/worker/errors.ts`
and `tofu/console` `sentry_dsn`. This stack adds, when `sentry_enabled` is
true:

| Part | What it does |
|---|---|
| Plugin `grafana-sentry-datasource` | The official Sentry data source, from the Grafana catalogue (`sentry_plugin_version`) |
| Data source `Sentry` (uid `arcforge-sentry`) | Reads organisation `arcforgelabs` with a read-only token |
| Folder `arcforge-console`, rule "Console error" | A console issue Sentry first saw in the last 15 minutes, not a purchase notice: `high`, email |
| Rule "New purchase" | A paid order: the console Worker sends one Sentry message per order (tag `notice:purchase`, plan and live/test mode only). `info`, email by the root route |
| Rule "Sentry use past the upgrade line" | More than 2,500 errors kept in 30 days, all projects: `warning`. Samuel's rule: then ask to move to the Sentry Team plan |

Order (one journal, after this change merges):

| # | Who | Step |
|---|---|---|
| 1 | Arc (browser) | In Sentry, make project `console` (platform JavaScript React, team `arc-forge-labs`). Copy its numeric id and its address (Settings, Client Keys). Neither is secret |
| 2 | Arc (browser) | In Sentry: Settings, Developer Settings, Custom Integrations, new internal integration `Grafana`, Read on Project, Issue & Event and Organization only. Make a token. Place it with `place-key plan/grafana.env TF_VAR_sentry_read_token` and the same for `apply/grafana.env` (64 hex, or with the `sntryi_` prefix; needs a gateway-runner role run on the merge commit for the new `place-key`). Record row `sentry-grafana-read` |
| 3 | Samuel (console click) | Grafana Cloud portal: the access policy of `GRAFANA_CLOUD_ACCESS_POLICY_TOKEN` adds `stack-plugins:read` and `stack-plugins:write`. Same token, no new key |
| 4 | Samuel (console click) | Grafana: service account `tofu-grafana-apply` adds the role Data sources Writer. No new key |
| 5 | Agent | A pull request sets `sentry_enabled = true` and `sentry_console_project_id`, and `tofu/console` `sentry_dsn`. Plan here: expected 4 add (plugin, data source, folder, rule group), nothing else |
| 6 | Arc | Apply `tofu/grafana`, then `tofu/console` (its plan: the Worker gets `SENTRY_DSN`) |
| 7 | Samuel and Arc | Test: in the console, open a page that throws a test error (or let Arc run one from the browser console). Sentry shows one issue in `console` with no email, cookie or query string. Within 20 minutes a `[high] Console error` email arrives |

Undo: `sentry_enabled = false` and empty `sentry_dsn`, plan and apply both
stacks. Then delete the integration token in Sentry.

## Retire after phone test

`arcforgelabs/alerts` holds the old GitHub-issue alerts and
`alert-deadman.yml`. Samuel chose to archive it after the phone gate test
passes. Never delete it. Fold nothing from it into this stack.

After the gate test, and only with Samuel's order:

1. Disable `alert-deadman.yml`.
2. Close the stale alert issues with a reason.
3. Close #44 and #1 as retired with the dead-man.
4. Archive the repository.

## Not in this stack yet

- Incident steps after a critical alert: on the decision card "Which agent
  may prepare incident steps after a critical alert?" (12 Nov 2026) Samuel
  chose "Own security box, after phone test". Nothing is built for it here,
  and the page never waits for that agent.
- A heartbeat for the Grafana-to-IRM hop. The Grafana Alerting integration
  type has none; it needs a separate IRM Webhook integration and an
  always-firing rule.
- A dark-host rule for every enrolled host. "Host silent" covers only a host
  that reported once. The OpenBao boxes report after Order step 4.
- Hand-made Grafana parts: contact point `samuel-email` and receiver `empty`.
  Import them, then remove them by code with a journal.
- The Knowledge Graph (Asserts) rules in folder `alerting-tprwygwwerdz`. They
  route at rule level to the `grafana-insight-processor` webhook and skip the
  routing tree of this stack. They do not page Samuel. Turning the app off
  needs his decision.
- Australian cover for IRM SMS and phone calls is not confirmed. Gate test 14
  shows it.

## Box status (console online light)

`alloy.tf` gives each managed box (unless its customer file sets
`box_status: false`, `customers/README.md`) an Alloy push token, and makes
`box-status-read`: `metrics:read` with a label policy on
`{collector="alloy-status"}`, for the console Worker (output
`box_status_read`, placed by `platform-console box-status-values`). Two
series a box, about US$0.013 a month. These series stay out of the internal
host rules (Host silent pages a phone; customer boxes must not).

A box that the order runner builds gets its token in the build, with no hand
apply (Samuel's card, 25 November 2026). At stage 8, before the role run, the
runner plans this stack at its live code (the last applied commit) with the
newest customer files. The plan targets only
`grafana_cloud_access_policy_token.alloy["prod-gw-<box>-01"]`, and the runner
applies it only when that one create is the whole plan
(`check_grafana_plan`). `platform-tofu` admits no other `tofu/grafana` plan
for the runner. The role run then places the token on the box. A box from a
person-written customer file still needs a `tofu/grafana` apply.

## Alert links after the December 29 rollout

At 03:45 UTC on December 29, 2026, 22 alert IDs changed owners as the
provider updated the health and security lists by position (#2828).
Older messages and bookmarks can open another rule. A notification sent
during the change can contain both IDs. Find the alert by its exact name
in Grafana and verify its folder and labels before acting. Avoid the old
view and silence links. Use the [incident mapping](tests/alert-uids-2026-12-29.csv)
to trace history. Blank fields mean the name or ID was new.

Keep the [current IDs](alert-uids.tf) stable by group and name. Allocate a
fresh ID for a new rule. Never reuse a retired ID. The dated test fixture
records the rollout and must stay independent of the configuration.
Review any rename or removal explicitly. For the initial pins, require
a native plan showing no changes. Stop if any rule or other resource changes.
