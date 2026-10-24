# Migrate prod-arc-haven onto platform

Docs-only runbook. **No live plan/apply from this document alone.** Privileged
provider writes run only from **prod-forge-gateway**, never from a cloud agent
or workstation. Stock OpenClaw only. No secret values in issues, PRs, logs, or
this file (names and ids only).

**Scope:** Arc Forge's **internal** box **prod-arc-haven** (not a customer).
First migration onto `arcforgelabs/platform`.

**Access team domain:** Cloudflare Access team **`steep-queen-0096`**. Do not
rename. GitHub OAuth and other callbacks are tied to it.

**Sources (prefer in this order):**

1. Yak live Linode inventory, 24 Oct 2026 23:40 ACDT (Project store
   `docs/INVENTORY.md`) — more current than infrastructure `docs/vps.md`.
2. `origin/main` of this repo (SHA recorded in the PR Evidence when this
   runbook lands).
3. platform#117 (Customer Gateway as code), #122 / [PR #123](https://github.com/arcforgelabs/platform/pull/123)
   (golden-rebuild scripts for `prod-goldtest`, in-flight until merged).
4. infrastructure#317 (real agent turn checks, not just health) — **status
   unknown from environments that cannot read that repo**; the requirement
   still stands in Phase 0.

---

## Hard rules

| Rule | Detail |
|---|---|
| Live plan/apply | **Only** from prod-forge-gateway under a Deploy record |
| OpenClaw | Stock upstream only (pin in role: **2026.10.4**) |
| Secrets | Never paste tokens, tunnel tokens, R2 keys, passphrases, or decrypted SOPS |
| Tooling | Open-source / portable (OpenTofu, Ansible, stock OpenClaw, Cloudflare, Tailscale, Linode) |
| Access team | Keep **steep-queen-0096** |
| Old host | Leave the current Haven Linode **untouched** until Samuel sign-off after cutover |

---

## Facts used as given (Haven today)

| Item | Value |
|---|---|
| Label | `prod-arc-haven` |
| Linode ID | **103359198** |
| Plan | **g6-standard-4** (8 GB) |
| Public IPv4 | 45.79.239.239 (inventory) |
| WireGuard (`wg-arcforge`) | **10.248.0.19** |
| Cloud Firewall | **11170949** (`prod-arc-haven-fw`). Yak confirms: admits only **14.1.95.135** and the **tailnet** on **tcp 2222**. The new host's Cloud Firewall **must match** this allowlist (same sources, same port only). |
| OpenClaw | Stock **2026.10.4** ("Arc"); gateway on loopback (typical :18789) |
| Also on box | Local **LiteLLM** (not only OpenClaw) |
| Public hostnames | `team.arcforge.au`, `widgets.arcforge.au` (CF tunnel; both behind Access) |
| Access | Team domain **steep-queen-0096** (do not rename). `team.arcforge.au` and `widgets.arcforge.au` use Samuel's **security-key** Access policy — the new host's Access app(s) **must keep that exact policy**; verification must confirm it. |
| Tailscale (per network notes; not re-read live) | Tags **`tag:openclaw-gateway`**, **`tag:database-client`**; grants involving tcp **11434/11436** exist live and are **not** in the repo policy |
| Workstation node | Samuel's workstation runs an **`openclaw-node`** service **connected to Haven** (repoint + re-pair on cutover; reverse on rollback) |
| Backups | 6-hourly OpenClaw backup to R2; **Litestream removed** in 17 Oct stock cutover; restore-drill status since then **unknown** |
| Manual snapshot | **`pre-stock-layout-20261013`** |
| Also inventory | widgets service; local-model grant from **workstation-01**; stale UFW rules |

**Single failure domain (known risk, not solved here):** all Linode hosts and
Linode Backup Service copies are in **Sydney** (`ap-southeast`). Do not treat
Linode Backup alone as geographic DR.

