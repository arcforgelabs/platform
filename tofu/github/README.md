# GitHub stack

GitHub policy has two owners in this stack: an organization default-branch
safety baseline (`organization.tf`), and Platform's product-specific ruleset and
labels (`main.tf`). See [the ownership decision](../../docs/github-alignment/README.md).

## Organization baseline — source ready, activation blocked

Samuel adopted the upstream ownership model on 7 November 2026 at 18:06
Adelaide: “Adopt this, including Peter’s personal setup when it comes to my
personal IAMSamuelRodda repo” and “Set it up, remove stale legacy references,
update documentation with the decision”.

The organization rule contains **only deletion and non-fast-forward
protection**, targeting `~DEFAULT_BRANCH` across `~ALL` repositories. It adds no
PR requirement, status checks, approvals, linear-history/signature requirement,
release enforcement or bypass identity. Existing repository product rules
remain independent; this change does not replace them with a blanket gate.
Future repositories inherit the baseline when activated.

Four repository exclusions are explicit in `organization.tf`:

- `openclaw` and `openclaw-enterprise`: their `.arcforge/sync.sh` rebuilds
  downstream `master` using `--force-with-lease`.
- `clawsweeper-state`: operational `state` branch; the bounded evidence does
  not establish its rewrite/compaction contract. Temporary hold, not a bypass.
- `crabbox`: mirror-like default branch and separate Arc Forge release
  branches; the exact sync writer contract remains unproved. Temporary hold.

The seven-writer audit is **not** seven automatic exclusions. `clownfish`'s
`.github/workflows/publish-results.yml` and `releases`'
`scripts/publish-release-evidence.sh` rebase and push `HEAD:main` without force.
The OpenClaw `docs-sync-publish.yml` writer likewise rebases and pushes to
`docs/main` without force. These three direct writers are compatible with this
minimal baseline; a blanket PR gate would not be. No writer bypass is needed
or granted. Re-check holds before removing an exclusion; do not guess an App
identity or grant organization-wide bypass.

Evidence: the 7 November 28-repository audit pins writer source at OpenClaw
`ee0c16e54d81e9554b89917fbf2ef3aac2653f10`, Enterprise
`6bab9de940606b02cb106c0997172d4f223f4303`, Clownfish
`f6bf5615ff5d2418dae612beaf5596d640634d71` and Releases
`9ffad7f718ac95469d544d9d24cc8f7ee21dcb98`. The state and Crabbox holds
were observed at `4b760dd5305e36b2933bea9c34ff50beec15243f` and
`2145d34570730cc793639d8d46ca6535cdf27fbc` respectively.

### Admission and activation

