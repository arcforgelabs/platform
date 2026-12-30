# CI runners

One repository variable, `PLATFORM_CI_RUNNER`, picks a paid or other runner for
[ci.yml](../.github/workflows/ci.yml). The lanes and their checks are the same on
every runner. `PLATFORM_CI_BOX=on` overrides this value and sends the heavy lanes
to our own box. `security-fast` then runs on GitHub.

With Blacksmith selected, an operator can give Boat priority for the
shared CI lanes after preflight by setting `PLATFORM_CI_BOAT_UNTIL` to a Unix timestamp in
seconds up to ten minutes ahead. Renew only after checking included credit.
Preflight stays on Blacksmith to check expiry before choosing a provider.
Missing, invalid or expired timestamps keep new jobs on Blacksmith.
The firewall test and native package verification keep their GitHub requirements.
Connected hybrid slots keep their existing reservations. Forks and ordinary retries stay on GitHub. See the scoped retry below. Delete
the timestamp to stop this preference. Already assigned jobs stay put.
The separate read-only security policy proof uses Blacksmith directly when
selected, as do workflow lint, the native acceleration request, Cato checks,
Console rehearsals, theme dry runs and the backlog diagnostic. These checks
do not need a Boat lease. Security Review keeps status writes and app keys
on GitHub and reads no policy artifact from CI. The policy proof must pass
both the normal gate and the independent security-fast check used for
prior-failure attribution. Claw Router staging enforces GitHub hosting itself.

The workstation is the last resort. With Blacksmith selected, a protected
operator dispatch with the exact main commit, zero hybrid slots and
`recovery_provider=local` starts preflight on the restricted runner group.
Eligible jobs then use disposable workstation guests. The two Boat lanes can
still use a fresh allowance. Remaining hosted jobs need GitHub capacity.
The watcher uses this path only on evidence of a Blacksmith spend block.
A dispatch with `recovery_provider=blacksmith` skips Boat for that run.
Neither option changes the repository selector or moves existing jobs.

In the standalone Boat modes, Boat is kept for jobs that need big images or a long setup, not to save minutes
on ordinary lanes. A Boat value moves only the sign-in lane (browser, Keycloak
and mail server) and the security monitoring lane (Wazuh manager install). Every
other lane stays on GitHub. The native package build and the Support Lab have
their own Boat workflows, which this variable does not change.

| Value | Lanes move to | Cost |
| --- | --- | --- |
| `local` | Eligible first attempts on protected main | Workstation, other jobs stay hosted |
| `off` | GitHub-hosted | Enterprise included minutes, then the Actions budget |
| `boat-small` | The two lanes above: Boat, 2 vCPU and 4 GB | USD 0.00175 a minute |
| `boat` | The two lanes above: Boat, 4 vCPU and 8 GB | USD 0.0035 a minute |
| `blacksmith` | Heavy lanes: Blacksmith. Keep off unless Samuel authorises it | Blacksmith invoice |

