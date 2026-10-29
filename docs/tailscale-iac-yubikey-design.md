# Tailscale policy: historical YubiKey proposal

**Status: superseded proposal.** Use the
[current Tailscale runbook](../tofu/tailscale/README.md) for the operating procedure.
Policy writes run from `prod-forge-gateway` through the gateway runner.
Do not use the workstation mint or apply paths below.

On 27 October 2026, Samuel approved closure of
[arcforgelabs/platform#135](https://github.com/arcforgelabs/platform/pull/135#issuecomment-6433326467)
and [arcforgelabs/platform#136](https://github.com/arcforgelabs/platform/pull/136#issuecomment-6433326920).
Those write scripts and their runbook are not held work awaiting a merge.
The replacement direction is
[arcforgelabs/platform#244](https://github.com/arcforgelabs/platform/issues/244),
within step 4.3 of the
[master order, arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215).
The [vendor parent document](../secrets/vendor-parents/README.md) records the Linode path.
A Tailscale parent can follow that pattern; this note does not implement it.

The read-only export tools from
[arcforgelabs/platform#137](https://github.com/arcforgelabs/platform/pull/137)
merged as `4de40503ab835aae34d75a4045092f85272fb959`.
Their [tooling guide](../scripts/tailscale/README.md) records the setup requirements.

## Original proposal (25 October 2026)

Everything below records the original proposal and review.
Its hold states, stacking order and workstation path are historical.
They do not override the current runbook linked above.

**Status:** accepted by Ark (25 Oct 2026) with required changes **R1–R4** below. Docs only in this pull request.  
Gateway apply remains the **default**, provided **R1** is in.  
**Do not** live plan or apply from a cloud agent. Live runs only from **prod-forge-gateway** on Samuel's go.  
**Never** rename Access team domain `steep-queen-0096`. **No** secrets in git, PRs, or logs.

> **Update, 25 October 2026.** Samuel chose to merge #100 with its gateway write client for now, and to bring in the YubiKey guard below later (#135, after R1 in #138). #100 merged as `6cfb5c4`; `tofu/tailscale` applies on merge from prod-forge-gateway, and the gate test passed (#143, Deploy #144). The old infrastructure stack and its `tf.sh` client are retired. Read the "in-flight" list below as history.

Related in-flight work (do not merge this design into those stacks yet):

- platform [#100](https://github.com/arcforgelabs/platform/pull/100) — `tofu/tailscale` + `tofu/xforge-b2` move (stores a write OAuth client on the gateway today; this design **rejects** that for policy writes)
- platform [#130](https://github.com/arcforgelabs/platform/pull/130) — Haven SSH `tcp:2222` grant (stacked on #100)
- platform [#128](https://github.com/arcforgelabs/platform/pull/128), [#133](https://github.com/arcforgelabs/platform/pull/133) — Haven / WireGuard-out runbooks
- platform [#18](https://github.com/arcforgelabs/platform/issues/18) — GitOps 3 · First real stack

This note does **not** edit `docs/architecture/maps/` or [#131](https://github.com/arcforgelabs/platform/pull/131).

---

## 1. Single home

### Where it lives today

| Location | What it holds | How it is applied today |
|---|---|---|
| **infrastructure** (observed via platform #100 and inventory; this agent cannot read `arcforgelabs/infrastructure` with the current token) | `terraform/tailscale/main.tf` + `configs/tailscale/policy.hujson` (also referenced as `terraform/tailscale` with `./tf.sh`) | Whole stack via `tf.sh` with a Bitwarden session on a workstation |
| **platform `main`** | Passphrase only: `secrets/tofu-state/tailscale.sops.yaml`; stack name reserved in `tofu/bootstrap` | Stack directory **not** on `main` yet |
| **platform #100** (`feat/gitops3-tailscale-b2`) | `tofu/tailscale/{main.tf,policy.hujson,versions.tf,test-policy.py,README.md}`, `scripts/tailscale/place-oauth-client` | Intended merge → gateway `apply-merged` with write OAuth client in `/etc/arcforge/secrets/platform/apply/tailscale.env` |

Inventory fragile item: applying the **repo** policy as-is would cut **prod-arc-haven** off — live tags and the `tcp:11434` / `tcp:11436` grant are not fully reflected in the copied repo file (Project INVENTORY §4 item 7, 25 Oct; live ≠ repo).

### Target: one copy in **platform**

**Home:** `arcforgelabs/platform` → `tofu/tailscale/` (policy file beside the stack, OpenTofu provider `tailscale/tailscale`).

| Action | Where |
|---|---|
| **Keep / land** | `tofu/tailscale/` in platform (reconciled policy after Samuel's export; not a blind copy of #100's policy) |
| **Move** | State from infrastructure's local/`tf.sh` state into the platform R2 state bucket for `tailscale` (already provisioned per #100 cutover notes), on Samuel's go from the gateway |
| **Delete after cutover** | infrastructure `terraform/tailscale/` (and any duplicate `configs/tailscale/policy.hujson` if that path remains the twin), `tf.sh` / `prepare.sh` usage for this stack, workstation local state files, Bitwarden item used by `tf.sh` for Tailscale write |
| **Supersede in #100** | Permanent write OAuth client on the gateway; unattended merge-apply of policy; any path that decrypts the write client secret on the gateway or in CI |

Customer join keys (`tofu/customers`, `tofu/modules/customer-gateway`) stay in their stacks. This design covers **policy / DNS / tailnet settings** only, plus the guard around writing them.

VISION.md already names platform as the one place infrastructure is defined. README deployment assumption: privileged provider writes run from **prod-forge-gateway**, not a workstation — that is why the **default** apply path below keeps the apply on the gateway while the write **secret** stays on Samuel's workstation.

---

## 2. Drift reconcile (hard precondition)

Live policy has drifted from every repo copy. **First apply must be a zero / near-zero plan.** No guarded apply until that gate passes.

### Gate (ordered)

1. **Export (Samuel, on prod-forge-gateway only)** using a **read-only** credential (see §3.4). Script (build PR): dumps live policy HuJSON + device list (name, tags, addresses — no keys) to an operator-local path. Nothing from the export is committed until the reconcile PR reviews it.
2. **Diff** export vs `tofu/tailscale/policy.hujson` (and device/tag inventory vs `tagOwners` / expected tags). Build PR ships the diff tool; design gate is: every live-only grant/tag that production depends on (Haven, `11434`/`11436`, etc.) is either in the repo or explicitly dropped with Samuel's sign-off.
3. **Reconcile PR** updates the repo to match live (or documents intentional drops). Reviews like any other policy change.
4. **Import / state** so OpenTofu owns the live ACL without rewriting it: provider docs require import (or `overwrite_existing_content`) before replacing a non-default ACL ([`tailscale_acl` resource](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/acl)). Keep `overwrite_existing_content` **false** (default). #100 already uses `import { to = tailscale_acl.policy; id = "acl" }`.
5. **First plan** on the gateway with the read-only client: must show **no ACL content change** (or only whitespace/comment normalization Samuel has approved). Only then enrol the write path.

### Provider whole-file behaviour (cited)

The `tailscale_acl` resource docs state: *“this resource will completely overwrite existing policy file contents for a given tailnet.”* Optional `overwrite_existing_content` skips the import safety check and *“can cause the policy file to be overwritten.”* ([registry docs](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/acl)).

**Rule:** never set `overwrite_existing_content = true` for this stack. Import + zero-diff plan first.

Cloud agents and CI **must not** run live plan/apply. The read-only client is **never** in GitHub Actions secrets or on `pull_request` runners (**R3**). Plans and drift run **only on the gateway**.

---

## 3. YubiKey guard (core)

### Combination (Ark 25 Oct, with Rig’s gateway default; accepted with R1–R4)

| Control | Role |
|---|---|
| **(a) Core** | Write OAuth **client secret** is SOPS-encrypted **only** to YubiKey age recipients (`age-plugin-yubikey`, `pin-policy=once`, `touch-policy=always` — same as `scripts/yubikey-setup.sh`). Secret **never** leaves Samuel's workstation. |
| **Default apply** | Workstation: YubiKey decrypt → mint **1-hour** API access token → pass **only that token** to prod-forge-gateway for one apply. Gateway never holds the client secret. **Accepted as default if R1 is in.** |
| **Alternative (Samuel only)** | Run the apply from the workstation (Ark preference). Conflicts with README “writes from gateway”; **Samuel still decides (§8 item 1).** |
| **(b) If gateway is in the apply path** | Apply wrapper refuses unless a saved plan is signed with an `ed25519-sk` key (`ssh-keygen -Y verify`), touch + `verify-required` (PIN). Signature covers **plan hash + commit SHA + target** (stack / tailnet). Proves what Samuel approved. **Does not** stop a malicious write during the token’s hour → **R1 + gateway drift** cover the window. |
| **(c) Not a guard** | GitHub “Require signed commits” accepts any verified GPG/SSH/S/MIME key on the account ([GitHub: commit signature verification](https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification); [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)). Use **CODEOWNERS** on the policy path with Samuel as required reviewer as **process** only (already `* @IAMSamuelRodda`; add an explicit `tofu/tailscale/` / `policy.hujson` line so intent stays if the catch-all changes). |

### What each stop / does not stop

| Threat | (a) secret on YubiKey + 1h token | (b) plan signature | (c) signed commits / CODEOWNERS |
|---|---|---|---|
| Compromised gateway (root, runner, stolen `apply/*.env`) | Stops lasting write: no client secret on box; at most one stolen 1h token if an apply is in flight | Limits *which* plan that token may apply | Does not stop API writes |
| Stolen Bitwarden session (old `tf.sh` path) | Stops: write secret not in Bitwarden; only YubiKey decrypt | N/A if Bitwarden never holds write secret | Process only |
| Rogue agent / PR with apply keys | Stops: agents never decrypt YubiKey age; no write secret in repo or BWS | Stops unattended apply of an unsigned plan | Process: review, not crypto bound to YubiKey |
| Malicious write inside the 1h token window | **Does not fully stop** (R4: no early token revoke) | **Does not stop** | Does not stop → **R1 audit-stream alert + gateway drift** |
| Admin console policy edit | Separate: IdP MFA + GitOps editor lock (§3.1) | N/A | N/A → **R1 flags unmatched console edits** |

### 3.1 Admin console bypass and GitOps edit lock

**MFA:** Tailscale does **not** implement MFA itself. It inherits the identity provider’s MFA ([Tailscale multifactor auth](https://tailscale.com/docs/multifactor-auth)). Requirement: IdP behind `samuel@arcforge.au` (and Tailscale login) requires YubiKey FIDO2 / passkey, with **no** SMS or TOTP-app fallback. **Open:** which IdP that is, and its recovery flow (§8).

**GitOps editor lock (verified):** Tailscale admin console → Policy file management → enable **Prevent edits in the admin console**, set **External reference** to the platform repo URL ([GitOps for Tailscale with GitHub Actions](https://tailscale.com/docs/integrations/github/gitops)). The old “GitOps comment in the policy file” lock was deprecated 3 Jun 2025 and no longer locks the editor.

**Limit (cited):** any admin who can edit the policy can still choose **Edit anyway** for emergencies; the next GitOps/OpenTofu apply overwrites console edits. So the lock is a **safety rail**, not a cryptographic control. Break-glass console edits still need IdP YubiKey MFA + named drift alert + a follow-up PR within 24h (tracking.md break-glass rule).

### 3.2 Inventory and revoke existing keys

Before the first guarded apply, Samuel inventories every API access token and OAuth / trust credential with `policy_file`, `policy_file:read`, legacy `acl` / `acl:read`, or `all` / `all:read` scopes (Trust credentials + Keys pages). Revoke extras (infrastructure `terraform-oauth`, any Bitwarden-held write clients, unused personal API keys). Keep only:

- one **write** OAuth client (secret on workstation, SOPS to YubiKeys)
- one **read** OAuth client (BWS machine account — §3.4)

### 3.3 SOPS recipients locked to YubiKeys

New path (example): `secrets/tailscale/write-oauth.sops.yaml` (name only in docs; no secret values).

`.sops.yaml` creation rule for that path lists **only** the three YubiKey recipients (`keychain`, `safe`, `offsite`) — **no** gateway host key, **no** paper/software age key, **no** agent keys. CI check fails if any non-`age1yubikey1…` recipient appears on that rule or if the ciphertext’s recipients diverge. Align with existing `scripts/yubikey-setup.sh` (`--pin-policy once --touch-policy always`).

Lost key: re-encrypt to the remaining two the same day; rotate the OAuth client the same day.

### 3.4 Read-only credential (plan / drift / export) — **R3**

Separate OAuth client for plan, drift, and export.

**Scope correction (docs, not assumption):** intent is least privilege for policy read, but Tailscale requires companions:

> `policy_file:read` — *“`devices:posture_attributes:read` and `devices:core:read` are required when using this scope.”*  
> Source: [Trust credentials · scopes](https://tailscale.com/docs/reference/trust-credentials)

Because the stack also manages DNS and tailnet settings (`tailscale_dns_configuration`, `tailscale_tailnet_settings` in #100), the **read** client also needs `dns:read` and `feature_settings:read` for plans that refresh those resources (same mapping as #100 README; settings endpoints sit under `feature_settings` in the scopes table).

**Minimal read client:** `policy_file:read` + `devices:core:read` + `devices:posture_attributes:read` + `dns:read` + `feature_settings:read`. Never `policy_file` (write), `all`, or `all:read`.

**Placement (Ark §8 item 4 + R3):** BWS machine account **`tailscale-policy-read`**, scoped to that one secret. The gateway may hold it in a file mode **0600** owned by a **dedicated drift user**, not root. Accepted risk: device map exposure.

**R3 — never in CI:** the read client must **not** appear in GitHub Actions secrets, repository secrets, or on any `pull_request` runner. **Plans and drift run only on prod-forge-gateway.** §8 item 9 is **decided: no pull-request plans** with this client (stack is not `pull_request` class for Tailscale).

### 3.5 Write client scopes and token mint — **R2**, **R4**

#### R2 — minimal write scopes

The stack manages policy, DNS, and tailnet settings. Write OAuth client scopes (never `all`):

| Scope | Why |
|---|---|
| `policy_file` | ACL / policy file write |
| `devices:core:read` | Required companion of `policy_file` ([trust credentials](https://tailscale.com/docs/reference/trust-credentials)) |
| `devices:posture_attributes` | Required companion of `policy_file` (write form of the posture companion) |
| `dns` | Stack owns `tailscale_dns_configuration` |
| `feature_settings` | Stack owns `tailscale_tailnet_settings` |

Do **not** add scopes “just in case.” If a first plan fails naming a missing scope, widen by that named scope only and record it.

**Narrower scope per apply:** yes — `/api/v2/oauth/token` accepts a `scope` request parameter (space-delimited). The OAuth client must already hold those scopes; the minted token can request a **subset** ([OAuth clients](https://tailscale.com/docs/features/oauth-clients)).

**Whole-stack apply (default):** OpenTofu still **refreshes** `tailscale_dns_configuration` and `tailscale_tailnet_settings` even when only the ACL changed. Omitting `dns` / `feature_settings` from the token will fail that refresh. For a normal guarded apply of this stack, the narrowed token **must keep** at least:

- write: `policy_file` (+ companions `devices:core:read`, `devices:posture_attributes`)
- **read** companions for refresh: `dns:read`, `feature_settings:read`

…or run a **targeted** apply (`tofu apply -target=tailscale_acl.policy` only) when deliberately skipping DNS/settings — document which path in the apply wrapper. Do **not** tell operators to “omit dns/feature_settings for ACL-only plans” on a whole-stack apply.

**`feature_settings` write caveat:** the full `feature_settings` (write) scope also grants write to **posture integrations** ([trust credentials](https://tailscale.com/docs/reference/trust-credentials) — posture integration POST/PATCH/DELETE sit under `feature_settings`). Prefer minting with `feature_settings:read` when the apply only needs to refresh settings state; use write `feature_settings` only when the plan changes `tailscale_tailnet_settings` (or accept the posture-write blast radius and record it).

#### R4 — can a minted access token be revoked early?

**No practical early revoke for the apply wrapper.**

- OAuth access tokens expire after **one hour**; that lifetime cannot be modified ([OAuth clients](https://tailscale.com/docs/features/oauth-clients)).
- There is **no** documented self-revoke / RFC 7009 endpoint for a token the client just minted. An open feature request asks for it ([tailscale/tailscale#14421](https://github.com/tailscale/tailscale/issues/14421)).
- `DELETE /api/v2/tailnet/:tailnet/keys/:keyId` can revoke API access tokens, but needs `api_access_tokens` scope ([trust credentials](https://tailscale.com/docs/reference/trust-credentials)) — **not** on the minimal write client — and the OAuth token response does not hand a ready key id for self-revoke (same FR).
- Revoking the **OAuth client** itself revokes all tokens it minted ([trust credentials — Revoke a trust credential](https://tailscale.com/docs/reference/trust-credentials): *“When you revoke a trust credential, any active API access tokens that the credential created are also revoked.”*; same point in [#14421](https://github.com/tailscale/tailscale/issues/14421)).

**Wrapper:** shreds the token from memory/env after apply; does **not** call a revoke API. **R1** covers the remaining hour.

**Human response when an R1 alert fires (stolen-token / unmatched change):** Samuel, from the admin console **Keys** / **Trust credentials** pages, either (1) revokes the specific API access token if it appears there, or (2) revokes the whole write OAuth client (kills every token it minted), then rotates / re-encrypts a new client to the YubiKeys the same day. Cite: [trust credentials revoke](https://tailscale.com/docs/reference/trust-credentials); [key and secret management](https://tailscale.com/docs/reference/key-secret-management); admin-revoke note in [#14421](https://github.com/tailscale/tailscale/issues/14421).

#### Mint → gateway apply (default)

Provider auth: OAuth client id+secret **or** `api_key` / `TAILSCALE_API_KEY` ([provider docs](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs)). Pass the minted access token as **`TAILSCALE_API_KEY` for one apply**, then shred. Client secret never copied to the gateway, CI, or chat.

Workstation steps (later build PR):

1. Decrypt write secret with YubiKey (touch).
2. `POST …/oauth/token` with client credentials and a **narrow `scope=`** that still includes refresh reads (`dns:read`, `feature_settings:read`) for whole-stack apply — or use targeted apply (**R2**).
3. Write the **workstation apply receipt** (commit, plan hash, mint time) used by R1 matching.
4. Sign plan metadata if (b) is in force.
5. Deliver token (+ signature) to gateway (e.g. SSH stdin), run apply wrapper, shred token (no API revoke — **R4**; human revoke via Keys / client revoke on R1 alert).

### 3.6 Keys and break-glass

**Three YubiKeys**, each its own age recipient: carried (**keychain**), home safe (**safe**), offsite (**offsite**). All three enrolled as FIDO2 passkeys on the IdP and usable for Tailscale login where passkeys apply ([passkeys](https://tailscale.com/docs/integrations/identity/passkeys); YubiKey listed among supported managers).

**No software age key** for the write credential.

**Break-glass:** log in as Tailscale owner with a surviving YubiKey → create new OAuth client → revoke old → re-encrypt SOPS. If all keys lost: IdP recovery codes, printed, stored offline with the offsite key (**open:** IdP and recovery flow).

---

## 4. Detection (R1), policy tests, Headscale

### R1 — Detection off the gateway (required for default gateway apply)

**Config audit log streaming on Premium — verified:**

- [Log streaming](https://tailscale.com/docs/features/logging/log-streaming): *“Log streaming is available for the Premium and Enterprise plans.”* It *“lets you collect and send **configuration audit logs** or network flow logs.”* Section **Configuration log streaming** covers exporting audit/admin activity (SIEM, S3, GCS, Azure, etc.).
- [Pricing](https://tailscale.com/pricing) (Premium FAQ): Premium includes log streaming to send **configuration audit logs** or network flow logs to a SIEM.
- [Configuration audit logging](https://tailscale.com/docs/features/logging/audit-logging): logs are on all plans in-console / API; streaming is via the log-streaming feature. Events include **Update policy file**, **Update DNS configuration**, and settings-class changes (who + what + when; policy changes include a full diff).

**Design:**

1. Stream Tailscale **configuration** audit logs toward **Grafana Cloud**.
2. **Relay placement (detection off the gateway):** the Vector relay (or Splunk-style HEC endpoint) that receives Tailscale’s stream **must not** run on **prod-forge-gateway**. Prefer a separate monitoring / SIEM node in the tailnet (private endpoint) or a Grafana Cloud–reachable collector that is not the apply host. If detection shared the apply box, a compromised gateway could silence or forge it. Path: Tailscale → that relay’s HEC → Grafana Loki (or a supported SIEM sink) per [log streaming — Vector](https://tailscale.com/docs/features/logging/log-streaming).
3. **`logstream@tailscale` in reconcile:** for a **private** endpoint, Tailscale needs a policy grant from `logstream@tailscale` to the relay node’s IPv6:port. With GitOps / Prevent edits, Tailscale **cannot** auto-patch the policy — add the grant in the repo during reconcile before enabling the private stream ([private endpoints](https://tailscale.com/docs/features/logging/log-streaming#private-endpoints): *“If your tailnet is configured to use GitOps… first use GitOps to add an access rule… then add your private endpoint”*).
4. Alert **Samuel by name** through a **Grafana Cloud contact point** (Ark §8 item 3; Samuel picks email or phone push).
5. Fire on every policy / DNS / settings change event; include **who** made it.
6. **Match to a guarded apply (workstation-sourced, not gateway-forgeable):** each guarded apply records a receipt **on the workstation** when the YubiKey mint + plan signature happen (commit SHA, plan hash, token mint time, operator). The gateway may append apply start/end, but the **authoritative match key** is the workstation receipt (signed or written outside the gateway). An unmatched console / API change — or a gateway-only claim with no workstation receipt — alerts. The gateway alone must not be able to forge a “matched apply” record.
7. Also alert on any **Create OAuth access token** audit event with **no** matching guarded-apply receipt in the same window (catches stolen write-client use that never reached apply-guarded).
8. Gateway drift job (live policy vs `main` HEAD) remains **second line**, with a **heartbeat**: a **missed run** alerts Samuel on the same contact point.
9. **Gap (cited):** configuration audit logs do **not** include changes initiated by Tailscale’s support team ([audit logging — Limitations](https://tailscale.com/docs/features/logging/audit-logging)). R1 cannot see those; treat support-driven edits as out-of-band and verify with Samuel after any support engagement.

### HuJSON `tests` + `test-policy.py`

Tailscale runs the policy `tests` section on ACL set; failing tests keep the old policy ([`tailscale_acl`](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/acl); #100 README notes validation at apply for provider 0.29.2).

Must assert at least:

| Case | Expect |
|---|---|
| Haven / `tag:openclaw-gateway` SSH | operators (and agreed tags) **accept** `tcp:2222` (and icmp as agreed); align with #130 |
| Model ports | gateway → workstation **accept** `11434` / `11436` as live requires; openclaw-gateway **deny** those ports to workstation unless live says otherwise |
| Cross-customer | `tag:customer` **deny** reaching other customers / gateway admin ports / databases |
| Agents vs admin | `tag:operator-agent` **deny** admin ports when no rotation window; no standing grants |

Expand beyond #100’s operator-agent-only `test-policy.py`.

### Headscale exit path

Inventory: Headscale **retired 11 Aug (legacy)**; `headscale.rodda.xyz` still noted in DNS on the lapsing `rodda.xyz` zone (Project INVENTORY §3 / §4). Tailscale hosted (`samuel@arcforge.au`, MagicDNS `tail652898.ts.net`) is the mesh; Samuel 25 Oct preference: Tailscale only unless a box cannot move.

**Exit note:** do not revive Headscale as a control plane. Confirm no clients still use `headscale.rodda.xyz`; remove that DNS when the zone migration allows. Control-plane ACL source of truth is platform `tofu/tailscale/policy.hujson` after cutover — not a Headscale policy store.

---

## 5. Tailnet lock (device additions)

Policy IaC does **not** replace Tailnet Lock. Lock governs **which devices** may join; ACLs govern **what they can reach**.

| Topic | Design | Source |
|---|---|---|
| When | **Ark §8 item 5:** enable **later**, after stack land (D) and Haven / WireGuard migration is stable | Ark |
| Signing nodes | ≥2: Samuel’s workstation + a second Samuel-controlled device chosen at enable time (**not** gateway, **not** an agent box) | [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock) |
| Key storage | TLK private keys are **stored on the node**; compromise of the device exposes the key | Same doc limitations |
| YubiKey for TLK? | **Not supported** (on-device only). **Gap:** not hardware-bound like age/SSH sk keys | [Introducing tailnet lock](https://tailscale.com/blog/tailnet-lock); [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock) |
| Disablement secrets | Offline only; **not** Bitwarden / BWS; **no** copy to Tailscale support. ≥2 offline copies (home safe + offsite with third YubiKey). Accepted risk: total loss ⇒ rebuild tailnet | Ark + [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock) |
| Device approval | Mutually exclusive with Tailnet Lock | Tailnet Lock limitations |
| Customer join | **Ark §8 item 6 (decided):** sign each node key individually — **never** pre-signed auth keys. Box joins with a tagged auth key and stays locked out until Samuel runs `tailscale lock sign` from a signing node. Revisit at volume. Aligns with Tailscale’s warning against signed auth keys ([`tailscale lock sign`](https://tailscale.com/docs/reference/tailscale-cli/lock)). Never store reusable signed keys in BWS | CLI lock docs + Ark |

---

## 6. Runbook (operator outline)

Detailed scripts land in stacked build PRs. Sequence:

1. **Export** live policy + devices on prod-forge-gateway (read-only).
2. **Diff** vs repo; open **reconcile** PR; merge only with Samuel review.
3. **Import** ACL into platform state; **first plan** must be zero / near-zero; confirm `overwrite_existing_content` is unset/false.
4. **Inventory / revoke** extra API keys and OAuth clients (§3.2).
5. **Enrol YubiKeys** (age + FIDO2); encrypt write OAuth secret to YubiKey-only SOPS rule; CI recipient lock green.
6. **Enable** Prevent edits + external repo URL; confirm IdP MFA.
7. **R1 live:** config audit stream → Grafana Cloud; unmatched-change alert + drift heartbeat to Samuel.
8. **First guarded apply:** mint 1h token (narrow `scope=`) → gateway apply (or workstation if Samuel chose) → verify → shred token (**no** API revoke — R4).
9. **Verify** R1 alerts + gateway drift green; policy tests green.
10. **Rollback:** re-apply previous policy version (same guarded path). Console **Edit anyway** only as break-glass; R1 flags it; PR within 24h.
11. **Delete** infrastructure twin (Yak recommended) and stop `tf.sh` for Tailscale.

---

## 7. PR stacking plan

| PR | Contents | Base | Hold? |
|---|---|---|---|
| **A #134** | Design note (Ark R1–R4 + Rig review fixes) | `main` | Do not merge until Samuel + Ark clear |
| **#137** | Read-only **export-live** + **diff-policy** (canonical home for `scripts/tailscale/` export tools) | **#134** | After #134; no write path |
| **#135** | Write-path scripts (`mint-apply-token`, `apply-guarded`, SOPS YubiKey rule, …) | was #134; **restack onto #137** and **drop duplicate** export/diff | **Hold / do-not-merge until R1 detection exists** |
| **#136** | Runbook / policy expectations / migration stub | was #135 | **Hold** with #135; restack after write-path lands |
| Later | R1 Vector/HEC (not on gateway) + Grafana alerts + drift heartbeat; land reconciled `tofu/tailscale` | behind held stack | |
| After cutover | infrastructure delete PR | Yak (recommendation) | |

**`scripts/tailscale/` conflict:** #135 and #137 both added overlapping export files. **#137 is the home** for read-only export/diff. #135 must delete those duplicates when restacked and keep only write-path + CI recipient check. Until then, treat #135/#136 as do-not-merge.

**Plan checks on stacked PRs:** `#56` — a PR that changes `.github/workflows/plan.yml` gets no gateway plan until that change is on `main`. #135 edits `plan.yml`, so its `plan` job is expected to fail until merge; that is not a reason to merge early. Prefer restacking so each open PR’s diff against `main` is reviewable; do not rely on stacking to hide plan failures.

Do **not** merge write path until R1 is live. **Ark §8 item 7:** rebase #100 and #130 under this design; #100’s gateway-resident write client must **not** merge.

---

## 8. Decisions (Samuel + Ark)

### Still open — Samuel

1. **Apply locus:** keep **default** (1h token → gateway apply, with R1) vs Ark’s alternative (apply on workstation)?
2. **IdP behind `samuel@arcforge.au`:** which provider? Confirm YubiKey FIDO2 required, no SMS/app fallback, and recovery-code flow. (Tailscale MFA is IdP-side — [docs](https://tailscale.com/docs/multifactor-auth).)

### Ark decided (25 Oct)

3. **Alert channel:** Samuel by name via a **Grafana Cloud contact point** (same as R1). Samuel picks email or phone push.
4. **Read client:** BWS machine account **`tailscale-policy-read`**, one secret. Gateway may hold it, **0600**, dedicated **drift user** (not root). Device-map exposure accepted. **R3:** never in CI / GHA / PR runners.
5. **Tailnet Lock:** enable **later**, after step D and once Haven / WireGuard migration is stable. Second signing node = Samuel-controlled device chosen at enable time. **No** disablement secret to Tailscale support; ≥2 offline copies (home safe + offsite with third YubiKey). Accepted risk: losing everything means rebuilding the tailnet.
6. **Enrolment:** sign each node key; **never** pre-signed auth keys. Revisit at volume.
7. **#100 / #130:** rebase under this design. #100’s gateway-resident write client must not merge.
9. **Plan class:** **no** pull-request plans with the read client. Plans + drift only on the gateway.

### Item 8 — recommendation

**infrastructure delete PR after cutover:** Rig recommends **Yak** opens it (Yak owns that repo). Samuel still confirms.

### Open item (Rig) — export hostname

Confirm with `hostname -f` on prod-forge-gateway what the live name is (plan runners have appeared as `prod-forge-gateway-03e1033e`). Export scripts match a documented pattern only after Samuel confirms; see #137.

---

## 9. Evidence basis for this note

| Claim | Source |
|---|---|
| Prevent edits + Edit anyway | [GitOps GitHub Actions](https://tailscale.com/docs/integrations/github/gitops) |
| ACL resource overwrites whole file; `overwrite_existing_content` | [tailscale_acl](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/acl) |
| OAuth access token 1 hour, fixed | [OAuth clients](https://tailscale.com/docs/features/oauth-clients) |
| Token endpoint accepts narrower `scope=` | [OAuth clients](https://tailscale.com/docs/features/oauth-clients) |
| No documented OAuth self-revoke; FR open | [OAuth clients](https://tailscale.com/docs/features/oauth-clients); [tailscale#14421](https://github.com/tailscale/tailscale/issues/14421); `api_access_tokens` DELETE in [trust credentials](https://tailscale.com/docs/reference/trust-credentials) |
| `policy_file` / `:read` companion device scopes | [Trust credentials](https://tailscale.com/docs/reference/trust-credentials) |
| Config audit log streaming on Premium | [Log streaming](https://tailscale.com/docs/features/logging/log-streaming); [Pricing](https://tailscale.com/pricing); [Audit logging](https://tailscale.com/docs/features/logging/audit-logging) |
| Provider accepts OAuth secret or API key | [Provider overview](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs) |
| Tailnet Lock keys on device; ≥2 signers; disablement secrets | [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock) |
| Signed auth keys not recommended | [`tailscale lock sign`](https://tailscale.com/docs/reference/tailscale-cli/lock) |
| MFA is IdP’s job | [Multifactor auth](https://tailscale.com/docs/multifactor-auth) |
| GitHub signed commits = any verified key | [Commit signature verification](https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification) |
| Live ≠ repo / Haven risk | Project inventory (25 Oct) §4.7; platform #100 policy copy; Samuel Tailscale-only preference |
| infrastructure paths | platform #100 README / `main.tf` comments (infrastructure repo not visible to the authoring agent token) |
| Ark verdict R1–R4 + §8 | Ark review of platform #134 (25 Oct); Rig review of #134/#137 (25 Oct) |
| `logstream@tailscale` + GitOps | [Log streaming — private endpoints](https://tailscale.com/docs/features/logging/log-streaming#private-endpoints) |
| Support changes not in audit logs | [Audit logging — Limitations](https://tailscale.com/docs/features/logging/audit-logging) |
| Human revoke of client/tokens | [Trust credentials — Revoke](https://tailscale.com/docs/reference/trust-credentials); [Key management](https://tailscale.com/docs/reference/key-secret-management); [#14421](https://github.com/tailscale/tailscale/issues/14421) |
