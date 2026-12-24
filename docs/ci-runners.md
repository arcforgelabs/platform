# CI runners

One repository variable, `PLATFORM_CI_RUNNER`, picks where the heavy lanes of
[ci.yml](../.github/workflows/ci.yml) run. The lanes and their checks are the
same on every runner. `preflight`, `platform/ci-gate` and the report jobs stay
on GitHub. `PLATFORM_CI_BOX=on` overrides this value and sends the heavy lanes to
our own box. `security-fast` then runs on GitHub.

| Value | Heavy lanes run on | Cost |
| --- | --- | --- |
| `off` | GitHub-hosted | Enterprise included minutes, then the Actions budget |
| `boat-small` | Boat, 2 vCPU and 4 GB | USD 0.00175 a minute |
| `boat` | Boat, 4 vCPU and 8 GB | USD 0.0035 a minute |
| `blacksmith` | Blacksmith. Keep off unless Samuel authorises it | Blacksmith invoice |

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

## What Boat does not run

The `snapshots` and `guards` role parts, the workstation and Bitwarden lanes, the
native and c0test builds, `preflight`, the report jobs and the gate stay on GitHub. Boat's image lacks `yq` and `shellcheck`, so the affected lanes
install the versions of GitHub's image first. On 24 December 2026 one run of
every lane on `boat-small` cost about USD 0.27.

A Boat pass of the UI, extensions, sign-in, customer setup or monitoring lane
counts for unchanged inputs on any later runner, so a pass on Ubuntu 24.04 can
stand in for GitHub's newer image. A role part counts only on the same runner.

## Change or fall back

```sh
gh variable set PLATFORM_CI_RUNNER -R arcforgelabs/platform --body boat-small
gh variable set PLATFORM_CI_RUNNER -R arcforgelabs/platform --body off
```

A new value applies to new runs on branches that hold this workflow. A re-run
(attempt 2 or later) and a fork pull request always use GitHub. If a job stays
queued because Boat refused it, set the variable to `off`, cancel the run and
choose **Re-run all jobs**. Re-running only the failed jobs keeps the old choice.
