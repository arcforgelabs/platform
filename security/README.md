# Security

This folder holds the security runbooks and the security history of Arc Forge. Security incidents are recorded in Grafana Incident, not here.

This folder stays in the private repository. The public copy never imports it: `security/` is not on the go-public import list, and it must not be added.

## Where each security item goes

Each item has one home. The kind of item decides the home.

| Kind of item | Home |
| --- | --- |
| Incident: a card or bank detail exposed, a key or token leaked, an attack alert on a server | A record in Grafana Incident |
| Weak spot in an account or an outside service, for example a supplier setting or a sign-in policy | A record in Grafana Incident. Severity `Minor`. Labels `security` and `weakness` |
| Weak spot in our own code or config that an attacker could use | A draft security advisory on the public repository, after go-public. Until then, an issue in this private repository, label `security` |
| Flaw in someone else's product that affects us | A report to that vendor, and a Grafana Incident record (labels `security` and `weakness`) while it affects us |
| Hardening task that is safe to show | A public issue, label `security` |
| Repeatable response steps | A runbook in [`runbooks/`](runbooks/) |

We build in public, so an issue is not a private place. If an item must stay private, it goes to Grafana Incident or to a draft advisory. The only exception is a code weak spot found before go-public: it stays an issue in this private repository until go-public, then it moves to a draft advisory and the issue closes.

The `security` label is in `.github/labels.json`. The next `tofu/github` apply creates it.

A GitHub security advisory is only for a flaw in published code. GitHub offers advisories and private vulnerability reporting only on public repositories.

## Grafana Incident

Grafana Incident is part of Grafana Incident Response and Management (IRM) in our Grafana Cloud stack. It is the industry pattern of one record for each incident, with a severity, roles, a timeline and tasks. Agents use it through the Grafana connector tools `create_incident`, `update_incident`, `add_activity_to_incident`, `list_incidents` and `get_incident`.

To declare an incident:

1. Create the record. Title: what is at risk, in plain words. Severity: `Critical`, `Major` or `Minor`. Label: `security`. Room prefix: `incident`.
2. Write only facts in the record: what, where, when, and who saw it. Never write a secret value, a card number, an expiry or a security code, in full or in part. Name a key by its row in the [secret register](../docs/secrets/register.toml).
3. Add a timeline note with the runbook link, then one note for each step as it happens.
4. Tell Samuel in the project chat, with notify on.
5. Use `isDrill: true` for a practice run, so that a test never looks like a real event.

The Grafana connector acts as Samuel's Grafana account, so a note that an agent adds shows his name. Start each agent note with the agent's name.

Close a record only when each task is done. Set the `Debrief Status` field: `Report completed` or `Report not needed`. Each action from the review becomes an issue here, linked from the record.

Everyone in the Grafana organisation can read a record. Grafana's private incident mode needs a Slack integration, which we do not have. So the no-secrets rule above is the protection.

Grafana IRM paging (the phone pager) is a separate part. It stays off until go-live (PR #1136).

## Incident states

| State | Who moves it | Key needed |
| --- | --- | --- |
| Declared | Any agent or person | No |
| Contained | An agent prepares it, Samuel approves | Yes, a YubiKey approval link for a step on a live system |
| Fixed | An agent prepares it, Samuel approves | Yes, for a live system. A new key adds its register row in the same pull request |
| Reviewed | An agent | No |
| Closed | An agent | No |

A step outside our systems, such as freezing a card in a bank app, is Samuel's hand step. Steps on our servers run only from the gateway, as [gateway access](../docs/gateway-access.md) says. Wazuh active response stays off.

## Rules

- Never write a secret value here, in full or in part, even a revoked one.
- Revoke a credential where it was issued. Rebuild a compromised host; do not repair it.
- An incident links the runbook it used. A gap that it finds becomes a runbook change.

## Folders

- [`runbooks/`](runbooks/): one file for each repeatable response. Live.
- [`incidents/`](incidents/): incident files written before 17 November 2026, when incidents moved to Grafana Incident. History only; add no new file.
- [`handovers/`](handovers/) and [`plans/`](plans/): security work notes moved from the retired `arcforgelabs/security` repository on 17 November 2026. History: each file shows its own date, and later work in this repository replaces it.