`organization_baseline_enabled` defaults to **false**. This is a concrete
custody blocker, not a demand for renewed task approval: the installed
`platform-github-token` helper mints tokens limited to one repository from
the gateway's GitHub App (`github-app.pem`). Its current Administration/Issues permissions do not establish
organization ruleset authority. No permissions or token scopes change here.
On 7 November 2026, `GET /orgs/arcforgelabs` returned
`plan.name = "enterprise"`. GitHub documents organization repository rulesets
for Team and Enterprise plans, so the plan prerequisite is supported by the
current API read and [feature contract](https://docs.github.com/en/organizations/managing-organization-settings/creating-rulesets-for-repositories-in-your-organization).
This is not a successful organization-ruleset admission test: the existing
OAuth route returns 404 and explicitly requires `admin:org` for
`GET /orgs/arcforgelabs/rulesets`. Do not refresh its scope or substitute
a personal token. No paid upgrade is needed or approved.

Before enabling, recheck the plan and verify an approved least-privilege gateway
credential route, inventory existing organization rulesets to avoid a second
owner, and review its plan. If either prerequisite is missing, stop and record
that blocker; do not use a personal token or UI write to bypass the gateway.
Enable by a reviewed source change to the variable default, not an ad-hoc
`-var` override (the operator wrapper does not permit arbitrary flags).

The existing PR workflow includes `tofu/github` in `PLAN_STACKS`. Repository-only
planning remains supported while the organization resource has zero instances.
An enabled organization plan is **not admitted by the current credential
contract**. This source validation is not a live gateway plan or activation.

## Pending product-check additions — not activated

A fresh 7 November default-head read confirmed the five existing policies still
require only `gitleaks`. The useful additions below are produced on every PR
without path filters or a job-level skip. Their successful current-head checks
are from GitHub Actions App **15368**, not a scanner or PR-description check:

| Repository | Context to append | Producer and real proof |
| --- | --- | --- |
| website | `website` | [ci.yml at d303ef2](https://github.com/arcforgelabs/website/blob/d303ef205937c516d4d7e5538395800120140a2b/.github/workflows/ci.yml): clean build, static build, smoke and sync tests; [successful job](https://github.com/arcforgelabs/website/actions/runs/42354259568/job/128348760162) |
| dictate | `ubuntu-latest / Python 3.12`, `windows-latest / Python 3.12` | [ci.yml at b786120](https://github.com/arcforgelabs/dictate/blob/b786120c7771313d2aafd8547c3afdb4048f491f/.github/workflows/ci.yml): unit/integration and real clipboard paths; successful [Linux](https://github.com/arcforgelabs/dictate/actions/runs/42354266929/job/128348783983) and [Windows](https://github.com/arcforgelabs/dictate/actions/runs/42354266929/job/128348784026) jobs |
| arc-forge-runtime | `test` | [ci.yml at cc73aa1](https://github.com/arcforgelabs/arc-forge-runtime/blob/cc73aa1c592eba0ffd55d506c708b80aef34f665/.github/workflows/ci.yml): syntax, shellcheck and runtime contracts; [successful job](https://github.com/arcforgelabs/arc-forge-runtime/actions/runs/42354267305/job/128348784652) |
| themes | `check` | [check.yml at b31d6dd](https://github.com/arcforgelabs/themes/blob/b31d6dddfa2c46c7d3a7395552528a6a8d01082e/.github/workflows/check.yml): required theme files, design lint and text contrast; [successful job](https://github.com/arcforgelabs/themes/actions/runs/42354281881/job/128348830625) |

This records candidates, not a second organization-policy owner. Append each
exact context with `integration_id = 15368` to its existing repository policy;
preserve every other rule, bypass actor and existing check. Re-read before
activation. Product source tests do not prove live deployment, Windows visual
behavior, provider state or future combined-branch correctness.

There is no admitted settings writer for these five changes in the current
stack: its repository rules resource owns Platform only, and the existing
GitHub job token is limited to one repository. Do not turn this table into a
blanket org check, run a workstation settings write, expand an App grant, or
apply Platform's unrelated pending labels. Activation remains blocked on a
supported gateway-owned product-policy route using already-authorized access.

## Platform product policy

Ruleset `main` (id `24701994`, imported in `main.tf`) retains:

- PRs with zero required approvals; no mandatory code-owner or last-push
  approval. Independent review remains part of delivery; CODEOWNERS routes it.
- Squash-only merges, linear history, no deletion or force push. Individual PR
  commit signatures are not required. GitHub's signed squash integration is
  not deployed-byte provenance.
- Existing organization/repository administrator bypass limited to PRs.

Ruleset `ci-gate` (id `27005264`, imported in `main.tf`) holds only the check, as upstream keeps
`openclaw/ci-gate` in a CI-only rule:

- Two GitHub Actions app 15368 requirements. Security Review publishes
  `platform/security-gate` and CI reports `platform/ci-gate` from
  `.github/workflows/ci.yml`. No strict freshness: main moving on alone does
  not stale a pull request.
- The same administrator bypass, pull requests only. It is the capability for
  the [inherited CI exception](../../docs/github-alignment/platform-landing.md#p18p20-inherited-ci-exception).
  Add no other bypass actor without Samuel's approval.


Keep the local deletion/force-push rules until organization activation is
verified. Their overlap during cutover is intentional: removing them before
activation would reduce protection. Product checks remain repository-owned.

## Credentials and state

### Read-only App inventory precursor

The existing admitted `tofu-plan-github SHA` route now unconditionally runs
an installed, fixed Platform `leak-guard` environment inventory before the
usual read-only sandbox plan. The embedded reader’s exact bytes must match
selected reviewed main before any inventory action. A separate installation
token requests only Actions read for repository `platform`; the source token
still requests only contents read, and plan/apply credentials are unchanged.

It requires complete bounded pagination before reporting absence. An existing
environment must be the exact empty workflow default, with affirmative null
branch policy and unchanged object reread, or already protected with only the
exact `main` branch policy and unchanged environment/policy rereads. Null is
the only reason to skip the unavailable policy-list endpoint. HTTP 403/404,
redirects, malformed/incomplete responses, duplicate names, count changes and
concurrent object changes fail closed. No environment or policy is modified.

The non-secret inventory receipt identifies source, installed shelf, fixed
repository and validated state (`absent`, `empty-default` or
`main-only-protected`). It is emitted before planning; a separate receipt
records the plan exit code. A successful inventory does not imply a successful
plan, key placement, protection activation or release readiness.

This is a separate diagnostic precursor, not #1981’s bounded environment cut.
#1646 and #1981 remain held pending actual gateway App inventory evidence and
their own review/admission. Merging does not install the reader; installation
needs its own admitted tools-owner cut and journal. No plugin publication or
installation, key generation/placement, hold change or wider grant is included.

Files on prod-forge-gateway under `/etc/arcforge/secrets/platform/` are
`root:root 0600`. Names only:

- `plan/github.env`: `GITHUB_APP_PERMISSIONS=administration=read,issues=read`,
  `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` for read access to this
  stack's R2 bucket.
- `apply/github.env`: `GITHUB_APP_PERMISSIONS=administration=write,issues=write`,
  the same S3 names with write access. App tokens are minted per run, not stored.

The fixed environment routes use the existing App with
`platform:actions=read` for post-apply and reconciliation observations. Both GitHub
environment GET endpoints require Actions read. The generic plan token lacks
that scope. This uses the same fixed read scope as the inventory reader. It
changes no App grant or stack credential file. Mint failure stops the check;
there is no credential fallback.

State bucket: `arcforge-platform-tfstate-github`; encryption key source:
`secrets/tofu-state/github.sops.yaml`. No credential or entitlement change is
included in this adoption.

A pull request gets no gateway plan: an operator plans this stack by hand on
the gateway (`sudo -n platform-tofu plan tofu/github`). With no mandatory
approval gate, independent review must verify that real plan.

## Completed approval-policy repair

PR #858 merged as
6098a519796945bb7c091b3d74b27baad00deaba.
Deploy #857 is closed.
Source and live policy match the Platform product policy above.
Do not apply this stack again to complete that repair.
Do not retry its stale managed publication receipt.

The recorded GitHub UI completion was a one-time route, not standing authority
for future settings writes. The gateway-only route remains the normal owner.
No broad gateway apply occurred. Seven unrelated label additions in the earlier
plan remained outside that repair and were not applied.

## Bounded leak-guard prerequisite — source only

The optional
`platform-tofu apply tofu/github <main commit> --leak-guard-only` targets only
the environment and its dependent main-branch rule. The saved plan must create
both, or create only the main rule beside an already exact
protected environment. Updates, imports, replacements, unrelated changes,
unknown policy settings and other rules are refused.

Fresh adoption accepts only an absent environment (complete paginated inventory)
or the exact empty workflow-created default. An affirmative null branch policy
means GitHub has no policy list to read; the helper instead reads and validates
the exact environment again, refusing a changed object. No HTTP 403 or 404 is
interpreted as absence. Resume and verification still require the complete
paginated policy list. Preflight repeats after confirmation under the stack
lock; failed post-apply readback requires reconciliation before retry.

The provider keeps its existing administration/issues write token from
`apply/github.env`. Each preflight/readback separately mints the fixed
`platform:actions=read` subset through the installed `platform-github-token`
helper: the environment inventory needs Actions read, which a provider subset
does not inherit from the App. This read token is passed only in the preflight
subprocess environment, never in argv, credential files or the provider
environment. Mint refusal or malformed output stops that check with a sanitized
error. No App grant, credential-file or sudo policy change is needed.

This source patch does not install the command, activate protection, place the
deny key or authorize release. The actual gateway App read passed through the
separate diagnostic precursor (#1983); #1646 records that evidence. The live
cut remains held for independent review of its bounded saved plan and an
admitted execution route. Do not widen grants to obtain either.

### Certificate saved-plan route (#1646)

Arc alone has two fixed operations for the environment prerequisite:

    1646 leak-guard-environment-plan <reviewed-main-SHA>
    1646 leak-guard-environment-apply <same-SHA> <plan-id>

Install the reviewed merged tooling through the existing gateway role owner;
merge alone installs nothing. A changed sudo rule requires role-check and a
reviewed full role-run, not a tools-only installation. Use the named Deploy
and current queue/admission rules. No new App grant is introduced.

The first operation runs the bounded actual provider plan with the existing
apply credentials, but never applies. It reuses --leak-guard-only's exact
saved-plan guard and actual-App Actions-read preflight. Its receipt contains
only the two validated resource addresses, actions and non-secret protection
fields from that saved plan, plus source, shelf and a 64-hex plan_id.
Independent review must approve that actual receipt and identity, not the
broad tofu-plan-github counts or a synthetic plan.

The binary plan and manifest stay in root:root 0700 directories with 0600
files under /var/lib/platform-tofu-leak-guard/. The identity binds the plan
bytes, selected main source, installed tool/shelf, state snapshot, state floor
and one-hour expiry. Plan and apply each hold the existing GitHub state lock
and shared role lock. Apply fetches the same reviewed source and initialises
the pinned provider, but **never replans before applying**. Changed state,
floor, source/tool binding, expiry, modes, owner or plan bytes refuse the cut.
OpenTofu also enforces its saved-plan stale-state check at the effect boundary.

After independent review, admit the exact apply wire, then include that full
wire (including plan_id) in the ordinary YubiKey sitting. A sitting for the
release-ruleset apply cannot approve this operation. The selector must claim
its exact hardware-approved turn before invoking the owner. The owner repeats
the live preflight and durably marks the plan applying before recording the
state floor and invoking the saved plan. It then requires an empty targeted
post-apply plan and exact live main-only readback before marking applied.

A failed, interrupted or uncertain apply is consumed, never retried or silently
replanned. Reconcile the existing job receipt and actual-App inventory under
its Deploy before preparing any further cut. No operation resets a consumed
plan. Retained evidence is bounded to 32 plan directories; capacity exhaustion
refuses new planning rather than deleting recovery evidence. There is no
agent-accessible raw-plan export or arbitrary-file reader.

These operations own no deny key, environment secret, variable activation,
App grants, plugin publication or plugin installation. The existing
1118 tofu-apply-github release-ruleset contract is unchanged.

## Future plan, apply and readback

Merge does not activate this stack. Every deployment is a separate explicit
[manual gateway cut](../../docs/gateway-access.md#manual-deployment-cuts).
For a new approved change, use a journal under [tracking](../../docs/tracking.md).
Run the plan on prod-forge-gateway:

    sudo -n platform-tofu plan tofu/github

Continue delivery within the approved goal without repeated personal approval.
Keep independent review, required checks and gateway admission separate.
For organization activation, first satisfy the admission prerequisites above.
Apply only the new reviewed change from merged main:

    sudo -n platform-tofu apply tofu/github <main commit>

Arc's route for the release rulesets only (#1925) is
`1118 tofu-apply-github <main commit> <adds> <changes>` (YubiKey lane), after
`tofu-plan-github <main commit>` gives the counts. platform-reviewed-apply
refuses the plan if it changes any row other than
`github_repository_ruleset.release_branches` and `.release_tags`, or deletes
or replaces one of them. Any other drift in the stack stops it: plan, read the
diff and take that change through its own owner first.

No root shell, workstation apply, arbitrary flags or settings UI writes.
Inspect the full plan: stop for unrelated changes or deletion. With the flag
disabled, no organization rule is created. Once enabled, expect one organization
ruleset create (or an explicit reviewed import if one already exists), only the
two rules above, no bypass, all default branches except the four named repos.
Read back the organization rule and representative included/excluded branch
rules through the API; separately compare Platform's full ruleset before/after.
Close the journal only after readback. Do not claim activation from HCL
validation or a green job.

Known plan limit: an Administration-read token may omit Platform bypass actors,
producing an apparent change even when live settings match. Read the full diff,
not only plan counts (Deploy #81); do not widen permissions to hide the noise.

## Labels and rollback

`.github/labels.json` remains the label owner; `.github/labeler.yml` maps paths.
Existing hand-made labels are imported. Removing a label schedules its deletion;
this adoption changes no labels. Roll back through a reviewed PR and the same
plain gateway apply with a journal, not a manual settings edit or state
removal. Disabling an already-active organization resource schedules its destroy:
review and authorize that effect explicitly rather than toggling it casually.

## Focused source proof

With the pinned OpenTofu from versions.yaml (no provider credentials):

    tofu -chdir=tofu/github init -backend=false -input=false -lockfile=readonly
    tofu -chdir=tofu/github validate
    tofu -chdir=tofu/github test -filter=tests/organization.tftest.hcl

The two test plans use a mocked GitHub provider and target only the organization
resource, avoiding unrelated Platform imports. They prove the disabled default
and the enabled minimal rule contract, not GitHub entitlement, gateway token
admission, product CI correctness or live application. No apply test exists.

## Security team (#1306 step 1h)

`security-team.tf` holds the `arcforgelabs-secops` team (made by hand on 16 Nov 2026; import blocks adopt it), the only code owner of the gate
files (`.github/CODEOWNERS`). Samuel's account is its only member for now
(16 Nov 2026); restricted accounts and other people join later, and only Samuel
sends an invite. It is off (`security_team_enabled = false`) because the
repository-scoped gateway credentials cannot manage an organization resource.
The gate lines of CODEOWNERS name `@arcforgelabs/arcforgelabs-secops`. Required review for those paths waits for a member
who is not the author.

## New public repo (go-public step 8) — source ready, off

`public-repo.tf` holds the settings of the new public repo of
[platform#1306](https://github.com/arcforgelabs/platform/issues/1306) step 8:
public, issues off, squash only, code owner review by the security team on the
gate files, the `platform/ci-gate` check, GitHub-owned pinned actions only, a
read-only workflow token, and the public-only App held to this one repo.

`public_repo_enabled` defaults to **false**; a plan makes nothing. It turns
true only in the step 8 pull request, after Samuel's order for step 8, which
cannot be undone. It also needs an organisation credential route that can
make a repo; today's token is for one repo (above). Settings the provider
cannot hold, and the runner-group and App read-back, are in
`scripts/public-repo/settings-check`. Order and blockers:
[docs/plans/public-repo-step-8-and-10.md](../../docs/plans/public-repo-step-8-and-10.md).
Tests: `tofu -chdir=tofu/github test`.

## Private Platform Actions allowlist

The named allowance is
`openclaw/clawhub/.github/workflows/package-publish.yml@*`.
It permits versions of that workflow, not other workflow paths or repositories.
[GitHub documents](https://docs.github.com/en/organizations/managing-organization-settings/disabling-or-limiting-github-actions-for-your-organization#allowing-select-actions-and-reusable-workflows-to-run)
workflow-path entries and the `*` wildcard.

With this policy, the organization does not select an exact executable version.
Repository review still selects the full immutable workflow commit and matching
CLI source in `plugin-clawhub-release.yml`. Keep those two commits equal.
Other eligible repositories can select mutable refs unless their own controls
prevent that. This allowance does not update any upstream source automatically.
Existing GitHub-owned and verified-creator allowances remain unchanged; the
named entry does not prove that all other workflows are globally denied.

### Separate policy owners

`clawhub-actions.tf` imports the private repository policy, not the organization
policy. Keep its selected-actions mode, other two patterns, allowances,
SHA setting, imported resource and `prevent_destroy`.
Replace its existing exact ClawHub entry with the named allowance.
The bounded `platform-tofu --clawhub-allowlist-only` guard admits that migration
from either recorded legacy commit, addition, or a reviewed rollback only.
It refuses unrelated plan changes. General `platform-reviewed-apply` still
cannot write the Actions policy.

For private Platform, the organization list supplies effective admission when
the enterprise delegates policy. Deploy #1644 records that historical delegation;
verify current applicability before deployment. Repository state alone does
not establish organization policy. No organization Actions resource is managed
in this stack; do not introduce a second organization writer.

`platform-org-actions-pin clawhub FULL_SHA` owns the organization selected-actions
operation. It adds only the fixed named allowance. Existing exact entries stay
intact as redundant allowances, preserving every other existing pattern.
It keeps both allowances and the complete base policy, then checks readback.
A repeated run writes nothing. It accepts no caller-selected pattern.
The private-stdin custody stays unchanged. The bounded access request below
does not refresh the existing agent token or add GitHub App grants.

### Fixed attended production route

The gateway role installs the helper on its tool shelf. Only Samuel's existing
all-hardware SSH identity receives the two exact sudo forms:

`platform-org-actions-pin clawhub|reconcile <full-reviewed-main-SHA>`.

The helper verifies activated source and installed bytes, holds the role and
policy locks, and reuses the native SSH/sudo lineage check. Root, certificate,
plain-key and mixed-key sessions cannot replace that proof. The certificate
selector has no new command. There is no general mint-script entry.

Use only an attended private SSH stdin pipe. No token in chat, agent terminals,
argv, files, journals or sudo input recordings. Input is bounded and times out.
The helper disables core dumps and process inspection before it reads input.
Redirects and environment proxies are disabled. It prints counts and fixed
status only, never provider exception details. Reconcile reads both endpoints
without PUT, including after an uncertain write. The apply mode keeps its
idempotent add-only behavior.

Samuel authorized requesting narrow organization policy access on 8 December
2026. Request a one-day fine-grained credential for Arc Forge Labs with only
organization "Actions policies: write", subject to endpoint admission.
Do not grant repository content, secrets, billing, membership or workflow write
permissions, upgrade an App, or refresh the agent's existing token. The prior
caller received HTTP 403; this request is a new bounded grant, not a fallback.
Keep issuance and private stdin delivery with the attended operator; no value
is stored by this helper. Revoke the temporary credential after verification.
No new long-lived key is created.

A full reviewed role installation must first supply the mapping and sudo rule;
a tools-only run cannot adopt a changed sudo policy. Follow the installed role
owner and exact hardware approval. Do not install this alongside an active
Fergus cut. Check active jobs and take a separate installation window without
changing, delaying or taking ownership of that release. If no safe window or
private credential delivery exists, retain the deployment blocker.

### Delivery and verification

1. Review source and focused proof, then pass required PR CI before merge.
2. Separately authorize and review gateway tool installation from current main.
   Compare the intended tool bytes with the installed state before deployment.
3. Use a current Deploy record and the admitted policy route for each owner.
   Independently review the saved repository plan before its bounded apply.
4. Read both organization endpoints and both repository endpoints after writes:
   `/actions/permissions` and `/actions/permissions/selected-actions`.
   Verify the named allowance and every unrelated setting against the baseline.
5. Verify managed repository convergence and organization helper idempotence.
   Confirm the release workflow and CLI retain equal, full immutable commits.

A successful write or readback does not prove private-repository admission.
Use an authorized nonpublishing check after deployment. Release dispatch stays
with the Release lead; this change must not alter or delay active Fergus work.
Do not use the stale command or authority in Deploy #1644 for this new change.
Source review, source merge, installation, policy application and live acceptance
are separate results. No release, secret placement or protection change follows
automatically.

Rollback needs a new reviewed source change and Deploy record. Remove only the
organization wildcard, preserving the existing exact entries and all other
patterns. The repository guard permits removal of the wildcard or restoration
of either recorded legacy exact entry. Never delete the repository resource:
that can reset the policy to allow all. Read both endpoints before any retry
after an uncertain result. Never reset the source floor.

## Shared ClawHub release environment

clawhub-release.tf preserves the legacy clawhub-fergus-release resource and
adds clawhub-release. The latter uses main only and no admin bypass.
GitHub environment settings own the shared User/Team reviewer list and
self-review policy. OpenTofu ignores changes to those two settings, so a later
apply cannot restore the creation seed over operator choices. The release
validator requires a valid nonempty reviewer list and an explicit self-review
policy. The legacy environment keeps its existing settings.
The exact-version/tarball-digest approval remains mandatory.

Samuel created the shared environment through GitHub. The import block adopts
that environment without replacement. Mock tests alone disable adoption, as
in the existing security-team tests. Real plans keep adoption enabled.
Before a stack plan, the admitted owner
must inventory its branch rules. If the main rule exists, import its numeric
rule ID into github_repository_environment_deployment_policy.clawhub_main.
Use the provider's repository:environment:rule-id import format. Do not create
a duplicate rule. Retain the legacy environment and any secrets or receipts.
No token enters state. Do not apply this stack as part of manual token entry.

Follow [manual setup](../../docs/operations/clawhub-release.md). The workflow
requires live protection and secret metadata before and after approval.
Shared names do not enable other plugins. Only Fergus has an upload path.


### Separate the private CI and security results

Deploy in order. First land the publisher that writes both status names.
Confirm pending, failure and success on the same PR head from the trusted
workflow, including failure on incomplete proof. Then apply only the reviewed
private ruleset addition through the normal route. Verify both required names
and app 15368 on main. Keep the public ruleset unchanged. Prove a missing
security result blocks a green CI check and a failed lane blocks a green
security result. Keep the single-context inherited-failure exception closed.

Only then retire the old combined status in a separate reviewed change.
Finish or refresh existing heads first. GitHub retains historical statuses,
so an old failure under the CI name can still block the original commit.
Rollback restores the two-name publisher first. Never remove a requirement
to clear a failing head.

## Add the private security check

First verify that the latest Security Review on a real PR published both
`platform/ci-gate` and `platform/security-gate` for the same head and CI
attempt. Check older open heads for missing evidence. Reconcile only missing
reviews against their completed CI runs. Stop on stale or ambiguous results.

Follow [manual deployment cuts](../../docs/gateway-access.md#manual-deployment-cuts).
Record the approved main commit, target and journal. After the reviewed
tools and source are active, Samuel runs this in a hardware SSH terminal.

```sh
sudo -n /usr/local/sbin/platform-tofu apply tofu/github <full-main-sha> --security-gate-only
```

Before typing yes, compare the live main publisher and staging script with
the pinned files at the approved commit. Stop on any difference.
Confirm only one in-place update of rule 27005264. Both checks must use
GitHub Actions (15368). Keep the existing actors and branch scope. The
command refreshes and compares the changes, applies the saved plan and requires an empty targeted plan afterward.
If verification fails, inspect state and the live rule before any retry.
Record the receipt and independently check the effective rules on main.
Verify that each missing or failing result blocks landing and that a passing
pair clears the requirement before retiring the old status publisher.
Any rollback needs its own reviewed cut.