**Linode API token gaps (list as unknowns):** the inventory token could not
read **firewall rules** (Haven's allowlist above is from Yak's confirmation,
not that token), **DNS**, or **alert definitions**. Those gaps stay until a
broader read-only token or console check for other hosts / alert defs.

---

## Prerequisite — reconcile live Tailscale policy into code

**Before any Tailscale ACL apply that could affect Haven or customer tags:**

Applying the repo tailnet policy **as-is would cut Haven off**. Live tags
`tag:openclaw-gateway`, `tag:database-client`, and tcp **11434/11436** grants
are present on the live net (network notes) and **absent** from the policy
checked into the repos that agents can see on `main`.

1. Read the **live** Tailscale ACL (admin console or API from the gateway —
   Samuel-held credential).
2. Diff against whatever lands as the platform Tailscale stack / policy
   (in-flight work has existed for `tofu/tailscale`; treat `main` as source of
   truth once merged).
3. Encode the live Haven-needed tags and grants in code **first**.
4. Plan from the gateway; apply only with Samuel's yes and a Deploy record.

This is a **Phase 0 and Phase 1 prerequisite**. Do not skip it because
`tag:customer` is the long-term customer shape — Haven today is not on that
tag.

---

## Recommendation: Phase 0 uses **prod-goldtest**, not prod-golden

| Live box | Linode ID | Plan | Notes |
|---|---|---|---|
| **prod-golden** | **108467671** | **g6-standard-2** | Hand-built 18 Oct 2026; **`golden.arcforge.space`** live behind Access; **not in any repo** as code; tags `customer`, `golden-test`; reference for module/role design |
| **prod-goldtest** | (does not exist yet) | intended g6-standard-2 | Named in #122 / PR #123; wipe/rebuild scripts **refuse** any host whose name does not start with `prod-goldtest` |

**Decision recorded in this runbook: create `prod-goldtest`. Do not reuse or
replace `prod-golden` for Phase 0.**

Why:

- PR #123's `rebuild.sh` / `wipe-openclaw.sh` hard-refuse non-`prod-goldtest`
  names so the golden reference cannot be wiped by accident.
- Recreating names that already exist (`golden.arcforge.space`, Access app,
  tunnel) fails or collides; importing golden mid-proof mixes reference and
  throwaway.
- Throwaway must be safe to tear down; golden should stay until a deliberate
  import-or-retire track under #117's gate.
- #122 already asks Samuel for a yes to **build** `prod-goldtest`.

Retire or import **prod-golden** later as its own step — out of scope for
Haven cutover except as a comparison measure target (`measure.sh`, owner's
yes).

---

## Phase 0 — Throwaway proof (`prod-goldtest`)

Prove the path end-to-end **before** touching Haven. All commands from
**prod-forge-gateway**, from a merged (or explicitly Deploy-recorded) commit.

### 0.0 Prerequisites (Samuel yes where marked)

| Step | Needs Samuel yes? |
|---|---|
| Reconcile live Tailscale policy into code (see above); do not apply a drifted ACL | **Yes** before any ACL apply |
| Mint / merge `secrets/tofu-state/customers.sops.yaml` if still missing; gateway `plan/` + `apply/customers.env` | Gateway work; Samuel for secrets unlock as usual |
| Confirm R2 state bucket for `customers` exists (bootstrap) | If bootstrap apply needed: **Yes** + Deploy record |
| Wire `tofu/customers` into plan lists when ready; keep **out** of `APPLY_STACKS` until proof | Process yes on apply enable later |
| Merge or land enough of #117 / host_secrets bridge that Ansible can get tunnel + R2 credentials | Code may land without live apply |

### 0.1 Create the throwaway (Samuel: **Yes**)

1. Add `customers/goldtest.yaml` by PR (no secrets; staff/support from Samuel).
2. From prod-forge-gateway, under a **Deploy record**: plan then apply
   `tofu/customers` for goldtest only → Linode `prod-goldtest`, Access app,
   tunnel, DNS on `*.arcforge.space`, R2 backup bucket, Tailscale join key
   with **`tag:customer`**, firewall.
