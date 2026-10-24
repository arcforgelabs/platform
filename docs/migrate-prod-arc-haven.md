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
| Cutover secrets | **Gate B2** (go/no-go): full gateway credential rotation at cutover — see below |
| Old host | Leave the current Haven Linode **untouched** until Samuel sign-off after cutover |
| Customer reuse | Do **not** use this migration pattern for customer boxes until the **Customer-use gate** below is closed |
| Platform harden | **Gate §3** (go/no-go): gateway + monitoring hardening before Phase 0 secrets bridge — see below |

---

## Go/no-go gates (Ark r2)

These are **blocking**. A failed gate means **stop** — no secrets bridge, no
goldtest apply, no Haven DNS flip.

### Gate B2 — full gateway credential rotation at cutover

At Haven cutover the new host gets **freshly issued** credentials only —
**never copied** from the old host. Old credentials are **revoked where they
were issued** (provider revoke), not merely superseded on paper:

| Credential | At cutover |
|---|---|
| Cloudflare **tunnel token** | New issue on new host; old token **revoked** at Cloudflare |
| **R2** host/backup key | New issue on new host; old key **revoked** where minted |
| OpenClaw **gateway password** | Freshly issued on new host; old password retired (no copy onto new host) |

**No-go** if any of those is copied from old → new, or if an old token/key
still works after cutover when it should have been revoked (except the
§1.6 rollback window rules for deliberately keeping old-host reachability
until sign-off — then finish revoke in §1.8).

Cutover is built on the **hardened target state** (Gate §3 done): operators
reach the gateway over the hardened path (tailnet SSH, root off, firewalls
up), not the pre-harden public posture.

### Gate §3 — hardening before Phase 0's secrets bridge

**Before** minting customer state keys, writing gateway env files, or
bridging `host_secrets` for goldtest/Haven, the platform must match this
hardened target (Yak + Ark design; Samuel: **Yes** + Deploy records):

| Host | Required |
|---|---|
| **prod-forge-gateway** | Linode **Cloud Firewall** **plus** host **nftables**; **SSH tailnet-only**; **root login off** by Haven cutover; old **ssh-rsa** key **retired** |
| **prod-monitoring** | Linode **Cloud Firewall** **plus** host **nftables**; **SSH tailnet-only**; **RustDesk taken off the public internet** |

Also settle origin exposure using the unknowns below (what serves 80/443).

**No-go** for Phase 0 secrets bridge until Gate §3 is evidenced or Samuel
waives it in writing on the step issue. **No-go** for Haven cutover until
gateway **root login is off** and the **ssh-rsa** key is retired.

---

## Customer-use gate (Ark)

This runbook migrates **internal** Haven only. The same pattern is **not** used
for customer boxes until **all four** are closed:

| # | Gate | Why (today on `main`) / status |
|---|---|---|
| **(a)** | **Per-customer state**, or secrets kept **out of** state | Today: `tofu/customers` holds every tenant's sensitive `host_secrets` in **one** state via `for_each`. **Decided (interim for first customer):** **per-host age keys** plus **per-customer OpenTofu state**; the gateway secrets file is **deleted after each run**. **OpenBao (#28) comes later** — do not wait on OpenBao for the interim path. |
| **(b)** | **Per-tenant Access groups**, **mandatory MFA**, **device posture** on the support policy, and Access **audit logging** | Template is **`email_code` only**; one shared **Arc Forge support** group reaches every tenant. Vehicle for Ark's per-tenant MFA fix: the **per-tenant Access policy** module input (**decided** below). |
| **(c)** | A documented **rotation** and **customer-offboarding** procedure | Not proven end-to-end beyond this Haven-oriented runbook |
| **(d)** | **Per-tenant Wazuh** and **Loki** tenancy | Not designed/landed for customer Gateways yet |

Until then: Embark, Horizon, and any future customer VPS stay off this path
(except that **(a)**'s interim shape is decided and may be built as code when
Samuel schedules it — still not a green light for customer cutover until
**(b)–(d)** close too).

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

