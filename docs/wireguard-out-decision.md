# Decision: WireGuard out — Tailscale-only mesh

Docs-only decision note. **No live plan/apply from this document alone.**
Privileged provider writes run only from **prod-forge-gateway**, with
**Samuel's go**, under a Deploy record. No secret values here (names and ids
only). Do **not** rename Cloudflare Access team **`steep-queen-0096`**.

**Companion runbook:** [wireguard-out-runbook.md](wireguard-out-runbook.md).

**Related:** platform [#24](https://github.com/arcforgelabs/platform/issues/24)
(GitOps 9 · Retire — includes WireGuard lanes). Haven interim wording in
[#128](https://github.com/arcforgelabs/platform/pull/128) that preserves the
customer WireGuard mesh is **superseded for end state** by this decision;
cutover still needs a deliberate Tailscale path before any peer removal (see
runbook).

**Related (monitoring code, Yak owns):** Yak opens the
`arcforgelabs/infrastructure` `configs/prometheus/` PR for customer liveness
on the tailnet + retirement of gateway federation / `:19090`. **That PR is
not open yet as of this note.** If
[infrastructure#433](https://github.com/arcforgelabs/infrastructure/pull/433)
appears in older threads, treat it as **stopped / draft — not the source of
truth** and not this deliverable. This platform PR does **not** wait on Yak's
monitoring PR; the runbook keeps the **target design** alignment below.

**Out of scope here:** `docs/architecture/maps/` and PR [#131](https://github.com/arcforgelabs/platform/pull/131).

---

## Interface name — **unconfirmed**

Docs and inventory have called the gateway's **`10.248.0.0/24`** customer mesh
both **`wg-customers`** and **`wg-arcforge`**. **Do not pick one as fact.**
Use whichever name **Yak's live read** confirms (`ip link` / `wg show` on
prod-forge-gateway). Until then, write **unconfirmed interface name** and
identify the mesh by **`10.248.0.0/24`** (hub **10.248.0.1**). Peer list and
public **51820/udp** ownership stay **named precondition reads** (Samuel /
Yak scripts — see runbook).

Historical citations below may quote whichever label that source used; that
is not a live confirmation.

---

## Decision (Samuel, 25 Oct 2026)

**Everything on Tailscale** unless a box has a **proven, testable reason** it
cannot move. **WireGuard is out of the target.** NetBird is already legacy and
being removed; Tailscale is the only mesh.

There is **no** approved end-state role for hand-built WireGuard on
**`10.248.0.0/24`** (names **`wg-customers`** / **`wg-arcforge`**
**unconfirmed**), or for public **51820/udp**.

---

## Refute: "WireGuard is critical for the monitoring VPS"

### Where the claim came from

The claim is an inference from older control-lane and harden docs, not from a
live read of **prod-monitoring**:

| Source | What it said (paraphrase) | Why it was read as "monitoring needs WG" |
|---|---|---|
| Platform store inventory (`docs/INVENTORY.md`, 24 Oct) | Gateway is WG hub `10.248.0.1`; customer-metrics Prometheus on gateway **:19090**; monitoring federates customer metrics through the gateway | Federation path was assumed to require WG on the monitoring host |
| Haven runbook [PR #128](https://github.com/arcforgelabs/platform/pull/128) Gate §3 / firewall proposals | Keep **51820/udp** from known peers (that runbook said **`wg-customers`**); preserve Haven on **`10.248.0.0/24`** at cutover | Treated the WG admin/scrape lane as still required during platform harden |
| Project preferences (25 Oct) | Yak: gateway **51820/udp** is hand-built (preferences said **`wg-customers`**); Haven cutover must preserve or replace that link | Same interim preserve language, before Samuel's WireGuard-out call; **live interface name still unconfirmed** |
| platform [#84](https://github.com/arcforgelabs/platform/issues/84) | alert-receiver install "reads Haven's host key over the **WireGuard lane**" | Support/ops lane still described as WG even though monitoring→gateway alert path is already tailnet (**9097** on `tailscale0`) |

None of those sources showed a WireGuard address **on prod-monitoring**.

### Yak live evidence (25 Oct 2026, read-only) — authoritative for the monitoring claim

Treat this as authoritative over older docs when they disagree:

- **prod-monitoring** is on the **tailnet** and has **no WireGuard address**.
- It reaches **prod-forge-gateway** over **Tailscale**: daily pings **21–25 Oct**
  all succeeded; scrape of gateway **:19090** reports **up**.
- Grafana Cloud has **no** data source or label pointing at **`10.248.x`**.
- **Customer WireGuard mesh (`10.248.0.0/24`, interface name
  unconfirmed)** = gateway hub + **prod-embark**, **prod-horizon**,
  **prod-arc-haven**.
- The **only** WireGuard dependency for metrics: Prometheus **on the gateway**
  scrapes customer hosts over WireGuard, then **federates** into
  prod-monitoring over Tailscale. Embark stopped being scraped over the old
  mesh address in **May 2026**.
- **Conclusion:** no evidence WireGuard is "critical for the monitoring VPS".
  Migration: put each customer host on the tailnet with a tag, change gateway
  Prometheus scrape targets from **`10.248.x`** to **tailnet names**, prove
  samples arrive, then remove that host's peer. **One box at a time**, starting
  with **goldtest**.

**Open incident (orthogonal, must not be ignored in verification):** customer
metrics federated to monitoring dropped to **0 samples/scrape** on
**23 Oct 09:44–10:44 ACDT** and were still at 0 when Yak recorded this. Yak is
investigating. Runbook verification **must** check **per-customer sample
counts** in Grafana Cloud, not only target `up`.

---

## Inventory of WireGuard uses (search record)

Searched **25 Oct 2026**. Live apply was **not** run. Private sibling repos
were **not readable** with this environment's GitHub token (HTTP 404 for
`arcforgelabs/infrastructure`, `arc-forge-deck`, `arc-forge-runtime`); those
rows use citations from platform issues, the Haven runbook, and the Project
inventory that already read infrastructure docs. Re-search those repos when
token scope allows and attach the hit list to the Deploy record.

### `arcforgelabs/platform` (this repo, `origin/main` + open PRs)

| Use | Where | End-state replacement or proven exception |
|---|---|---|
| Runner sandbox denies WireGuard (and Docker/tailnet) ranges | `ansible/roles/gateway-runner` README, `tasks/runner.yml`, `templates/platform-runner.service.j2` | **Keep deny.** Tailscale stays denied for plan/runner units; remove "WireGuard" from comments only after the interface is gone so the deny list still covers leftover RFC1918 if any |
| Retire WireGuard lanes as customers move to OCE | [#24](https://github.com/arcforgelabs/platform/issues/24) GitOps 9 · Retire | **Aligns.** This decision is the mesh half of that retire step |
| Haven cutover preserves customer WG mesh / `10.248.0.0/24` | [PR #128](https://github.com/arcforgelabs/platform/pull/128) runbook (said `wg-customers`) | **Supersede end state:** join Tailscale + prove reachability **before** removing the peer; do not keep WG as target |
| Gate §3 keep **51820/udp** from known peers | Same PR / Ark firewall proposals | **Interim only** until the last peer is gone; then **close public 51820/udp** (runbook) |
| alert-receiver / Haven key over "WireGuard lane" | [#84](https://github.com/arcforgelabs/platform/issues/84), [#88](https://github.com/arcforgelabs/platform/issues/88) (`from="10.248.0.1"`) | **Replace** with Tailscale source (gateway tailnet addr / tag). Monitoring already opens **9097** for prod-monitoring on `tailscale0` |
| Customer hosts already designed for Tailscale | `tofu/modules/customer-gateway`, `tofu/customers`, ansible `openclaw-gateway` (tailnet SSH **2222**) | **Already the target.** New boxes should not join the `10.248.0.0/24` mesh |
| Backup path named with `10.248.0.7` / `.9` | [#60](https://github.com/arcforgelabs/platform/issues/60) (deleted `.bak` filenames) | Historical only; no live dependency |

**No** OpenTofu stack on `main` provisions WireGuard. Support SSH for customer
gateways is designed as **Tailscale + tcp 2222** (see also [#130](https://github.com/arcforgelabs/platform/pull/130) Haven grant).

### `arcforgelabs/infrastructure` (cited; repo not readable here)

| Use | Citation | End-state replacement or proven exception |
|---|---|---|
| Hand-built customer mesh on gateway, **`10.248.0.0/24`**, hub **10.248.0.1**; name **`wg-customers` or `wg-arcforge` unconfirmed** | Yak 25 Oct (mesh facts); Haven runbook / inventory [R] (name labels vary) | **Retire** per runbook; Tailscale tags + MagicDNS names; confirm interface name on live read |
| Peers: embark **.7**, horizon **.9**, arc-haven **.19** | Inventory [R]; Yak mesh list | One host at a time → tailnet; remove peer after proof |
| Gateway scrapes customers over WG; federates **:19090** to monitoring | Yak 25 Oct | **Monitoring target design** (Yak opens the infrastructure prometheus PR): retire federation job and **:19090** wiring from prod-monitoring config; customer **liveness** = **tailnet names + TCP to a real served port** (not public ICMP, not `10.248.x`) |
| `scripts/monitoring/install-alert-receiver.sh` (Haven key over WG) | platform #84 | Tailscale path |
| Ansible / server manifests for customer control lane over WG SSH **2222** | Inventory [R] | Tailscale SSH / tagged policy (platform customer-gateway module) |
| Retired lanes `wg-deploy`, `wg-pi` | Inventory [R] (12 Oct / earlier) | Already out; do not revive |

### `arcforgelabs/arc-forge-deck` (cited; repo not readable here)

| Use | Citation | End-state replacement or proven exception |
|---|---|---|
| Deploy to prod-forge-gateway over SSH / GHCR path | platform [#106](https://github.com/arcforgelabs/platform/issues/106) | **No WireGuard dependency found in accessible citations.** Deploy key / Caddy path is host-local on the gateway. Re-search `WireGuard` / `10.248` / `51820` when token allows; if a hit appears, either move it to Tailscale or record a testable exception |

### `arcforgelabs/arc-forge-runtime` (cited; repo not readable here)

| Use | Citation | End-state replacement or proven exception |
|---|---|---|
| Runtime agents retired with WireGuard lanes | platform [#24](https://github.com/arcforgelabs/platform/issues/24) ("delete … WireGuard lanes and the runtime agents") | **Target:** gone with OCE/customer retire. Re-search when readable; no proven "must stay on WG" exception on record |

### Ansible / OpenTofu / support-lane summary

| Lane | Today | Target |
|---|---|---|
| Customer metrics scrape | Gateway Prometheus → `10.248.x` → federate `:19090` → monitoring (Tailscale) | Customer on tailnet; scrapes/liveness by **tailnet name**; **retire federation + :19090** (Yak's infrastructure prometheus PR when open) |
| Customer / Haven SSH support | Often `deploy@10.248.0.x:2222` via gateway hub | **Tailscale** to tagged hosts on **tcp 2222** (policy as code); Lish break-glass |
| Monitoring ↔ gateway alerts | Already Tailscale (**9097**) | Keep Tailscale; drop any remaining WG key-fetch wording |
| Runner isolation | Denies WG + tailnet to plan units | Keep; comment cleanup after interface removal |

**Proven exception register:** empty. No box has a testable reason it cannot
move to Tailscale. Any future exception needs Samuel's written yes on the
Deploy record, with the failing Tailscale proof attached.

---

## Monitoring target design (Yak opens the infrastructure PR)

End state for customer host health (no WireGuard). Code lands in Yak's
`configs/prometheus/` PR when he opens it — **not** infrastructure#433.

1. **Liveness:** blackbox (or equivalent) probes use **tailnet MagicDNS names**
   and **TCP** to a **real served port** on that host — **not** public ICMP and
   **not** `10.248.x`.
2. **Federation retirement:** remove the gateway **federation** job and gateway
   **:19090** wiring from **prod-monitoring** config, with a written rollback
   (restore prior prometheus config + restart path).
3. **Alerts:**
   - Keep / reform **`CustomerHostPingFailed`** for **never-reachable**
     (tailnet TCP liveness).
   - Add a **zero / absent samples** guard (zero-federated-samples while
     federation still exists; then an **absent**-series guard once scrapes are
     direct or replaced — match the metric names in Yak's PR).
4. **Verification:** Grafana Cloud **per-customer sample counts**, not only
   target `up`. Required while the 23 Oct zero-sample incident is open and
   after each host cutover.

---

## Migration shape (detail in runbook)

1. Precondition reads (Samuel / Yak scripts): confirm **unconfirmed**
   interface name; peer list (`wg show` on that interface); who owns public
   **51820/udp**.
2. Order: **goldtest → Haven → rest** (embark, horizon, then any leftover peer).
3. Per host: Tailscale enrol + tag → prove reachability → repoint scrapes /
   liveness off `10.248.x` → prove samples → remove WG peer → rollback notes.
4. After last peer: close public **51820/udp**; disable/remove the confirmed
   customer-mesh interface.
5. **Tailnet lock** with **Headscale** documented as the exit path if the
   hosted tailnet control plane is unavailable (break-glass; not a return to
   WireGuard).

---

## What this PR does not do

- No live access, apply, merge, or peer removal.
- No edits under `docs/architecture/maps/`.
- No secrets, tokens, or private keys.
- Does not rename **`steep-queen-0096`**.