3. Bridge sensitive `host_secrets` →
   `/etc/arcforge/secrets/customers/goldtest.json` on the gateway (root only).
   This is the open #117 runner step — implement minimally if still open.
   Never print the file.

### 0.2 First live run of `openclaw-gateway`

```bash
# On prod-forge-gateway, from a merged commit checkout
cd ansible
ansible-playbook playbooks/openclaw-gateway.yml -e customer=goldtest --check --diff
ansible-playbook playbooks/openclaw-gateway.yml -e customer=goldtest --diff
```

Expect: stock OpenClaw install, golden config, cloudflared, backups enabled,
checks in the role README. The role has **not** been proven on a host as of
the inventory date — expect follow-up PRs.

Optional timing loop once PR #123 scripts are on `main`:
`scripts/golden-rebuild/rebuild.sh` (twice).

### 0.3 Access + tunnel + Tailscale

- Unauthenticated GET to the goldtest hostname → **302** to Access
  (`steep-queen-0096`).
- Tunnel healthy; widgets hostname behaviour per module (no Access on widgets
  path in the customer module design).
- Host joined with **`tag:customer`**; SSH from gateway as `arcforge` on
  **2222** over the tailnet grant `tag:gateway` → `tag:customer` tcp:2222.

### 0.4 Restore a **real** R2 backup onto the throwaway

1. Take or choose a real OpenClaw backup object from an allowed source
   (goldtest's own `backup create --verify`, or a copy Samuel approves —
   **not** a production Haven wipe).
2. Restore onto the throwaway (role `--tags restore-check` pattern: restore
   into a **spare folder** first; then a full restore only if Samuel yes).
3. Record command, commit, result in the Deploy / #122 issue. No secret
   material in the comment.

### 0.5 Real agent turn check (not just health)

- Pass role checks: `gateway status --deep`, security audit bounds, Access
  302.
- **Additionally:** complete a **real agent turn** (send a message, get a
  model reply through the Access-fronted UI or documented CLI path). Health
  alone is not enough.
- infrastructure#317 describes this class of check; if that issue is
  unreadable in a given environment, mark it **unknown** and still perform
  the turn check here. Capture evidence without pasting secrets or full
  customer/personal content.

### 0.6 Teardown (Samuel: **Yes**)

