# Grafana Cloud alerts

Related: [arcforgelabs/platform#155](https://github.com/arcforgelabs/platform/issues/155),
[arcforgelabs/platform#185](https://github.com/arcforgelabs/platform/issues/185).

This stack is the rule engine and the router for Arc Forge's own alerts, on
Grafana Cloud stack `arcforgelabs`. Some hand-made parts are still outside it
(Not in this stack yet). Wazuh only detects. Grafana IRM pages
Samuel's phone for critical alerts, after the phone gate test below.

Design: "Grafana phone pager" (12 Nov 2026). It supersedes
[`docs/plans/monitoring-plan.md`](../../docs/plans/monitoring-plan.md).

The state is encrypted and the stack is class main: plan and apply only on
prod-forge-gateway with `sudo -n platform-tofu plan|apply tofu/grafana`, with a
Deploy record ([tracking](../../docs/tracking.md)).

| File | What it holds |
|---|---|
| `security.tf` | Contact points, the notification tree, the security rules and the rule group for all folders |
| `irm.tf` | Grafana IRM: integration, escalation chain, Samuel's personal rules. Off until `irm_enabled` |
| `keycloak.tf`, `health.tf`, `synthetic.tf` | Keycloak, host health and Synthetic Monitoring rules |
| `alloy.tf` | One write-only push token per host for Grafana Alloy |
| `tests/irm.tftest.hcl` | Plan tests against a fake provider (`tofu test`, no credential) |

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
  |     group by alertname, wait 5m, group 24h, repeat 24h
  +-- no severity label --> root route: samuel-high
```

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

## IRM gate

| Variable | Default | Use |
|---|---|---|
| `irm_enabled` | `false` | False: the plan creates no IRM resource and adds no `oncall` block. `samuel-critical` sends email only. |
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

Put both on the Deploy record. Any other change is drift: stop and ask Samuel.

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

## Permissions

IRM resources need IRM roles on the existing Grafana service account
(`grafana-tokens` in [`docs/secrets/register.toml`](../../docs/secrets/register.toml)).
No new key. Do not give it more than this list:

| Role | For |
|---|---|
| Integrations Editor | `grafana_oncall_integration` and its default route |
| Escalation Chains Editor | `grafana_oncall_escalation_chain`, `grafana_oncall_escalation` |
| User Settings Admin | `data.grafana_oncall_user` and Samuel's `grafana_oncall_user_notification_rule` rows |

Samuel adds these roles in the Grafana console before the first plan with
`irm_enabled = true`. A missing role can show at plan (the user lookup, and
the refresh after the first apply) or at apply (create). If a plan or apply
asks for a role not in this list, stop and ask Samuel. Do not widen the
account to get past the refusal.

## Order

| # | Who | What |
|---|---|---|
| 1 | Samuel | Silence "No Wazuh alerts in Loki" in the Grafana app, with a fixed expiry of about 7 days. The rule stays. |
| 2 | Agent | Close Deploy #975. Then finish Deploy #728 (Wazuh manager, agents and Alloy). Run #728 on a commit that contains this change, or do step 3 after it. Accept #728 only when both agents are active, Loki has `{source="wazuh"}` lines and Alloy metrics come from 3 hosts. Samuel then removes the silence. |
| 3 | Agent | After this change merges: `sudo -n platform-wazuh manager <merge commit>`, then `sudo -n platform-wazuh agents prod-forge-gateway <merge commit>`, with a Deploy record. This puts rule 100314 on wazuh-1 and the gateway file watch on the gateway. Skip it if #728 ran on a commit that contains this change. |
| 4 | Agent | A pull request enrols `prod-forge-openbao` and `prod-forge-openbao-unseal`: agent (`security_agents`) and Alloy (`var.alloy_hosts`). Then an apply and an agents run, with a Deploy record. Until then, 3 of the 9 critical rules are blind: "OpenBao down", "OpenBao sealed" and "OpenBao audit write failure". The unseal box has no rule at all. |
| 5 | Agent | A pull request adds a reviewed job that stops Alloy on wazuh-1 for a fixed 15 minutes, then starts it again (for example a `platform-wazuh` subcommand). No such job exists now. Gate test 6 needs it. |
| 6 | Agent | Run the gateway-runner role on the merge commit (`sudo -n platform-role-self <merge commit>`), with a Deploy record. This installs the new `place-key`, which accepts `TF_VAR_irm_username`. |
| 7 | Agent | Watch the Wazuh high and critical volume by email for 24 hours. Include the gateway file watch (see below). |
| 8 | Samuel | On the billing page of the stack, confirm that the IRM users included in Pro cover him. The expected extra cost is US$0, but this is not confirmed. Add the IRM roles above. |
| 9 | Samuel | Phone hand steps below. Then place `TF_VAR_irm_username` (IRM gate above). |
| 10 | Agent | A pull request sets `irm_enabled = true`. Plan by hand, then apply, with a Deploy record. |
| 11 | Samuel and agent | Gate test below, on the same Deploy record. Do not call the pager live before every line passes, the OpenBao lines too. |

Expected high emails from the gateway file watch (rule 100312):

- A gateway role run on a new commit rewrites
  `/etc/arcforge/platform/box-users-sync.ref`.
- The same run changes each script it updates under `/usr/local/sbin` or
  `/usr/local/libexec/platform-runner`.
- To turn the order runner on or off changes
  `/etc/arcforge/platform/order-runner.enabled`.

These files are watched on purpose. Do not ignore them.

## Phone hand steps (Samuel, about 10 minutes)

1. Install the Grafana IRM app from the App Store or Google Play.
2. Sign in to stack `arcforgelabs` with your own Grafana login.
3. Allow notifications. On iPhone, also allow Critical Alerts.
4. In the app settings, turn on "Override Do Not Disturb" for important notifications.
5. In your IRM profile, add your phone number and verify it (for the phone call step).
6. Send the in-app test notification, with Do Not Disturb on. It must arrive.
7. After the apply, check your important notification rules. They must be exactly: critical push, wait 5 minutes, phone call. Other important rules are not code. Import them and remove them by pull request.
8. After each page: acknowledge it to stop the chain. When you have dealt with it, resolve the alert group in the app. Nothing resolves it for you.

## Gate test

Record each line on one Deploy record.

| # | Test | Pass when |
|---|---|---|
| 1 | `tofu test`, and a plan with `irm_enabled = false` | No IRM resource and no `oncall` block. Only the two expected changes (IRM gate) |
| 2 | After the apply with `irm_enabled = true`, read the chain `samuel-critical` and Samuel's important rules in IRM | Chain: notify Samuel (important), wait 15 minutes, repeat. Rules: critical push, wait 5 minutes, phone call. Exactly this order |
| 3 | List the Grafana Alerting contact points, then plan again | The only receiver with an `oncall` block is `samuel-critical`, and the plan is empty. If IRM made a contact point or route of its own, import it and remove it by pull request, like `samuel-email` |
| 4 | In-app test notification, with Do Not Disturb on | It arrives and makes a sound |
| 5 | One safe Wazuh critical event: a reviewed sudoers change on the gateway (rule 100314) | Push in about 1 minute. Email too |
| 6 | Stop Alloy on wazuh-1 for 15 minutes with the job from Order step 5. Do not do it by hand | "No Wazuh alerts in Loki": push and email |
| 7 | Leave the page from test 5 unacknowledged | Phone call at about 5 minutes. Still escalating after 15 minutes, after Grafana sent "resolved". Record how many rounds the repeat step makes before IRM stops it |
| 8 | Acknowledge in the app | The chain stops. No more push or call |
| 9 | Do not resolve the group from test 8. Wait until the email shows "resolved". Then send the same event again | A new page arrives in a new alert group |
| 10 | Acknowledge and resolve the group from test 9. Send the same event again | A new page arrives |
| 11 | Read the lock screen | Labels only: alert name, rule id, agent. No user name or address |
| 12 | A warning rule fires | One email marked `[warning]`, not `[high]` |
| 13 | The OpenBao family, after Order step 4: one safe OpenBao critical alert. Samuel approves the method first. Never seal or stop the live OpenBao | Push and email |
| 14 | Phone call to Samuel's Australian number (test 7) | The call arrives. If not, IRM does not cover his number: record it and ask Samuel |

## Retire after phone test

`arcforgelabs/alerts` holds the old GitHub-issue alerts and
`alert-deadman.yml`. Samuel chose to archive it after the phone gate test
passes. Never delete it. Fold nothing from it into this stack.

After the gate test, and only with Samuel's go:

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
- A dark-host rule for every enrolled host. The OpenBao boxes do not report
  yet (Order, step 4).
- Hand-made Grafana parts: contact point `samuel-email` and receiver `empty`.
  Import them, then remove them by code with a Deploy record.
- The Knowledge Graph (Asserts) rules in folder `alerting-tprwygwwerdz`. They
  route at rule level to the `grafana-insight-processor` webhook and skip the
  routing tree of this stack. They do not page Samuel. Turning the app off
  needs his decision.
- Australian cover for IRM SMS and phone calls is not confirmed. Gate test 14
  shows it.
