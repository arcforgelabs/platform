# On-demand Console test on Boat

`platform-console-demo` runs the existing Console browser test with demo data.
It does not replace `platform/ci-gate` or change its runners.

## Local preflight

Use Crabbox v0.84.0 for this pilot. From the root of the reviewed checkout,
resolve the profile and inspect its sync plan:

```sh
export CRABBOX_CONFIG="$PWD/scripts/crabbox/boat-console.yaml"
crabbox config show --json
crabbox sync-plan --json
```

Check that `asciiBox` reports `noEnv: true`, `noSnapshots: true` and
`visibility: private`. Do not run if one of these settings is absent.

The profile syncs Console files, not the full repository or Git history. Review
all source changes and untracked Console files before transfer. Use a clean,
reviewed checkout for the first run. Do not send customer data, local state,
credentials or untrusted code to Boat.

## Live pilot

Use the `arcforgelabs` Boat organisation, not a personal account.
Start with one seat on the US$20/month plan. Keep wallet auto top-up off and set
[extra starts to fail](https://docs.boat.dev/billing#from-the-cli).
Do not connect GitHub or turn on the AI credentials proxy for this pilot.

Install the reviewed role on `prod-forge-gateway` using the
[manual deployment route](../../docs/gateway-access.md#manual-deployment-cuts).
Use the operator `place-key boat-console/api-key` command with the organisation
key on stdin. Read it from the operator's vault using the local vault client.
Use an organisation-scoped key with `account.read`, `sandbox.create`,
`sandbox.read`, SSH access and `sandbox.delete-own`. Do not grant account writes.
Do not put the key in a shell argument, file on the workstation, or chat.
The slot is root-only. The gateway resolves the `arcforgelabs` organisation ID
before allocation. It never bills a personal account. The native CLI's copy
and SSH key stay in a temporary root-only directory under `/run`.

Use a [Deploy record](../../docs/tracking.md#deploys) for one box from a full
reviewed main commit:

```text
sudo -n platform-testbox boat-plan <full main commit>
sudo -n platform-testbox boat-run <deploy issue number> <full main commit>
```

The plan does not use the key or call Boat. The run provisions one private
sandbox with a 30-minute TTL, no account environment, and no snapshots.
It runs the Console test once after setup, then times a repeat on success.
It attempts release even when a test or warmup fails. A different Deploy record
cannot start a second attempt, even after release. Record the lease ID,
result, timings, cost and release status on the Deploy record.

If release is unconfirmed, use `boat-stop` with the **same** issue and commit.
Keep the original key until release is verified. If no native sandbox ID was
recorded and stop cannot verify release, keep the claim and Deploy record open.
Check the organisation's sandbox inventory and ask Boat support to reconcile
the fixed lease and creation request. Do not adopt a sandbox by name or allocate
a replacement. Release verification does not prove completion of storage purge.