Remove `customers/goldtest.yaml` (or destroy path per #117 way-back), apply
from gateway so Linode / tunnel / Access / R2 for goldtest go away, delete
gateway secrets file for goldtest. Confirm prod-golden and prod-arc-haven
were never targeted.

**Phase 0 exit:** written evidence that plan/apply, role, host_secrets,
Access/tunnel, Tailscale join, real R2 restore, and real agent turn all
passed on the throwaway, then teardown completed.

---

## Phase 1 — Haven itself

Do not start cutover until Phase 0 exit is done.

### 1.1 Inventory (read-only)

Capture before any write. Prefer live reads from the gateway over stale docs.

| Area | What to record (ids/names only) |
|---|---|
| Compute | Linode **103359198**, plan g6-standard-4, disks, configs, Backup Service window |
| Firewall | ID **11170949**; allow **only** **14.1.95.135** and the **tailnet** on **tcp 2222** (Yak). Confirm still true at cutover time. |
| Network | Public IP; WG **10.248.0.19**; Tailscale node id/tags; stale **UFW** rules on host |
| Edge | Tunnel name/id; CNAMEs `team.arcforge.au`, `widgets.arcforge.au`; Access app(s); team **steep-queen-0096**; confirm both hostnames use Samuel's **security-key** policy (ids/names only) |
| OpenClaw | Version confirm; agent name; listeners; sandbox; backup schedule to R2; last backup object names (not keys) |
| LiteLLM | Local service unit/ports; what depends on it (Haven vs workstation grants) |
| Widgets | Process/port (module expects :18790 on customer shape — confirm Haven) |
| Workstation `openclaw-node` | Service on Samuel's workstation **connected to Haven**: how it finds the gateway (hostname/tailnet), pair state, what breaks if Haven moves |
| Grants | Local-model grant from **workstation-01** (ports **11434/11436** class); database-client use |
| Snapshots | Manual **`pre-stock-layout-20261013`**; latest Linode Backup |
| Monitoring | Existing blackbox / control-UI probes for `team.arcforge.au` (and widgets if any); Grafana Cloud targets |
| DNS / alerts | **Unknown** via current Linode token — console or Cloudflare read |

### 1.2 Target state on platform repo

Intended end state (adjust only with Samuel yes):

- Haven represented in git (likely `customers/<name>.yaml` **or** a dedicated
  internal stack — **Samuel decides**; domains today are `*.arcforge.au`,
  while `tofu/customers` on `main` names `*.arcforge.space`).
- Cloudflare Access app + tunnel + DNS managed by OpenTofu; **same** Access
  team domain **steep-queen-0096**; Access policies for `team` / `widgets`
  remain Samuel's **security-key** policy (exact match, not a weaker stand-in).
- Cloud Firewall on the new host **matches** Haven today: only **14.1.95.135**
  and the **tailnet** on **tcp 2222**.
- Host configured by `ansible/roles/openclaw-gateway` (stock OpenClaw), plus
  **explicit** handling for LiteLLM, widgets, workstation **`openclaw-node`**,
  and any non-module Tailscale tags/grants until those are folded into code.
- R2 OpenClaw backups on the platform pattern; Linode Backup retained until
  sign-off.
- Operator access: Tailscale SSH 2222 from gateway (and/or WG control lane
  during transition — do not drop WG until Tailscale path is proven).
- Monitoring enrolled on the **new** host **before** cutover (see §1.4a).

### 1.3 Data move — recommend with tradeoffs (Samuel decides)

| Option | Idea | Pros | Cons |
|---|---|---|---|
| **A. New host + cutover (recommended)** | Build `prod-haven` (or agreed name) from platform code; restore OpenClaw data from R2; cut DNS/tunnel; keep **103359198** powered on until sign-off | Rollback = point DNS/tunnel back; old disk untouched; matches Phase 0 path | Temporary double run cost; LiteLLM/widgets/grants must be rebuilt or moved; domain/module mismatch to resolve |
| **B. In-place adopt** | Import existing Linode/CF/Tailscale objects into state; Ansible converge on **103359198** | No second box; keeps WG IP | Import sharp edges (tunnel tokens, Access); harder rollback; first live role run on the real internal agent; stale UFW/firewall drift |

**Recommendation: A (new host + cutover).** Phase 0 already proves A.
Rollback keeps the old Linode untouched. Option B only if Samuel accepts
import risk and a break-glass window on the live agent.

Whichever option: take a fresh OpenClaw backup and confirm Linode snapshot /
Backup freshness **before** cutover. Restore-drill status since Litestream
removal is **unknown** — run a restore into a spare path on the **new** host
before users are pointed at it.

### 1.4a Monitoring enrolment **before** cutover

Enrol the **new** host in monitoring **before** users are pointed at it
(**Samuel: Yes** for any live probe/config change under a Deploy record):

1. Blackbox / control-UI (or equivalent) **probes for `team.arcforge.au` and
   `widgets.arcforge.au`** aimed at the new front door once it can answer
   without stealing production DNS — or staged probes that become primary at
   cutover. Do not drop existing probes on the old host until after soak.
2. Placeholder for **Wazuh** and **Alloy** (Grafana) enrolment: follow
   **Ark's design** when it lands; until then record "pending Ark design" in
   the Deploy record and do not invent a one-off agent install.
3. Confirm Grafana Cloud (or self-hosted path) sees the new host's intended
   signals before cutover.

### 1.4 DNS / Access / tunnel cutover

1. Pre-create or import Access app and policies on **steep-queen-0096** (no
   rename). Attach Samuel's **security-key** policy to both `team.arcforge.au`
   and `widgets.arcforge.au` exactly as today — do not substitute email-only
   or weaker MFA.
2. Bring tunnel + ingress on the **new** host (or updated ingress on adopt).
   Ensure Cloud Firewall matches §Facts (14.1.95.135 + tailnet, tcp 2222 only).
3. Lower TTLs ahead of time if DNS is not already Cloudflare-proxied only.
4. Cut CNAMEs / tunnel routes for `team.arcforge.au` and `widgets.arcforge.au`
   in one controlled window (**Samuel: Yes**).
5. **Workstation `openclaw-node`:** repoint at the new Haven gateway and
   **re-pair** the node (Samuel present for workstation unlock / pairing).
   Do not leave the workstation paired only to the old host after cutover.
6. Do not recreate OAuth callbacks that embed the Access team hostname.

### 1.5 Verification

- Access 302 on `team.arcforge.au` and expected Access behaviour on
  `widgets.arcforge.au`; confirm both still enforce Samuel's **security-key**
  policy (policy name/id in evidence — no secrets); team domain still
  **steep-queen-0096**.
- Cloud Firewall on the serving host matches: only **14.1.95.135** and the
  **tailnet** on **tcp 2222**.
- `gateway status --deep`; security audit bounds; no unexpected public
  listeners.
- **Real agent turn** on Haven (same bar as Phase 0).
- Backup create --verify; offsite visible in R2 (names only in evidence).
- Tailscale SSH from gateway; WG path still available until decommission.
- LiteLLM and workstation-01 local-model grant still work, or agreed
  replacement documented.
- Workstation **`openclaw-node`** is paired to the **new** Haven and completes
  a node-path check Samuel accepts.
- Monitoring: probes for team/widgets green against the new path; Wazuh/Alloy
  status noted (enrolled per Ark design, or explicitly still pending).

### 1.6 Rollback (old Linode untouched)

Until Samuel signs off:

1. Point `team` / `widgets` DNS and tunnel ingress back to **103359198**.
2. Confirm Access still on **steep-queen-0096** with the **security-key**
   policy on both hostnames.
3. **Re-pair** workstation **`openclaw-node`** back to the old Haven gateway.
4. Leave the new host up for forensics or destroy only with yes.
5. **Do not** delete, rebuild, or power off Linode **103359198** without an
   explicit Samuel yes after soak. Do not revoke old-host credentials until
   §1.8.

### 1.7 Expected downtime and what users notice

| Window | What users notice |
|---|---|
| Pre-cutover backup / restore / monitoring enrol on new host | None on team.arcforge.au |
| DNS / tunnel cutover (option A) | Brief errors or Access retries on `team.arcforge.au` and widgets; active sessions may need re-login; agent mid-turn may fail once |
| Workstation `openclaw-node` repoint / re-pair | Node work from the workstation pauses until re-paired |
| LiteLLM / local-model gap if not moved first | Model calls that depended on Haven LiteLLM or workstation grants fail until restored |
| Rollback | Second short blip; `openclaw-node` re-pair again; then behaviour returns to pre-cutover Haven |

### 1.8 Decommission after sign-off (Samuel: **Yes**)

Only after soak and explicit sign-off that the new host is permanent. Old
Linode may still be powered on until this step finishes credential revoke.

1. **Rotate / revoke** the old host's **Cloudflare tunnel** credentials (so a
   powered-on old box cannot steal traffic).
