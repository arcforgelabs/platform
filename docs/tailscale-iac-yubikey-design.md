# Tailscale policy under OpenTofu with YubiKey guard

**Status:** design for review (Samuel + Ark). Docs only in this pull request.  
**Do not** live plan or apply from a cloud agent. Live runs only from **prod-forge-gateway** on Samuel's go.  
**Never** rename Access team domain `steep-queen-0096`. **No** secrets in git, PRs, or logs.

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

Cloud agents and CI **must not** run live plan/apply against the write path. Plan/drift may use the read-only client when Samuel places it for that purpose.

---

## 3. YubiKey guard (core)

### Combination (Ark 25 Oct, with Rig’s gateway default)

| Control | Role |
|---|---|
| **(a) Core** | Write OAuth **client secret** is SOPS-encrypted **only** to YubiKey age recipients (`age-plugin-yubikey`, `pin-policy=once`, `touch-policy=always` — same as `scripts/yubikey-setup.sh`). Secret **never** leaves Samuel's workstation. |
| **Default apply** | Workstation: YubiKey decrypt → mint **1-hour** API access token → pass **only that token** to prod-forge-gateway for one apply. Gateway never holds the client secret. |
| **Alternative (Samuel only)** | Run the apply from the workstation (Ark preference). Conflicts with README “writes from gateway”; Samuel decides. |
| **(b) If gateway is in the apply path** | Apply wrapper refuses unless a saved plan is signed with an `ed25519-sk` key (`ssh-keygen -Y verify`), touch + `verify-required` (PIN). Signature covers **plan hash + commit SHA + target** (stack / tailnet). Proves what Samuel approved. **Does not** stop a malicious write during the token’s hour → **drift check is mandatory**. |
| **(c) Not a guard** | GitHub “Require signed commits” accepts any verified GPG/SSH/S/MIME key on the account ([GitHub: commit signature verification](https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification); [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)). Use **CODEOWNERS** on the policy path with Samuel as required reviewer as **process** only (already `* @IAMSamuelRodda`; add an explicit `tofu/tailscale/` / `policy.hujson` line so intent stays if the catch-all changes). |

### What each stop / does not stop

| Threat | (a) secret on YubiKey + 1h token | (b) plan signature | (c) signed commits / CODEOWNERS |
|---|---|---|---|
| Compromised gateway (root, runner, stolen `apply/*.env`) | Stops lasting write: no client secret on box; at most one stolen 1h token if an apply is in flight | Limits *which* plan that token may apply | Does not stop API writes |
| Stolen Bitwarden session (old `tf.sh` path) | Stops: write secret not in Bitwarden; only YubiKey decrypt | N/A if Bitwarden never holds write secret | Process only |
| Rogue agent / PR with apply keys | Stops: agents never decrypt YubiKey age; no write secret in repo or BWS | Stops unattended apply of an unsigned plan | Process: review, not crypto bound to YubiKey |
| Malicious write inside the 1h token window | **Does not fully stop** | **Does not stop** | Does not stop → **mandatory drift alert** |
| Admin console policy edit | Separate: IdP MFA + GitOps editor lock (§3.1) | N/A | N/A |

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

### 3.4 Read-only credential (plan / drift / export)

Separate OAuth client for plan, drift, and export.

**Scope correction (docs, not assumption):** Ark’s shorthand “`policy_file:read` only” is the *intent*, but Tailscale requires companions:

