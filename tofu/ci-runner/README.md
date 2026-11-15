# ci-runner

`ci-runner-1` is Platform's own GitHub Actions runner box (platform#1316). It
is one Vultr High Performance server with 8 vCPU and 16 GB, for about US$96 a
month. Samuel approved it on 15 November 2026 in the thread "Cut GitHub
Actions costs": "lets get the own private box now, and keep the public repo
work moving forward". He also chose a new container for each job.

```text
GitHub (job queued, label arcforge-ci)
   ^  outbound HTTPS only
   |
ci-runner-1   no inbound port, no SSH, not on the tailnet
   ci-slot@1..4 (root, systemd)
     1. App key (root only) -> one-job runner config, group platform-ci
     2. docker create --runtime sysbox-runc  (a NEW container)
     3. the job runs: root and Docker inside its own container
     4. docker rm -f  (its files and Docker data go too), then again
```

## Why a new container for each job

About 40% of CI minutes run as root or start Docker. These are the Ansible
roles, Wazuh, sign-in and workstation lanes. GitHub's own runners are new
machines, so this is safe there. On a shared box, one bad package in one pull
request could change the box and make later results wrong. With Sysbox, a job
is root and runs Docker in its own container, with no privileged container.
The container is deleted after the job, so nothing is left for the next job.

`checks-workstation` stays on GitHub's runners because it formats a loop
device. The short `preflight`, `security-fast` and `ci-gate` jobs stay there
too.

## What keeps outside code off the box

| Wall | Where |
|---|---|
| No runner starts while the repository allows forks (`allow_forking` must be `false`) | `ci-slot`, before every job. This is the fork wall: a fork pull request runs its own `ci.yml`, so a `ci.yml` step cannot keep fork code off the box |
| Workflows from fork pull requests stay off (org setting "Run workflows from fork pull requests") | GitHub organization settings; a second wall behind `ci-slot` |
| This repository's own runs use the box only on attempt 1 and only when the repository variable `PLATFORM_CI_BOX` is `on`; a re-run goes to GitHub's runners | `ci.yml` preflight step "Pick the runner of the heavy lanes" (routing for this repository's own runs, not a wall) |
| The runner group `platform-ci` serves `arcforgelabs/platform` only, and never a public repository | `ci-slot` makes the group so and refuses to start a runner if it is wider |
| No runner starts if the repository is not private | `ci-slot` (see Public repository) |
| One config per job, spent when the job ends | GitHub just-in-time runners |
| The App key never enters a job container; a container cannot reach the metadata service or a private network | first-boot `nftables.conf` and `ci-slot` |

## Public repository (issue 1306)

When the repository is public, fork pull requests run on GitHub's free runners.
Public repositories get free standard runners, so the plan is to turn the box
off then. Set `PLATFORM_CI_BOX` to off and destroy this stack with a Deploy
record. Until then, `ci-slot` stops if the repository is not private. Opening
the box to a public repository needs a pull request that changes that check.

## Keys

| Key | Where | Register row |
|---|---|---|
| State passphrase and R2 state keys | `secrets/tofu-state/ci-runner.sops.yaml`, `plan/` and `apply/ci-runner.env` | `ci-runner-stack` |
| Vultr `svc-ci-runner-read` (plan) and `svc-ci-runner` (apply) | `plan/` and `apply/ci-runner.env` as `VULTR_API_KEY` | `vultr-service-keys` |
| GitHub App `arcforge-ci-runners` id and private key | `apply/ci-runner.env` (`TF_VAR_ci_runner_app_id`, `TF_VAR_ci_runner_app_key`), the encrypted state and user data, and root-only `/etc/ci-runner/secret/app.pem` | `ci-runner-app-key` |

The App has one permission: organization **Self-hosted runners**, read and
write. It has no repository, contents or secrets permission. It is installed
on `platform` only. A plan runs without the App id and key, by design; the
stack's precondition refuses one without the other.

The App key is in the instance user data. Vultr shows user data to API keys of
this account, and every such key works only from the gateway's addresses. On
the box, only root may read the metadata service.

## Set up and apply (gateway)

All of these run from a merged main commit, with a Deploy record
(`docs/tracking.md`).

1. Role run: `sudo -n platform-role-self <main SHA>` installs the new job lists.
2. Bucket: `sudo -n platform-order-setup state-buckets <main SHA>`. This is a
   YubiKey approval for the one-hour R2 token and one for its revoke.
3. State key: `sudo -n platform-stack-setup state-key ci-runner <main SHA>`.
   Its ciphertext goes into a pull request as
   `secrets/tofu-state/ci-runner.sops.yaml`. After the merge, do a role run.
4. State keys: `sudo -n platform-stack-setup keys ci-runner <main SHA>`. One
   approval covers the plan and apply files.
5. Vultr users: follow the `tofu/vultr-identities` README, Change or rotate
   (steps 2 to 6). Samuel turns the owner key on and off, and sets API access
   for `svc-ci-runner-read` and `svc-ci-runner`. Then run
   `sudo -n vultr-place-keys --commit <main commit> --only ci-runner-read` and
   `sudo -n vultr-place-keys --commit <main commit> --only ci-runner`.
6. GitHub App, with Arc in the browser (/desktop): create `arcforge-ci-runners`
   with the one permission, no webhook, and install it on `platform`. Make a
   private key. Place it with
   `base64 -w0 <key.pem> | sudo -n place-key apply/ci-runner.env TF_VAR_ci_runner_app_key`,
   then `echo <id> | sudo -n place-key apply/ci-runner.env TF_VAR_ci_runner_app_id`.
   Delete the downloaded file.
7. `sudo -n platform-tofu plan tofu/ci-runner`: the plan must create 1
   firewall group, 1 instance and 1 `terraform_data`, and destroy nothing.
   Then `sudo -n platform-tofu apply tofu/ci-runner <main commit>`.
8. Prove it: four runners show in the organization's `platform-ci` group. Set
   `PLATFORM_CI_BOX=on`, then run one pull request. Each heavy lane must pass
   on the box, and a re-run must go to GitHub.

## Change, rebuild, remove

- **Change anything** (runner version, Sysbox, slots, plan): open a pull
  request, change `local.build` in `main.tf`, and apply. The box is replaced;
  it holds nothing to keep.
- **The box is down**: cancel the run and re-run it. Attempt 2 runs on
  GitHub's runners. Set `PLATFORM_CI_BOX` to off while it is down.
- **The job image** is built at first boot and again every Sunday
  (`ci-image.timer`), so Ubuntu's security fixes come in. Host security
  updates are unattended.
- **Remove**: set `PLATFORM_CI_BOX` to off, then run
  `sudo -n platform-tofu destroy-target tofu/ci-runner vultr_instance.ci <main commit>`
  with a Deploy record. Delete the App in the GitHub console.

## Tests

```bash
cd tofu/ci-runner
tofu init -backend=false -input=false -lockfile=readonly
tofu test
python3 -I tests/test-ci-slot.py
```

The plan tests prove these points: the box has its own firewall group, first
boot drops all inbound traffic, SSH is masked, jobs use Sysbox, the group is
never public, and an App id given without a key is refused. CI runs them in
the `checks-estate-tofu-test` step "Test the CI runner box stack".

The job image was built once from `files/Dockerfile` on 15 November 2026
(2.6 GB). That build used the same pinned base and a runner checked by its
SHA-256.