## Prerequisites (before Phase 0 secrets bridge)

Gate **§3** (above) is the hardening go/no-go. Inventory still notes
prod-forge-gateway and prod-monitoring lacked Cloud Firewalls, public SSH
exposure, RustDesk on the public internet (monitoring), and root SSH on the
gateway (14 Oct audit) — treat live drift as unknown until Samuel's
read-only sudo check (unknowns below).

### Reconcile live Tailscale policy into code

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

### Decided — Haven representation + per-tenant Access policy

**Samuel decided:** Haven uses the same `customer-gateway` module customers
will use. The module gets a **per-tenant Access policy** input covering:

- MFA requirement
- Allowed methods (so Haven can express **security-key**; not locked to
  `email_code`)
- Staff rules

That input is also the vehicle for **Ark's per-tenant MFA fix** (Customer-use
gate **(b)**).

**Code prerequisite before goldtest uses the module:** this Access-policy
input must land on `main` (or the Deploy-recorded commit goldtest applies)
**before** Phase 0 creates `prod-goldtest` through `tofu/customers`. Do not
apply goldtest against today's module defaults and hope to retrofit
security-key later for Haven.

#### Follow-up PR (proposed — **do not open yet**)

Separate code PR, not this docs PR. Suggested title and scope for when Samuel
asks for it:

- **Suggested title:** `feat: per-tenant Access policy input on customer-gateway`
- **Scope:**
  - Add a typed input on `tofu/modules/customer-gateway` for per-tenant Access
    policy (MFA requirement, allowed methods, staff rules).
  - Wire it from `customers/<name>.yaml` (schema + `platform-plan-source`
    customers schema).
  - Express Haven-capable **security-key** (and keep `email_code` for tenants
    that still use it).
  - Offline `tofu/customers` tests updated; no live plan/apply in that PR
    unless Samuel asks.
  - Docs cross-link from `customers/README.md` and the module README.
- **Out of scope for that PR:** live goldtest/Haven apply; OpenBao; splitting
  `tofu/customers` state (see interim secrets decision below).
- **Opens later:** only when Samuel (or the coordinator) asks — **not** as
  part of landing this runbook.

### Decided — interim secret delivery (first customer / goldtest)

**Samuel decided:** until OpenBao is ready, deliver host secrets as:

