# Dependency update bots: comparison for Arc Forge pins

**Recommendation:** run **self-hosted Renovate** (our own GitHub Actions workflow or a job on `prod-forge-gateway`), using the **npm pin already in `versions.yaml`**, and keep **Dependabot** only for ecosystems it already understands well (npm lockfiles elsewhere, Dockerfile base images, GitHub Actions) until Renovate proves it can own those too. Do **not** install the Mend Renovate organisation app. Treat **Updatecli** as the credible open-source fallback if AGPL or Renovate ops become a blocker.

This document is the comparison. It installs nothing. No workflow, no app, no apply.

Checked against `origin/main` at `169b77a` after `git fetch origin main` (25 October 2026).

---

## 1. Why we need a bot now

Arc Forge pins tools by checksum in files Dependabot does not parse as a package ecosystem:

| Pin home | What it holds today | Dependabot? |
|---|---|---|
| [`versions.yaml`](../versions.yaml) | Gateway and CI tools (`tofu`, `flux`, `helm`, `kubectl`, …), Actions runner, Python wheels, apt suite pins, **npm `renovate` 44.140.0** with integrity | No — custom YAML, not a supported ecosystem |
| `tofu/**/versions.tf` and providers | OpenTofu / provider constraints | Partial — `opentofu` / `terraform` ecosystems for registry modules and providers; not a substitute for `versions.yaml` tool binaries |
| Ansible role defaults (for example OpenBao `openbao_version` + `openbao_deb_sha256`) | Version + release asset SHA-256 outside `versions.yaml` | No Ansible Galaxy / role-default ecosystem for these pins |
| Future `clusters/` Helm / Flux | Chart and image pins (folder not started) | Helm / Docker ecosystems help once charts exist; digests and non-standard files still need a flexible manager |
| Container digests | Image digests in Dockerfiles / manifests (sandbox Dockerfile today uses a floating tag) | Docker ecosystem updates tags; digest pinning is weaker than Renovate’s digest workflow |

`versions.yaml` itself already states the intended owner:

> Renovate keeps this file current (GitOps 7) and waits 7 days after a release.

