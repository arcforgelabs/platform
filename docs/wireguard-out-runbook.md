# Runbook: retire WireGuard (`10.248.0.0/24`) onto Tailscale

Docs-only runbook. **No live plan/apply from this document alone.** Live
steps run **only from prod-forge-gateway**, with **Samuel's go**, each under
a **Deploy record**. Names and ids only — no secrets.

**Decision:** [wireguard-out-decision.md](wireguard-out-decision.md)
(Samuel 25 Oct: Tailscale-only mesh; WireGuard out of the target).

**Related:** platform [#24](https://github.com/arcforgelabs/platform/issues/24).

**Monitoring code (Yak owns):** Yak opens the
`arcforgelabs/infrastructure` `configs/prometheus/` PR (customer liveness on
tailnet + federation / `:19090` retirement). **Not open yet** as the
deliverable for this work. Do **not** treat
[infrastructure#433](https://github.com/arcforgelabs/infrastructure/pull/433)
as that PR — if it exists in older threads it is **stopped / draft, not
source of truth**. Keep the **target design** below anyway; do not block host
cutovers on Yak's PR if liveness/scrape proofs can still be shown.

**Interface name — unconfirmed:** docs have used both **`wg-customers`** and
**`wg-arcforge`** for the gateway's **`10.248.0.0/24`** mesh. Use the name
**Yak's live read** confirms. Until then, say **unconfirmed interface** and
operate on **`10.248.0.0/24`**.

**Hard rules**

| Rule | Detail |
|---|---|
| Live apply | **Only** from **prod-forge-gateway** + Samuel's go + Deploy record |
| Order | **goldtest → Haven (prod-arc-haven) → rest** (embark, horizon, leftovers) |
| One box at a time | Prove Tailscale reachability **before** removing that host's WG peer |
| Rollback | Every step has a written rollback; stop at first failed gate |
| Access team | Never rename **`steep-queen-0096`** |
| Secrets | Never paste keys, tokens, join keys, or `wg` private material |
| End state | **No WireGuard**; no `10.248.x` scrapes or liveness |
| Interface name | **Unconfirmed** until Yak live-read; then use that name everywhere |

---

## Yak live reads (authoritative baseline, 25 Oct 2026, read-only)

Record these as the starting picture. Re-read on the gateway before each
cutover; attach fresh output to the Deploy record (no secrets).

| Fact | Read |
|---|---|
| prod-monitoring | On tailnet; **no WireGuard address** |
| Monitoring → gateway | Daily pings **21–25 Oct** succeeded; scrape gateway **:19090** **up** (over Tailscale) |
| Grafana Cloud | **No** datasource/label on **`10.248.x`** |
| Customer WG mesh peers | Hub = **prod-forge-gateway** (`10.248.0.1`); spokes = **prod-embark**, **prod-horizon**, **prod-arc-haven**. **Interface name unconfirmed** (`wg-customers` vs `wg-arcforge`) |
| Only WG metrics dependency | Gateway Prometheus scrapes customers over WG, then federates to monitoring over Tailscale |
| Embark | Stopped old-mesh scrape address in **May 2026** |
| Zero-sample incident | Federated customer metrics **0 samples/scrape** from **23 Oct 09:44–10:44 ACDT**, still 0 at Yak's note — Yak investigating |
| Interface name / peer list / 51820 ownership | **Named preconditions** — waiting on Yak/Samuel reads (below) |

---

## Named preconditions (Samuel / Yak)

Do **not** invent peer IPs, interface names, or firewall owners. These are
**named reads** until Yak/Samuel run them and paste **non-secret** summaries
into the Deploy record.

1. **Interface name** — on prod-forge-gateway, read-only: `ip link` /
   `wg show` (no iface arg first if needed). Record the live name for the
   **`10.248.0.0/24`** mesh. Until confirmed, both **`wg-customers`** and
   **`wg-arcforge`** stay **unconfirmed**.
2. **Peer list** — `sudo wg show <confirmed-iface>`:
   - Record: peer public keys' **fingerprints / last-4 only**, allowed IPs,
     endpoint hostnames/IPs already public, handshake age. **No private keys.**
3. **Port 51820/udp ownership** — who admits it on the Linode Cloud Firewall
   and/or host nftables/ufw (gateway has had **no** Cloud Firewall in inventory
   — confirm live). Record rule ids / table names only.
4. **Tailnet lock exit path** — confirm whether **tailnet lock** is enabled;
   document **Headscale** as the control-plane exit (recovery), not a return
   to WireGuard. Exact Headscale recovery steps stay in infrastructure ops
   docs when readable; here: **do not disable lock without Samuel's go**.

**No-go** for peer removal until (1) and (2) are on the Deploy record for that
host.

---

## Monitoring target design (every verification gate)

Align with the target Yak will land in infrastructure `configs/prometheus/`
(when he opens that PR — **not** #433):

| Concern | Target |
|---|---|
| Liveness | **Tailnet MagicDNS name** + **TCP** to a **real served port** (OpenClaw gateway port on loopback is not enough if the probe cannot reach it — use the port operators already expect on the tailnet, or the blackbox module Yak's PR lands). **Not** public ICMP. **Not** `10.248.x`. |
| Federation | **Retire** gateway federation job and gateway **:19090** wiring from **prod-monitoring** config, with rollback note on that Deploy |
| Alerts | Reform **`CustomerHostPingFailed`** for never-reachable (tailnet TCP). Add **zero / absent samples** guard (zero-federated-samples while federation remains; then absent-series after) |
| Proof | Grafana Cloud **per-customer sample counts** (and/or the replacement metric Yak's PR names) — **not only** target `up` |

While federation still exists, a host may show `up` on `:19090` with **0**
customer samples (see 23 Oct). **Treat `up` alone as insufficient.**

---

## Lish fallback

If Tailscale SSH or MagicDNS fails mid-cutover:

1. **Linode Lish** (browser or glish) to the affected Linode — break-glass
   console; no public SSH reopen without Samuel's go.
2. From Lish: confirm `tailscaled` state, fix enrol, or abort and execute the
   step rollback.
3. Gateway hub remains reachable for WG **only** until that host's peer is
   removed — do not rely on WG for monitoring (monitoring has no WG).

---

## Phase 0 — goldtest first

**Host:** `prod-goldtest` (throwaway; wipe/rebuild scripts refuse other names).
Do **not** start with a paying customer.

### 0.1 Enrol on Tailscale

| Step | Action | Rollback |
|---|---|---|
| A | Deploy record + Samuel's go | Close record as cancelled |
| B | Join goldtest to the tailnet with the agreed tag (e.g. `tag:customer` or the goldtest tag used in #122 / customer module). Prefer platform `tofu/customers` path when ready; hand enrol only under break-glass | `tailscale logout` / remove node from admin; shred join material |
| C | ACL/policy allows operators + gateway scrape/probe sources to the needed ports (tcp liveness + ssh **2222** if used). Prefer policy-as-code (`tofu/tailscale` when on `main`) | Revert ACL grant object |

**Gate:** `tailscale status` on goldtest shows connected; MagicDNS name
resolves from **prod-forge-gateway** and **prod-monitoring**.

### 0.2 Prove Tailscale reachability (before any WG change)

From **prod-forge-gateway** and **prod-monitoring** (as appropriate):

- ICMP or `tailscale ping` to the goldtest tailnet name (connectivity).
- **TCP** probe to the **real served port** chosen for liveness (per monitoring
  target design / Yak's prometheus PR when open). Record command + result on
  the Deploy record.

**Gate:** TCP liveness succeeds over Tailscale. **No-go** if only public ICMP
or only `10.248.x` works.

### 0.3 Repoint scrape / liveness off WireGuard

| Step | Action | Rollback |
|---|---|---|
| D | If goldtest was never on the `10.248.0.0/24` mesh, skip peer work; still add tailnet liveness so the path is proven | Remove probe config |
| E | If a gateway Prometheus scrape still points at a goldtest `10.248.x` (unlikely for a new box), change target to **tailnet name** | Restore previous scrape job file / compose fragment from backup path named in Deploy record |
| F | Land or match monitoring target design (Yak's prometheus PR when open): tailnet TCP liveness; do **not** add new `10.248.x` probes | Revert prometheus config PR / file |

**Gate:** Grafana Cloud (or local prometheus query forwarded as today) shows
**non-zero** samples for goldtest's expected series **or** an explicit
"no app metrics yet, liveness-only" note Samuel accepts — and TCP liveness
green. Still check counts, not only `up`.

### 0.4 Remove goldtest WG peer (only if present)

| Step | Action | Rollback |
|---|---|---|
| G | Remove goldtest peer from the **confirmed** hub interface (name from precondition §1) | Re-add peer from the recorded public key + allowed IP (backup of `wg` config snippet on the Deploy record, **no private keys in git**) |
| H | Confirm goldtest still passes §0.2–0.3 without WG | Re-add peer immediately if Tailscale path fails |

**Gate:** No goldtest entry in `wg show`; monitoring/liveness still green on
Tailscale.

### 0.5 Goldtest done-when

- Tailscale-only ops path documented on the Deploy record.
- No `10.248.x` dependency for goldtest.
- Sample-count (or accepted liveness-only) proof attached.

---

## Phase 1 — Haven (`prod-arc-haven`)

Haven is internal (not a paying customer) but **is** on the customer WG mesh
(**10.248.0.19** per inventory; interface name **unconfirmed**). Prefer
completing goldtest first.

Supersedes Haven runbook language that **preserves** the WG mesh as the
default: the default is now **replace with Tailscale**, then remove the peer.

### 1.1 Enrol / confirm Tailscale

Haven may already be on the tailnet (`tag:openclaw-gateway`,
`tag:database-client` per inventory). **Confirm live** (admin console or
`tailscale status`) — inventory vs memory disagreed on customer hosts; Haven
is Arc's box.

| Step | Action | Rollback |
|---|---|---|
| A | Deploy record + Samuel's go | Cancel |
| B | Confirm tags + MagicDNS; add missing ACL grants (e.g. operators → tcp **2222**, see [#130](https://github.com/arcforgelabs/platform/pull/130)) **without** applying a drifted full policy that drops other grants | Remove only the grant you added |
| C | From gateway: Tailscale SSH or `ssh` to Haven **:2222** over tailnet | Use Lish; do not reopen public 2222 without Samuel |

**Gate:** Operator reachability over Tailscale. Support lane no longer
*requires* `deploy@10.248.0.19:2222`.

### 1.2 Prove before remove

- TCP liveness to Haven over **tailnet name** (real served port).
- Gateway scrape targets that still use **10.248.0.19** → repoint to tailnet
  name; reload/roll prometheus on gateway under Deploy record.
- Grafana Cloud: **per-customer / per-host sample counts** for Haven (and
  federate job if still present) — must not rely on `up` alone.
- alert-receiver / `arc-alert-card` paths that still say `from="10.248.0.1"`
  ([#88](https://github.com/arcforgelabs/platform/issues/88)): schedule a
  follow-up Deploy to trust the gateway **tailnet** source before or in the
  same window as peer removal.

**Gate:** Tailscale proofs green **and** sample counts acceptable (or
incident # noted with Samuel's written waive for Haven-only).

### 1.3 Remove Haven WG peer

| Step | Action | Rollback |
|---|---|---|
| D | Backup non-secret peer config lines to Deploy record | — |
| E | Remove Haven peer from the **confirmed** hub interface | Re-add peer; confirm handshake |
| F | Re-run §1.2 proofs | If fail: restore peer, page Samuel, stop |

### 1.4 Haven done-when

- No Haven on `10.248.0.0/24`.
- SSH/support and metrics/liveness on Tailscale.
- Haven migration runbook (#128) cutover checklists that still say "preserve
  WG" should be read as **replace-then-remove** when both PRs are on `main`.

---

## Phase 2 — rest of the `10.248.0.0/24` mesh

Order after Haven (adjust only with Samuel's go):

1. **prod-embark** (10.248.0.7) — already off old mesh scrape since May 2026;
   still confirm peer + any leftover scrape/SSH.
2. **prod-horizon** (10.248.0.9).
3. Any peer discovered in the confirmed-iface `wg show` that is not in Yak's
   list — **stop** and get Samuel's yes before touching.

For each host, copy the Phase 1 pattern:

1. Tailscale enrol + tag  
2. Prove TCP liveness + sample counts  
3. Repoint gateway scrapes / support SSH off `10.248.x`  
4. Remove peer  
5. Re-prove  

**Customer-use gate:** do not treat this as the general customer migration
pattern until Haven/goldtest lessons are written back (see #128
customer-use gate). Paying customers still need Samuel's go per host.

---

## Phase 3 — retire federation and `:19090` (monitoring config)

Prefer **Yak's** infrastructure PR (`configs/prometheus/`) as the code change
when he opens it (**not** #433). Platform Deploy record references that
commit.

| Step | Action | Rollback |
|---|---|---|
| A | After customer hosts are on tailnet liveness (or in lockstep with Yak's PR), remove federation job that scrapes gateway `:19090` from prod-monitoring | Restore previous prometheus.yml / file from backup; restart prometheus stack as documented in infrastructure |
| B | Remove or idle gateway `:19090` customer-metrics publish once nothing scrapes it | Re-enable listen + federation job |
| C | Confirm alerts: `CustomerHostPingFailed` (reformed) and zero/absent-sample guard fire in a **controlled test** (Samuel yes) | Revert alert rules |

**Gate:** Grafana Cloud shows expected series without federation; no lingering
label/datasource on `10.248.x`; sample counts sane per customer.

---

## Phase 4 — close public 51820/udp and remove the interface

**Only after** `wg show` has **no** customer peers (hub-only empty, or
interface unused).

| Step | Action | Rollback |
|---|---|---|
| A | Samuel confirms peer list empty on the **confirmed** interface | — |
| B | Remove Cloud Firewall / nftables / ufw allows for **51820/udp** (public) | Restore prior rule set from Deploy record |
| C | Bring down and disable the **confirmed** customer-mesh interface (config path on gateway — record path in Deploy; do not commit private keys) | `wg-quick up` / restore config from root-only backup |
| D | Remove gateway-runner comment references to WireGuard in a **follow-up code PR** if desired (optional; deny lists can keep RFC1918) | Revert that PR |

**Gate:** External probe to gateway **51820/udp** times out / filtered;
`wg show` empty or interface absent; Tailscale mesh carries support +
liveness.

---

## Tailnet lock and Headscale exit path

- Prefer **tailnet lock** enabled for the hosted tailnet so node keys cannot
  join silently.
- **Exit path:** if the Tailscale control plane is unavailable or lock
  recovery is needed, use the documented **Headscale** recovery/exit path
  (legacy Headscale notes exist in inventory; live Headscale was retired —
  treat "Headscale as exit path" as the **named break-glass design** Samuel
  accepts: recover coordination without standing WireGuard back up). Exact
  commands live in infrastructure recovery docs; this runbook forbids
  "turn WG back on" as the default exit.
- **No-go:** disabling tailnet lock or re-creating the `10.248.0.0/24`
  WireGuard mesh without a break-glass issue and Samuel's go.

---

## Per-step rollback checklist (copy onto each Deploy record)

For the host in flight:

- [ ] Tailscale: leave node / revoke tag / remove ACL grant added in this Deploy  
- [ ] Prometheus / blackbox: restore previous scrape and liveness config  
- [ ] WG: re-add peer from recorded public key + allowed IPs (root-only backup)  
- [ ] Firewall: restore 51820 rules only if this Deploy changed them  
- [ ] Alerts: revert rule file if this Deploy changed alerts  
- [ ] Re-verify: Tailscale **and/or** WG path that was working before the failed step  
- [ ] Lish used if SSH mesh failed  

---

## Verification cheat sheet (Grafana Cloud)

Run after every host cutover and after federation retirement:

1. Target `up` for the host's liveness job (tailnet TCP) — necessary, not
   sufficient.
2. **Per-customer / per-host sample counts** for the metrics you expect
   (node and/or app). Compare to pre-cutover baseline on the Deploy record.
3. Confirm **no** query results keyed on `10.248.x`.
4. If counts are **0** while `up==1`, **stop** and escalate (matches 23 Oct
   incident class) — do not remove the next peer.

---

## What this runbook does not do

- No live apply from a cloud agent or workstation.
- No merge of this docs PR as a Deploy.
- No edits to `docs/architecture/maps/` or PR #131.
- No rename of **`steep-queen-0096`**.
- No standing up NetBird or WireGuard as a parallel mesh.
