# Who holds which key: content spec for the vendor landscape explainer (view 10)

Author: Ark (security). Written 25 October 2026 (Australia/Adelaide time). For: Yak, to render in the vendor landscape explainer. Status: content spec. Nothing in this file has been built.

> **Intro sentence for the page:** This view shows, for each class of secret Arc Forge runs on, where it is held, who can use it, how far a leak would reach, what makes us rotate it, and where it is revoked. The Cloudflare master token comes first because it carries the most risk.

**Page banners.** The holder layout is the secret rollover design (revision 1). Everything marked Interim or Planned is a **PROPOSAL, NOT APPROVED**, except two interim items Samuel has decided: one age key per server, and one encrypted OpenTofu state per customer. OpenBao is planned and nothing in it is live.

**Hygiene rules this spec follows.** It holds no secret values, token names, identifiers, fingerprints, customer names, addresses or internal links. Every row is a class of secret, not a single live key. Legacy products that are already removed stay out of this spec.

---

## 1. Table: one row per secret class, ranked by risk

Risk tiers: **Critical** reaches the whole account or every customer. **High** can cross customers if mis-scoped. **Medium** reaches one customer. **Low** reaches one server's own services. The ranking is Ark's, taken from the blast-radius column. The design itself names only the Cloudflare master token as the top risk.

{{TABLE}}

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

{{MATRIX}}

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
{{JSON}}
```

---

## 4. Pop-up text per row

Each pop-up gives the definition first, then the facts. The same text is in `rows[].popup` above.

{{POPUPS}}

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