GitOps 7 ([#22](https://github.com/arcforgelabs/platform/issues/22)) also names “Actions pinned by SHA and Renovate in every repo.” Renovate appears in the GitOps 1 supplier list ([#16](https://github.com/arcforgelabs/platform/issues/16)). **No** `.github/dependabot.yml`, **no** `renovate.json` / `.github/renovate.json`, and **no** Renovate workflow exist on `main` yet. Workflows only pin Actions by full commit SHA with a version comment (for example `actions/checkout@11d5960a… # v4`).

So the gap is not “should we update dependencies” — it is “which bot may open PRs for the pins Dependabot cannot see, under our open-source and auth rules.”

---

## 2. What is already true in this repo

| Fact | Evidence |
|---|---|
| Renovate is **already pinned** | `versions.yaml` → `npm.renovate.version: 44.140.0` with npm integrity |
| Renovate is **not running** | No config file, no workflow, no Dependabot config |
| Actions are SHA-pinned by hand | All four workflows under `.github/workflows/` |
| OpenBao pin lives outside `versions.yaml` | `ansible/roles/openbao/defaults/main.yml` |
| Supply-chain depth plan is Syft + Dependency-Track | Vendor landscape / supply-chain map (PR #131; not edited here): Syft writes CycloneDX; Dependency-Track matches CVEs across products; Dependabot covers lockfile alerts per repo |
| Landscape lean (not a decision) | Renovate as **candidate**, likely **self-hosted Actions workflow**, **not** Mend org app; Dependabot kept for npm / Dockerfile / Actions until proven otherwise |

---

## 3. The open-source rule and the exit path

Arc Forge rules that apply to this choice:

1. **Prefer software we can run ourselves.** Closed or hosted-only control planes need a clear way out (`ex: self` on the vendor landscape). A new supplier needs an approved `Supplier change:` issue in `arcforgelabs/business` ([README](../README.md)).
2. **Git stays the control plane.** Merge is the deploy. A bot may open PRs; it must not apply infrastructure.
3. **No outside app should hold organisation write access** unless we accept that blast radius. The landscape already records Renovate’s intended account shape as: *no outside app holding organisation write access*.
4. **Licence matters for the bot binary we execute.** Renovate is **AGPL-3.0-only**. Dependabot-the-service is GitHub-hosted; `dependabot-core` is MIT. Updatecli is **Apache-2.0**.

### Exit path by option

| Option | Exit |
|---|---|
| Self-hosted Renovate (Actions or gateway) | Delete the workflow / stop the job; keep Dependabot for ecosystems it covers; pins return to hand bumps. Source and the npm pin stay under our control. |
| Mend Renovate GitHub app | Uninstall the app from the org; revoke its installation token. Config in git may remain useful for a later self-hosted run, but PR authorship and scheduling leave Mend’s control plane. |
| Dependabot only | Turn off version updates in repo settings / remove `dependabot.yml`. Alerts can stay. Custom pins stay manual. |
| Updatecli | Delete the workflow and policy files. Same exit shape as self-hosted Renovate. |

---

## 4. Options compared

### 4.1 Renovate, self-hosted

**What it is:** Open-source Renovate (`renovatebot/renovate`, AGPL-3.0-only) run by us: GitHub Actions workflow installing the pinned npm package, or a scheduled job on `prod-forge-gateway` using the same pin.

**Open-source fit:** Passes the “we run it” test. AGPL means network-served modifications must be offered under AGPL; running the upstream release as a CI job that opens PRs is the common, low-friction shape. Confirm with Samuel/legal if we ever ship a modified Renovate service.

**Managers for our files:**

| Our need | Support |
|---|---|
| `versions.yaml` (version + URL + sha256 + npm integrity) | **Yes**, via `customManagers` (`regex` / `jsonata`) + datasources such as `github-releases` / `github-release-attachments`, `npm`, `pypi`, `deb`. Digest/version on separate lines is supported with care (`matchStringsStrategy: combination`). |
| OpenTofu / Terraform providers and modules | Built-in `terraform` manager (and related). |
| Helm charts / values / Flux | Built-in `helmv3`, `helm-values`, `flux`, etc. |
| Ansible Galaxy / Ansible | Built-in `ansible`, `ansible-galaxy`. Role default pins still often need regex. |
| Container digests | First-class Docker digest pinning and updates. |
| GitHub Actions by SHA | Built-in `github-actions` manager; can keep SHA pins with version comments. |
| 7-day wait after release | `minimumReleaseAge` (matches the comment already in `versions.yaml`). |

**Auth scope (typical self-hosted on GitHub):**

- Fine-grained: a **GitHub App we own** (or a tightly scoped token) with contents + pull requests (+ issues if using the Dependency Dashboard) on selected repos.
- In Actions: prefer a **repo- or org-owned GitHub App** installation token over a personal PAT; avoid giving Mend anything.
- Can stay off the organisation “installed apps” list that Samuel rejected for Renovate; the credential is ours.

**Ops cost:** We schedule it, pin it (already done), watch failures, and own upgrades of Renovate itself (dogfooding the npm pin).

### 4.2 Renovate via the Mend GitHub app

**What it is:** Mend-hosted Renovate SaaS that installs as a GitHub App on the organisation, runs on Mend’s schedule, and opens PRs with Mend-controlled runners.

**Open-source fit:** The engine is still open source, but **operation and credentials sit with Mend** (Israel jurisdiction on the landscape). That conflicts with “no outside app holding organisation write access” and with the exit preference for self-hostable control planes.

**Managers:** Same Renovate managers as self-hosted (same engine).

**Auth scope:** Organisation (or selected-repo) GitHub App installation — contents, PRs, and related permissions held by Mend for every repo the app can see. Larger blast radius than a workflow limited to `arcforgelabs/platform`.

**When it would win:** Only if self-hosting proved too expensive to operate **and** Samuel approved a supplier change for Mend. That is not the lean recorded on the landscape.

### 4.3 Dependabot

**What it is:** GitHub-native version updates and security alerts. Configure with `.github/dependabot.yml`. Engine pieces live in `dependabot-core` (MIT); the product you get in GitHub is a hosted service.

**Open-source fit:** Acceptable as a **GitHub-platform feature** we already pay for with the host, not as a new supplier. Exit is trivial. It does **not** replace a custom-file bot.

**Managers for our files:**

| Our need | Support |
|---|---|
| `versions.yaml` | **No** — no custom regex / arbitrary file manager ([dependabot-core#1290](https://github.com/dependabot/dependabot-core/issues/1290) remains the long-standing gap). |
| OpenTofu / Terraform | **Yes** for supported manifests (`opentofu` / `terraform` ecosystems). |
| Helm | **Yes** (`helm`), including some image refs inside charts. |
| Ansible role defaults / Galaxy | **No** for our OpenBao-style pins. |
| Container digests | Tag updates for Docker; digest-first workflows are Renovate’s strength. |
| GitHub Actions | **Yes** for `owner/repo@ref` forms; SHA+comment updates are supported in current docs. |
| 7-day cooldown | `cooldown` exists on Dependabot (product defaulting has moved over time — verify at enablement). |

**Auth scope:** GitHub first-party. No third-party app. Scoped by repository configuration. Lowest new-trust cost.

**Role here:** Keep for **alerts** (lockfile / dependency graph) and optionally for **version updates** on standard ecosystems. Do not expect it to own `versions.yaml`.

### 4.4 Credible open-source alternative: Updatecli

**What it is:** [Updatecli](https://github.com/updatecli/updatecli) — Apache-2.0 policy engine. You write YAML pipelines (source → condition → target) that update files and open PRs. Runs as a binary in any CI, including GitHub Actions.

**Why it is the credible alternative (not a random CLI):**

- Explicit licence (Apache-2.0) that fits a strict open-source preference better than AGPL for some reviewers.
- First-class **file / YAML / Dockerfile / Helm / Terraform / GitHub release / OCI digest** plugins — a natural fit for `versions.yaml` and Ansible defaults.
- Self-hosted only; no Mend-shaped SaaS fork of the same product.
- Used in CNCF-adjacent automation; active project.

**Trade-offs vs Renovate:**

| | Updatecli | Self-hosted Renovate |
|---|---|---|
| Discovery | You declare each update policy | Auto-discovers many ecosystems; custom managers for the rest |
| `versions.yaml` | Natural (YAML targets + GitHub release sources) | Natural (regex/jsonata custom managers) |
| Org presets / Dependency Dashboard | No Renovate-style dashboard | Yes |
| Already pinned in this repo | No | **Yes** (`npm.renovate`) |
| Named in GitOps 1 / #22 | No | **Yes** |
| Learning cost | Per-policy YAML | One Renovate config + package rules |

Other names checked and **rejected as primary alternatives** for this gap: running `dependabot-core` yourself (possible, MIT, but no supported path for arbitrary `versions.yaml`); small CLIs (goupdate, autoupdate) that do not cover our pin surface.

---

## 5. Auth scope summary

| Option | Who holds write credentials | Org blast radius |
|---|---|---|
| Self-hosted Renovate | Arc Forge (GitHub App we create, or Actions token pattern we control) | Can be one repo or a short allow-list |
| Mend Renovate app | Mend installation on the org | Every repo the app is granted |
| Dependabot | GitHub first-party | Per-repo config; no new vendor |
| Updatecli | Arc Forge (same patterns as self-hosted Renovate) | Same as self-hosted Renovate |

Privilege rule for any bot: **open PRs only**. Never receive apply secrets, state passphrases, or provider write tokens. Plans and applies stay on `prod-forge-gateway` through existing workflows.

---

## 6. Fit with Syft / Dependency-Track

These tools answer different questions. Do not merge them into one bot.

```text
Pin bot (Renovate / Dependabot / Updatecli)
    → opens PRs that bump declared versions and digests
    → merge updates git (and later, deploy)

Build / release CI
    → Syft generates CycloneDX (and SPDX if needed) from images and trees
    → upload SBOM to Dependency-Track

Dependency-Track
    → matches CVEs across products and retained releases
    → answers "do we use X, where, which version still runs"

Dependabot alerts / GitHub dependency graph
    → per-repo lockfile and manifest flaws
    → portfolio view is what Dependency-Track adds
```

| Layer | Job | Bot impact |
|---|---|---|
| Composition (SBOM) | Syft lists what a build contains | Bot does not replace Syft. After a pin merges and an image rebuilds, Syft must run again so Dependency-Track sees the new digest. |
| Matching | Dependency-Track (and Dependabot alerts for lockfiles) | Faster pin PRs shorten time-to-fix after a CVE when the fix is “bump the pin.” |
| Placement | Which box runs which version | Out of scope for the pin bot; inventory / deploy records own that. |
| Feed-in | CI must upload SBOMs | Enabling Renovate without Syft upload only updates git; it does not complete the supply-chain map. |

Scanner decision already on record (assessment page in the maps tree, not edited here): **one scanner — Syft**; Grype deferred; Trivy redundant for generation. Trivy remains pinned in `versions.yaml` for possible later use; that pin is still a Renovate/Updatecli concern, not a reason to run Trivy as the SBOM path.

---

## 7. Side-by-side

| Criterion | Self-hosted Renovate | Mend Renovate app | Dependabot | Updatecli |
|---|---|---|---|---|
| Open-source rule | Pass (we run AGPL software) | Weak (hosted control plane) | Pass as GitHub feature | Pass (Apache-2.0) |
| Exit path | Delete workflow | Uninstall app | Remove config | Delete workflow |
| `versions.yaml` | Yes (custom managers) | Yes | **No** | Yes (policies) |
| OpenTofu / Helm / Flux | Strong built-ins | Same | Partial | Strong with policies |
| Ansible pins | Galaxy + regex | Same | Weak | Strong with policies |
| Container digests | Strong | Strong | Partial | Strong |
| Already pinned here | **Yes** | N/A | N/A | No |
| Named in GitOps plan | **Yes** (#22, #16) | No (and landscape says no org app) | Alerts only in supply-chain map | No |
| New supplier pressure | Low if treated as toolchain already listed | High (Mend) | None | Needs supplier note if adopted as the primary bot |
| Auth blast radius | Low if scoped | High | Lowest | Low if scoped |

---

## 8. Recommendation

**Choose self-hosted Renovate** as the bot for pins Dependabot cannot read, implemented later under GitOps 7 — not in this document’s PR.

Concrete shape to implement when Samuel accepts:

1. Add a Renovate config in git (`renovate.json` or `.github/renovate.json`) with:
   - `customManagers` for `versions.yaml` (version, URL, sha256, npm integrity) and for Ansible pins such as OpenBao.
   - `minimumReleaseAge: "7 days"` to match the existing `versions.yaml` comment.
   - `enabledManagers` allow-list so the first iteration only touches the custom pins we care about.
2. Run it from a scheduled GitHub Actions workflow that installs **exactly** `npm.renovate` from `versions.yaml` (checksum/integrity enforced), using a **GitHub App we own** limited to this repo (or a short list). Prefer the gateway only if Actions cannot meet the trust model.
3. Keep Dependabot available for security alerts; add `dependabot.yml` version updates for GitHub Actions / Docker only if Renovate is not yet covering them.
4. Do **not** install the Mend organisation app.
5. Keep Updatecli written down as the exit/fallback if AGPL or Renovate operations block progress — same PR-only privilege model.
6. Wire Syft → Dependency-Track on a separate track; require that rebuilt images after pin merges emit a new SBOM.

### Unknowns (do not pretend these are settled)

1. **Samuel’s formal yes** on self-hosted Renovate vs Updatecli after reading this comparison (landscape still says “candidate, not decided”).
2. **Supplier register:** Renovate is named in GitOps 1’s toolchain list — confirm business approval covers **self-hosted** Renovate and does not imply Mend.
3. **AGPL acceptance** for running Renovate in CI (unmodified upstream vs any fork we might make).
4. **Where it runs:** GitHub-hosted Actions with our App token vs `prod-forge-gateway` (OIDC, networking, and whether npm install on the gateway is desired).
5. **Checksum automation proof:** a dry-run that updates one `versions.yaml` tool (version + sha256 + URL) and one Ansible pin without human editing.
6. **PR authorship / CODEOWNERS / rulesets:** bots must open PRs that still satisfy the `main` ruleset and human review (related pain: [#97](https://github.com/arcforgelabs/platform/issues/97)).
7. **Multi-repo scope:** GitOps 7 says “Renovate in every repo” — start with `platform` only; org roll-out timing unknown.
8. **Syft/Dependency-Track hosting** is planned, not built — pin bot value for CVE response is limited until SBOM upload exists.
9. **Floating tags** (for example `debian:bookworm-slim` in the sandbox Dockerfile) — digest pinning policy not decided.

---

## 9. What this document does not do

- Does not add Renovate or Dependabot config.
- Does not install a GitHub App.
- Does not change `docs/architecture/maps/` or PR #131.
- Does not apply infrastructure or merge itself.
