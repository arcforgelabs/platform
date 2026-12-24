# CI runners

One repository variable, `PLATFORM_CI_RUNNER`, picks a paid or other runner for
[ci.yml](../.github/workflows/ci.yml). The lanes and their checks are the same on
every runner. `PLATFORM_CI_BOX=on` overrides this value and sends the heavy lanes
to our own box. `security-fast` then runs on GitHub.

Boat is kept for jobs that need big images or a long setup, not to save minutes
on ordinary lanes. A Boat value moves only the sign-in lane (browser, Keycloak
and mail server) and the security monitoring lane (Wazuh manager install). Every
other lane stays on GitHub. The native package build and the Support Lab have
their own Boat workflows, which this variable does not change.

| Value | Lanes move to | Cost |
| --- | --- | --- |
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

Boat's image lacks `yq` and `shellcheck`, so the two lanes install the versions of
GitHub's image first. A Boat pass of either lane counts for unchanged inputs on
any later runner, so a sign-in pass on Ubuntu 24.04 can stand in for GitHub's
newer image.

## Change or fall back

```sh
gh variable set PLATFORM_CI_RUNNER -R arcforgelabs/platform --body boat-small
gh variable set PLATFORM_CI_RUNNER -R arcforgelabs/platform --body off
```

A new value applies to new runs on branches that hold this workflow. A re-run
(attempt 2 or later) and a fork pull request always use GitHub. If a job stays
queued because Boat refused it, set the variable to `off`, cancel the run and
choose **Re-run all jobs**. Re-running only the failed jobs keeps the old choice.
