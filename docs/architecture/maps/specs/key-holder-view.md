# Who holds which key: content spec for the vendor landscape explainer (view 10)

Author: Ark (security). Written 25 October 2026 (Australia/Adelaide time). For: Yak, to render in the vendor landscape explainer. Status: content spec. Nothing in this file has been built.

> **Intro sentence for the page:** This view shows, for each class of secret Arc Forge runs on, where it is held, who can use it, how far a leak would reach, what makes us rotate it, and where it is revoked. The Cloudflare master token comes first because it carries the most risk.

**Page banners.** The holder layout is the secret rollover design (revision 1). Everything marked Interim or Planned is a **PROPOSAL, NOT APPROVED**, except two interim items Samuel has decided: one age key per server, and one encrypted OpenTofu state per customer. OpenBao is planned and nothing in it is live.

**Hygiene rules this spec follows.** It holds no secret values, token names, identifiers, fingerprints, customer names, addresses or internal links. Every row is a class of secret, not a single live key. Legacy products that are already removed stay out of this spec.

---

## 1. Table: one row per secret class, ranked by risk

Risk tiers: **Critical** reaches the whole account or every customer. **High** can cross customers if mis-scoped. **Medium** reaches one customer. **Low** reaches one server's own services. The ranking is Ark's, taken from the blast-radius column. The design itself names only the Cloudflare master token as the top risk.