1. **Per-host age keys**, and
2. **Per-customer OpenTofu state** (not one shared state holding every
   tenant's `host_secrets`), and
3. The **gateway secrets file deleted after each run** (no lingering
   `/etc/arcforge/secrets/customers/<name>.json` between runs).

**OpenBao (#28)** comes **later** — do not block goldtest/Haven interim path
on OpenBao Agent. Implement the interim shape in follow-up code when
scheduled; this runbook only records the decision.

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
| **Gate §3** harden: Cloud Firewall **+ nftables** on **prod-forge-gateway** and **prod-monitoring**; RustDesk off public net; SSH tailnet-only; gateway root off by cutover; retire **ssh-rsa** | **Go/no-go** before secrets bridge (**Yes** or written waive) |
| Samuel **read-only sudo** check of gateway host firewall rules (unknown #1) | **Yes** |
| Settle what serves gateway **80/443** / Cloudflare vs tunnel (unknown #2) | Design yes with Yak + Ark |
| Reconcile live Tailscale policy into code (see above); do not apply a drifted ACL | **Yes** before any ACL apply |
| Land **per-tenant Access policy** module input (decided; follow-up code PR — not opened yet) | **Code prerequisite before goldtest uses the module** |
| Interim secrets: per-host age keys, per-customer state, delete gateway secrets file after each run (OpenBao #28 later) | Build when scheduled; **decided** shape |
| Mint / merge per-customer state keys / gateway env as the interim shape requires | **Only after Gate §3**; Samuel for secrets unlock as usual |
| Confirm R2 state bucket(s) for customers exist (bootstrap) | If bootstrap apply needed: **Yes** + Deploy record |
| Wire customers stack(s) into plan lists when ready; keep **out** of `APPLY_STACKS` until proof | Process yes on apply enable later |
| host_secrets bridge (#117) aligned with interim delete-after-each-run | Code may land without live apply; bridge runs only after Gate §3 |

### 0.0a Phase 0 pre-apply drills (Ark; before any real apply)

**Before any real** customers-stack apply or `openclaw-gateway` run against
goldtest, pass both drills from the hardened gateway (Deploy record; no
secrets in comments):

1. **Goldtest edge-firewall test** — prove the intended Cloud Firewall +
   nftables posture (or a documented dry-run against a throwaway/rule plan)
   so a mis-applied edge rule cannot strand the first live goldtest apply
   without a known recovery path.
2. **LISH recovery test** — prove Linode LISH (or equivalent out-of-band
   console) recovery works for the operator path that will be used if
   tailnet/SSH/firewall locks the host out.

**No-go** for the first real goldtest apply until both pass.

### 0.1 Create the throwaway (Samuel: **Yes**)

**Blocked on** Gate **§3**, the §0.0a drills, and the follow-up code PR for
**per-tenant Access policy** input (proposed above — **not opened yet**).
Do not apply goldtest through today's module until the Access-policy code
lands.

1. Add `customers/goldtest.yaml` by PR (no secrets; staff/support from Samuel;
   Access policy fields once the schema exists).
2. From prod-forge-gateway, under a **Deploy record**: plan then apply the
   customers path for goldtest only → Linode `prod-goldtest`, Access app,
   tunnel, DNS on `*.arcforge.space`, R2 backup bucket, Tailscale join key
   with **`tag:customer`**, firewall — using **per-customer state** per the
   interim secrets decision.
3. Bridge sensitive `host_secrets` onto the gateway for the Ansible run only
   (root-only path), then **delete the gateway secrets file after the run**
   (interim decision). Prefer the decided **per-customer state** + **per-host
   age keys** shape over one shared multi-tenant state. Align #117's bridge
   with delete-after-each-run. Never print secret values.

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
  path in the customer module design — goldtest may differ from Haven's
  security-key-on-both pattern; still prove Access enforcement on the
  hostname(s) that *are* Access-fronted).
- Host joined with **`tag:customer`**; SSH from gateway as `arcforge` on
  **2222** over the tailnet grant `tag:gateway` → `tag:customer` tcp:2222.

### 0.3a Must exercise before Phase 0 exit (Ark)

Phase 0 is incomplete unless all three are proven on the throwaway. Do not
hand-wave these into Phase 1.

| Exercise | What to do on `prod-goldtest` | Rollback note |
|---|---|---|
| **1. Secret rotation** | Issue a **second** set of host secrets (Gateway password / backup passphrase / R2 host credentials as the role allows) and apply them so the host no longer depends on the first set. Confirm the old set no longer works for the paths you rotated. Never print values. | Keep the pre-rotation secrets file (or Bitwarden refs) on the gateway long enough to re-apply the previous set if the rotation breaks the throwaway; then destroy both sets at teardown. |
| **2. Tunnel re-issue** | Mint a **new** Cloudflare tunnel token for goldtest, install it on the host, restart cloudflared, confirm the hostname still answers. Confirm the **previous** token is revoked or unused (old connector cannot serve). | Re-issue again from the stack/host_secrets path, or destroy the tunnel with goldtest teardown. Do not fall back to copying a token from another host. |
| **3. Access carry-over + enforcement before "cutover"** | Attach the intended Access policy (for goldtest: the policy Samuel chooses as the stand-in; for Haven later: **security-key**). **Blocking:** before any DNS flip that would make the throwaway the public name (or before declaring tunnel cutover done on goldtest), prove Access is enforced **through this host** — unauthenticated request gets Access challenge/302 to **steep-queen-0096**, and a security-key (or chosen) login succeeds only under that policy. | Roll Access app/policy attachment back to the prior policy id; leave DNS on the previous target. Do not flip DNS if enforcement failed. |

If any of the three fails, **stop**. Fix in a code/Deploy follow-up; do not proceed to Haven.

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

### 0.6 Teardown — revoke, do not only delete files (Samuel: **Yes**)

Destroy is not enough if credentials still work. For goldtest, **revoke** each
of the following (provider/API revoke or equivalent), then remove local copies:

1. **Cloudflare tunnel token(s)** — original and any re-issued token (both
   sets from §0.3a).
2. **R2 host key / backup token** — revoke account token access for the
   goldtest bucket credentials (do not delete unrelated backup objects).
3. **Tailscale node** — revoke/expire the goldtest node key.
4. **WireGuard peer** — if goldtest was on `wg-arcforge`, **remove the peer**
   from the hub; do not leave a dead IP with a live key.

Also remove `customers/goldtest.yaml` (or destroy path per #117 way-back),
apply from the gateway so Linode / tunnel / Access / R2 resources go away,
and delete gateway secrets files for goldtest (both original and rotated
sets). Confirm prod-golden and prod-arc-haven were never targeted.

**Phase 0 exit:** written evidence that Gate **§3** was go, §0.0a
**edge-firewall** and **LISH recovery** drills passed before first real
apply, then plan/apply, role, host_secrets, Access/tunnel, Tailscale join,
**secret rotation**, **tunnel re-issue**, **Access carry-over with
enforcement checked before cutover**, real R2 restore, and real agent turn
all passed on the throwaway, then teardown with **revokes** (tunnel, R2,
Tailscale, WG) completed — not merely file deletes.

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

- Haven represented in git via the **same** `customer-gateway` module
  customers use (**decided**), with a **per-tenant Access policy** input so
  §1.4 can require **security-key** without weakening to `email_code`. Domains
  today are `*.arcforge.au`; module on `main` still names `*.arcforge.space` —
  domain wiring may need a small follow-on (separate from the Access-policy
  PR unless Samuel folds them).
- Cloudflare Access app + tunnel + DNS managed by OpenTofu; **same** Access
  team domain **steep-queen-0096**; Access policies for `team` / `widgets`
  remain Samuel's **security-key** policy (exact match, not a weaker stand-in).
- Cloud Firewall on the new host **matches** Haven today: only **14.1.95.135**
  and the **tailnet** on **tcp 2222**.
- Host configured by `ansible/roles/openclaw-gateway` (stock OpenClaw), plus
  **explicit** handling for LiteLLM, widgets, workstation **`openclaw-node`**,
  and any non-module Tailscale tags/grants until those are folded into code.
- Secrets path: **interim decided** — per-host age keys, per-customer state,
  gateway secrets file **deleted after each run**; OpenBao (#28) later.
- R2 OpenClaw backups on the platform pattern; Linode Backup retained until
  sign-off.
- Operator access: **SSH tailnet-only** from the **hardened** gateway (Gate
  §3); WG control lane only as agreed during transition — do not drop WG
  until Tailscale path is proven.
- Cutover runs only after Gate **§3** (gateway root off, ssh-rsa retired,
  firewalls up) and under Gate **B2** (fresh tunnel / R2 / gateway password).
- Monitoring enrolled on the **new** host **before** cutover (see §1.4a),
  following **platform#7** (below); **prod-monitoring** itself is on the
  Gate §3 hardened posture (RustDesk off public internet).

### 1.3 Data move — recommend with tradeoffs (Samuel decides)

| Option | Idea | Pros | Cons |
|---|---|---|---|
| **A. New host + cutover (recommended)** | Build `prod-haven` (or agreed name) from platform code; restore OpenClaw data from R2; cut DNS/tunnel; keep **103359198** powered on until sign-off | Rollback = point DNS/tunnel back; old disk untouched; matches Phase 0 path | Temporary double run cost; LiteLLM/widgets/grants must be rebuilt or moved; domain/module mismatch to resolve |
| **B. In-place adopt** | Import existing Linode/CF/Tailscale objects into state; Ansible converge on **103359198** | No second box; keeps WG IP | Import sharp edges (tunnel tokens, Access); harder rollback; first live role run on the real internal agent; stale UFW/firewall drift |

**Recommendation: A (new host + cutover).** Phase 0 already proves A.
Rollback keeps the old Linode untouched. Option B only if Samuel accepts
import risk and a break-glass window on the live agent — and still must
**re-issue** tunnel token and host secrets rather than keep possibly exposed
values (Ark: treat the old host as **possibly exposed**).

Whichever option: take a fresh OpenClaw backup and confirm Linode snapshot /
Backup freshness **before** cutover. Restore-drill status since Litestream
removal is **unknown** — run a restore into a spare path on the **new** host
before users are pointed at it.

**Gate B2 at cutover (go/no-go):** the new Haven host receives **freshly
issued** Cloudflare **tunnel token**, **R2** key, and OpenClaw **gateway
password** — **never copied** from Linode **103359198**. Old ones are
**revoked where they were issued**. Treat the old host as **possibly
exposed**. Build the cutover session on the **Gate §3 hardened** gateway
(tailnet SSH, root off), not the pre-harden public posture.

### 1.4a Monitoring enrolment **before** cutover

Enrol the **new** host in monitoring **before** users are pointed at it
(**Samuel: Yes** for any live probe/config change under a Deploy record).

Follow **platform#7** (Security 6 · Alerts off the workstation):

- **Alertmanager** files a **GitHub issue** (alerts repos) **assigned to
  Samuel** when an alert fires (urgent in contact hours per that step).
- A **dead-man check** covers pipeline silence.
- **No agent** (and no custom Gateway-host alert code) sits in the alert
  path.

Also:

1. Blackbox / control-UI (or equivalent) **probes for `team.arcforge.au` and
   `widgets.arcforge.au`** aimed at the new front door once it can answer
   without stealing production DNS — or staged probes that become primary at
   cutover. Do not drop existing probes on the old host until after soak.
2. Placeholder for **Wazuh** and **Alloy** (Grafana) enrolment: follow
   **Ark's design** when it lands; until then record "pending Ark design" in
   the Deploy record and do not invent a one-off agent install. Customer
   tenancy for Wazuh/Loki is blocked by Customer-use gate **(d)**.
3. Confirm Grafana Cloud (or self-hosted path) sees the new host's intended
   signals before cutover.

### 1.4 DNS / Access / tunnel cutover

Operate from the **Gate §3 hardened** prod-forge-gateway. Confirm Gate **B2**
checklist before flipping DNS.

1. **Gate B2:** on the **new** host only, install **freshly issued** Cloudflare
   **tunnel token**, **R2** key, and OpenClaw **gateway password** (never copy
   from **103359198**). **Revoke** the old tunnel token and R2 key **where
   they were issued** (subject to §1.6 rollback-window rules if rollback is
   still possible — otherwise revoke at cutover and re-issue fresh for
   rollback if needed). Treat anything that lived on the old host as
   **possibly exposed**.
2. Pre-create or import Access app and policies on **steep-queen-0096** (no
   rename). Attach Samuel's **security-key** policy to both `team.arcforge.au`
   and `widgets.arcforge.au` exactly as today — do not substitute email-only
   or weaker MFA.
3. Bring tunnel + ingress on the **new** host with the **new** token.
   Ensure Cloud Firewall matches §Facts (14.1.95.135 + tailnet, tcp 2222 only).
4. Lower TTLs ahead of time if DNS is not already Cloudflare-proxied only.
5. **Blocking — Access proof through the new host before DNS flip:** with
   traffic still able to hit the new tunnel (temporary hostname, tunnel test
   URL, or equivalent that does **not** yet move production DNS), prove
   Samuel's **security-key** Access policy is enforced on both
   `team.arcforge.au` and `widgets.arcforge.au` **as served by the new host**:
   unauthenticated → Access challenge/302 to **steep-queen-0096**; security-key
   login succeeds under that policy only. Record policy name/id in the Deploy
   record. **If this fails, do not flip DNS.**
6. Cut CNAMEs / tunnel routes for `team.arcforge.au` and `widgets.arcforge.au`
   in one controlled window (**Samuel: Yes**) only after Gate B2 + step 5
   pass.
7. **Workstation `openclaw-node`:** repoint at the new Haven gateway and
   **re-pair with a freshly issued credential** — never a credential copied
   from the old host or from a backup of the old pair (Samuel present for
   workstation unlock / pairing).
8. Do not recreate OAuth callbacks that embed the Access team hostname.

### 1.5 Verification

- **Gate B2 passed:** fresh tunnel token, R2 key, gateway password on new
  host; old ones revoked where issued (or held only for §1.6 then §1.8).
- **Blocking Access gate already passed in §1.4 step 5** before DNS flip;
  after flip, re-check Access 302 / security-key enforcement on public
  `team` and `widgets` (policy name/id — no secrets); team domain still
  **steep-queen-0096**.
- Cutover operated from **Gate §3** hardened gateway (root off, ssh-rsa
  retired, SSH tailnet-only, Cloud Firewall + nftables).
- Cloud Firewall on the serving Haven host matches: only **14.1.95.135** and
  the **tailnet** on **tcp 2222**.
- `gateway status --deep`; security audit bounds; no unexpected public
  listeners.
- **Real agent turn** on Haven (same bar as Phase 0).
- Backup create --verify; offsite visible in R2 (names only in evidence).
- Tailscale SSH from gateway; WG path still available until decommission.
- LiteLLM and workstation-01 local-model grant still work, or agreed
  replacement documented.
- Workstation **`openclaw-node`** is paired to the **new** Haven with the
  **fresh** credential and completes a node-path check Samuel accepts.
- Monitoring: probes for team/widgets green against the new path; alert path
  matches **#7** (Alertmanager → GitHub issue to Samuel, dead-man, no agent);
  Wazuh/Alloy status noted (enrolled per Ark design, or explicitly still
  pending).

### 1.6 Rollback (old Linode untouched)

Until Samuel signs off. Prefer rolling public names back to **103359198**
without re-using the **new** host's tunnel token on the old box.

**Rollback window — keep old credentials alive:** during §1.6, do **not**
revoke the old Haven tunnel token, R2 key, Tailscale node, or WG peer. Those
revokes wait for §1.8 **after** soak sign-off. If the old tunnel was already
revoked too early, re-issue a **fresh** token for the old host only for this
window — still never copy the new host's token onto the old disk.

1. Point `team` / `widgets` DNS and tunnel ingress back to **103359198**.
2. Confirm Access still on **steep-queen-0096** with the **security-key**
   policy on both hostnames (**blocking:** prove enforcement through the
   host that is serving again before calling rollback done).
3. **Re-pair** workstation **`openclaw-node`** back to the rollback Haven
   target with a **freshly issued** credential (not the cutover pair, not a
   copied old value).
4. Leave the new host up for forensics or destroy only with yes; its
   credentials stay distinct.
5. **Do not** delete, rebuild, or power off Linode **103359198** without an
   explicit Samuel yes after soak.

### 1.7 Expected downtime and what users notice

| Window | What users notice |
|---|---|
| Pre-cutover backup / restore / monitoring enrol / Access proof on new host | None on public team/widgets if proof uses a non-production path |
| DNS / tunnel cutover (option A) | Brief errors or Access retries on `team.arcforge.au` and widgets; active sessions may need re-login; agent mid-turn may fail once |
| Workstation `openclaw-node` fresh re-pair | Node work from the workstation pauses until re-paired with the new credential |
| LiteLLM / local-model gap if not moved first | Model calls that depended on Haven LiteLLM or workstation grants fail until restored |
| Rollback | Second short blip; fresh `openclaw-node` re-pair to rollback target; then behaviour returns toward pre-cutover Haven |

Aim for a short announced window. Exact minutes depend on Cloudflare proxy
(usually fast) and whether tunnel connector restart is required — measure on
goldtest first (including §0.3a rotation / re-issue / Access proof).

### 1.8 Post-soak credential revocation (Samuel: **Yes**)

Only after soak and explicit sign-off that the new host is permanent.
**Not** during the §1.6 rollback window.

Cutover already put **fresh** secrets and a **new** tunnel token on the new
host (Ark). Treat the old Haven as **possibly exposed**. After sign-off,
**revoke** (provider revoke — not only delete files or power off):

1. Old Haven **Cloudflare tunnel token**.
2. Old Haven **R2** backup / host key.
3. Old Haven **Tailscale node** key (remove/expire the node).
4. Old Haven **WireGuard peer** on `wg-arcforge` (**10.248.0.19** removed from
   the hub on prod-forge-gateway under a Deploy record).

Then power off / delete Linode **103359198** only with a further Samuel yes
(may be the same window if he says so in one Deploy record).

Never paste secret values into the Deploy record — names, ids, and
"revoked" / "removed" only.

---

## Unknowns (explicit)

Do not invent answers; resolve with a read or Samuel.

### Ark r2 — open now

1. **Gateway host firewall rules** need a **read-only sudo check by Samuel**
   (live nftables / local rules on prod-forge-gateway — inventory token
   cannot substitute for this).
2. Find out **what serves 80/443 on the gateway** and whether it sits behind
   **Cloudflare** or a **tunnel** — this settles the **origin-IP** question
   for Gate §3.
3. Phase 0 must include a **goldtest edge-firewall test** and a **LISH
   recovery test** before any real apply (§0.0a) — procedures and pass
   criteria to be written with Yak/Ark; status of either test today:
   **not run**.

### Still open from earlier inventory / design

4. Cloudflare live Access/tunnel/DNS detail beyond Samuel's confirmed
   **security-key** policy on team/widgets — inventory could not read CF API
   (token gap as of 24 Oct notes). Re-confirm policy ids at cutover.
5. Live Tailscale ACL and device list — not re-read; drift vs repo is asserted
   from network notes.
6. Cloud Firewall rule bodies for **other** hosts — Linode token cannot read
   firewall rules. Haven **11170949** allowlist is Yak-confirmed
   (14.1.95.135 + tailnet, tcp 2222); still re-check at cutover.
7. Linode DNS and **alert definitions** — token cannot read.
8. Restore-drill status for Haven (and peers) **since 17 Oct** Litestream
   removal.
9. Exact on-host process list / OpenClaw version verify (inventory was not
   SSH-verified on 24 Oct).
10. How widgets and LiteLLM are supervised on Haven (unit names, ports).
11. Whether workstation-01 local-model grant must remain during/after cutover.
12. Exact `openclaw-node` pair/repoint procedure on Samuel's workstation
    (commands stay on the workstation; document outcome only).
13. Whether R2 bucket for Haven backups already matches platform naming.
14. infrastructure#317 full text / acceptance criteria — **unknown** if the
    infrastructure repo is not readable; requirement for a real agent turn
    remains.
15. Ark's Wazuh / Alloy enrolment design for customer/internal Gateways
    (placeholder until it lands); per-tenant Wazuh/Loki blocked by
    Customer-use gate **(d)**.
16. Paper age recipient / per-customer state passphrase readiness on gateway
    under the interim secrets decision.
17. Whether customer R2 state bucket(s) and gateway env files already exist.
18. prod-golden long-term: import vs delete after goldtest proof (#117 gate).
19. When Customer-use gates **(b)–(d)** close relative to first customer
    migration (**(a)** interim shape is decided; implementation still open).
20. Whether Haven `*.arcforge.au` domain wiring lands in the Access-policy
    follow-up PR or a separate small change.

---

## Every step that needs Samuel's yes

| # | Decision / action |
|---|---|
| 1 | **Gate §3** go/no-go: harden gateway + monitoring (Cloud Firewall + nftables, RustDesk off public net, SSH tailnet-only, root off by cutover, retire ssh-rsa) |
| 2 | Read-only sudo check of gateway host firewall rules; settle 80/443 origin (Cloudflare vs tunnel) |
| 3 | Pass **goldtest edge-firewall** + **LISH recovery** drills before any real Phase 0 apply |
| 4 | Ask for / approve the follow-up code PR: **per-tenant Access policy** on `customer-gateway` (**decided** — prerequisite before goldtest uses the module; **not opened yet**) |
| 5 | Create **prod-goldtest** from gateway — only after Gate §3, §0.0a drills, and Access-policy code |
| 6 | Any live **plan/apply** of provider stacks (customers, bootstrap, Tailscale policy) |
| 7 | Apply reconciled Tailscale ACL that could affect Haven |
| 8 | Build interim secrets delivery (per-host age keys, per-customer state, delete gateway secrets file after each run); OpenBao #28 later |
| 9 | Data-move choice: **A new host + cutover** (recommended) vs **B in-place adopt** |
| 10 | DNS / Access / tunnel **cutover** on hardened gateway — only after Gate **B2** + blocking Access proof |
| 11 | **Gate B2:** fresh tunnel token, R2 key, gateway password; revoke old where issued |
| 12 | Enrol monitoring per **#7** + probes (and later Wazuh/Alloy per Ark) before cutover |
| 13 | Workstation **`openclaw-node`** re-pair with a **fresh** credential (and fresh re-pair on rollback) |
| 14 | Full restore onto a host that will serve users (beyond spare-folder drill) |
| 15 | Post-soak (§1.8): **revoke** old Haven tunnel / R2 / Tailscale / WG peer (after rollback window) |
| 16 | Destroy / power off / delete old Linode **103359198** (only after soak + sign-off) |
| 17 | Teardown of goldtest: **revoke** tunnel, R2, Tailscale, WG — not file-delete only |
| 18 | Import or delete **prod-golden** (separate from Haven; do not mix into Phase 0) |
| 19 | Close Customer-use gates **(b)–(d)** (and land **(a)** interim) before any customer-box reuse |
| 20 | Broader Linode/Cloudflare/Tailscale read-only tokens if agents must close unknowns |

---

## Related platform work (do not duplicate)

| Issue / PR | Role |
|---|---|
| #117 | Customer file → tofu + ansible path; host_secrets bridge still open (align with delete-after-each-run) |
| #122 | Warm goldtest rebuild goals |
| [PR #123](https://github.com/arcforgelabs/platform/pull/123) | In-flight `scripts/golden-rebuild/` (prefer what lands on `main`) |
| #7 | Alerts off the workstation: Alertmanager → GitHub issue to Samuel, dead-man, **no agent** in path |
| #28 | OpenBao Agent on each host — **later**; interim secrets decided without waiting on it |
| Follow-up (not opened) | Proposed: `feat: per-tenant Access policy input on customer-gateway` — prerequisite before goldtest uses the module |
| #88 #89 #91 | Historical Haven deploys (alerts/heartbeat); context only |

---

## What this runbook deliberately does not do

- No live infrastructure changes.
- No secrets, tokens, or decrypted values.
- No rename of **steep-queen-0096**.
- No reuse of old-host credentials on the new Haven (Ark).
- No customer-box migration until Customer-use gates **(a)–(d)** close.
- No multi-region DR design (Sydney single failure domain noted only).
- No customer (Embark/Horizon) migration — Haven first, internal only.
