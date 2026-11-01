# Migrate prod-arc-haven onto platform

## Current continuation — 1 November 2026

**This dated plan is not proof of native Linux login or artifact feedback.**

Cloudflare Access + Keycloak → fresh Linux app login → authorised remote Haven → local artifact → annotation in chat.

Use the [current Claude Code handover](https://github.com/arcforgelabs/artifacts/blob/cursor/platform-upgrade-2026-10-30/artifacts/platform-upgrade-2026-10-30/next-steps.md).
It owns the seven acceptance checks and current source findings.
Keep the separate MFA workaround paused under [#498](https://github.com/arcforgelabs/platform/issues/498).
Keep Haven data and conversations. Do not apply an older “start from zero” instruction to this path.
Workstation provisioning, server desktop setup and SSH routing do not prove native-app authentication or annotation.
Existing review, merge, Deploy, recovery and live approval gates remain.
This documentation update authorises no implementation, installation or cutover.

This PR has a merge conflict. Reconcile its source before review.
The Linux app can use the current remote Haven without a server rebuild.
Do not delete Haven data or sessions from the older migration instructions.
A future migration needs backup, restore, access, continuity and rollback proof.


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
| Live plan/apply | **Only** from **prod-forge-gateway** under a Deploy record (never cloud agent / workstation) |
| Target design | **Cut over to the target design directly** — **no parallel legacy** kept alive for compatibility (Samuel **25 Oct**). Nothing live depends on Stripe webhooks. |
| Rollback | Every cutover still has a **written rollback** and needs **Samuel's go** |
| OpenClaw | Stock upstream only (role pin today: **2026.10.4**; stock latest Yak-checked: **2026.10.7**) |
| Secrets | Never paste tokens, tunnel tokens, R2 keys, passphrases, or decrypted SOPS |
| Tooling | Open-source / portable (OpenTofu, Ansible, stock OpenClaw, Cloudflare, Tailscale, Linode) |
| Access team | Keep **steep-queen-0096** |
| Cutover secrets | **Gate B2** (go/no-go): Ark r2 §4 B2 full rotation inventory at cutover — see below; old secrets **retired**, not "exposed" |
| Old host | Leave the current Haven Linode **untouched** until Samuel sign-off after cutover |
| Customer reuse | Do **not** use this migration pattern for customer boxes until the **Customer-use gate** below is closed |
| Platform harden | **Gate §3** (go/no-go): gateway + monitoring hardening before Phase 0 secrets bridge — see below |

---

## Go/no-go gates (Ark r2)

These are **blocking**. A failed gate means **stop** — no secrets bridge, no
goldtest apply, no Haven DNS flip.

### Gate B2 — rotation scope (Ark design r2 §4 B2)

Source: `/workspace/security/designs/host-hardening-gateway-monitoring.md`
**r2 §4 B2**, by Ark. Landed here **verbatim** in substance (no secret
values — fingerprint / last-4 only if any register examples ever appear).

**Rotation inventory** (to be confirmed by Yak; values never written down,
fingerprint / last-4 only):

- **SSH host keys** (new host generates fresh ones; don't copy
  `/etc/ssh/ssh_host_*`) and every user **`authorized_keys`** entry
  (re-issued from the credential register, not copied)
- **Local account passwords**, including the **sudo password**
- **Tailscale node identity** (new node; remove the old node from the
  tailnet at decommission) and any Tailscale auth/API keys on the host
- **WireGuard private keys** and the peer configs that trust them
- **TLS private keys / Cloudflare origin certs**, Cloudflare **tunnel
  tokens**, and **API tokens** on the host
- **Database passwords** (Postgres) and any **service credentials** in env
  files
- **Per-customer secrets** in the root-only gateway file: **re-issued, not
  moved**, whichever delivery design wins
- Any **cloud/provider tokens** on the host (Linode, GitHub, Grafana Cloud
  push keys, age/sops keys)

**Order:**

1. Issue **new** credentials on the **new** host.
2. **Cut over**.
3. **Revoke** the old credentials **at the issuer** (not only deleted from
   the old disk).

Keep the old Linode **powered but isolated** as the rollback until Samuel
signs off. **Revoking the old external tokens is the last step before
decommission**, and **Samuel decides when**.

**Done when:** every item in the rotation inventory has a
`rotated on` / `revoked on` date in the credential register.

**Framing:** the old host's secrets are treated as **retired** (standard
migration hygiene), **not as exposed**. Samuel confirmed the **15–18 Oct
logins were him**.

**No-go** if any inventory item is copied from old → new, or if an old
external credential still works after the revoke step when it should have
been revoked at the issuer. During the §1.6 rollback window the old host
stays reachable; external revoke waits for Samuel (§1.8).

Cutover is built on the **hardened target state** (Gate §3 done): operators
reach the gateway over the hardened path (tailnet SSH, root off, firewalls
up), not the pre-harden public posture.

### Gate §3 — hardening before Phase 0's secrets bridge

**Before** minting customer state keys, writing gateway env files, or
bridging `host_secrets` for goldtest/Haven, the platform must match this
hardened target (Yak + Ark; Samuel: **Yes** + Deploy records).

| Host | Required |
|---|---|
| **prod-forge-gateway** | Linode **Cloud Firewall** **plus** host **nftables** (nftables for **non-Docker** traffic — Docker publishes skip host INPUT); **SSH tailnet-only**; **root login off** by Haven cutover; old **ssh-rsa** key **retired**. **Not tunnelled** — edge rules in firewall proposals (keep tcp/udp 443, remove 2222). **Mesh target is Tailscale only** — do **not** harden around WireGuard/`51820` as end state (live WG is legacy to retire). |
| **prod-monitoring** | Linode **Cloud Firewall** **plus** host **nftables**; **SSH tailnet-only**; **RustDesk taken off the public internet** |

**No-go** for Phase 0 secrets bridge until Gate §3 is evidenced or Samuel
waives it in writing on the step issue. **No-go** for Haven cutover until
gateway **root login is off** and the **ssh-rsa** key is retired.

### Firewall rule set — proposals pending Samuel's approval (Ark)

Source: `/workspace/security/designs/firewall-rules-platform.md`, by Ark.
Everything in this subsection is a **proposal** until Samuel approves.

#### New Haven host (proposed target)

- **Default-deny inbound** Linode **Cloud Firewall**, declared in **OpenTofu**.
- Only allowed inbound: **udp 41641** (**optional**).
- **No host firewall** on the Haven/customer OpenClaw box (edge + bind are
  the controls — see Docker note below).
- Every service must bind to **127.0.0.1**.

**Docker-published ports skip the host firewall (Ark):** ports Docker
publishes go in through Docker's **nat** and **DOCKER-USER** chains, which
run **before** the **INPUT** chain that **ufw** and **nftables** use. Plainly:
for anything Docker publishes, the real controls are the **Linode edge Cloud
Firewall** and the **bind address**, **not** host nftables. Host nftables
still matters on **prod-forge-gateway** for traffic that does **not** go
through Docker.

**Three checks before trusting zero-inbound** (must pass before calling the
model proven for Haven):

1. Nothing listening on **80/443**.
2. Logs show **no direct origin hits**.
3. Nothing needs **ACME http-01** on **:80**.

**OpenClaw network exposure:**

- **Haven live (Yak 25 Oct):** only channel is **Telegram** (long polling).
  **No WhatsApp** in config/credentials — do not inventory or “disable”
  WhatsApp for Haven.
- **Stock OpenClaw v2026.10.7 (Yak earlier check):** zero inbound holds on
  default channel modes (Telegram long polling with `webhookUrl` unset;
  Slack socket; Discord gateway with `activities` unset; WhatsApp as linked
  device if ever used on other boxes). Upstream refs:
  - https://docs.openclaw.ai/channels/telegram/transports
  - https://docs.openclaw.ai/channels/slack/transports
  - https://docs.openclaw.ai/channels/discord
  - https://docs.openclaw.ai/channels/whatsapp
  - https://docs.openclaw.ai/gateway/security/network-exposure

**Hard-fail build / verification checks** (Haven target state **and** the
proposed module plan below):

1. **`gateway.bind: loopback`** must be set explicitly — **hard failure** if
   missing/wrong. In Docker, **unset means `0.0.0.0`**, and published ports
   bypass ufw.
2. **Hard failure:** no Docker port may be published on **`0.0.0.0` or `::`**
   unless that port is on the **edge-firewall allowlist**.
3. **Fail the build / verification** on any listener on **`0.0.0.0` or `::`**.
4. **sshd** bound to the **tailnet address**, **or** behind an edge firewall
   that **denies** public SSH (Haven today: sshd on **2222** listens on every
   address — target must close that gap).
5. Edge firewall **default-deny** with only optional **udp 41641**; **remove
   stale world 80/443** rules from the Haven edge (they match no public web
   port today).
6. **Tailscale Funnel must be off** unless a channel deliberately needs it
   (the default **Gmail webhook** is the trap). Serve only when Funnel is
   off.
7. **`/controlui` Mini App** only if Samuel approves, and then **only behind
   Access** — **never on a raw port**.
8. Legacy Telegram webhook on **`127.0.0.1:8787`** is **harmless on
   loopback** — **leave it**, but **fail the build if it ever binds
   `0.0.0.0`**.

**Webhook channels** (Gmail PubSub, Twilio, Synology, and any **future
Stripe**) follow the standing rule as a **fresh build**: their **own
hostname**, an **Access bypass scoped to that path only**, provider
**signature verification** with a **replay window**, signing secret in the
credential register. **Never a host port.** Do **not** preserve a legacy
path on `gateway.arcforge.au`.

**Version pin:** Haven runs OpenClaw **2026.10.4** — **keep the version-pin
item**. Stock latest Yak-checked is **2026.10.7**; do not assume 10.4 matches
10.7 docs without a bump.

#### prod-forge-gateway (proposed; different — not tunnelled)

prod-forge-gateway is **not** behind a Cloudflare tunnel. It serves
`api` / `console` / `llm` / `docs` / `agents`.arcforge.au (and related
names) **directly** via **Caddy** at **172.105.161.15**. Public edge
listeners are **tcp 80 / tcp 443 / udp 443** (HTTP/3).

**Migration principle (Samuel 25 Oct):** cut over **straight to the target
design** with **no legacy compatibility kept alive** and **no parallel
legacy running**. Every cutover still has a **written rollback** and needs
**Samuel's go**. Live plan/apply runs **only from prod-forge-gateway**.

##### Remove entire `gateway.arcforge.au` site (Samuel 25 Oct)

**Target state:** remove the **entire `gateway.arcforge.au` site**, not
individual routes alone — that means stale mesh/setup routes on that site,
**`/webhooks/stripe`**, the three companion onboarding routes (activate,
Tailscale enrol, install SSH key), **and the DNS record** — subject to the
conditional below. **Do not** keep the site for Stripe webhooks: nothing
live depends on them.

| What | Disposition |
|---|---|
| Stale mesh / setup routes on the site | **Come out regardless.** Revoke any management/setup keys at source; 14-day volume backup treated as holding secrets. |
| **`/webhooks/stripe`** | **Come out regardless** — **not** a reason to keep the site. Signing secret **revoked** and recorded **retired** in the register by **fingerprint only**. Future Stripe = **fresh build** under the standing webhook rule. |
| Companion **activate** / **Tailscale enrol** / **install SSH key** | **Conditional on Yak's 7-day traffic check** (below). |
| **DNS record** for `gateway.arcforge.au` | Removed with the whole site **if** the companion routes have no real callers; otherwise the site may remain only for authenticated companion routes (Ark). |

**Yak precondition — last 7 days of traffic:** before delete, Yak checks the
last **7 days** of traffic to those routes. If anything **real** called the
companion routes, **identify it first**. (Caddy has **no access logs on
disk** → the check needs **Docker access**, which is **root-equivalent** —
see open question.)

**Companion routes (conditional):**

- If **nothing** called them in 7 days → the **whole site and its DNS
  record** go.
- If **something** did → those routes **stay** and each gets its **own
  authentication**, per **Ark**.

Any onboarding the **new platform** needs later is **designed fresh**, with
**sign-in required from the start** — not carried across as legacy.

**Execution, backups, rollback** (restore the Caddyfile and container
config; re-create the DNS record) belong to **Yak's change** and need
**Samuel's go**, because it is a **delete**. Out of scope for this
runbook's apply path; do not block Haven cutover on the delete timing.

**Open question — gateway sudo / Docker (Ark decides):** Docker access is
**root-equivalent**, so a "narrow" sudo rule that includes Docker **is not
narrow**. Proposed method for the traffic check: **one session on Samuel's
own login with Yak typing the commands**. Fallback: **time-boxed NOPASSWD**
rule, **removed in the same sitting** and recorded in the register. **Ark
decides** whether to allow a time-boxed window or have **Samuel run the
Docker steps himself**.

Its edge rules therefore differ from Haven (**proposal pending Samuel**):

- Keep **tcp 80**, **tcp 443**, and **udp 443** (HTTP/3 in use) for the
  remaining public names (not for a kept `gateway.arcforge.au` unless
  companion traffic forces that site to stay)
- Keep **41641/udp**
- **Remove 2222**
- Caddy **8443** stays **tailnet-only**
- Add **nftables** (with the Cloud Firewall) for non-Docker traffic
- **Do not** treat **`51820/udp` / WireGuard** as a Gate §3 or cutover
  **target**. Yak live read **25 Oct**: gateway still has hand-built
  **`wg-customers`** (`10.248.0.0/24`, Haven on it) — that is **live
  legacy**, not end state. Retire it toward Tailscale (separate WireGuard-out
  work); do not write peer-allowlist harden as the destination.

**Mesh (Samuel decided 25 Oct):** **Tailscale is the only mesh.** **WireGuard
is out of the target.** Do **not** model WireGuard ports, peers, or
`wg-customers` preserve as end state.

Wire site-removal outcome into Gate §3 evidence for the gateway host.
Other public names (`api` / `console` / …) are separate from
`gateway.arcforge.au`.

#### Open decisions for Samuel / Ark

1. Whether **`field.embarkearthworks.au`** (customer-facing Embark app on
   the gateway's **public 443**) should sit **behind Access** or stay
   **deliberately public**, alongside the existing **`widgets.arcforge.au`**
   question (public by design vs gap).
2. **Ark:** gateway Docker / sudo for Yak's 7-day traffic check — Samuel's
   login session with Yak typing, vs time-boxed NOPASSWD (removed same
   sitting), vs Samuel runs Docker steps himself.

#### Follow-up code PR (proposed — **do not open yet**)

Separate from this docs PR and from the Access-policy follow-up:

- **Suggested title:** `feat: default-deny customer-gateway firewall and loopback bind check`
- **Scope:** `customer-gateway` / `openclaw-gateway` path —
  - default-deny Cloud Firewall with **no inbound rules** (optional udp
    41641 only if Samuel approves);
  - mesh/admin path is **Tailscale** (WireGuard is **not** the target);
  - document that Docker-published ports are controlled by **edge firewall +
    bind**, not host nftables;
  - **hard-fail** unless **`gateway.bind: loopback`**;
  - **hard-fail** if any Docker publish is on **`0.0.0.0` / `::`** unless
    edge-allowlisted;
  - **hard-fail** on other **`0.0.0.0` / `::`** listeners;
  - Tailscale **Funnel off** unless a deliberate channel need (watch Gmail
    webhook trap); Serve only otherwise;
  - `/controlui` only if approved and **only behind Access** (never raw
    port);
  - leave legacy Telegram webhook on **`127.0.0.1:8787`**; **fail** if it
    binds **`0.0.0.0`**;
  - webhook channels: own hostname + scoped Access bypass + signed replay
    window; **never a host port**;
  - Haven path: **Telegram only** — **no WhatsApp** inventory or disable
    step; keep OpenClaw pin **2026.10.4** unless Samuel asks for a bump;
  - hard-fail verification: no listener on **`0.0.0.0` / `::`**; sshd
    tailnet-bound or edge-denied; edge default-deny (optional udp 41641);
    drop stale world **80/443** on Haven.
- **Out of scope:** live Haven/goldtest apply; changing prod-forge-gateway
  in the same PR unless Samuel asks; bumping OpenClaw **2026.10.4 →
  2026.10.7** unless Samuel asks; adding WhatsApp to Haven; WireGuard-out /
  `wg-customers` retirement (separate work — not Gate §3 peer-allowlist as
  destination).
- **Opens later:** only when Samuel (or the coordinator) asks.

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
| WireGuard (`wg-arcforge`) — **live legacy, not target** | **10.248.0.19** (retire toward Tailscale; do not preserve as end state) |
| Cloud Firewall | **11170949** (`prod-arc-haven-fw`). Rules include **80/443 open to the world** and **2222→14.1.95.135**, plus a **misleading** `100.64.0.0/10` SSH rule. Yak live check **25 Oct**: Haven has **no public web port** — those **80/443** edge rules are **stale**; **remove them in the target**. Proposed new-host shape: default-deny / optional udp 41641 only (**pending Samuel**). |
| Listeners (Yak read-only, **25 Oct**) | **443** and **8443** on Haven's **tailnet address only**; OpenClaw **18789** and **18790** **loopback only**; **sshd on 2222** is the **only** listener on every address. **No public web port.** |
| OpenClaw | Stock **2026.10.4** ("Arc") on Haven — **keep the version pin**. Stock latest Yak-checked **2026.10.7** (upgrade is a separate decision). |
| Channels (Yak **25 Oct**) | **Telegram** only (long polling). **No WhatsApp** section in config and **no WhatsApp credentials** — **out of Haven inventory**; no WhatsApp disable step. |
| Also on box | Local **LiteLLM** (not only OpenClaw) |
| Public hostnames | `team.arcforge.au`, `widgets.arcforge.au` (CF tunnel; no public origin listen) |
| Access | Team domain **steep-queen-0096** (do not rename). `team.arcforge.au` uses Samuel's **security-key** Access policy (keep that exact policy on the new host). **`widgets.arcforge.au` today:** unauthenticated GET returns **404 with no Access redirect** — whether security-key is actually on widgets, and what should serve it, is an **unknown** below. |
| Tailscale (per network notes; not re-read live) | Tags **`tag:openclaw-gateway`**, **`tag:database-client`**; grants involving tcp **11434/11436** exist live and are **not** in the repo policy |
| Workstation node | Samuel's workstation runs an **`openclaw-node`** service **connected to Haven** (repoint + re-pair on cutover; reverse on rollback) |
| Backups | 6-hourly OpenClaw backup to R2; **Litestream removed** in 17 Oct stock cutover; restore-drill status since then **unknown** |
| Manual snapshot | **`pre-stock-layout-20261013`** |
| Also inventory | widgets service (tunnel-fronted; not a public origin port); local-model grant from **workstation-01**; stale UFW rules |

**Single failure domain (known risk, not solved here):** all Linode hosts and
Linode Backup Service copies are in **Sydney** (`ap-southeast`). Do not treat
Linode Backup alone as geographic DR.

**Linode API token gaps (list as unknowns):** the inventory token could not
read **firewall rules** (Haven **11170949** raw rules above are from Yak,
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
| **prod-golden** | **108467671** | **g6-standard-2** | Hand-built 18 Oct 2026; **`golden.arcforge.space`** live behind Access; **not in any repo** as code; tags `customer`, `golden-test`. Firewall **212351051** is **block-all with zero rules** and already serves the hostname through **tunnel + Access** — proof of the default-deny model and the **test bed for T-1** (Ark firewall design). |
| **prod-goldtest** | (does not exist yet) | intended g6-standard-2 | Named in #122 / PR #123; wipe/rebuild scripts **refuse** any host whose name does not start with `prod-goldtest` |

**Decision recorded in this runbook: create `prod-goldtest`. Do not reuse or
replace `prod-golden` for Phase 0 wipe/rebuild.**

Why:

- PR #123's `rebuild.sh` / `wipe-openclaw.sh` hard-refuse non-`prod-goldtest`
  names so the golden reference cannot be wiped by accident.
- Recreating names that already exist (`golden.arcforge.space`, Access app,
  tunnel) fails or collides; importing golden mid-proof mixes reference and
  throwaway.
- Throwaway must be safe to tear down; golden should stay until a deliberate
  import-or-retire track under #117's gate.
- #122 already asks Samuel for a yes to **build** `prod-goldtest`.

**prod-golden as firewall proof / T-1 bed:** keep it for Ark's zero-inbound
checks and T-1 tests (owner yes). Retire or import into tofu later as its
own step — out of scope for Haven wipe; use `measure.sh` only with owner's
yes.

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

1. **Goldtest / T-1 edge-firewall test** — prove the intended default-deny
   Cloud Firewall posture (prod-golden fw **212351051** is the proof bed /
   T-1 test bed per Ark). Include the three zero-inbound checks. Confirm a
   mis-applied edge rule cannot strand apply without LISH recovery.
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
| Firewall | ID **11170949**; world **80/443** (stale — no public web port); **2222→14.1.95.135**; misleading `100.64.0.0/10` SSH. Target: drop stale 80/443; default-deny + optional udp **41641**. |
| Listeners (25 Oct) | Confirm still: **443/8443** tailnet-only; **18789/18790** loopback; **sshd:2222** on all addresses (gap). Fail on any **`0.0.0.0` / `::`**. |
| Network | Public IP; WG **10.248.0.19**; Tailscale node id/tags; stale **UFW** rules on host |
| Edge | Tunnel name/id; CNAMEs `team.arcforge.au`, `widgets.arcforge.au`; Access app(s); team **steep-queen-0096**; confirm **team** security-key policy; resolve **widgets** Access/404 unknown |
| OpenClaw | Pin **2026.10.4**; Telegram long polling only; **no WhatsApp**; sandbox; backup schedule to R2; last backup object names (not keys) |
| LiteLLM | Local service unit/ports; what depends on it (Haven vs workstation grants) |
| Widgets | Tunnel path / loopback **18790** (not a public origin port) |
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
  team domain **steep-queen-0096**; `team.arcforge.au` keeps Samuel's
  **security-key** policy (exact match). **widgets** Access/serving target
  follows the unknown resolution (do not assume security-key is live there
  today).
- Cloud Firewall on the new Haven host (**proposal pending Samuel**, Ark
  firewall design): **default-deny inbound** in OpenTofu; only optional
  inbound **udp 41641**; **remove stale world 80/443** (Haven has no public
  web port — Yak 25 Oct). **No host firewall** on the OpenClaw box (Docker
  publishes → **edge + bind**). **sshd** on the **tailnet address** or
  denied at the edge (not on every address as today). Pass the three
  zero-inbound checks **and** hard-fail if any listener is on **`0.0.0.0` /
  `::`**. OpenClaw: pin **2026.10.4**; `gateway.bind: loopback`; Telegram
  long polling only (**no WhatsApp** on Haven); Funnel off unless
  deliberate; `/controlui` only behind Access; legacy Telegram webhook may
  stay on `127.0.0.1:8787` but fail if it binds `0.0.0.0`. Operator / admin
  path is **Tailscale** — do **not** keep an outbound WireGuard admin lane
  as target.
- Host configured by `ansible/roles/openclaw-gateway` (stock OpenClaw), plus
  **explicit** handling for LiteLLM, widgets, workstation **`openclaw-node`**,
  and any non-module Tailscale tags/grants until those are folded into code.
- Secrets path: **interim decided** — per-host age keys, per-customer state,
  gateway secrets file **deleted after each run**; OpenBao (#28) later.
- R2 OpenClaw backups on the platform pattern; Linode Backup retained until
  sign-off.
- Operator access: **SSH tailnet-only** from the **hardened** gateway (Gate
  §3).
- **Mesh target — Tailscale only.** Today Haven still sits on live legacy
  **`wg-customers` / `10.248.0.0/24`** (Yak 25 Oct). Cutover **does not**
  preserve WireGuard as end state; move reachability onto Tailscale and
  retire WG (separate WireGuard-out work). Document any transitional window
  in the Deploy record — never leave "preserve `wg-customers`" as the
  destination.
- Cutover runs only after Gate **§3** (gateway root off, ssh-rsa retired,
  firewalls up) and under Gate **B2**.
- Monitoring enrolled on the **new** host **before** cutover (see §1.4a),
  following **platform#7** (below); **prod-monitoring** itself is on the
  Gate §3 hardened posture (RustDesk off public internet).

### 1.3 Data move — recommend with tradeoffs (Samuel decides)

| Option | Idea | Pros | Cons |
|---|---|---|---|
| **A. New host + cutover (recommended)** | Build `prod-haven` (or agreed name) from platform code; restore OpenClaw data from R2; cut DNS/tunnel; keep **103359198** powered on until sign-off | Rollback = point DNS/tunnel back; old disk untouched; matches Phase 0 path | Temporary double run cost; LiteLLM/widgets/grants must be rebuilt or moved; domain/module mismatch to resolve |
| **B. In-place adopt** | Import existing Linode/CF/Tailscale objects into state; Ansible converge on **103359198** | No second box | Import sharp edges (tunnel tokens, Access); harder rollback; first live role run on the real internal agent; stale UFW/firewall drift; still must retire live WG (not preserve) |

**Recommendation: A (new host + cutover).** Phase 0 already proves A.
Rollback keeps the old Linode **powered but isolated**. Option B only if
Samuel accepts import risk and a break-glass window on the live agent — and
still must follow **Gate B2** (re-issue the full rotation inventory; never
copy). Old-host secrets are **retired** (migration hygiene), **not** treated
as exposed (Samuel: 15–18 Oct logins were him).

Whichever option: take a fresh OpenClaw backup and confirm Linode snapshot /
Backup freshness **before** cutover. Restore-drill status since Litestream
removal is **unknown** — run a restore into a spare path on the **new** host
before users are pointed at it.

**Gate B2 at cutover (go/no-go):** apply the full Ark r2 §4 B2 inventory
above — issue new credentials on the new host (never copy from
**103359198**), cut over, then revoke old credentials **at the issuer** when
Samuel says so. Old Linode stays powered/isolated for rollback until
sign-off. Build the session on the **Gate §3 hardened** gateway.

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

1. **Gate B2:** on the **new** host only, issue the full Ark r2 §4 B2
   rotation inventory (SSH host keys + `authorized_keys`, local/sudo
   passwords, Tailscale node identity + any host Tailscale keys, WireGuard
   private keys + trusting peer configs, TLS/origin certs, Cloudflare tunnel
   + API tokens, DB/service env credentials, per-customer gateway-file
   secrets re-issued not moved, cloud/provider tokens including Linode /
   GitHub / Grafana Cloud push / age-sops). **Never copy** from
   **103359198** (including `/etc/ssh/ssh_host_*`). Yak confirms the live
   inventory; register entries use fingerprint / last-4 only. Keep the old
   Linode powered/isolated for rollback. **Do not** revoke old external
   tokens until after cutover + Samuel's timing (§1.8) — revoke **at the
   issuer**, not only by deleting files on the old disk.
2. Pre-create or import Access app and policies on **steep-queen-0096** (no
   rename). Attach Samuel's **security-key** policy to `team.arcforge.au`
   exactly as today. For **widgets**, apply the resolved target (Access on /
   Access off / what serves it) — do not assume today's 404-without-Access
   is intentional until the unknown is closed. Do not substitute weaker MFA
   on team.
3. Bring tunnel + ingress on the **new** host with the **new** token.
   Cloud Firewall per **Samuel-approved** Ark proposal (intended:
   default-deny, optional udp 41641 only; no host firewall; loopback-only
   listeners). Do not copy old Haven's world **80/443** or misleading
   `100.64.0.0/10` SSH rule.
4. Lower TTLs ahead of time if DNS is not already Cloudflare-proxied only.
5. **Blocking — Access proof through the new host before DNS flip:** with
   traffic still able to hit the new tunnel (temporary hostname, tunnel test
   URL, or equivalent that does **not** yet move production DNS), prove
   Samuel's **security-key** Access policy is enforced on **`team.arcforge.au`
   as served by the new host**, and prove **widgets** matches the resolved
   intended behaviour (Access challenge if required, or documented non-Access
   response — not a silent regression). Unauthenticated team → Access
   challenge/302 to **steep-queen-0096**; security-key login succeeds under
   that policy only. Record policy name/id (and widgets decision) in the
   Deploy record. **If this fails, do not flip DNS.**
6. Cut CNAMEs / tunnel routes for `team.arcforge.au` and `widgets.arcforge.au`
   in one controlled window (**Samuel: Yes**) only after Gate B2 + step 5
   pass.
7. **Workstation `openclaw-node`:** repoint at the new Haven gateway and
   **re-pair with a freshly issued credential** — never a credential copied
   from the old host or from a backup of the old pair (Samuel present for
   workstation unlock / pairing).
8. Do not recreate OAuth callbacks that embed the Access team hostname.

### 1.5 Verification

- **Gate B2 passed:** every item in the Ark r2 §4 B2 rotation inventory is
  freshly issued on the new host (nothing copied); credential register will
  gain `rotated on` / `revoked on` dates through §1.8. Old secrets framed as
  **retired**, not exposed.
- **Blocking Access gate already passed in §1.4 step 5** before DNS flip;
  after flip, re-check team security-key enforcement and widgets intended
  behaviour (policy name/id — no secrets); team domain still
  **steep-queen-0096**.
- Cutover operated from **Gate §3** hardened gateway (root off, ssh-rsa
  retired, SSH tailnet-only, Cloud Firewall + nftables for non-Docker;
  gateway keeps **tcp 80/443** and **udp 443**, **41641/udp**, Caddy
  **8443** tailnet-only, **2222** removed). Do **not** treat **`51820` /
  `wg-customers` peer allowlist** as the hardened destination.
- New Haven is on the **Tailscale** mesh for operator/customer reachability;
  any remaining **`wg-customers` / `10.248.0.0/24`** is transitional only
  and scheduled to retire (not "preserve as target").
- Haven Cloud Firewall matches the **Samuel-approved** target (proposed:
  default-deny / optional udp 41641; **no** world 80/443; three
  zero-inbound checks green). Not a copy of stale **11170949** web rules.
- Listeners: OpenClaw **18789/18790** loopback; **443/8443** tailnet-only
  if still used; **sshd** tailnet-bound or edge-denied; **fail** on any
  **`0.0.0.0` / `::`** listener.
- OpenClaw/Docker hard-fails green: pin **2026.10.4**; `gateway.bind:
  loopback`; Telegram only (no WhatsApp inventory/steps); Funnel off unless
  deliberate; `/controlui` only behind Access if approved; legacy Telegram
  webhook on loopback `8787` OK, fail if bound to `0.0.0.0`.
- `gateway status --deep`; security audit bounds; no public web port.
- **Real agent turn** on Haven (same bar as Phase 0).
- Backup create --verify; offsite visible in R2 (names only in evidence).
- Tailscale SSH from gateway; do **not** require a WireGuard path as
  success criteria.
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
3. If cutover had already moved customer reachability off live legacy
   WireGuard, restore whatever path still serves rollback to
   **103359198** (document in the Deploy record). Do **not** treat
   re-establishing `wg-customers` as the long-term target.
4. **Re-pair** workstation **`openclaw-node`** back to the rollback Haven
   target with a **freshly issued** credential (not the cutover pair, not a
   copied old value).
5. Leave the new host up for forensics or destroy only with yes; its
   credentials stay distinct.
6. **Do not** delete, rebuild, or power off Linode **103359198** without an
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

**Revoking the old external tokens is the last step before decommission**,
and **Samuel decides when**. Not during the §1.6 rollback window. Old Linode
stays **powered but isolated** until then.

Gate B2 already **issued** new credentials on the new host. Old-host secrets
are **retired** (standard migration hygiene), **not** treated as exposed
(Samuel: 15–18 Oct logins were him). After Samuel's yes, **revoke at the
issuer** for every Gate B2 inventory item that still works externally — not
only by deleting files on the old disk. Include at least:

1. Cloudflare tunnel tokens and API tokens / origin certs that were on the
   old host.
2. R2 / other object-storage keys.
3. Tailscale node identity (remove old node from the tailnet) and any
   Tailscale auth/API keys.
4. WireGuard private keys and peer configs that trust them (remove
   **10.248.0.19** from the hub when applicable).
5. Provider tokens (Linode, GitHub, Grafana Cloud push, age/sops) that were
   bound to the old host.
6. Any other Gate B2 inventory item still live at an issuer.

**Done when:** every rotation-inventory row in the credential register has
`rotated on` / `revoked on` dates (fingerprint / last-4 only — no secret
values in issues or this runbook).

Then power off / delete Linode **103359198** only with a further Samuel yes
(may be the same window if he says so in one Deploy record).

---

## Unknowns (explicit)

Do not invent answers; resolve with a read or Samuel.

### Ark r2 — open now

1. **Gateway host firewall rules** need a **read-only sudo check by Samuel**
   (live nftables / local rules on prod-forge-gateway — inventory token
   cannot substitute). Live **`wg-customers` / `51820`** may still exist as
   legacy inventory; that is **not** Gate §3 destination work.
2. Find out **what serves 80/443 on the gateway** and whether it sits behind
   **Cloudflare** or a **tunnel** — this settles the **origin-IP** question
   for Gate §3. (Gateway itself is not tunnelled for those names — Caddy on
   **172.105.161.15**; confirm live.)
3. Phase 0 must include a **goldtest edge-firewall test** and a **LISH
   recovery test** before any real apply (§0.0a) — procedures and pass
   criteria to be written with Yak/Ark; status of either test today:
   **not run**.
4. Whether **14.1.95.135** is still needed for Haven SSH (LISH is the
   recovery path under the Ark firewall proposal).
5. Whether **`widgets.arcforge.au`** is **public by design** or a **gap**
   (today: **404 with no Access redirect**).
6. Whether **`field.embarkearthworks.au`** (Embark on gateway public 443)
   should be **behind Access** or stay **deliberately public** (with #5).
7. **Decided:** WireGuard is **out of the target** (Tailscale is the mesh).
   Open only: transitional window / WireGuard-out sequence for live
   **`wg-customers`** (separate work) — **not** preserve-as-end-state.
8. Whether the **Linode private network** and the shared **192.168** range
   are filtered — **test in T-1** on prod-golden (fw **212351051**).
9. Yak confirmation of the live Gate **B2** rotation inventory against
   Ark r2 §4 B2 (scope is landed; host-by-host presence still to confirm).
10. Samuel approval of the Ark **firewall-rules-platform** proposals
    (Haven default-deny; gateway tcp/udp 443 + 41641, remove 2222,
    nftables). Do **not** approve **`51820` peer-allowlist** as the target
    mesh posture.
11. **Yak change (Samuel's go — it is a delete):** remove entire
    **`gateway.arcforge.au` site** (stale mesh/setup routes +
    **`/webhooks/stripe`** — Stripe is **not** a keep reason — + companion
    routes **if** unused + **DNS record**). Backups/rollback = restore
    Caddyfile + container config + re-create DNS. Revoke any management/
    setup keys at source; 14-day volume backup holds secrets. Stripe
    signing secret **revoked / retired** by **fingerprint only**.
12. **Yak precondition:** last **7 days** of traffic to companion routes
    (activate, Tailscale enrol, install SSH key). Needs Docker (no Caddy
    access logs on disk) → root-equivalent. Method: Samuel login + Yak
    types, or time-boxed NOPASSWD removed same sitting (**Ark decides**).
13. If 7-day check finds **no** real callers → whole site + DNS go. If
    callers exist → companion routes **stay** with **own authentication**
    each (Ark); identify callers first.
14. Any platform onboarding needed later: **designed fresh**, **sign-in
    required from the start** (not legacy carry).
15. Exact companion path strings from live Caddy/config (for the traffic
    check).

### Still open from earlier inventory / design

16. Cloudflare live Access/tunnel/DNS detail beyond confirmed **team**
    security-key — inventory could not read CF API (token gap as of 24 Oct
    notes). Re-confirm policy ids at cutover; widgets / field.embark per #5–6.
17. Live Tailscale ACL and device list — not re-read; drift vs repo is asserted
    from network notes. **Tailscale is the only mesh** (Samuel 25 Oct).
18. Cloud Firewall rule bodies for **other** hosts — Linode token cannot read
    firewall rules. Haven **11170949**: world 80/443 **stale** (no public web
    port); 2222→14.1.95.135; misleading `100.64.0.0/10` SSH.
19. Linode DNS and **alert definitions** — token cannot read.
20. Restore-drill status for Haven (and peers) **since 17 Oct** Litestream
    removal.
21. Exact on-host process list / OpenClaw version verify (inventory was not
    SSH-verified on 24 Oct; listeners re-checked Yak 25 Oct).
22. How widgets and LiteLLM are supervised on Haven (unit names, ports).
23. Whether workstation-01 local-model grant must remain during/after cutover.
24. Exact `openclaw-node` pair/repoint procedure on Samuel's workstation
    (commands stay on the workstation; document outcome only).
25. Whether R2 bucket for Haven backups already matches platform naming.
26. infrastructure#317 full text / acceptance criteria — **unknown** if the
    infrastructure repo is not readable; requirement for a real agent turn
    remains.
27. Ark's Wazuh / Alloy enrolment design for customer/internal Gateways
    (placeholder until it lands); per-tenant Wazuh/Loki blocked by
    Customer-use gate **(d)**.
28. Paper age recipient / per-customer state passphrase readiness on gateway
    under the interim secrets decision.
29. Whether customer R2 state bucket(s) and gateway env files already exist.
30. prod-golden long-term: import vs delete after goldtest / T-1 proof
    (#117 gate).
31. When Customer-use gates **(b)–(d)** close relative to first customer
    migration (**(a)** interim shape is decided; implementation still open).
32. Whether Haven `*.arcforge.au` domain wiring lands in the Access-policy
    follow-up PR or a separate small change.

---

## Every step that needs Samuel's yes

| # | Decision / action |
|---|---|
| 1 | **Gate §3** go/no-go: harden gateway + monitoring; gateway keeps tcp/udp 443 + 41641, remove 2222, Caddy 8443 tailnet-only; mesh target **Tailscale only** (no WireGuard/`51820` as destination) |
| 2 | **Approve or reject** Ark firewall proposals: Haven default-deny / optional 41641; Docker = edge+bind not host nftables; hard-fail bind/publish checks |
| 3 | Whether **field.embarkearthworks.au** is Access or deliberately public (with widgets). **Decided:** Tailscale-only mesh; WireGuard out of target. |
| 3a | **Decided (25 Oct):** cut over to **target design** only — no parallel legacy. **Remove entire `gateway.arcforge.au` site** (`/webhooks/stripe` always out — not a keep reason; Stripe secret revoked/retired by fingerprint; companion routes conditional on Yak 7-day traffic; DNS goes if unused). Yak owns delete/backup/rollback with **Samuel's go**. Fresh onboarding = sign-in from the start. Apply only from prod-forge-gateway |
| 3b | **Ark decides:** gateway Docker/sudo for 7-day traffic check — Samuel login + Yak typing vs time-boxed NOPASSWD (removed same sitting) vs Samuel runs Docker steps (Docker = root-equivalent; "narrow" Docker sudo is not narrow) |
| 4 | Read-only sudo on gateway: host firewall rules (live inventory) — separate from 3b Docker question. Live WG/`51820` is legacy inventory only. |
| 4a | **Decided:** do **not** preserve `wg-customers` as end state; Tailscale is the mesh. Open: WireGuard-out transitional sequence (separate work). |
| 5 | Pass **goldtest edge-firewall** + **LISH recovery** drills; use **prod-golden** (fw 212351051) as T-1 / zero-inbound proof bed |
| 5a | Ask for / approve follow-up code PRs (**not opened yet**): per-tenant Access policy; default-deny firewall + hard-fail loopback/Docker-publish checks |
| 6 | Create **prod-goldtest** from gateway — only after Gate §3, firewall approval, §0.0a drills, and prerequisite module code |
| 7 | Any live **plan/apply** of provider stacks (customers, bootstrap, Tailscale policy) |
| 8 | Apply reconciled Tailscale ACL that could affect Haven |
| 9 | Build interim secrets delivery (per-host age keys, per-customer state, delete gateway secrets file after each run); OpenBao #28 later |
| 10 | Data-move choice: **A new host + cutover** (recommended) vs **B in-place adopt** |
| 11 | DNS / Access / tunnel **cutover** on hardened gateway — only after Gate **B2** + blocking Access proof |
| 12 | **Gate B2** (Ark r2 §4 B2): issue full rotation inventory on new host; cut over; Samuel times issuer revoke; register `rotated on` / `revoked on` |
| 13 | Resolve **widgets** / **field.embarkearthworks.au** public-vs-Access; whether **14.1.95.135** is still needed |
| 14 | Yak confirms live Gate B2 inventory against the Ark list (fingerprint / last-4 only) |
| 15 | Enrol monitoring per **#7** + probes (and later Wazuh/Alloy per Ark) before cutover |
| 16 | Workstation **`openclaw-node`** re-pair with a **fresh** credential (and fresh re-pair on rollback) |
| 17 | Full restore onto a host that will serve users (beyond spare-folder drill) |
| 18 | Post-soak (§1.8): **revoke** old Haven credentials at issuer (after rollback window); Samuel times |
| 19 | Destroy / power off / delete old Linode **103359198** (only after soak + sign-off) |
| 20 | Teardown of goldtest: **revoke** tunnel, R2, Tailscale, WG — not file-delete only |
| 21 | Import or delete **prod-golden** after T-1 / measure use (separate from Haven wipe) |
| 22 | Close Customer-use gates **(b)–(d)** (and land **(a)** interim) before any customer-box reuse |
| 23 | Broader Linode/Cloudflare/Tailscale read-only tokens if agents must close unknowns |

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
| Follow-up (not opened) | Proposed: `feat: default-deny customer-gateway firewall and loopback bind check` — Ark firewall design + Yak OpenClaw **v2026.10.7** bind/channel checks; pending Samuel approval |
| #88 #89 #91 | Historical Haven deploys (alerts/heartbeat); context only |

---

## What this runbook deliberately does not do

- No live infrastructure changes.
- No secrets, tokens, or decrypted values (fingerprint / last-4 only if
  registers cite examples).
- No rename of **steep-queen-0096**.
- No reuse / copy of old-host credentials on the new Haven (Gate B2).
- No framing of old-host secrets as "exposed" — they are **retired** (Samuel:
  15–18 Oct logins were him).
- No customer-box migration until Customer-use gates **(a)–(d)** close.
- No multi-region DR design (Sydney single failure domain noted only).
- No customer (Embark/Horizon) migration — Haven first, internal only.