2. **Rotate / revoke** the old host's **R2 backup** token (bucket access for
   that host only; do not delete backup objects here).
3. **Revoke** the old host's **Tailscale node key** (remove/expire the node).
4. **Remove** the old host's **WireGuard peer** from `wg-arcforge` (drop
   **10.248.0.19** from the hub config on prod-forge-gateway under a Deploy
   record).
5. Then power off / delete Linode **103359198** only with a further Samuel
   yes (may be the same window if he says so in one Deploy record).

Never paste rotated secret values into the Deploy record — names, ids, and
"revoked" only.

Aim for a short announced window. Exact minutes depend on Cloudflare proxy
(usually fast) and whether tunnel connector restart is required — measure on
goldtest first.

---

## Unknowns (explicit)

Do not invent answers; resolve with a read or Samuel.

1. Cloudflare live Access/tunnel/DNS detail beyond Samuel's confirmed
   **security-key** policy on team/widgets — inventory could not read CF API
   (token gap as of 24 Oct notes). Re-confirm policy ids at cutover.
2. Live Tailscale ACL and device list — not re-read; drift vs repo is asserted
   from network notes.
3. Cloud Firewall rule bodies for **other** hosts — Linode token cannot read
   firewall rules. Haven **11170949** allowlist is Yak-confirmed
   (14.1.95.135 + tailnet, tcp 2222); still re-check at cutover.