| Rank | Secret class | Where it's held / store | Who or what can use it | Scope / blast radius if leaked | Rotation trigger and pattern | Risk tier |
|---|---|---|---|---|---|---|
| 1 | **S3 — Cloudflare master token** | Samuel's Bitwarden password manager, plus a protected file on each operator workstation where setup has run. Kept out of OpenBao by design. | The Cloudflare command-line tool on Samuel's and the agents' workstations. It mints every narrower Cloudflare token. | The whole Cloudflare account: all domain name records, Access sign-in rules, tunnels, Workers and R2 storage. Every customer's front door. It can mint children with any permission except a new master. | Workstation loss, offboarding of any agent or person that had the file, compromise. Scheduled re-mint every 12 months is proposed, not decided.<br>*Pattern:* Overlap: mint new, re-run setup, prove, revoke old. Needs the break-glass global key each time. Zero downtime. | Critical |
| 2 | **S17 — Break-glass material** | Samuel's Bitwarden password manager, behind YubiKey. No machine copies. | Samuel only. | Account-level and total, by design: the Cloudflare global key and recovery codes, Bitwarden organisation recovery, the Linode account and its console passwords, later the OpenBao unseal shares and the age recovery key. | Any use at all, a change of custodian. Checked every quarter that it still opens.<br>*Pattern:* Manual, Samuel only. Rotate after every use. | Critical |
| 3 | **S12 — GitHub credentials** | Personal access tokens held by agents and coding tools today. Interim: a GitHub App key in Bitwarden Secrets Manager. Planned: OpenBao, with build pipelines signing in without stored secrets. | Cursor coding projects, build pipelines, Yak's repository automation, Ark's audit-log reads. | Code and pipeline changes across the organisation's repositories, including the platform repository that provisions every customer server. A supply-chain path into every customer. | Offboarding, compromise. 90-day expiry on personal tokens and 12-month App keys are proposed.<br>*Pattern:* Overlap (add a second App key, switch, delete the old), moving to short-lived App tokens that expire within an hour. | Critical |
| 4 | **S14 — Linode access tokens** | An agent's read-only token today; Samuel's own account sign-in. Planned: per-job tokens with expiry in OpenBao. | OpenTofu's Linode provider, inventory reads, firewall management. | Account-wide, because Linode tokens cannot be limited to one server. Read gives the full inventory; write can power off, rebuild, open the console on, or delete any customer server. | Offboarding, compromise. 90-day expiry proposed.<br>*Pattern:* Overlap: create new, switch, revoke old. Zero downtime. | Critical |
| 5 | **S11 — Bitwarden Secrets Manager machine tokens** | Bitwarden Secrets Manager, through scoped machine tokens used at deploy and rotation time by operator and agent scripts on the gateway. Proposal, not approved: one machine account per job and per customer. Narrowed to bootstrap only once OpenBao is live. | Operator and agent scripts on the gateway, which fetch a secret and install it as a protected file on the target host. No running service uses it. | Read, or write, of every secret in the projects that machine token can see. One all-projects token would mean every customer. | Offboarding, server rebuild, compromise. 90-day expiry proposed.<br>*Pattern:* Overlap: add a second token, swap, revoke the first. Zero downtime. | Critical |
| 6 | **S4 — Cloudflare scoped tokens** | Bitwarden password manager items and protected files on workstations today. Interim: one Bitwarden Secrets Manager project per scope. Planned: OpenBao, minted by a scheduled job. | Deploy jobs, the Workers deploy tool, per-customer provisioning, tracing. | Whatever its policy allows. A real test token turned out to be account-wide sign-in, tunnel and Workers write. The old domain-record token can redirect any customer's domain. | Scope change (mint new, never widen in place), offboarding, compromise. 90-day expiry for deploy tokens, 30 days or less for temporary ones.<br>*Pattern:* Overlap: mint new, deliver, prove, revoke old. Zero downtime. | High |
| 7 | **S10 — OpenTofu state secrets** | OpenTofu state files, location and encryption to confirm. Interim (decided): one encrypted state per customer, passphrase in Bitwarden Secrets Manager. Planned: an OpenBao encryption key per state. | OpenTofu runs by Yak and the build pipeline, and Rig's platform modules. | State keeps plain copies of any secret a provider returns. One unencrypted shared state would hold every customer's secrets in one file. | Offboarding of anyone who runs OpenTofu, compromise of a state file (then rotate the secrets inside it too). 12-month key rotation proposed.<br>*Pattern:* Re-key and re-encrypt: add the new key, re-encrypt, remove the old. Zero downtime. | High |
| 8 | **S9 — age encryption keys** | Platform secret files today: encrypted with SOPS to the YubiKey recipients. Interim (decided): a private key generated on each server that never leaves it. A cross-customer operator recovery key in Bitwarden is still a pending decision. | Start-up and deploy-time decryption on that server. | Decrypts everything ever encrypted to it, including old copies in git history. A leak means rotating the secrets it protected, not just the key. | Server rebuild (new server, new key). Server compromise, which also rotates every secret it protected. Recovery key every 12 months, if adopted.<br>*Pattern:* Re-key and re-encrypt. On compromise, also overlap or cutover each protected secret. | High |
| 9 | **S1 — Secure Shell (SSH) user keys** | Private keys in Samuel's Bitwarden SSH agent, unlocked by YubiKey. Public halves trusted on each server. Planned: an OpenBao certificate authority signing short-lived certificates. | Samuel, interactively. A non-root deploy user for automation. | Administrator access to the servers that trust the key. A shared key makes logs unattributable and revocation all-or-nothing. | Offboarding, device loss, compromise. Proposed 12 months per person key, 6 months for the deploy key.<br>*Pattern:* Overlap: add the new key, prove it in a separate session, then remove the old. Zero downtime. | High |
| 10 | **S13 — Tailscale credentials** | Node keys on each server. Single-use joining keys, which may ride in first-boot server data and die on first use. Planned: the sign-in client secret in OpenBao. | Provisioning a new server, the Tailscale service on every server, admin interface use. | A reusable joining key can add rogue machines to the management network with that key's tags. A broad sign-in client can mint keys for any tag. | Server removal at decommission, offboarding. Joining keys single-use and under a day; sign-in client every 12 months.<br>*Pattern:* Short-lived joining keys; overlap for the sign-in client; re-issue identity for each server. | High |
| 11 | **S15 — Monitoring credentials** | Grafana Cloud push tokens on servers, location to confirm. Interim: one push token per server, service accounts in Bitwarden Secrets Manager. Wazuh keys are planned, not deployed. | The log collector on every server, alerting jobs, and later Wazuh agents and manager. | A push token can inject or poison one stack's logs. A read token can read every customer's logs. A Wazuh admin could read all endpoint data and silence detections. | Server decommission (revoke that server's push token), offboarding. Proposed 12 months for Grafana tokens, 6 months for admin users.<br>*Pattern:* Overlap for Grafana Cloud tokens; re-issue identity for Wazuh agents; cutover for internal users. | High |
| 12 | **S6 — R2 storage keys** | Derived from a Cloudflare token and held on the server that runs backups. Planned: short-lived R2 credentials minted on demand. | Backup and state sync jobs. | Read and write on the storage buckets in scope: customer backups, and perhaps state files that themselves contain secrets. | Offboarding, compromise. 90 days for long-lived parent tokens.<br>*Pattern:* Overlap (mint a new token, so a new key pair), or an in-place roll that keeps the key name; later short-lived. | Medium |
| 13 | **S8 — Customer app secrets** | Configuration files on each customer server today. Interim: encrypted per server and read through OpenClaw secret references. Planned: OpenBao per customer. | The OpenClaw gateway on that customer's server. | Spend on the provider account, impersonating the customer's bot on its chat channels, data taken out through integrations. Cross-customer only if one provider key is shared. | Provider event, customer request, compromise. Default 6 months.<br>*Pattern:* Overlap where the provider allows two keys, which most model providers do. Zero downtime. | Medium |
| 14 | **S5 — Cloudflare Tunnel tokens** | On the customer server, and in OpenTofu state if the tunnel is created by code. Interim: encrypted to that server's key. Planned: OpenBao per customer. | The tunnel connector on the customer server. | Anyone holding it can run a connector for that tunnel, so serve or intercept that one customer's web traffic. | Every 12 months and every server move; on compromise, also force-disconnect live connectors.<br>*Pattern:* In-place roll: rotate at Cloudflare, deliver, restart the connector. Brief restart. | Medium |
| 15 | **S7 — Customer gateway credentials** | A root-only file on the customer server today. Interim (decided): encrypted to that server's key in that customer's state path. Planned: OpenBao per customer. | The customer's staff reaching their gateway, behind Cloudflare Access sign-in with multi-factor authentication. | Control of that customer's agent gateway (tools, channels, data), limited by the Access sign-in in front of it. Must never unlock another customer. | Every 6 months and every server move; customer staff change; compromise.<br>*Pattern:* Single-secret cutover: set new, reload, staff log in again. Brief re-login. | Medium |
| 16 | **S16 — Other server secrets** | On each server, not yet registered. Interim: encrypted per server and registered. Planned: OpenBao, including issued certificates. | Services on that server. | Per item and per server: a database password opens that service's data; an origin certificate can impersonate that server to Cloudflare. The customer WireGuard lane left with the old gateway (Deploy record 292). Tailscale is the mesh. | Every server move, plus per item: certificates per their validity, database passwords every 6 months.<br>*Pattern:* Single-secret cutover, or overlap with two alternating database roles. | Low |
| 17 | **S2 — Secure Shell (SSH) host keys** | On each server. Planned: host certificates from OpenBao so clients never have to trust on first use. | The server's login service and administrators' known-hosts lists. | Impersonating the server to an administrator, only if the attacker also controls the network path. Low on the Tailscale network. | Rebuild only; compromise.<br>*Pattern:* Re-issue identity: the new server generates fresh keys. | Low |

---

## 2. Recommended chart

**Primary: `ExCharts.heatmap`.** Rows are the 17 secret classes, ranked by risk with S3 at the top. Columns are the 15 holders. Each cell is the holder's role for that class.
- Why: the question is a two-way lookup ("which holders touch which secret"). A heatmap answers it in one grid. The rule sheet rates it Great, and it shows where secrets bunch up: on each server, in Bitwarden and at Cloudflare.
- Why not a connection or Sankey chart: 17 × 15 holder links would be a tangle, and there is no flow quantity to size bands by.
- Reading by row gives "where is this key". Reading by column gives "what does this vendor or holder carry". The Revoke here cells show where to cut a key off, which is the lesson of the 24 October test-token incident.

**Companion (second view from another family, as the page rules require): `ExCharts.container`.** Use four zones, one per risk tier (Critical, High, Medium, Low), each holding its secret classes.
- S3 is the only item on layer `key` (red), so red stays on one thing.
- No item is dashed today: every class has a live holder. Use layer `off` only for a class whose holders are all planned.
- Every other item uses layer "".
- Both views reuse the same `popup` objects.

**Phone or table fallback:** use `ExCharts.views` with three views: Heatmap, Tiers (container) and Table (`ExCharts.table` from section 1, with `ex` = the row's popup).

### Cell encoding (for `values` and `fmt`)

| Value | Word in the cell | Meaning |
|---|---|---|
| 4 | Revoke here | Issues the secret, or is where it is cut off. Revoke here, not only in a store. |
| 3 | Holds | Holds a copy today. |
| 2.9 | Holds? | May hold a copy, not yet confirmed. The page rule says show unknowns with a question mark or dashed line. |
| 2.5 | Interim | Holds it in the interim design (decided or proposed), not today. |
| 2 | Guards | Does not hold it, but unlocks or stands in front of what does (for example the YubiKey, or Cloudflare Access). |
| 1 | Planned | Planned holder at a later stage. Not live. |
| 0 | (blank) | No role. |

The odd values 2.9 and 2.5 are there because the kit's `heatmap` colours by number and labels through `fmt(v)` only. They let one numeric grid carry seven words without any change to the kit. If Yak prefers, a small kit change that passes `(v, row, col)` to `fmt` could replace them.

### Matrix preview (the same data as the JSON `cells`)

| Class | Cloudflare | Tailscale | Linode (Akamai Cloud) | GitHub | Grafana Cloud | Model and channel providers | Bitwarden password manager | Bitwarden Secrets Manager | Yubico YubiKey | SOPS with age | OpenBao (planned) | OpenTofu state | On each server | Operator workstations | Agents and Cursor |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S3 | Revoke here |  |  |  |  |  | Holds |  | Guards |  |  |  |  | Holds | Holds? |
| S17 | Revoke here |  | Revoke here |  |  |  | Holds |  | Guards |  | Planned |  |  |  |  |
| S12 |  |  |  | Revoke here |  |  |  | Interim |  |  | Planned |  |  |  | Holds |
| S14 |  |  | Revoke here |  |  |  |  |  |  |  | Planned |  |  |  | Holds |
| S11 |  |  |  |  |  |  |  | Holds |  |  | Planned |  |  |  | Holds? |
| S4 | Revoke here |  |  |  |  |  | Holds | Interim |  |  | Planned |  |  | Holds | Holds? |
| S10 | Holds? |  |  |  |  |  |  | Interim |  |  | Planned | Holds |  |  |  |
| S9 |  |  |  |  |  |  | Planned |  | Holds |  |  |  | Interim |  |  |
| S1 |  |  |  |  |  |  | Holds |  | Guards |  | Planned |  | Revoke here |  |  |
| S13 |  | Revoke here | Interim |  |  |  |  |  |  |  | Planned |  | Holds |  |  |
| S15 |  |  |  |  | Revoke here |  |  | Interim |  |  | Planned |  | Holds? |  |  |
| S6 | Revoke here |  |  |  |  |  |  |  |  |  | Planned |  | Holds |  |  |
| S8 |  |  |  |  |  | Revoke here |  |  |  | Interim | Planned |  | Holds |  |  |
| S5 | Revoke here |  |  |  |  |  |  |  |  | Interim | Planned | Holds? | Holds |  |  |
| S7 | Guards |  |  |  |  |  |  |  |  | Interim | Planned | Interim | Revoke here |  |  |
| S16 | Revoke here |  |  |  |  |  |  |  |  | Interim | Planned |  | Revoke here |  |  |
| S2 |  |  |  |  |  |  |  |  |  |  | Planned |  | Revoke here |  |  |

### Suggested wiring (sketch: Yak owns the real code)

```js
const S = /* the JSON block below */;
const W = {4:'Revoke here',3:'Holds',2.9:'Holds?',2.5:'Interim',2:'Guards',1:'Planned',0:''};
ExCharts.heatmap(el, {
  label: 'Who holds which key',
  rows: S.rows.map(r => r.label),
  cols: S.cols.map(c => c.label),
  values: S.rows.map(r => r.cells),
  fmt: v => W[v] ?? '',
  labelW: 260, cellW: 76, cellH: 30,
  cellEx: (row, col, v) => {
    const r = S.rows.find(x => x.label === row), c = S.cols.find(x => x.label === col);
    if (!v) return r.popup;                       // empty cell opens the row's definition
    return { t: row + ' · ' + col, l: W[v] + ' · ' + r.tier + ' risk',
             d: S.legend.find(x => x.value === v).meaning,
             x: [r.popup.d, 'Held: ' + r.store, 'Blast radius: ' + r.blastRadius,
                 'Rotate when: ' + r.rotationTrigger] };
  }
});
ExCharts.container(el2, {
  zones: S.tiers.map(t => ({ title: t.id + ' risk', ex: { t: t.id + ' risk', l: 'Risk tier', d: t.def + '.', x: [] },
    items: S.rows.filter(r => r.tier === t.id).map(r => ({ title: r.id + ' ' + r.name, sub: 'Rank ' + r.rank, layer: r.layer, ex: r.popup })) })),
  perRow: 2
});
```

---

## 3. JSON data block

The block uses these keys:
- `rows[]`: one entry per class, in rank order. Fields are `cells` (aligned to `cols`), `popup` `{t,l,d,x}`, `layer` for the container view, and the table fields.
- `cols[]`: the holders. `mapId` is the vendor register id each column maps to.
- `legend` and `tiers`.

A standalone copy of this block is saved beside this file as `key-holder-view.json`.

```json
{
 "view": "Who holds which key",
 "chartKind": "heatmap",
 "companionKind": "container",
 "phoneFallback": "table",
 "legend": [
  {
   "value": 4,
   "word": "Revoke here",
   "meaning": "Issues the secret, or is where it is cut off. Revoke here, not only in a store."
  },
  {
   "value": 3,
   "word": "Holds",
   "meaning": "Holds a copy today."
  },
  {
   "value": 2.9,
   "word": "Holds?",
   "meaning": "May hold a copy; not yet confirmed. Draw dashed."
  },
  {
   "value": 2.5,
   "word": "Interim",
   "meaning": "Holds it in the interim design (decided or proposed), not today."
  },
  {
   "value": 2,
   "word": "Guards",
   "meaning": "Does not hold the secret but unlocks or stands in front of what does."
  },
  {
   "value": 1,
   "word": "Planned",
   "meaning": "Planned holder at a later stage; not live."
  },
  {
   "value": 0,
   "word": "",
   "meaning": "No role."
  }
 ],
 "cols": [
  {
   "id": "cloudflare",
   "label": "Cloudflare",
   "mapId": "cloudflare",
   "planned": false
  },
  {
   "id": "tailscale",
   "label": "Tailscale",
   "mapId": "tailscale",
   "planned": false
  },
  {
   "id": "linode",
   "label": "Linode (Akamai Cloud)",
   "mapId": "linode",
   "planned": false
  },
  {
   "id": "github",
   "label": "GitHub",
   "mapId": "github",
   "planned": false
  },
  {
   "id": "grafanacloud",
   "label": "Grafana Cloud",
   "mapId": "grafanacloud",
   "planned": false
  },
  {
   "id": "providers",
   "label": "Model and channel providers",
   "mapId": "xai, anthropic, openai, gemini, telegram",
   "planned": false
  },
  {
   "id": "bw_pm",
   "label": "Bitwarden password manager",
   "mapId": "bitwarden",
   "planned": false
  },
  {
   "id": "bw_sm",
   "label": "Bitwarden Secrets Manager",
   "mapId": "bitwarden",
   "planned": false
  },
  {
   "id": "yubikey",
   "label": "Yubico YubiKey",
   "mapId": "yubico",
   "planned": false
  },
  {
   "id": "sops",
   "label": "SOPS with age",
   "mapId": "sops",
   "planned": false
  },
  {
   "id": "openbao",
   "label": "OpenBao (planned)",
   "mapId": "openbao",
   "planned": true
  },
  {
   "id": "tofu",
   "label": "OpenTofu state",
   "mapId": "opentofu",
   "planned": false
  },
  {
   "id": "server",
   "label": "On each server",
   "mapId": "linode + openclaw (holder, not a vendor)",
   "planned": false
  },
  {
   "id": "workstation",
   "label": "Operator workstations",
   "mapId": "(holder, not a vendor)",
   "planned": false
  },
  {
   "id": "agents",
   "label": "Agents and Cursor",
   "mapId": "cursor (+ the shared agent machine, not on the map)",
   "planned": false
  }
 ],
 "rows": [
  {
   "id": "S3",
   "label": "S3 — Cloudflare master token",
   "name": "Cloudflare master token",
   "tier": "Critical",
   "rank": 1,
   "layer": "key",
   "store": "Samuel's Bitwarden password manager, plus a protected file on each operator workstation where setup has run. Kept out of OpenBao by design.",
   "usedBy": "The Cloudflare command-line tool on Samuel's and the agents' workstations. It mints every narrower Cloudflare token.",
   "blastRadius": "The whole Cloudflare account: all domain name records, Access sign-in rules, tunnels, Workers and R2 storage. Every customer's front door. It can mint children with any permission except a new master.",
   "rotationTrigger": "Workstation loss, offboarding of any agent or person that had the file, compromise. Scheduled re-mint every 12 months is proposed, not decided.",
   "rotationPattern": "Overlap: mint new, re-run setup, prove, revoke old. Needs the break-glass global key each time. Zero downtime.",
   "cells": [
    4,
    0,
    0,
    0,
    0,
    0,
    3,
    0,
    2,
    0,
    0,
    0,
    0,
    3,
    2.9
   ],
   "popup": {
    "t": "S3 — Cloudflare master token",
    "l": "Secret class · Critical risk (rank 1 of 17)",
    "d": "The Cloudflare master token is the account-owned key that can create every other Cloudflare token Arc Forge uses. It has no expiry and no network limit, so whoever holds a copy holds the account.",
    "x": [
     "Highest risk in the estate: it reaches every customer's domain records, sign-in rules and tunnels.",
     "Lives in Samuel's Bitwarden vault and is copied to a protected file on each workstation where setup has run.",
     "Which machines hold that file is still being confirmed, so the agent column shows a question mark.",
     "Revoke it at Cloudflare, not just in the vault: a deleted vault item does not stop a stolen copy.",
     "Re-minting it needs the Cloudflare global key, which is break-glass material guarded by YubiKey.",
     "Stays out of OpenBao on purpose: it is the root that mints everything, so it stays with people, not machines.",
     "Fewer copies and a network allow-list are proposed to shrink its reach."
    ]
   }
  },
  {
   "id": "S17",
   "label": "S17 — Break-glass material",
   "name": "Break-glass material",
   "tier": "Critical",
   "rank": 2,
   "layer": "",
   "store": "Samuel's Bitwarden password manager, behind YubiKey. No machine copies.",
   "usedBy": "Samuel only.",
   "blastRadius": "Account-level and total, by design: the Cloudflare global key and recovery codes, Bitwarden organisation recovery, the Linode account and its console passwords, later the OpenBao unseal shares and the age recovery key.",
   "rotationTrigger": "Any use at all, a change of custodian. Checked every quarter that it still opens.",
   "rotationPattern": "Manual, Samuel only. Rotate after every use.",
   "cells": [
    4,
    0,
    4,
    0,
    0,
    0,
    3,
    0,
    2,
    0,
    1,
    0,
    0,
    0,
    0
   ],
   "popup": {
    "t": "S17 — Break-glass material",
    "l": "Secret class · Critical risk (rank 2 of 17)",
    "d": "Break-glass material is the small set of account-owner keys and recovery codes kept for when everything else has failed. It can undo or rebuild anything, so its only controls are who holds it and noticing when it is used.",
    "x": [
     "Holds the Cloudflare global key, Bitwarden recovery, the Linode account and console passwords.",
     "Kept only in Samuel's Bitwarden vault, unlocked by a YubiKey hardware key.",
     "No agent, server or workstation file ever holds a copy.",
     "Every use should raise an alert, and every use is followed by rotating what was used.",
     "A quarterly check proves it still opens, the YubiKey works and the Linode console works.",
     "OpenBao unseal shares join this set once OpenBao exists (planned)."
    ]
   }
  },
  {
   "id": "S12",
   "label": "S12 — GitHub credentials",
   "name": "GitHub credentials",
   "tier": "Critical",
   "rank": 3,
   "layer": "",
   "store": "Personal access tokens held by agents and coding tools today. Interim: a GitHub App key in Bitwarden Secrets Manager. Planned: OpenBao, with build pipelines signing in without stored secrets.",
   "usedBy": "Cursor coding projects, build pipelines, Yak's repository automation, Ark's audit-log reads.",
   "blastRadius": "Code and pipeline changes across the organisation's repositories, including the platform repository that provisions every customer server. A supply-chain path into every customer.",
   "rotationTrigger": "Offboarding, compromise. 90-day expiry on personal tokens and 12-month App keys are proposed.",
   "rotationPattern": "Overlap (add a second App key, switch, delete the old), moving to short-lived App tokens that expire within an hour.",
   "cells": [
    0,
    0,
    0,
    4,
    0,
    0,
    0,
    2.5,
    0,
    0,
    1,
    0,
    0,
    0,
    3
   ],
   "popup": {
    "t": "S12 — GitHub credentials",
    "l": "Secret class · Critical risk (rank 3 of 17)",
    "d": "GitHub credentials are the tokens and app keys that let people, agents and pipelines read and change Arc Forge's code. Because the platform repository builds every customer server, a stolen one is a path into all of them.",
    "x": [
     "Issued and revoked at GitHub.",
     "Today, agents and Cursor coding projects hold personal access tokens.",
     "The plan moves automation to a GitHub App whose tokens expire after one hour.",
     "Build pipelines then sign in to OpenBao with their own identity, so no long-lived secret is stored in them.",
     "A stolen organisation token was the cause of a real public supply-chain attack on a security scanner.",
     "Audit-log access, which proves an old token is unused before revoking it, depends on the GitHub Enterprise plan."
    ]
   }
  },
  {
   "id": "S14",
   "label": "S14 — Linode access tokens",
   "name": "Linode access tokens",
   "tier": "Critical",
   "rank": 4,
   "layer": "",
   "store": "An agent's read-only token today; Samuel's own account sign-in. Planned: per-job tokens with expiry in OpenBao.",
   "usedBy": "OpenTofu's Linode provider, inventory reads, firewall management.",
   "blastRadius": "Account-wide, because Linode tokens cannot be limited to one server. Read gives the full inventory; write can power off, rebuild, open the console on, or delete any customer server.",
   "rotationTrigger": "Offboarding, compromise. 90-day expiry proposed.",
   "rotationPattern": "Overlap: create new, switch, revoke old. Zero downtime.",
   "cells": [
    0,
    0,
    4,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    1,
    0,
    0,
    0,
    3
   ],
   "popup": {
    "t": "S14 — Linode access tokens",
    "l": "Secret class · Critical risk (rank 4 of 17)",
    "d": "Linode access tokens are the keys to the hosting account's control panel interface. They cannot be narrowed to one server, so even a read-only token sees every customer server.",
    "x": [
     "Issued and revoked in Linode's Cloud Manager.",
     "An agent currently holds a read-only token for inventory.",
     "A write-scoped token could rebuild or delete any customer server, so write scopes are kept to named jobs.",
     "Linode has no short-lived credential engine, so tokens are stored and rotated on a schedule.",
     "Planned: per-job tokens with expiry, kept in OpenBao, with a reminder before expiry."
    ]
   }
  },
  {
   "id": "S11",
   "label": "S11 — Bitwarden Secrets Manager machine tokens",
   "name": "Bitwarden Secrets Manager machine tokens",
   "tier": "Critical",
   "rank": 5,
   "layer": "",
   "store": "Bitwarden Secrets Manager, through scoped machine tokens used at deploy and rotation time by operator and agent scripts on the gateway. Proposal, not approved: one machine account per job and per customer. Narrowed to bootstrap only once OpenBao is live.",
   "usedBy": "Operator and agent scripts on the gateway, which fetch a secret and install it as a protected file on the target host. No running service uses it.",
   "blastRadius": "Read, or write, of every secret in the projects that machine token can see. One all-projects token would mean every customer.",
   "rotationTrigger": "Offboarding, server rebuild, compromise. 90-day expiry proposed.",
   "rotationPattern": "Overlap: add a second token, swap, revoke the first. Zero downtime.",
   "cells": [
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    3,
    0,
    0,
    1,
    0,
    0,
    0,
    2.9
   ],
   "popup": {
    "t": "S11 — Bitwarden Secrets Manager machine tokens",
    "l": "Secret class · Critical risk (rank 5 of 17)",
    "d": "Bitwarden Secrets Manager machine tokens are the first secret a script needs to fetch other secrets for machines, sometimes called secret zero. Today they are used only at deploy and rotation time, and their reach is exactly the projects each token can read.",
    "x": [
     "Live today: Bitwarden Secrets Manager is the machine source for secrets that services need.",
     "Scripts run from the gateway fetch a secret with a scoped machine token and install it as a protected file on the host.",
     "No running service reads Secrets Manager at runtime; services read only their protected file.",
     "Changing a secret means updating Secrets Manager, rewriting the file and restarting the service.",
     "Proposal, not approved: one machine account per job and per customer, each token with an expiry date.",
     "The one documented per-customer machine account was retired on 12 October 2026, along with its runtime file.",
     "Recurring automation uses machine tokens and never reads a person's vault.",
     "Once OpenBao is the machine source, these shrink to bootstrap and break-glass use."
    ]
   }
  },
  {
   "id": "S4",
   "label": "S4 — Cloudflare scoped tokens",
   "name": "Cloudflare scoped tokens",
   "tier": "High",
   "rank": 6,
   "layer": "",
   "store": "Bitwarden password manager items and protected files on workstations today. Interim: one Bitwarden Secrets Manager project per scope. Planned: OpenBao, minted by a scheduled job.",
   "usedBy": "Deploy jobs, the Workers deploy tool, per-customer provisioning, tracing.",
   "blastRadius": "Whatever its policy allows. A real test token turned out to be account-wide sign-in, tunnel and Workers write. The old domain-record token can redirect any customer's domain.",
   "rotationTrigger": "Scope change (mint new, never widen in place), offboarding, compromise. 90-day expiry for deploy tokens, 30 days or less for temporary ones.",
   "rotationPattern": "Overlap: mint new, deliver, prove, revoke old. Zero downtime.",
   "cells": [
    4,
    0,
    0,
    0,
    0,
    0,
    3,
    2.5,
    0,
    0,
    1,
    0,
    0,
    3,
    2.9
   ],
   "popup": {
    "t": "S4 — Cloudflare scoped tokens",
    "l": "Secret class · High risk (rank 6 of 17)",
    "d": "Cloudflare scoped tokens are narrower children minted from the master token for one job, such as deploying Workers or managing domain records. They are only as safe as their policy, which has been wider than its notes before.",
    "x": [
     "Minted from the master token and revoked at Cloudflare.",
     "One real token's notes said login test; its policy was account-wide sign-in, tunnel and Workers write.",
     "The old no-expiry domain-record token covers every domain and is first in line to be replaced.",
     "A scope change means minting a new token, so no old copy silently gains access.",
     "Agents should only ever hold a minted, scoped, expiring token for one task.",
     "Planned: a scheduled job mints, stores in OpenBao and revokes the old one after a health check."
    ]
   }
  },
  {
   "id": "S10",
   "label": "S10 — OpenTofu state secrets",
   "name": "OpenTofu state secrets",
   "tier": "High",
   "rank": 7,
   "layer": "",
   "store": "OpenTofu state files, location and encryption to confirm. Interim (decided): one encrypted state per customer, passphrase in Bitwarden Secrets Manager. Planned: an OpenBao encryption key per state.",
   "usedBy": "OpenTofu runs by Yak and the build pipeline, and Rig's platform modules.",
   "blastRadius": "State keeps plain copies of any secret a provider returns. One unencrypted shared state would hold every customer's secrets in one file.",
   "rotationTrigger": "Offboarding of anyone who runs OpenTofu, compromise of a state file (then rotate the secrets inside it too). 12-month key rotation proposed.",
   "rotationPattern": "Re-key and re-encrypt: add the new key, re-encrypt, remove the old. Zero downtime.",
   "cells": [
    2.9,
    0,
    0,
    0,
    0,
    0,
    0,
    2.5,
    0,
    0,
    1,
    3,
    0,
    0,
    0
   ],
   "popup": {
    "t": "S10 — OpenTofu state secrets",
    "l": "Secret class · High risk (rank 7 of 17)",
    "d": "OpenTofu state is the record of everything the infrastructure code has built, and it can contain copies of the secrets those resources returned. Its encryption key is therefore as sensitive as everything inside it.",
    "x": [
     "Holds plain copies of secrets such as tunnel tokens and generated passwords.",
     "Where state is stored and whether it is encrypted is still being confirmed.",
     "The vendor map records state in Cloudflare R2 storage, so Cloudflare shows a question mark here.",
     "Decided: one state per customer, so one customer's state never holds another's secrets.",
     "Each state gets its own encryption passphrase, held in Bitwarden Secrets Manager for now.",
     "Planned: OpenBao holds one encryption key per state."
    ]
   }
  },
  {
   "id": "S9",
   "label": "S9 — age encryption keys",
   "name": "age encryption keys",
   "tier": "High",
   "rank": 8,
   "layer": "",
   "store": "Platform secret files today: encrypted with SOPS to the YubiKey recipients. Interim (decided): a private key generated on each server that never leaves it. A cross-customer operator recovery key in Bitwarden is still a pending decision.",
   "usedBy": "Start-up and deploy-time decryption on that server.",
   "blastRadius": "Decrypts everything ever encrypted to it, including old copies in git history. A leak means rotating the secrets it protected, not just the key.",
   "rotationTrigger": "Server rebuild (new server, new key). Server compromise, which also rotates every secret it protected. Recovery key every 12 months, if adopted.",
   "rotationPattern": "Re-key and re-encrypt. On compromise, also overlap or cutover each protected secret.",
   "cells": [
    0,
    0,
    0,
    0,
    0,
    0,
    1,
    0,
    3,
    0,
    0,
    0,
    2.5,
    0,
    0
   ],
   "popup": {
    "t": "S9 — age encryption keys",
    "l": "Secret class · High risk (rank 8 of 17)",
    "d": "age keys are the small encryption keys that lock secret files in git so only the intended server or person can open them. Losing one exposes every file ever locked to it, including old versions.",
    "x": [
     "Today the platform's secret files are locked to three YubiKey hardware keys.",
     "The decided interim gives each customer server its own key, made on the server and never copied off.",
     "One server, one key, one customer: a leak stays inside one customer.",
     "A server rebuild issues a new key rather than copying the old one.",
     "An offline operator recovery key would be the one cross-customer key, held as break-glass only. Not yet decided.",
     "Retires as the delivery method once OpenBao delivers secrets; may stay for offline backups."
    ]
   }
  },
  {
   "id": "S1",
   "label": "S1 — Secure Shell (SSH) user keys",
   "name": "Secure Shell user keys",
   "tier": "High",
   "rank": 9,
   "layer": "",
   "store": "Private keys in Samuel's Bitwarden SSH agent, unlocked by YubiKey. Public halves trusted on each server. Planned: an OpenBao certificate authority signing short-lived certificates.",
   "usedBy": "Samuel, interactively. A non-root deploy user for automation.",
   "blastRadius": "Administrator access to the servers that trust the key. A shared key makes logs unattributable and revocation all-or-nothing.",
   "rotationTrigger": "Offboarding, device loss, compromise. Proposed 12 months per person key, 6 months for the deploy key.",
   "rotationPattern": "Overlap: add the new key, prove it in a separate session, then remove the old. Zero downtime.",
   "cells": [
    0,
    0,
    0,
    0,
    0,
    0,
    3,
    0,
    2,
    0,
    1,
    0,
    4,
    0,
    0
   ],
   "popup": {
    "t": "S1 — Secure Shell (SSH) user keys",
    "l": "Secret class · High risk (rank 9 of 17)",
    "d": "Secure Shell user keys are the private keys people and deploy jobs use to log in to servers as administrators. They are revoked by removing their public half from each server that trusts it.",
    "x": [
     "Every key is now held in Samuel's Bitwarden vault and unlocked by YubiKey.",
     "Revocation happens on each server, by removing the key from its trusted list.",
     "The shared deploy key that had root on the monitoring server has been split off to a non-root deploy user.",
     "Retired key backup files on that server were deleted; the register keeps their fingerprints as history.",
     "Admin access comes over the Tailscale network only, with the Linode console as break-glass.",
     "Planned: short-lived certificates from OpenBao, 8 to 24 hours for people and 1 hour for deploy jobs, so expiry does the revoking."
    ]
   }
  },
  {
   "id": "S13",
   "label": "S13 — Tailscale credentials",
   "name": "Tailscale credentials",
   "tier": "High",
   "rank": 10,
   "layer": "",
   "store": "Node keys on each server. Single-use joining keys, which may ride in first-boot server data and die on first use. Planned: the sign-in client secret in OpenBao.",
   "usedBy": "Provisioning a new server, the Tailscale service on every server, admin interface use.",
   "blastRadius": "A reusable joining key can add rogue machines to the management network with that key's tags. A broad sign-in client can mint keys for any tag.",
   "rotationTrigger": "Server removal at decommission, offboarding. Joining keys single-use and under a day; sign-in client every 12 months.",
   "rotationPattern": "Short-lived joining keys; overlap for the sign-in client; re-issue identity for each server.",
   "cells": [
    0,
    4,
    2.5,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    1,
    0,
    3,
    0,
    0
   ],
   "popup": {
    "t": "S13 — Tailscale credentials",
    "l": "Secret class · High risk (rank 10 of 17)",
    "d": "Tailscale credentials are the joining keys, machine keys and sign-in clients that admit machines to the private management network. Whoever can mint them can add a machine that admins trust.",
    "x": [
     "Issued and revoked in Tailscale's admin console.",
     "Each server holds its own machine key, which does not expire by default.",
     "Joining keys are single-use, tagged and live under a day.",
     "That joining key is the only secret allowed in Linode's first-boot server data, because it is dead after use.",
     "Tags keep each customer server apart, and access rules deny customer-to-customer traffic.",
     "Rebuilding a server issues a new machine identity and removes the old one."
    ]
   }
  },
  {
   "id": "S15",
   "label": "S15 — Monitoring credentials",
   "name": "Monitoring credentials",
   "tier": "High",
   "rank": 11,
   "layer": "",
   "store": "Grafana Cloud push tokens on servers, location to confirm. Interim: one push token per server, service accounts in Bitwarden Secrets Manager. Wazuh keys are planned, not deployed.",
   "usedBy": "The log collector on every server, alerting jobs, and later Wazuh agents and manager.",
   "blastRadius": "A push token can inject or poison one stack's logs. A read token can read every customer's logs. A Wazuh admin could read all endpoint data and silence detections.",
   "rotationTrigger": "Server decommission (revoke that server's push token), offboarding. Proposed 12 months for Grafana tokens, 6 months for admin users.",
   "rotationPattern": "Overlap for Grafana Cloud tokens; re-issue identity for Wazuh agents; cutover for internal users.",
   "cells": [
    0,
    0,
    0,
    0,
    4,
    0,
    0,
    2.5,
    0,
    0,
    1,
    0,
    2.9,
    0,
    0
   ],
   "popup": {
    "t": "S15 — Monitoring credentials",
    "l": "Secret class · High risk (rank 11 of 17)",
    "d": "Monitoring credentials are the tokens servers use to send logs to Grafana Cloud, and later to register with Wazuh. Read access can cross customers, and write access can hide an attack.",
    "x": [
     "Grafana Cloud issues the tokens; it is still being tested as the central log store.",
     "Where today's push tokens sit on each server is still being confirmed.",
     "Target: one push token per server, so a decommissioned server is cut off alone.",
     "Whether one customer's tokens can see another's logs is an open question.",
     "Wazuh is planned and not deployed, so its enrolment password and agent keys are planned holders only."
    ]
   }
  },
  {
   "id": "S6",
   "label": "S6 — R2 storage keys",
   "name": "R2 storage keys",
   "tier": "Medium",
   "rank": 12,
   "layer": "",
   "store": "Derived from a Cloudflare token and held on the server that runs backups. Planned: short-lived R2 credentials minted on demand.",
   "usedBy": "Backup and state sync jobs.",
   "blastRadius": "Read and write on the storage buckets in scope: customer backups, and perhaps state files that themselves contain secrets.",
   "rotationTrigger": "Offboarding, compromise. 90 days for long-lived parent tokens.",
   "rotationPattern": "Overlap (mint a new token, so a new key pair), or an in-place roll that keeps the key name; later short-lived.",
   "cells": [
    4,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    1,
    0,
    3,
    0,
    0
   ],
   "popup": {
    "t": "S6 — R2 storage keys",
    "l": "Secret class · Medium risk (rank 12 of 17)",
    "d": "R2 storage keys are the access key pairs for Cloudflare's file storage, derived from a Cloudflare token. They should be limited to one customer's bucket.",
    "x": [
     "Issued from a Cloudflare token and revoked at Cloudflare.",
     "Should be one bucket per customer with a key scoped to it, never one key every server shares.",
     "Its secret half is a fingerprint of the token value, so the register must fingerprint it differently.",
     "Planned: short-lived credentials minted on demand, so long-lived parents stay off customer servers."
    ]
   }
  },
  {
   "id": "S8",
   "label": "S8 — Customer app secrets",
   "name": "Customer app secrets",
   "tier": "Medium",
   "rank": 13,
   "layer": "",
   "store": "Configuration files on each customer server today. Interim: encrypted per server and read through OpenClaw secret references. Planned: OpenBao per customer.",
   "usedBy": "The OpenClaw gateway on that customer's server.",
   "blastRadius": "Spend on the provider account, impersonating the customer's bot on its chat channels, data taken out through integrations. Cross-customer only if one provider key is shared.",
   "rotationTrigger": "Provider event, customer request, compromise. Default 6 months.",
   "rotationPattern": "Overlap where the provider allows two keys, which most model providers do. Zero downtime.",
   "cells": [
    0,
    0,
    0,
    0,
    0,
    4,
    0,
    0,
    0,
    2.5,
    1,
    0,
    3,
    0,
    0
   ],
   "popup": {
    "t": "S8 — Customer app secrets",
    "l": "Secret class · Medium risk (rank 13 of 17)",
    "d": "Customer app secrets are the model provider keys, chat channel bot tokens and integration keys a customer's agent uses. Each belongs to one customer and is revoked at the provider that issued it.",
    "x": [
     "Issued by model and channel providers such as xAI, Anthropic, OpenAI, Google Gemini and Telegram.",
     "Each server's full list is still being inventoried.",
     "If any provider key is shared across customers, that is a cross-customer risk to remove.",
     "OpenClaw reads them through secret references, and its audit check confirms none sit in plain text.",
     "Most model providers allow two live keys, so rotation causes no downtime."
    ]
   }
  },
  {
   "id": "S5",
   "label": "S5 — Cloudflare Tunnel tokens",
   "name": "Cloudflare Tunnel tokens",
   "tier": "Medium",
   "rank": 14,
   "layer": "",
   "store": "On the customer server, and in OpenTofu state if the tunnel is created by code. Interim: encrypted to that server's key. Planned: OpenBao per customer.",
   "usedBy": "The tunnel connector on the customer server.",
   "blastRadius": "Anyone holding it can run a connector for that tunnel, so serve or intercept that one customer's web traffic.",
   "rotationTrigger": "Every 12 months and every server move; on compromise, also force-disconnect live connectors.",
   "rotationPattern": "In-place roll: rotate at Cloudflare, deliver, restart the connector. Brief restart.",
   "cells": [
    4,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    2.5,
    1,
    2.9,
    3,
    0,
    0
   ],
   "popup": {
    "t": "S5 — Cloudflare Tunnel tokens",
    "l": "Secret class · Medium risk (rank 14 of 17)",
    "d": "A Cloudflare Tunnel token lets a server connect outward to Cloudflare and receive one customer's web traffic without opening any inbound port. It is one per customer.",
    "x": [
     "One tunnel and one token per customer, so a leak stays with one customer.",
     "Rotation stops new connections only; a stolen token's live connections must also be disconnected.",
     "There is no overlap option, so rotation means a planned restart.",
     "Whether OpenTofu state holds a copy depends on how the tunnel is created, still to confirm."
    ]
   }
  },
  {
   "id": "S7",
   "label": "S7 — Customer gateway credentials",
   "name": "Customer gateway credentials",
   "tier": "Medium",
   "rank": 15,
   "layer": "",
   "store": "A root-only file on the customer server today. Interim (decided): encrypted to that server's key in that customer's state path. Planned: OpenBao per customer.",
   "usedBy": "The customer's staff reaching their gateway, behind Cloudflare Access sign-in with multi-factor authentication.",
   "blastRadius": "Control of that customer's agent gateway (tools, channels, data), limited by the Access sign-in in front of it. Must never unlock another customer.",
   "rotationTrigger": "Every 6 months and every server move; customer staff change; compromise.",
   "rotationPattern": "Single-secret cutover: set new, reload, staff log in again. Brief re-login.",
   "cells": [
    2,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    2.5,
    1,
    2.5,
    4,
    0,
    0
   ],
   "popup": {
    "t": "S7 — Customer gateway credentials",
    "l": "Secret class · Medium risk (rank 15 of 17)",
    "d": "Customer gateway credentials are the token or password that opens one customer's OpenClaw gateway. Cloudflare Access sign-in stands in front of it as a second lock.",
    "x": [
     "Checked on the customer's own server, so that is where it is changed.",
     "Cloudflare Access with multi-factor authentication guards it, so a leaked gateway password alone is not enough.",
     "Keycloak was chosen on 26 October 2026 (platform issue 175). Customer code is on main (pull request 171) and the box is not deployed. Staff code targets Google Cloud (pull request 391). Deploy record 385 is still open.",
     "Auth0 was ruled out for being closed source and holds nothing.",
     "Whether OpenClaw can accept two valid values during a change is still being tested."
    ]
   }
  },
  {
   "id": "S16",
   "label": "S16 — Other server secrets",
   "name": "Other server secrets",
   "tier": "Low",
   "rank": 16,
   "layer": "",
   "store": "On each server, not yet registered. Interim: encrypted per server and registered. Planned: OpenBao, including issued certificates.",
   "usedBy": "Services on that server.",
   "blastRadius": "Per item and per server: a database password opens that service's data; an origin certificate can impersonate that server to Cloudflare. The customer WireGuard lane left with the old gateway (Deploy record 292). Tailscale is the mesh.",
   "rotationTrigger": "Every server move, plus per item: certificates per their validity, database passwords every 6 months.",
   "rotationPattern": "Single-secret cutover, or overlap with two alternating database roles.",
   "cells": [
    4,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    2.5,
    1,
    0,
    4,
    0,
    0
   ],
   "popup": {
    "t": "S16 — Other server secrets",
    "l": "Secret class · Low risk (rank 16 of 17)",
    "d": "Other server secrets are the local passwords, certificates and database passwords that belong to one server's own services. Each reaches only that server.",
    "x": [
     "Includes local and administrator passwords, origin certificates and database passwords.",
     "The customer WireGuard lane left with the old gateway (Deploy record 292). Tailscale is the mesh.",
     "Cloudflare issues the origin certificates, so it is where they are revoked.",
     "All are re-issued, not copied, when a server moves.",
     "A payment webhook signing secret from Stripe may sit here too; to be confirmed."
    ]
   }
  },
  {
   "id": "S2",
   "label": "S2 — Secure Shell (SSH) host keys",
   "name": "Secure Shell host keys",
   "tier": "Low",
   "rank": 17,
   "layer": "",
   "store": "On each server. Planned: host certificates from OpenBao so clients never have to trust on first use.",
   "usedBy": "The server's login service and administrators' known-hosts lists.",
   "blastRadius": "Impersonating the server to an administrator, only if the attacker also controls the network path. Low on the Tailscale network.",
   "rotationTrigger": "Rebuild only; compromise.",
   "rotationPattern": "Re-issue identity: the new server generates fresh keys.",
   "cells": [
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    1,
    0,
    4,
    0,
    0
   ],
   "popup": {
    "t": "S2 — Secure Shell (SSH) host keys",
    "l": "Secret class · Low risk (rank 17 of 17)",
    "d": "Secure Shell host keys prove a server's identity to administrators when they connect. They never leave the server and are replaced when it is rebuilt.",
    "x": [
     "Generated on each server and never copied.",
     "A rebuild generates fresh ones and records the fingerprints.",
     "Mostly matters on public login ports, which are being closed.",
     "Planned: OpenBao host certificates remove the trust-on-first-use step."
    ]
   }
  }
 ],
 "tiers": [
  {
   "id": "Critical",
   "def": "Account-wide or every customer"
  },
  {
   "id": "High",
   "def": "Can cross customers if mis-scoped"
  },
  {
   "id": "Medium",
   "def": "One customer"
  },
  {
   "id": "Low",
   "def": "One server's own services"
  }
 ]
}
```

---

## 4. Pop-up text per row

Each pop-up gives the definition first, then the facts. The same text is in `rows[].popup` above.

**S3 — Cloudflare master token** — The Cloudflare master token is the account-owned key that can create every other Cloudflare token Arc Forge uses. It has no expiry and no network limit, so whoever holds a copy holds the account.
- Highest risk in the estate: it reaches every customer's domain records, sign-in rules and tunnels.
- Lives in Samuel's Bitwarden vault and is copied to a protected file on each workstation where setup has run.
- Which machines hold that file is still being confirmed, so the agent column shows a question mark.
- Revoke it at Cloudflare, not just in the vault: a deleted vault item does not stop a stolen copy.
- Re-minting it needs the Cloudflare global key, which is break-glass material guarded by YubiKey.
- Stays out of OpenBao on purpose: it is the root that mints everything, so it stays with people, not machines.
- Fewer copies and a network allow-list are proposed to shrink its reach.

**S17 — Break-glass material** — Break-glass material is the small set of account-owner keys and recovery codes kept for when everything else has failed. It can undo or rebuild anything, so its only controls are who holds it and noticing when it is used.
- Holds the Cloudflare global key, Bitwarden recovery, the Linode account and console passwords.
- Kept only in Samuel's Bitwarden vault, unlocked by a YubiKey hardware key.
- No agent, server or workstation file ever holds a copy.
- Every use should raise an alert, and every use is followed by rotating what was used.
- A quarterly check proves it still opens, the YubiKey works and the Linode console works.
- OpenBao unseal shares join this set once OpenBao exists (planned).

**S12 — GitHub credentials** — GitHub credentials are the tokens and app keys that let people, agents and pipelines read and change Arc Forge's code. Because the platform repository builds every customer server, a stolen one is a path into all of them.
- Issued and revoked at GitHub.
- Today, agents and Cursor coding projects hold personal access tokens.
- The plan moves automation to a GitHub App whose tokens expire after one hour.
- Build pipelines then sign in to OpenBao with their own identity, so no long-lived secret is stored in them.
- A stolen organisation token was the cause of a real public supply-chain attack on a security scanner.
- Audit-log access, which proves an old token is unused before revoking it, depends on the GitHub Enterprise plan.

**S14 — Linode access tokens** — Linode access tokens are the keys to the hosting account's control panel interface. They cannot be narrowed to one server, so even a read-only token sees every customer server.
- Issued and revoked in Linode's Cloud Manager.
- An agent currently holds a read-only token for inventory.
- A write-scoped token could rebuild or delete any customer server, so write scopes are kept to named jobs.
- Linode has no short-lived credential engine, so tokens are stored and rotated on a schedule.
- Planned: per-job tokens with expiry, kept in OpenBao, with a reminder before expiry.

**S11 — Bitwarden Secrets Manager machine tokens** — Bitwarden Secrets Manager machine tokens are the first secret a script needs to fetch other secrets for machines, sometimes called secret zero. Today they are used only at deploy and rotation time, and their reach is exactly the projects each token can read.
- Live today: Bitwarden Secrets Manager is the machine source for secrets that services need.
- Scripts run from the gateway fetch a secret with a scoped machine token and install it as a protected file on the host.
- No running service reads Secrets Manager at runtime; services read only their protected file.
- Changing a secret means updating Secrets Manager, rewriting the file and restarting the service.
- Proposal, not approved: one machine account per job and per customer, each token with an expiry date.
- The one documented per-customer machine account was retired on 12 October 2026, along with its runtime file.
- Recurring automation uses machine tokens and never reads a person's vault.
- Once OpenBao is the machine source, these shrink to bootstrap and break-glass use.

**S4 — Cloudflare scoped tokens** — Cloudflare scoped tokens are narrower children minted from the master token for one job, such as deploying Workers or managing domain records. They are only as safe as their policy, which has been wider than its notes before.
- Minted from the master token and revoked at Cloudflare.
- One real token's notes said login test; its policy was account-wide sign-in, tunnel and Workers write.
- The old no-expiry domain-record token covers every domain and is first in line to be replaced.
- A scope change means minting a new token, so no old copy silently gains access.
- Agents should only ever hold a minted, scoped, expiring token for one task.
- Planned: a scheduled job mints, stores in OpenBao and revokes the old one after a health check.

**S10 — OpenTofu state secrets** — OpenTofu state is the record of everything the infrastructure code has built, and it can contain copies of the secrets those resources returned. Its encryption key is therefore as sensitive as everything inside it.
- Holds plain copies of secrets such as tunnel tokens and generated passwords.
- Where state is stored and whether it is encrypted is still being confirmed.
- The vendor map records state in Cloudflare R2 storage, so Cloudflare shows a question mark here.
- Decided: one state per customer, so one customer's state never holds another's secrets.
- Each state gets its own encryption passphrase, held in Bitwarden Secrets Manager for now.
- Planned: OpenBao holds one encryption key per state.

**S9 — age encryption keys** — age keys are the small encryption keys that lock secret files in git so only the intended server or person can open them. Losing one exposes every file ever locked to it, including old versions.
- Today the platform's secret files are locked to three YubiKey hardware keys.
- The decided interim gives each customer server its own key, made on the server and never copied off.
- One server, one key, one customer: a leak stays inside one customer.
- A server rebuild issues a new key rather than copying the old one.
- An offline operator recovery key would be the one cross-customer key, held as break-glass only. Not yet decided.
- Retires as the delivery method once OpenBao delivers secrets; may stay for offline backups.

**S1 — Secure Shell (SSH) user keys** — Secure Shell user keys are the private keys people and deploy jobs use to log in to servers as administrators. They are revoked by removing their public half from each server that trusts it.
- Every key is now held in Samuel's Bitwarden vault and unlocked by YubiKey.
- Revocation happens on each server, by removing the key from its trusted list.
- The shared deploy key that had root on the monitoring server has been split off to a non-root deploy user.
- Retired key backup files on that server were deleted; the register keeps their fingerprints as history.
- Admin access comes over the Tailscale network only, with the Linode console as break-glass.
- Planned: short-lived certificates from OpenBao, 8 to 24 hours for people and 1 hour for deploy jobs, so expiry does the revoking.

**S13 — Tailscale credentials** — Tailscale credentials are the joining keys, machine keys and sign-in clients that admit machines to the private management network. Whoever can mint them can add a machine that admins trust.
- Issued and revoked in Tailscale's admin console.
- Each server holds its own machine key, which does not expire by default.
- Joining keys are single-use, tagged and live under a day.
- That joining key is the only secret allowed in Linode's first-boot server data, because it is dead after use.
- Tags keep each customer server apart, and access rules deny customer-to-customer traffic.
- Rebuilding a server issues a new machine identity and removes the old one.

**S15 — Monitoring credentials** — Monitoring credentials are the tokens servers use to send logs to Grafana Cloud, and later to register with Wazuh. Read access can cross customers, and write access can hide an attack.
- Grafana Cloud issues the tokens; it is still being tested as the central log store.
- Where today's push tokens sit on each server is still being confirmed.
- Target: one push token per server, so a decommissioned server is cut off alone.
- Whether one customer's tokens can see another's logs is an open question.
- Wazuh is planned and not deployed, so its enrolment password and agent keys are planned holders only.

**S6 — R2 storage keys** — R2 storage keys are the access key pairs for Cloudflare's file storage, derived from a Cloudflare token. They should be limited to one customer's bucket.
- Issued from a Cloudflare token and revoked at Cloudflare.
- Should be one bucket per customer with a key scoped to it, never one key every server shares.
- Its secret half is a fingerprint of the token value, so the register must fingerprint it differently.
- Planned: short-lived credentials minted on demand, so long-lived parents stay off customer servers.

**S8 — Customer app secrets** — Customer app secrets are the model provider keys, chat channel bot tokens and integration keys a customer's agent uses. Each belongs to one customer and is revoked at the provider that issued it.
- Issued by model and channel providers such as xAI, Anthropic, OpenAI, Google Gemini and Telegram.
- Each server's full list is still being inventoried.
- If any provider key is shared across customers, that is a cross-customer risk to remove.
- OpenClaw reads them through secret references, and its audit check confirms none sit in plain text.
- Most model providers allow two live keys, so rotation causes no downtime.

**S5 — Cloudflare Tunnel tokens** — A Cloudflare Tunnel token lets a server connect outward to Cloudflare and receive one customer's web traffic without opening any inbound port. It is one per customer.
- One tunnel and one token per customer, so a leak stays with one customer.
- Rotation stops new connections only; a stolen token's live connections must also be disconnected.
- There is no overlap option, so rotation means a planned restart.
- Whether OpenTofu state holds a copy depends on how the tunnel is created, still to confirm.

**S7 — Customer gateway credentials** — Customer gateway credentials are the token or password that opens one customer's OpenClaw gateway. Cloudflare Access sign-in stands in front of it as a second lock.
- Checked on the customer's own server, so that is where it is changed.
- Cloudflare Access with multi-factor authentication guards it, so a leaked gateway password alone is not enough.
- Keycloak was chosen on 26 October 2026 (platform issue 175). Customer code is on main (pull request 171) and the box is not deployed. Staff code targets Google Cloud (pull request 391). Deploy record 385 is still open.
- Auth0 was ruled out for being closed source and holds nothing.
- Whether OpenClaw can accept two valid values during a change is still being tested.

**S16 — Other server secrets** — Other server secrets are the local passwords, certificates and database passwords that belong to one server's own services. Each reaches only that server.
- Includes local and administrator passwords, origin certificates and database passwords.
- The customer WireGuard lane left with the old gateway (Deploy record 292). Tailscale is the mesh.
- Cloudflare issues the origin certificates, so it is where they are revoked.
- All are re-issued, not copied, when a server moves.
- A payment webhook signing secret from Stripe may sit here too; to be confirmed.

**S2 — Secure Shell (SSH) host keys** — Secure Shell host keys prove a server's identity to administrators when they connect. They never leave the server and are replaced when it is rebuilt.
- Generated on each server and never copied.
- A rebuild generates fresh ones and records the fingerprints.
- Mostly matters on public login ports, which are being closed.
- Planned: OpenBao host certificates remove the trust-on-first-use step.


---

## 5. Label mapping to the vendor landscape register

| Spec column or holder | Register id(s) | Note |
|---|---|---|
| Cloudflare | `cloudflare` | Exact. |
| Tailscale | `tailscale` | Exact. |
| Linode (Akamai Cloud) | `linode` | Exact display name. |
| GitHub | `github` | Exact. |
| Grafana Cloud | `grafanacloud` | Status **testing** on the map, so it is not called live. |
| Model and channel providers | `xai`, `anthropic`, `openai`, `gemini`, `telegram` | One column groups five register entries. |
| Bitwarden password manager | `bitwarden` | The register has **one** Bitwarden entry. The spec splits it into a people column and a machine column. Both columns map to `bitwarden`. |
| Bitwarden Secrets Manager | `bitwarden` | As above. There is no separate register entry. |
| Yubico YubiKey | `yubico` | Exact display name. |
| SOPS with age | `sops` | age has no register entry. The SOPS entry already says it encrypts with age. |
| OpenBao (planned) | `openbao` | Status planned. Every OpenBao cell is Planned. |
| OpenTofu state | `opentofu` | Exact. |
| On each server | `linode` + `openclaw` | A holder, not a vendor. It means the customer or platform server itself. |
| Operator workstations | (none) | A holder, not a vendor. |
| Agents and Cursor | `cursor` | Also covers the shared agent machine and its bot secret cards, which are not on the map. |
| Keycloak (in S7 pop-up only) | `keycloak` | Status planned on the map. Customer code is on main (pull request 171) and the box is not deployed. Staff code targets Google Cloud (pull request 391). |
| Auth0 (in S7 pop-up only) | `auth0` | Status retired on the map (ruled out 24 October 2026). Holds nothing. |
| Wazuh (in S15 pop-up only) | `wazuh` | Built 27 October 2026 (Deploy record 297), on the main Vultr account. |
| Stripe (in S16 pop-up only) | `stripe` | Marked to be confirmed (see section 6). |
| PostgreSQL, Litestream, Caddy | `postgresql`, `litestream`, `caddy` | Named only inside S16 and S6 text, with no column of their own. The customer WireGuard lane left with the old gateway (Deploy record 292). |

---

## 6. Retired and removed keys (optional footnote, generic only)

- **Shared root key split (25 October 2026):** a shared deploy key was taken off root on the monitoring server and moved to a non-root deploy user with no admin rights. Root now trusts only Samuel's personal key. Three retired per-server vault keys, left in backup files, were deleted. Their fingerprints stay in the credential register as history and are deliberately **not** shown on the page.
- **Exposed Cloudflare test token (24 October 2026):** it was deleted at Cloudflare and verified dead. Its real policy was much wider than its notes. It appears on the page only as the lesson in the S4 pop-up, with no names or identifiers.
- **Stripe:** the register lists Stripe, and a payment-webhook route existed on the gateway. Shared memory says nothing live depends on Stripe webhooks. I found no recorded retirement of a Stripe signing secret, so the page shows it only as "to be confirmed" under S16.

---

## 7. Reviewer notes (not for the page)

- Source of truth: the secret rollover design, revision 1, sections 3 and 4.3. The class numbering S1–S17 is the design's numbering. The Cloudflare master token is **S3**, not S1, and keeping the design numbers means the register and page match.
- Settled 25 October 2026 (from the infrastructure and platform repositories): Bitwarden Secrets Manager is the live machine source today, used at deploy and rotation time by operator and agent scripts on the gateway, which install protected secret files on hosts. No running service reads it at runtime. So the vendor map's "machines read Secrets Manager at runtime" overstates it; S11 is now Holds, and only the one-account-per-job-and-per-customer split stays a proposal.
- **To correct separately (Ark's design doc, not edited here):** the secret rollover design understates S11. It frames machine delivery as interim per-host age keys plus per-customer OpenTofu state, but Bitwarden Secrets Manager is already the live deploy-time machine source.
- Open items shown as "Holds?":
  - which machines hold the master token file (S3)
  - whether agents hold scoped Cloudflare tokens today (S4)
  - where OpenTofu state lives and whether it is encrypted (S10)
  - whether tunnel tokens are in OpenTofu state (S5)
  - where Grafana push tokens sit on servers (S15)
  - where the scripts' Secrets Manager machine token files are kept between runs (S11, agents column)
- Words follow the page rules: full words, with a short form written once in brackets where it helps, for example "Secure Shell (SSH)".
- Generated by `build_key_holder_spec.py` in this folder from `key-holder-view.template.md`. Edit rows in the script and prose in the template, then re-run it; it rewrites this file and `key-holder-view.json` together.
