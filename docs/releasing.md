# Release policy

Platform follows the upstream OpenClaw release model: dev, beta and stable
channels from one `main` branch. Platform does not use extended-stable.
Upstream sources, read at openclaw/openclaw main
[`5fecd06`](https://github.com/openclaw/openclaw/tree/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21)
on 10 November 2026:

- [Release policy](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/docs/reference/RELEASING.md)
- [Release channels](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/docs/install/development-channels.md)
- [Release preparation](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/.agents/skills/release-openclaw-maintainer/references/preparation.md)
  and [backports](https://github.com/openclaw/openclaw/blob/5fecd066ad5fd78ffe3a38cf25cc2cae73e71f21/.agents/skills/release-openclaw-maintainer/SKILL.md#backports-and-new-fixes)

A merge never deploys and never releases.

[Interactive Platform release flow](https://silver-adventure-zq771ng.pages.github.io/platform-release-flow/#proposed) shows the release trains, current deployment and the production channel proposal on private Arc Forge Labs Pages.

## Who uses which channel

| Who | Channel |
| --- | --- |
| Console source selection | **Stable** by default. The pre-v0 publisher accepts only an explicit **Dev** confirmation. See [Prepare a production Console cut](#prepare-a-production-console-cut-in-github). |
| Arc Forge's other infrastructure, including the gateway, sign-in and payments | **Dev**: a chosen `main` commit. |
| Customers who sign in to Arc Forge services | The version Arc Forge has deployed to that service. |
| New customer boxes, built by the order runner | **The promoted cut**: one `main` commit that a journal names. It may be the commit of a beta tag. See [Order builds](#order-builds). |
| Outside users of this repository, when it is open source | Beta or stable tags, by their choice. |

Arc Forge cuts beta and stable tags by hand when the features deserve one. A
beta tag that names a `main` commit may also be the promoted cut for orders.
Upstream says the moving head of `main` must not run production. Our dev
channel is never the moving head: each deploy names one commit.

The OpenClaw update channel on a customer box is a separate thing. A new
customer box installs OpenClaw stable by default. The customer may change it.

The [OpenClaw stable workflow](../.github/workflows/openclaw-stable.yml)
checks every 10 minutes on GitHub Actions, subject to scheduler delay.
It opens a ready-for-review pin PR when npm latest and the official GitHub
stable release agree on a newer version. Normal PR CI installs the pinned
package in a test environment and checks the customer configuration.
The workflow does not merge, promote the order cut, or update existing boxes.
The workflow leaves existing PRs unchanged. For an open draft, it reports
an error. Check the pin change and mark the PR ready to start CI. The
workflow does not reopen a closed PR. If an earlier run left a branch
without a PR, the workflow checks that its commits only change the pin
file. It can then add a commit based on current `main` without rewriting
the branch. It stops if the branch has other changes.

## Order builds

The order runner builds a paid box with no person (`platform-order-runner`).
It is the one production path with no operator to name a commit, so it takes
its code from one pointer, the **promoted cut**, as an npm dist-tag points
upstream installs at one version.

- `platform_order_cut` (gateway inventory, `ansible/inventory/hosts.yml`) holds
  one full commit on `main` or on a reviewed release branch (for example a
  beta tag's commit). The gateway tools refuse any other commit
  (`platform-role-self`, `on_main` and `reviewed_train`). The
  role run in a journal writes it to `/etc/arcforge/platform/order-cut`.
  A merge alone changes nothing. The runner waits if the installed cut or
  its verified installation receipt is missing.
- Each order pins the cut before stage 4 and keeps it to stage 9, like an
  upstream update campaign pins the commit it announced. A merge to `main`
  never changes an order that runs.
- The code is the cut. The data is the order's own customer file, from the
  commit that merged it (the data commit, [code and data
  contract](code-data-contract.md)). The runner and stage 8
  (`platform-customer-gateway apply|restore-test <box> <cut> --data <commit>`)
  put `customers/` of the data commit over the cut, and the form check runs
  on that pair.
- Stage 5 adds the box to the console list. It plans `tofu/console` with the
  code that is live there (the last applied commit,
  `/var/lib/platform-tofu-applied/console`) and the customer files of the
  newest `main`. So a console merge that is not applied yet never stops an
  order. A console apply during that plan makes the order wait one tick.
- A fix reaches a stopped order only through a new promoted cut and a resume
  line (`platform_order_runner_resume`). The resumed order takes the cut of
  that time, and its journal names the old and the new cut.

### Promote a cut

A promote runs under Samuel's order, in a journal. Nobody types a go.

1. Pick the cut: a `main` commit with a green `platform/ci-gate`. A beta tag
   on `main` is fine.
2. Check that every shared stack the runner touches plans empty at the live
   code, so no unapplied change waits behind the cut. Check also that
   `/var/lib/platform-tofu-applied/console` holds a commit: without it, stage 5
   waits until the next console apply writes it.
3. Run one test order (a `catalogue/test-accounts.json` account) through all
   nine stages at the candidate, with the restore test. This is our small form
   of upstream's Full Release Validation. Three stopped orders stop every
   order, so a bad cut must fail here first.
4. Set `platform_order_cut` in a pull request, then the role run under the
   journal. Write the previous value in the journal: a rollback is the
   same steps with that value.

### Test one candidate before promotion

Leave `platform_order_cut` unchanged. The optional inventory setting
`platform_order_candidate` defaults to `{}`. Use the reviewed runner and a
candidate with a verified installation receipt. Confirm that the intended
runner can receive non-live Stripe orders for a catalogue test account.
If that route is unavailable, stop. A test account alone does not select
Stripe test mode. A test can still create real infrastructure.

1. Under the approved test journal, create one unpaid order. Record the
   returned `order_id` and the account ID. Leave payment pending.
2. In a reviewed inventory change set `platform_order_candidate` to a mapping
   with exactly `order_id`, `account_id` and `commit` (full installed candidate
   SHA). Apply the role and verify the binding and unchanged global cut
   before completing the test payment.
3. Stages 1–3 use the normal payment, ownership, catalogue and customer PR
   checks. Signed progress records the binding on first setup. Stage 4
   verifies it again and pins the candidate. A missing or changed binding
   then blocks the test, including on resume. Existing orders keep their
   normal selection. Shared stacks keep their applied versions.
4. Verify stage 8 restore and the stage 9 test candidate receipt with the
   exact code and customer data commits. Record test resource cleanup under
   the journal. Remove the binding through reviewed inventory and the role
   after completion or approved cancellation. Promotion remains separate.

The gateway tools are the tooling that runs a cut. They come from the
gateway's own role run, at a reviewed main commit or a release tag (below).
There is no separate patch release of the tools: upstream cuts every release
from one commit, and so do we. A new tool commit and a new cut are qualified
together when both change.

## Release channels

| Channel | Source | Cut |
| --- | --- | --- |
| Dev | A `main` commit. Not a release. | Whenever Arc Forge deploys: name the commit in the journal. |
| Beta | Tag `vYYYY.M.N-beta.K` on branch `release/YYYY.M.N`. | By hand, when new features deserve a beta. |
| Stable | Tag `vYYYY.M.N` on the same branch. | By hand, when a beta has proved itself. |

## Version naming

| Release | Example | Git tag |
| --- | --- | --- |
| Stable | `2026.11.1` | `v2026.11.1` |
| Beta | `2026.11.1-beta.2` | `v2026.11.1-beta.2` |
| Stable fix | `2026.11.2` | `v2026.11.2` |
| Dev | none | none: name the `main` commit |

- A version is `year.month.number`, with no leading zeros.
- The number is a train counter in the month. It is not the day of the month.
- A new train takes the highest stable or beta number plus one, and starts at `-beta.1`.
- `K` in `-beta.K` counts the betas of one train.
- A stable fix gets the next free number. Do not add a fourth part or a numeric suffix.
- Do not use `-alpha`, `-rc` or `-next`.
- Tags are annotated, never moved and never deleted. A fix always gets a new version.
- Dev has no version. Name a dev build by its full commit.

## Approve desktop downloads

**Connect a computer** and the setup prompt share permanent Console links.
Open them in a signed-in Console browser. The Worker resolves the installer
and guide when clicked. Approving a build needs no Console rebuild.

### Public Windows and Ubuntu

Follow the desktop pilot and check the downloaded package against the build
receipt and checksum. Keep the matching installer, receipt and checksum
together in a published `desktop-v<version>` release in `arcforgelabs/openclaw`.
Use the native Ubuntu installer for Linux. Keep Windows Companion separate.
For tag `desktop-v<V>`, replace `<V>` with the full Arc Forge version.

| Track | Installer | Receipt | Checksums |
| --- | --- | --- | --- |
| Windows | `arc-forge-openclaw-windows_<V>_x64.zip` | `build-windows.json` | `SHA256SUMS-windows` |
| Ubuntu | `arc-forge-openclaw-linux-native_<V>_amd64.deb` | `build-linux-native.json` | `SHA256SUMS-linux-native` |

Rename each workflow's `build.json` and the Linux `SHA256SUMS` at publication.
Generate the Windows checksum with `sha256sum arc-forge-openclaw-windows_*_x64.zip > SHA256SUMS-windows`
in a directory with only the verified installer ZIP. Verify both filenames and digests.

After verification, put the matching line on its own in the approved GitHub
release notes. Replace the placeholder with the 64 lowercase hexadecimal
digits from the verified installer. Check that GitHub reports that same
asset digest. Approve each platform separately.

```text
<!-- arcforge-approved windows sha256:<ZIP digest> -->
<!-- arcforge-approved ubuntu sha256:<native deb digest> -->
```

The newest published complete release approved for that platform wins.
Prereleases are eligible because desktop pilots use them. The two installers
approved before this convention are recognized by tag and digest. An unrelated
release, a draft or replacement bytes without matching approval cannot win.
For rollback remove the affected approval line or withdraw the affected
installer. Keep an older approved release available. Allow five minutes
for the public release cache. Check both the download and guide.
The Mac channel follows OpenClaw's latest stable universal DMG directly.

### Internal Ubuntu Chromium

Keep the original versioned pilot with its build receipt and source in
private Platform releases. The private `arc-cef-linux-approved` prerelease
is the staff distribution channel. Publishing a pilot alone does not
approve it. After the pilot passes, compare its installer hash against
the receipt. Publish the approved bytes as `arc-cef-desktop_amd64.deb` on
that channel with a matching `SHA256SUMS` using that exact filename.
Update the channel notes to link to the versioned pilot. Download both
files again and check the digest against the pilot. To roll back, promote
the previous verified pilot the same way. Never mark the channel as Latest.
Both live Arc Forge membership and GitHub access to Platform are required.

## Prepare a production Console cut in GitHub

Run **Platform Deploy** from `main` and choose a destination and channel.
`configured` uses the reviewed [destination setting](../scripts/release/deploy-targets.json),
initially `stable` for `console-production`. Choose `dev`, `beta` or `stable`
in the form to use that channel for one run. Change the setting in a pull
request to change the default for future runs.

| Channel | Selected source |
| --- | --- |
| Dev | The exact `main` commit at dispatch, or the full reviewed `main` SHA entered in `dev_commit`. |
| Beta | The newest published beta or regular Stable version, as in OpenClaw. |
| Stable | The newest published regular Stable version. |

A preview records the full SHA and SHA-256 of the archived Console bundle.
Beta and Stable also record the tag and publisher run. New releases carry
an attested publication record. For a historical release without an
attestation, the workflow verifies the exact retained publication log. All
channels require passing CI. The preview makes no deployment request.

With `request_confirmation` enabled, the workflow first verifies the
`production-release` environment. Its only required reviewer is the
`production-deployers` team. The environment admits `main` only and has
administrator bypass disabled. The production-deployers team
reviews the recorded cut in GitHub Actions. The workflow verifies the environment and
exact source again after approval, then writes `platform-release-confirmation`.
A changed cut or a new attempt needs a new confirmation.

### Publish Console code before v0

Use this route only for an authorized code and asset release of
`arcforge-console`. The [confirmation workflow](../.github/workflows/platform-deploy.yml)
records approval. A separate [publish workflow](../.github/workflows/console-direct.yml)
changes traffic. Neither a merge nor a confirmation makes a release live.

1. Record the target, reviewed commit and healthy version in the private
   [Deploy record](tracking.md#deploys). Check that no other writer has a
   pending change. The GitHub lock covers only this publish workflow.
   Stop if a gateway apply, manual edit or earlier release is unresolved.
2. Check the live version serves all traffic and matches the latest upload.
   Confirm the existing database, settings and connections support both
   versions. Handle migrations, access, listings and billing changes separately.
3. Select `console-production`, **Dev** and the full reviewed commit in
   **Platform Deploy** on protected `main`. Request confirmation. Keep the
   production review. Verify the successful first run matches the exact
   `production` branch commit. Stop on a mismatch. The publisher cannot
   advance that branch or use a Beta or Stable confirmation.
4. Run **Publish approved Console** on protected `main` with the confirmation
   run ID and full previous version ID. Complete the production environment
   review. The job checks the approved archive and branch again. It installs
   the pinned uploader and publishes the checked-in bundle without rebuilding.
   Only the publish step receives the Console editor token.
5. Record both run links, approved commit, previous and new version IDs and
   outcome. Verify the active version serves 100% and the public purchase page
   references the approved script and the served bytes match.
   Check the affected signed-in view separately.
   A successful upload alone proves neither traffic nor customer behavior.

**Stop on an unclear result.** Read version history, deployment history and
the public page before any further write. A failed upload or binding check
can leave an inactive version. A failed job can also leave new traffic live.
Never rerun the job or switch to a gateway apply to finish it.

The [publisher](../scripts/console/publish.py) compares connections before
moving traffic. If the public script check fails after promotion, it tries
to restore the previous version only while the deployment still matches.
Verify traffic and the old script after rollback. Keep the record open on
any mismatch. Resolve competing writes before a fresh authorized attempt.

Do not use the #2059 delivery or executor workflows, a saved gateway plan,
or a container rehearsal to publish this bundle. Preserve earlier receipts
for recovery. Before a later infrastructure apply, compare the plan with
live code and assets. Stop if it would restore a different bundle.

#### Review a release on iPhone

Open GitHub **Inbox** and tap the deployment review request for the correct
run. Check the source and target. Select `production-release` and approve
only the intended release. The confirmation and publish jobs each request
review. A workflow link can show only **Cancel workflow**.

If the request is missing, check **Profile → Settings → Notifications**.
For a fallback, bookmark the [Actions list](https://github.com/arcforgelabs/platform/actions)
in Safari. Open the waiting run there, choose **Review deployments**, select
the environment and choose **Approve and deploy**. See
[GitHub Mobile reviews](https://github.blog/changelog/2021-04-01-reviewing-deployments-on-github-mobile/)
and [GitHub's instructions](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments).

#### Why use GitHub for this release?

CI checks the bundle. The publish job uses a standard GitHub-hosted Ubuntu
runner to send those files to Cloudflare. For this public repository,
[standard runner minutes are free](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
There is no monthly minute allowance to use up. The publish job has a
12-minute timeout. [Concurrency and other limits](https://docs.github.com/en/actions/reference/limits)
still apply. Recheck costs if repository visibility or runner size changes.

This route uses no [Workers Builds minutes](https://developers.cloudflare.com/workers/ci-cd/builds/limits-and-pricing/).
Cloudflare includes 3,000 minutes per month on Free and 6,000 on paid plans.
Paid plans charge $0.005 per extra minute. Running Console on Cloudflare
has separate usage limits and costs.

## Dev deploys

For gateway targets using the dev channel, an operator picks a reviewed `main` commit
and runs the existing gateway command with a journal
([tracking](tracking.md), [gateway access](gateway-access.md#manual-deployment-cuts)).
The gateway may take a beta or stable tag in its place
([The gateway on a channel](#the-gateway-on-a-channel)).
A weekly dev deploy may be automated later. That needs its own decision,
because no merge may start a deploy.

The sign-in theme JAR is released by the manual workflow Accounts Theme Release attaches it to a
platform release `accounts-theme-v<version>` (not a `v*` tag), and the
Keycloak roles pin its SHA-256. See `ui/theme/README.md`, Deploy.

## Cut a beta

Before publishing a new beta or a stable fix, Platform Release runs
[Console release staging](../.github/workflows/console-release-staging.yml)
once for the selected commit on a GitHub-hosted runner. The job archives the
same Console bundle used by the production cut and records its SHA-256.
It takes the Keycloak image and test realm from the selected commit, then
starts a loopback Keycloak with a test account and a disposable Ubuntu
container. The browser signs in to the bundled Console, supplies a synthetic
account, and checks that the Console links only to its assigned box.
The job deletes both containers,
including after a failed check. A failed job stops publication.

Stable promotion uses the same commit as its published beta. The ordinary
release dry run still checks the proposed tag without starting staging.
For a standalone rehearsal, dispatch **Console release staging** from
`main`. The test box runs in the GitHub job and the Console uses local
bindings. Hosted staging, payment acceptance and provider-backed customer
provisioning require their own admitted deployment route.

Run the manual workflow **Platform Release** from `main`. Its first run is a
dry run (`dry_run` is on by default): it names the tag and checks the commit,
and makes nothing. Run it again with `dry_run` off to cut.

| Kind | Input | It makes |
| --- | --- | --- |
| `beta-new` | `commit`: a full `main` commit with a green `platform/ci-gate` | branch `release/YYYY.M.N` at the commit, tag `vYYYY.M.N-beta.1`, a pre-release |
| `beta` | `train`: `YYYY.M.N` | tag `vYYYY.M.N-beta.K+1` at the branch head, a pre-release |
| `stable` | `train` | tag `vYYYY.M.N` at the branch head, a release |
| `fix` | `train` (already stable) | branch `release/YYYY.M.F` from the old branch head, tag `vYYYY.M.F`, a release |

The workflow names the tag with `scripts/release/next-tag`, so the numbers
follow [Version naming](#version-naming). Every tag is annotated, and the
head it tags must have a green `platform/ci-gate`. Each version has its own
branch, so the gateway tools can check that a tag's commit is on `main` or on
its own `release/YYYY.M.N`.

After the cut, the branch base never moves. To take newer `main` features, cut the next train.

## Fixes only

A release branch takes fixes to features that the train already holds. New
features stay on `main` for the next train.

1. Merge the fix to `main` first.
2. Push `git cherry-pick -x <main commit>` straight to `release/YYYY.M.N`, as
   upstream does. Push several picks together when you can: the push runs one
   full CI run (every lane) on the branch head.
3. When `platform/ci-gate` passes on the head, run **Platform Release**: kind
   `beta` (before stable) or kind `fix` (after stable: the next free stable
   number, on its own branch).

A release branch carries only reviewed `main` code: the gateway tools refuse a
release commit unless every commit `main` lacks is a clean `-x` pick of a
`main` commit, and `platform/ci-gate` passed on that commit (below).

## Promote to stable

Run **Platform Release** with kind `stable` when the branch head is the last
good beta. Do not change the code between the last beta and stable.

## The gateway on a channel

A release never deploys. A gateway takes one only when an operator runs it,
with a journal, as for a dev deploy:

- `role-check <source>`: the whole gateway role in check mode with its diff.
  It executes candidate Ansible and needs its own exact YubiKey turn.
- `role-run <source>`: the role run. It installs the tools of that one commit.
- `tools-run <source>`: the tools only, beside other jobs, when nothing else
  in the role changes.

When a run stops or shows a change you did not expect, the operator finds the
cause before reporting ([gateway access](gateway-access.md), "The order and
the journal", step 7).

The source is the full 40-character commit, never a moving name or tag in
an approval wire. Resolve an annotated release tag/channel to its commit first;
the shared platform-role-self.resolve helper retains annotated-tag,
channel, main/release-train ancestry and clean-pick validation. Then put that
resolved commit in both the sitting and role/check/tools invocation. The
installed role owner revalidates the commit and source floor; it never resolves
a different moving source after approval.

Arc reaches these routes through its client on Haven
(`/usr/local/libexec/arc-operator-client.py`, from
`scripts/gateway/operator-client.py`). The client refuses a command it does not
know. When a source adds a route or changes the client, the owner runs the
"Arc operator client config" play (`ansible/playbooks/openbao-agent.yml`) at
that source before Arc runs the new route. On 26 November 2026 `role-check` was
refused as "invalid command" until this play ran.

## A deploy run on one base

Samuel decided on 27 November 2026: each deploy run stays on one tested base.
A fix that a run needs must not bring other merged work with it. This follows
upstream: a fix merges to `main` first, then goes to the release branch as a
cherry-pick.

1. At the start of a run, pick the tested `main` commit for the run. Cut a
   train from it: **Platform Release**, kind `beta-new`. The run's journal names
   the branch `release/YYYY.M.N` and the tag.
2. When a step stops on a code fault, merge the fix to `main` first. Then push
   `git cherry-pick -x <main commit>` to the run's branch. No pull request.
3. When `platform/ci-gate` passes on the branch head, re-pin the run to that
   head (or its next beta tag). Do not take newer `main`.

A pick must apply clean. If it needs a hand edit, do not pick it: cut a new
train from `main` instead.

The gateway tools accept a commit on `main` or on a `release/YYYY.M.N` branch
(`platform-role-self`, `on_main`). A release commit counts only when every
commit its branch holds that `main` lacks is a `-x` pick with the same change
as a commit on `main`, and `platform/ci-gate` from the repository's own Actions
passed on that commit (`reviewed_train`). So a leaked token or an agent mistake
can put on the branch only code that was already reviewed and checked on
`main`. Customer files (`--data`) still come from `main` only.

A tool never goes back: the next commit must be ahead of the last one this
host installed. A move from a release branch to newer `main`, or to a newer
branch, is not a step back when each commit that only the old branch holds is
a `-x` cherry-pick with the same change as a commit that the new source holds
(`picked_into`). Any other diverged move is refused.

## Cadence

Upstream sets no fixed cadence. In October 2026 a beta train started about once
a week, and stable followed 5 to 18 days after the first beta of its train.
Platform cuts beta and stable when the features deserve it, with no timer.

## Protection

`tofu/github` holds two rulesets:

- **release branches** (`refs/heads/release/*`): no delete, no force push,
  linear history. Picks are pushed straight to the branch; the gateway tools
  check them (A deploy run on one base).
- **release tags** (`refs/tags/v*`): no delete, no move. No bypass.

## What Platform does not copy

- Extended-stable (numbers 33 and up): not used.
- npm dist-tags, Full Release Validation and the release orchestration scripts:
  Platform publishes no package. The Git tag is the release. Orders copy the
  idea of a dist-tag (the promoted cut) and use one test order in place of
  Full Release Validation ([Order builds](#order-builds)).
- Correction numbers such as `2026.9.6-1`: upstream lists them, but its
  channel page calls them legacy, and they sort as a prerelease. A fix takes
  the next free number.
- Signed tags: upstream signs release tags. Platform tags are annotated only
  until a signing key is set up.