4. Linode DNS and **alert definitions** — token cannot read.
5. Restore-drill status for Haven (and peers) **since 17 Oct** Litestream
   removal.
6. Exact on-host process list / OpenClaw version verify (inventory was not
   SSH-verified on 24 Oct).
7. How widgets and LiteLLM are supervised on Haven (unit names, ports).
8. Whether workstation-01 local-model grant must remain during/after cutover.
9. Exact `openclaw-node` pair/repoint procedure on Samuel's workstation
   (commands stay on the workstation; document outcome only).
10. Whether Haven is modeled as `customers/haven.yaml` (with `.au` exceptions)
    or a non-customer stack.
11. Whether R2 bucket for Haven backups already matches platform naming.
12. infrastructure#317 full text / acceptance criteria — **unknown** if the
    infrastructure repo is not readable; requirement for a real agent turn
    remains.
13. Ark's Wazuh / Alloy enrolment design for customer/internal Gateways
    (placeholder until it lands).
14. Paper age recipient / customers state passphrase readiness on gateway.
15. Whether `tofu/customers` R2 state bucket and gateway env files already
    exist.
16. prod-golden long-term: import vs delete after goldtest proof (#117 gate).

---

## Every step that needs Samuel's yes

| # | Decision / action |
|---|---|
| 1 | Create **prod-goldtest** (Linode + CF + R2 + Tailscale) from gateway |
| 2 | Any live **plan/apply** of provider stacks (customers, bootstrap, Tailscale policy) |
| 3 | Apply reconciled Tailscale ACL that could affect Haven |
| 4 | Data-move choice: **A new host + cutover** (recommended) vs **B in-place adopt** |
| 5 | How Haven is represented in git (customers file vs internal stack; `.au` vs `.space`) |
| 6 | DNS / Access / tunnel **cutover** window |
| 7 | Enrol monitoring probes (and later Wazuh/Alloy per Ark) on the new host before cutover |
| 8 | Workstation **`openclaw-node`** repoint + re-pair (and reverse on rollback) |
| 9 | Full restore onto a host that will serve users (beyond spare-folder drill) |
| 10 | Post-sign-off decommission: revoke old tunnel / R2 token / Tailscale node key; remove WG peer **10.248.0.19** |
| 11 | Destroy / power off / delete old Linode **103359198** (only after soak + sign-off) |
| 12 | Teardown of goldtest |
| 13 | Import or delete **prod-golden** (separate from Haven; do not mix into Phase 0) |
| 14 | Broader Linode/Cloudflare/Tailscale read-only tokens if agents must close unknowns |

---

## Related platform work (do not duplicate)

| Issue / PR | Role |
|---|---|
| #117 | Customer file → tofu + ansible path; host_secrets bridge still open |
| #122 | Warm goldtest rebuild goals |
| [PR #123](https://github.com/arcforgelabs/platform/pull/123) | In-flight `scripts/golden-rebuild/` (prefer what lands on `main`) |
| #88 #89 #91 | Historical Haven deploys (alerts/heartbeat); context only |

---

## What this runbook deliberately does not do

- No live infrastructure changes.
- No secrets, tokens, or decrypted values.
- No rename of **steep-queen-0096**.
- No multi-region DR design (Sydney single failure domain noted only).
- No customer (Embark/Horizon) migration — Haven first, internal only.