Boat bills CI by the second, from the plan's included money first and then the
wallet. CI costs more than an ordinary Boat sandbox, so read the money left, not
the VM hours. See [Boat CI](https://docs.boat.dev/ci). CI jobs do not count
against Boat's start limits. Never pick a size above `boat-large`.

Check the money left in both places before and during use.

```sh
gh api "organizations/arcforgelabs/settings/billing/usage?year=$(date +%Y)&month=$(date +%-m)"
boat limits --json    # subscriptionRemainingSeconds / 100000 = USD left
boat ci               # recent jobs and refusals
```

The GitHub billing page of the enterprise shows the included amount. The API
does not.

## Boat notes

Boat's image lacks `yq` and `shellcheck`, so eligible tests install the versions of
GitHub's image first. Role checks require a matching provider label for reuse. A Boat pass of sign-in or monitoring counts for unchanged inputs on
any later runner, so a sign-in pass on Ubuntu 24.04 can stand in for GitHub's
newer image.

## Change or fall back

Run from the Platform checkout with Python 3.9+ and GitHub CLI 2.48.0 or newer.
Every command uses `gh api --slurp`, including rollback. On Windows use
`py -3` in place of `python3`. Use one operator at a time. The two GitHub
variables have no shared transaction. The command checks each write and
clears any hidden paid choice before it removes a legacy box override.

```sh
python3 scripts/ci-runner.py status
python3 scripts/ci-runner.py native
python3 scripts/ci-runner.py local
# Only after Samuel approves provider charges
python3 scripts/ci-runner.py blacksmith --approved-spend
python3 scripts/ci-runner.py boat-small --approved-spend
python3 scripts/ci-runner.py boat --approved-spend
```

Status shows the configured choice for eligible jobs. An absent setting
defaults to off after checking organization values. A legacy box override
still wins. Use `native` to clear conflicts. Check status again after any
interrupted write. The command does not change budgets or cancel active runs.

### Workstation admission

Keep local off until the workflow has landed and an isolated one-job runner
is available. Platform can allow forks. Keep workflows from fork PRs disabled,
the repository private and its default branch `main` protected. The cloud box
still requires forks disabled. Its group and registration rules are unchanged.

The selector must read the organization runner group. For this lookup,
GitHub requires `admin:org` on classic
or OAuth tokens, or read access to organization self-hosted runners on a
fine-grained credential. Use the approved operator identity. Keep all
operator credentials outside guests. Restrict
the dedicated `platform-workstation-ci` group to this repository, exclude public repositories and allow only
`arcforgelabs/platform/.github/workflows/ci.yml@refs/heads/main`. GitHub applies
this restriction outside the PR's copy of the workflow. Before switching require exactly one
online, idle, ephemeral runner with only the labels `self-hosted`, `linux`,
`x64` and `platform-workstation`. Never add
`arcforge-ci` to this runner. That label accepts other jobs including sudo.

Labels cannot prove isolation. Before each registration, enforce the same
fork and group rules, use the restricted runner App outside the guest, and
create a fresh VM with no host shares, host credentials or access to private
services, metadata or production. Permit only required external dependencies
through a managed network boundary. Destroy the VM and job disk on completion,
timeout or failure. An offline image check alone does not admit a runner.

### One hybrid run

From native mode, use the workstation launcher's `hybrid` command to dispatch
one full CI run on protected main. Leave the browser's `hybrid_slots` input at
zero. It is a reservation count supplied by the launcher. A positive count
without connected runners can strand work. Only a first manual attempt by
IAMSamuelRodda with both provider switches off can use the reservation.
Push and PR routing do not change.

Each available slot takes one role check in order, up to four. The order is
plans, reset, contracts, snapshots. The rest of the run uses GitHub, including
both native builds. With no capacity, dispatch with zero slots. The launcher
requires native mode and does not select a paid provider. Keep the enterprise
Actions spending stop at zero. If included minutes run out, hosted jobs and
the registration workflow can be blocked. Queued jobs keep their target if
the workstation disconnects. A retry runs on GitHub.

The workstation accepts only first attempts on protected main, from a push
or a manual CI run by IAMSamuelRodda. PRs, releases and retries stay hosted.
Start the workstation supervisor before merging or dispatching CI. It checks
the isolated group before each registration, runs one job per disposable VM
and can serve up to eight jobs concurrently. Keep it running until the queue drains.
The controller serializes registration and checks the GitHub issuance record
for every existing peer against the current main revision. A merge during a
batch can block new admissions until older guests finish. Drain from native
after they finish. Removal targets a single idle offline slot by name and ID.
Run the empty-group check after all jobs finish.

- Local jobs cover additional checks, services, edge, identity, customer
  stacks, estate, extensions and seven recommended setup cases.
  In local mode the Octopool install fixture stays on GitHub because it uses sudo.
  The separate cloud box still supports sudo and keeps its existing routing.
- The UI build and browser cases can run locally. The worker cases use Docker.
- Local role cases are contracts, reset, plans, snapshots and the three
  OpenBao cases. Install their system dependencies in the clean image.
  Gateway, deployment, guards and tool shelf require sudo or Docker.
- Keep sign-in, monitoring, workstation tests, Bitwarden E2E, security
  checks, native packaging, the final gate and reporting on hosted runners.

An offline runner can leave work queued.
There is no automatic provider switch. Investigate the assigned provider first.
Do not cancel a whole run or replay successful checks to change providers.

### Recover a refused job

Run `python3 scripts/ci-runner.py plan --run-id RUN_ID` from reviewed source.
This reads one attempt and its check annotations. It never writes settings,
retries jobs or certifies a check. An assigned runner or executed step needs
inspection. A queue delay alone proves no spending refusal.

- For services-paused, confirm the provider and wait for service or use the
  normal failed-only GitHub retry if GitHub capacity is confirmed available.
  Leave the Blacksmith pin unset. Never loop or raise a limit.
- For GitHub payment or spending refusals, confirm the account state. Native
  builds, native verification and the workstation firewall still need GitHub.
  Leak guard and Security Review remain on trusted hosting. Once available,
  retry only missing failed jobs. For a stale published status, check the PR
  head and the latest Security Review first. If reconciliation is still
  missing, use Security Review on main with `completed_ci_run_id` set to the
  successful CI run. Do not dispatch twice or post a replacement status.
- For mixed failures, check each one. A failed gate may reflect a real test
  failure. Preserve every required check and its existing dependencies.

For a billing refusal in eligible CI jobs, Samuel can select one Blacksmith
retry only when spend is already approved and Blacksmith is available and
selected. Use the original run's workflow revision. Older revisions cannot
use this route. Only non-draft same-repository PRs and protected main pushes
in private Platform qualify. Manual runs, forks and the box are excluded.
Check the current head, failed jobs and dependents, and ensure no other
operator, pending retry or existing pin owns the run. A pin selects the runner
for eligible jobs on the whole next attempt. It cannot limit GitHub's choice
of jobs, so use **Re-run failed jobs** only.

1. Set the repository variable `PLATFORM_CI_RETRY` to the plan's exact
   `RUN_ID:NEXT_ATTEMPT` for that run. Verify it before retrying.
2. As IAMSamuelRodda, use `gh run rerun RUN_ID --failed -R arcforgelabs/platform`
   once. Keep the pin in place until the attempt finishes. Check assigned
   runner names, results, final gate and published status on the same head.
3. Remove only your own pin and verify removal. To abandon before retrying,
   remove it first. Already assigned jobs stay put. Later attempts do not
   match. If admission fails, stop and inspect the new evidence.

### One-job registration from the workstation

The [manual controller](../.github/workflows/workstation-runner.yml) runs
only on GitHub-hosted Ubuntu. The private `arcforge-workstation-ci` App
uses GitHub workload federation. Trust only this repository, the controller
file on `main`, the `workflow_dispatch` event and `IAMSamuelRodda`. The App
can manage runners across the organization. The controller registers runners only
on group 16 and checks the group restrictions before issuing a registration.
It has no stored App key. Revoke the federation policy to stop new grants.

Use the workstation launcher from a trusted checkout. Before registration,
check the repository rules above. Use a fresh random slot and a fresh
3072-bit RSA key pair in memory for each job. The launcher sends only the
public key. The controller returns an encrypted one-job registration in a
one-day artifact. The App token stays on GitHub. Never print the registration
or pass an operator credential to the guest.

Use `python3 scripts/ci-runner.py local --slot SLOT` with the running slot ID
to check readiness through the App when the CLI cannot read runner groups.
The selector requires a successful, current manual check on main for that
slot. A skipped job fails this check. Use `native` after assignment. Shut
down and discard the VM before using the controller's `remove` operation
for an abandoned offline slot. Never remove a busy runner.

## PR fallback during a Blacksmith block

While PLATFORM_CI_PR_LOCAL is on, Workflow Sanity and the Native Boat
request job use GitHub's slim runner on PRs and pushes. Both require GitHub
capacity. Existing attempts retain their target.

The workstation watcher sets PLATFORM_CI_PR_LOCAL to on for new first attempts
when the Blacksmith Actions hard stop is exhausted. Only ready, same-repository
PRs targeting main in private Platform qualify. The existing protected-main
group is unchanged. Restrict the separate platform-workstation-pr group to
this private repository and exactly
`arcforgelabs/platform/.github/workflows/ci-pr-local.yml@6f40e664decdffa1005522b10893aa67a9a9a774`.
Serve one job at a time in a fresh isolated guest with the platform-pr label.
Do not share a guest, controller credentials or writable storage with main.

The guest checks the merge parents and runs the CI runner, scope, order and
test-line suites. Hosted preflight accepts a successful local result only for
the same merge SHA. Missing proof after success or a failed job blocks the gate.
A skipped worker keeps the tests in preflight. The rest of a local-assisted
run uses GitHub, including scope calculation, the selected matrix, reporting
and the gate. GitHub billing can still block those jobs and security checks.
Workflow lint has independent routing. Existing runs do not move between hosts.

If the workstation is unavailable, turn PLATFORM_CI_PR_LOCAL off. Check any
queued PR work before stopping the watcher. Re-run all jobs on GitHub for a
stranded PR only after confirming capacity and the exact head. Retries do
not request a PR guest. Check the job's group and runner name, then confirm
the group is empty and the guest and disk have been removed.

## Recover a blocked main run

The workstation can dispatch CI with `fallback_sha` set to the exact protected
main commit and zero hybrid slots. Only IAMSamuelRodda's first manual attempt
qualifies. With both switches off, the isolated runner starts the read-only
preflight. The existing local job list and its matrix filters still apply.
The dispatch leaves the provider settings alone. Reruns stay hosted.

Use this only after a GitHub billing stop or for an operator test. When
Blacksmith has been separately approved and selected, the same dispatch uses
Blacksmith for preflight, eligible jobs, markers, reporting and the gate.
First attempts on same-repository PRs and pushes use that selection too.
Native packaging and the firewall test still require GitHub. A quota error never
authorizes a purchase. Hosted-only checks and the required gate can remain
blocked while GitHub has no allowance. A partial run cannot certify a change.

When Blacksmith is already selected, the workstation can reserve up to four
one-job VMs for a single recovery dispatch. The launcher sets both the exact
main SHA and the connected count. The first VM runs read-only preflight.
Each additional VM takes one role test in order (plans, reset, contracts).
Blacksmith takes remaining eligible work, including preflight at zero capacity.
This decision happens before scheduling. Jobs already assigned keep their
target. Never set a nonzero count without connected guests. A failed test
does not trigger a paid retry. Other runs keep the repository selection.

### Separate security runner trial

The protected workstation controller can create one empty group through
`create-security-group`. Use a fresh slot identifier for the run and leave
the public key empty. Check the recorded group ID and read back its access
before any registration. If creation is uncertain, inspect inventory and
stop. Never retry the write blindly or repurpose groups 16 or 17.

Only the private Platform repository and `ci-security-canary.yml` on main
qualify. The probe has no checkout, secrets or write permissions. The
controller cannot issue a security registration. The guest has loopback
only. A host-side relay connects to that VM over Hyper-V sockets and
permits only approved external destinations. Before admitting a real
job, independently verify one-job disposal, restricted egress, denied host
access and rejection of other workflows. Review any new admission path or
change to the workflow list separately. Security Review and Leak guard stay
on their current hosts throughout this trial.

### Attended disposable PR route

Only the owner may arm this route. Leave PLATFORM_CI_DISPOSABLE_BRANCH
and PLATFORM_CI_DISPOSABLE_SHA absent for normal runs. For a first attempt
on a reviewed same-repository branch to main, set the branch and then the
full PR head before opening. A PR may not authorize its own runner.
Check the PR number, current head, base, synthetic merge and job against
the queue immediately before registration. Restrict group 19 to private
Platform and the exact reviewed build workflows. Reject changes to their
source relative to protected main. Use a fresh isolated guest per job,
with no operator keys, production access or persistence. Require the same
two native builds, comparison and test selection. Turn off lane reuse and
Boat acceleration for that run. Keep hosted defaults for other runs.

The trusted group 18 is separate. Only after the security trial, operator
approval and independent admission review may it serve Labeler, Leak guard
and Security Review from reviewed protected main. Verify the trusted
revision, pinned upstream, single matching PR and originating CI attempt.
Use dedicated one-job guests, no shared package cache and only required
external network destinations. Never run PR code on this pool. No secret
from those workflows belongs in a build guest or controller log.

Verify actual assignments for each job including related workflows and
the published decisions for the exact head. Never substitute a local
result for a missing status. Stop on source drift, incomplete inventory,
a competing queue or an unexpected charge. After draining, remove the SHA
and branch, verify empty groups and remove temporary workflow grants.

#### Match the build workflow revision

For group 19, allow only the four disposable reusable workflows in the
caller at their full pinned commit. Fetch the ci/pinned-disposable-v1
branch and run `python3 -I scripts/verify-disposable-ci.py` from reviewed
main before issuing a guest. Stop on differences. Refresh the reusable
jobs from main, review the changes and update the pin before using them.
Check the referenced workflow path and SHA in the run as well as the
caller on the synthetic merge. Install the group restrictions before
opening or updating the PR. A queued job may keep waiting after a grant.

The reusable CI gate checks the selected lanes. A separate verdict
requires the graph and the lane check to succeed. Check both, then check
the independent Security Review publication on the PR head. The inactive
hosted gate cannot supply that decision.

#### Collect evidence for one PR

Record the opening time, spending counters, protected main commit and
reviewed branch head. After GitHub creates the merge commit, check both
parents and compare its tree with the reviewed change. Keep the CI run
ID and attempt alongside the PR number. If the head or base moves, stop
issuing guests and review the new pair before trying again.

Collect every job for that head, including Labeler, Leak guard, Native
Boat and Workflow Sanity. Find the Security Review publisher separately.
Its run can point at main. Match its review matrix to the PR number, full
head, CI run ID and attempt. For each job that ran, record the job URL,
runner group, one-use runner ID and conclusion. Check that each ID occurs
once and that the guest and disk are gone. A skipped job shows no coverage
for its lane. A queued job with no runner does not prove local execution.

Check both published gates on the same head and inspect required checks
before calling the PR green. Compare the counters again after reporting
catches up. Account for concurrent work separately. An unchanged monthly
total alone cannot establish which runners served a PR.