> `policy_file:read` — *“`devices:posture_attributes:read` and `devices:core:read` are required when using this scope.”*  
> Source: [Trust credentials · scopes](https://tailscale.com/docs/reference/trust-credentials)

**Minimal read client:** `policy_file:read` + `devices:core:read` + `devices:posture_attributes:read`. Do **not** grant `policy_file` (write), `all`, or `all:read`.

This client can list devices (names, tags, addresses) — sensitive network map. Store in **Bitwarden Secrets Manager** under its **own machine account**, never in git. Gateway may hold it for scheduled drift and PR plans if Samuel places it; it cannot change the policy.

### 3.5 Default token mint → gateway apply

Documented token lifetime: *“An API access token expires after one hour. This time cannot be modified.”* ([OAuth clients](https://tailscale.com/docs/features/oauth-clients); example `expires_in: 3600`).

Provider auth: OAuth client id+secret **or** `api_key` / `TAILSCALE_API_KEY` ([provider docs](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs)). The minted access token is passed to the gateway as **`TAILSCALE_API_KEY` for one apply**, then shredded. Client secret never copied to the gateway, CI, or chat.

Workstation steps (build PR scripts):

1. Decrypt write secret with YubiKey (touch).
2. `POST https://api.tailscale.com/api/v2/oauth/token` (client credentials).
3. Sign plan metadata if (b) is in force.
4. Deliver token (+ signature) to gateway over an operator channel that does not log secrets (e.g. SSH stdin), run apply wrapper, shred token.

### 3.6 Keys and break-glass

**Three YubiKeys**, each its own age recipient: carried (**keychain**), home safe (**safe**), offsite (**offsite**). All three enrolled as FIDO2 passkeys on the IdP and usable for Tailscale login where passkeys apply ([passkeys](https://tailscale.com/docs/integrations/identity/passkeys); YubiKey listed among supported managers).

**No software age key** for the write credential.

**Break-glass:** log in as Tailscale owner with a surviving YubiKey → create new OAuth client → revoke old → re-encrypt SOPS. If all keys lost: IdP recovery codes, printed, stored offline with the offsite key (**open:** IdP and recovery flow).

---

## 4. Policy tests, drift alert, Headscale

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

### Mandatory named drift alert

Scheduled job (gateway): read-only client fetches live policy; compare to `main`’s `tofu/tailscale/policy.hujson`. On any difference, alert a **named** person (Samuel — confirm paging path: email / Alertmanager / other). Drift is mandatory because (b) cannot bound the token hour.

### Headscale exit path

Inventory: Headscale **retired 11 Aug (legacy)**; `headscale.rodda.xyz` still noted in DNS on the lapsing `rodda.xyz` zone (Project INVENTORY §3 / §4). Tailscale hosted (`samuel@arcforge.au`, MagicDNS `tail652898.ts.net`) is the mesh; Samuel 25 Oct preference: Tailscale only unless a box cannot move.

**Exit note:** do not revive Headscale as a control plane. Confirm no clients still use `headscale.rodda.xyz`; remove that DNS when the zone migration allows. Control-plane ACL source of truth is platform `tofu/tailscale/policy.hujson` after cutover — not a Headscale policy store.

---

## 5. Tailnet lock (device additions)

Policy IaC does **not** replace Tailnet Lock. Lock governs **which devices** may join; ACLs govern **what they can reach**.

| Topic | Design | Source |
|---|---|---|
| Signing nodes | ≥2: Samuel’s workstation + a second device he controls (**not** gateway, **not** an agent box) | [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock) — must select at least two signing nodes |
| Key storage | TLK private keys are **stored on the node**; compromise of the device exposes the key | Same doc, limitations: *“Tailnet Lock keys are stored on the device.”* |
| YubiKey for TLK? | **Not supported.** Early blog hoped for TPM/FIDO2 later; current docs still say on-device only. **Gap:** signing strength is disk-on-trusted-node, not hardware-bound like age/SSH sk keys | [Introducing tailnet lock](https://tailscale.com/blog/tailnet-lock); [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock) |
| Disablement secrets | From `tailscale lock init`; store **offline** with break-glass material; **not** Bitwarden / BWS. Loss without a support-held secret can make the tailnet unrecoverable | [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock); [`tailscale lock`](https://tailscale.com/docs/reference/tailscale-cli/lock) |
| Device approval | Mutually exclusive with Tailnet Lock | Tailnet Lock limitations |
| Customer join | Prefer sign node keys at enrolment from a signing node. **Pre-signed auth keys:** Tailscale warns: signed auth key embeds a signing private key; *“we do not recommend using signed auth keys”* even if single-use ([`tailscale lock sign`](https://tailscale.com/docs/reference/tailscale-cli/lock)). **Open decision** for Samuel: accept that risk for short-lived tagged keys minted on the workstation, or sign each node key instead. Never store reusable signed keys in BWS | CLI lock docs warning |

---

## 6. Runbook (operator outline)

Detailed scripts land in stacked build PRs. Sequence:

1. **Export** live policy + devices on prod-forge-gateway (read-only).
2. **Diff** vs repo; open **reconcile** PR; merge only with Samuel review.
3. **Import** ACL into platform state; **first plan** must be zero / near-zero; confirm `overwrite_existing_content` is unset/false.
4. **Inventory / revoke** extra API keys and OAuth clients (§3.2).
5. **Enrol YubiKeys** (age + FIDO2); encrypt write OAuth secret to YubiKey-only SOPS rule; CI recipient lock green.
6. **Enable** Prevent edits + external repo URL; confirm IdP MFA.
7. **First guarded apply:** mint 1h token on workstation → gateway apply (or workstation apply if Samuel chose the alternative) → verify reachability (Haven 2222, gateway models, monitoring) → shred token.
8. **Verify** drift job green; policy tests green.
9. **Rollback:** re-apply previous policy version from git (same guarded path). Console **Edit anyway** only as break-glass, then PR within 24h.
10. **Delete** infrastructure twin and stop `tf.sh` for Tailscale.

---

## 7. PR stacking plan

| PR | Contents | Base |
|---|---|---|
| **A (this)** | Design note only | `main` |
| **B** | Export + diff scripts; drift check stub + alert hook; apply wrapper (token env + optional `ssh-keygen -Y verify`); YubiKey-only `.sops.yaml` rule stub; CODEOWNERS explicit policy paths; CI recipient check | **A’s branch** |
| **C** | Runbook (`docs/tailscale-iac-runbook.md`); expanded HuJSON tests + `test-policy.py`; Headscale DNS retirement checklist | **B** (or A if B not ready) |
| **D** | `tofu/tailscale` land **or** stub + migration from #100 (reconciled policy; remove gateway-resident write secret; wire plan to read-only client only) — **needs Samuel go** after export | **C** |

Do **not** merge until Samuel + Ark accept the design and the drift gate passes. Rebase / reshape #100 and #130 onto this stack after A is accepted so they do not reintroduce an unattended write client on the gateway.

---

## 8. Open decisions (Samuel + Ark)

Every item below was checked against public docs where possible; remaining gaps need Samuel.

1. **Apply locus:** accept **default** (workstation mints 1h token → gateway apply) vs Ark’s alternative (apply on workstation)? (README says gateway-only privileged writes.)
2. **IdP behind `samuel@arcforge.au`:** which provider? Confirm YubiKey FIDO2 required, no SMS/app fallback, and recovery-code flow. (Not answered by inventory; Tailscale MFA is IdP-side — [docs](https://tailscale.com/docs/multifactor-auth).)
3. **Drift alert channel and named owner:** Samuel via which path?
4. **Read client placement:** BWS machine account name; may the gateway hold the read client for scheduled drift and PR plans?
5. **Tailnet Lock enable now vs later?** Second signing node identity? Send a disablement secret to Tailscale support (`--gen-disablement-for-support`) or not?
6. **Pre-signed auth keys vs per-node `tailscale lock sign`:** Tailscale recommends against signed auth keys ([CLI warning](https://tailscale.com/docs/reference/tailscale-cli/lock)). Which enrolment UX do we accept?
7. **Relationship to #100 / #130:** rebase under this design (recommended) vs park #100’s Tailscale half until D?
8. **infrastructure delete PR:** who opens it after cutover (this agent cannot see that repo with the current token)?
9. **`pull_request` vs `main` plan class** once only the read client is used for plans (device list visibility on PR runners) — still Samuel’s call from #18 / #100.

---

## 9. Evidence basis for this note

| Claim | Source |
|---|---|
| Prevent edits + Edit anyway | [GitOps GitHub Actions](https://tailscale.com/docs/integrations/github/gitops) |
| ACL resource overwrites whole file; `overwrite_existing_content` | [tailscale_acl](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/acl) |
| OAuth access token 1 hour, fixed | [OAuth clients](https://tailscale.com/docs/features/oauth-clients) |
| `policy_file:read` requires device read scopes | [Trust credentials](https://tailscale.com/docs/reference/trust-credentials) |
| Provider accepts OAuth secret or API key | [Provider overview](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs) |
| Tailnet Lock keys on device; ≥2 signers; disablement secrets | [Tailnet Lock](https://tailscale.com/docs/features/tailnet-lock) |
| Signed auth keys not recommended | [`tailscale lock sign`](https://tailscale.com/docs/reference/tailscale-cli/lock) |
| MFA is IdP’s job | [Multifactor auth](https://tailscale.com/docs/multifactor-auth) |
| GitHub signed commits = any verified key | [Commit signature verification](https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification) |
| Live ≠ repo / Haven risk | Project INVENTORY §4.7; platform #100 policy copy; preferences (Tailscale-only) |
| infrastructure paths | platform #100 README / `main.tf` comments (direct clone of infrastructure failed: repo not visible to this token) |
