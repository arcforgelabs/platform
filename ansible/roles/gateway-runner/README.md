# gateway-runner

The GitHub Actions runner for `arcforgelabs/platform` on prod-forge-gateway
(GitOps 2, platform#17). It runs the plan for each pull request, and the
apply on each merge to main for the stacks listed for it (GitOps 3,
platform#18). A later step adds the drift jobs.

## What it installs

| Item | Where | Owner |
|---|---|---|
| Account `platform-runner`, uid 1990, no login, no other groups | home `/var/lib/platform-runner` (`root:root 0755`); it writes only in `runner/`, made fresh for each job, where `HOME` points | root (home), itself (`runner/`) |
| Every tool in `versions.yaml` `tools`, each checked against its SHA-256 before use | `/opt/platform-tools/<tool>-<version>/`, linked from `/opt/platform-tools/bin/` | root, `0755`, closed to others |
| The Actions runner from `versions.yaml` `runner` | `/opt/platform-runner/actions-runner-<version>/` | root |
| `platform-runner.service` | `/etc/systemd/system/` | root |
| `platform-runner-prepare`, `platform-github-token`, `platform-plan-gate`, `platform-plan-source`, `platform-tofu-sandbox` | `/usr/local/libexec/platform-runner/` | root |
| `platform-tofu` | `/usr/local/sbin/` | root |
| Sudo rule: `platform-runner` may run `platform-tofu plan tofu/*` and `platform-tofu apply-merged tofu/*`, and nothing else | `/etc/sudoers.d/platform-runner` | root |
| One encrypted state passphrase per stack, from `secrets/tofu-state/<stack>.sops.yaml` | `/etc/arcforge/platform/tofu-state/` (`0700`) | root |
| The stacks the runner may plan, and from what (`platform_plan_stacks`) | `/etc/arcforge/platform/plan-stacks` | root |
| The stacks the runner applies on merge (`platform_apply_stacks`) | `/etc/arcforge/platform/apply-stacks` | root |
| The addresses no job or plan may reach (`platform_ip_deny` plus every address of the host, from facts) | `/etc/arcforge/platform/ip-deny` | root |
| Lock directory for every gateway job, `root:root 0700` | `/run/platform-tofu`, from `/etc/tmpfiles.d/platform-tofu.conf` | root |
| Each stack's last applied commit (`<stack>.applied`), `root:root 0700` | `/var/lib/platform-tofu` | root |
| No SSH login as root (`PermitRootLogin no`), and no `/root/.ssh/authorized_keys`: the first boot's `gateway-next-deploy` key is removed. The role runs on the host with `sudo platform-role-self` | `/etc/ssh/sshd_config.d/05-no-root-login.conf` | root |

uid 1990 is fixed because uid 999 is taken twice on this host (audit T18 in
infrastructure `servers/prod-forge-gateway/docs/host-audit-2026-10-14.md`).
The role stops if another account holds 1990.

## Disposable connector prerequisite (#848)

The role installs the exact cloudflared 2026.8.2 amd64 Debian package from
Cloudflare's retained package pool. `versions.yaml` `packages.cloudflared` owns
the version and SHA-256, verified against the upstream GitHub release asset.
The signed `any` apt index advertises only latest, not this exact version.
This install adds no apt repository, changes no signing key and trusts no
unsigned apt index: the exact package is checksum-verified before apt runs.
It is held against unattended upgrades. No other package is upgraded.

The package supplies `/usr/bin/cloudflared`; its maintainer script creates a
CLI symlink and package marker only. `policy_rc_d: 101` prevents service starts.
The role adds no service, token, tunnel configuration or customer role and
does not run a connector. Check mode verifies the download endpoint but skips
the package install and hold, because get_url does not cache a package then.

After merge and independent review, use the existing admitted
`platform-role-self <main-commit>` route, exclusive gateway-role lock and Deploy
record. Parent-owned continuity and capacity admission still apply. Verify
`dpkg-query -W cloudflared`, `/usr/bin/cloudflared --version`, root ownership
and absence of an activated cloudflared service before the separate bounded
tunnel-proof runbook. Installation alone proves no live tunnel. A newer
installed version is a reconciliation blocker: the role does not force a
downgrade. Future package changes require a separately reviewed version pin.

The hosted `role-test` check exercises the unchanged package tasks in its
existing digest-pinned throwaway Ubuntu Docker tier with Ansible 2.17.7 and a
read-only source mount, no host network/credentials/sockets. It checks actual
fresh installation, exact version/root ownership/hold, repeat idempotency,
nonactivation, absent/preexisting policy-rc.d restoration and newer-version
refusal without package changes. The newer control changes only Debian version
metadata on the exact vendor payload/scripts, not a later vendor binary.
Dependency/vendor downloads use ordinary CI networking. This real apt/dpkg
proof may exceed 30 seconds; no cheaper static check exercises maintainer
scripts and package policy. The test prints wall time; CI execution remains a
required gate, separate from actual gateway installation and live acceptance.

## How a job runs

1. `platform-runner-prepare` runs as root before each start. It reads the
   GitHub App key, gets a token for this repo only, and registers a
   just-in-time runner with the labels `self-hosted`, `Linux`, `X64`,
   `platform-gateway`. GitHub makes it ephemeral: it takes one job and exits.
2. The runner runs from a fresh copy of root-owned hard links in
   `runner/`. A job can add files but cannot change the runner's own files.
   After the job, systemd kills every process the job left, the copy is
   deleted, and the next start registers a new runner. The home above
   `runner/` is root's, and prepare refuses to run if it is not; it removes
   the old copy and makes the new one without following any symlink.
3. The runner user holds no credential. A plan step pipes the job's GitHub
   OIDC token into `sudo platform-tofu plan tofu/<stack>`, and
   `platform-plan-gate` decides first (below). Then `platform-tofu` reads the stack's
   read-only keys and decrypts the state passphrase as root, then starts
   OpenTofu in a throwaway systemd unit as a dynamic user. Root never reads
   the checkout: the runner user packs it with `tar`, and the unit unpacks it
   from stdin, so no path is checked and then bound. The unit cannot see
   `/etc/arcforge` and gets the two values as systemd credentials, which
   exist only while it runs. A plan gets only its own stack's passphrase and
   keys.
4. Before it runs anything as root, `platform-tofu` checks that each
   directory on its `PATH`, each tool it calls and every directory above
   them is root-owned and closed to others, and runs `sops` from `/`.
5. Neither the runner unit nor a plan unit can connect to loopback (except
   the DNS stub `127.0.0.53`), link-local, private, Docker, WireGuard or
   tailnet addresses, or any address of the gateway, IPv4 or IPv6. Internet
   egress stays open: GitHub, the registry and provider APIs have no fixed
   address list. Both units may open IPv4, IPv6 and Unix sockets only. The
   runner unit needs Unix sockets because `sudo platform-tofu` inside it must
   reach systemd; the Tailscale, Docker, containerd and per-user sockets are
   hidden from it.
   A plan unit runs pull-request code, so it gets no host socket at all: its
   `/run` (and so `/var/run`) is an empty read-only tmpfs. Only its two
   credentials and `/run/systemd/resolve/stub-resolv.conf` (where
   `/etc/resolv.conf` points, for DNS through `127.0.0.53`) are bound in;
   systemd also adds its own `/run/systemd/incoming`, which the unit cannot open. It needs Unix
   sockets only because OpenTofu talks to each provider over one in the
   unit's private `/tmp`. The checkout, `HOME` and the providers are in that
   private `/tmp`, which systemd deletes when the unit ends; the host's `/run`
   is mounted `noexec`, and a provider is a program.
   **Remaining risk:** abstract Unix sockets are not files, so an empty `/run`
   does not hide them; they belong to the network namespace, which a plan
   unit shares with the host because it needs the internet. On 2026-10-15
   one host process listened on one: `systemd` (`@ISCSIADM_ABSTRACT_NAMESPACE`,
   the iSCSI admin socket). Check again with `ss -xlp | grep '@'` when
   services change. `tests/plan-unit-live.sh` proves the rest on the host.
6. `apply` and `tofu` lock each stack in `/run/platform-tofu/` (`root:root
   0700`, from tmpfiles.d) and refuse to run if that directory is anything
   else.
7. `platform-role-self` holds `/run/platform-tofu/gateway-role.lock` alone,
   because a role run replaces the tools every job uses. `platform-tofu`,
   `platform-openbao`, `platform-wazuh`, `platform-workstation`,
   `platform-customer-gateway`, `platform-staff-keycloak` and
   `platform-testbox` hold it shared, plus a lock for their own target
   (stack, `openbao`, `wazuh`, `workstation-<device>`, `customer-<client id>`,
   `staff-keycloak`, `testbox`). Jobs on different targets run side by side; no
   job overlaps a role run. A taken lock refuses at once, so no job waits
   (platform#527).

The runner is registered on the repo, so no other repo can send it a job.
`platform-gateway` is its own label; the field runner on this host uses
`arcforge-gateway`.

## Apply on merge

On each push to `main`, the `apply` job in `.github/workflows/plan.yml` runs
after the plan. For each stack in `APPLY_STACKS` it pipes its OIDC token into
`sudo platform-tofu apply-merged tofu/<stack>`. `platform-plan-gate --apply`
checks the token as for a plan (signature, repo, main's `plan.yml`, the job
running now on this runner, here the `apply` job), and also:

| Check | Stops |
|---|---|
| The event is a push to `refs/heads/main` | A pull request, a schedule or a manual run applying anything |
| The token's commit is `main`'s head now (GitHub API) | A re-run of an old run applying older code over a newer merge. The newer merge's own run applies instead. |
| The stack is in `apply-stacks` (`platform_apply_stacks`) | Any stack not listed for apply on merge, for example `bootstrap` |

Then `platform-tofu` takes the stack's host lock, decrypts its passphrase,
reads its write keys (`apply/<stack>.env`) and starts the same throwaway
unit as a plan. In the unit, OpenTofu plans with the write keys, applies that
saved plan only when it changes something, and plans again. The second plan
must show no changes, or the job fails. That is the gate of platform#18,
checked on every apply.

Before it takes the lock, `platform-tofu` refuses to start while any
`platform-apply-*` unit is still running, for any stack. A killed
`platform-tofu` (a cancelled job, a runner crash) does not take its unit down
with it, and its host lock goes with it, so without this check the next apply
could write beside the old one. Root's `apply` and `tofu` make the same check.

After a whole apply, `platform-tofu` writes the commit to
`/var/lib/platform-tofu/<stack>.applied`, and prints the previous one before
it starts. The `record` job uses it to list every pull request merged since
the stack's last apply, not only the newest: one apply can carry several
merges.

The code it applies is the job's checkout of `main`'s head. That rests on
the same runner properties as a `main` plan (below): nothing a pull request
ran is alive when the apply job starts.

The `record` job then opens a **Deploy record** issue for each run whose
apply changed something, failed or was cancelled, on a GitHub-hosted runner, so the gateway
job never holds a token that can write issues. A passed apply already showed
an empty plan after it, so its record is closed at once. A failed or
cancelled apply's record stays open; a cancelled one says it may be half
applied.

A stack that is not in `platform_apply_stacks` is applied from a root shell
only (`platform-tofu apply`), with a deploy record by hand.

The workflow never cancels a run on `main`, and the `apply` job has its own
concurrency group, so two applies never overlap and none stops half way.

## Which job may plan which stack

A plan step runs as root through sudo, and a branch can change any file in
the repo, the workflows included. So `platform-tofu` trusts nothing the job
says about itself: sudo resets its environment, and root never reads its
checkout. Before it decrypts anything, `platform-plan-gate` checks the job's
GitHub OIDC token (platform#56):

| Check | Stops |
|---|---|
| Signed by GitHub's Actions key (from `token.actions.githubusercontent.com`, RS256), issuer GitHub, audience `arcforge-platform-tofu`, at most 15 minutes old | A made-up token, or one a job got for another service |
| `repository` is this repo, `runner_environment` is `self-hosted`, the workflow is `.github/workflows/plan.yml` itself (no reusable workflow) | Another repo, a hosted job, another workflow file |
| `.github/workflows/plan.yml` at the token's commit is the same git blob as on `main` (GitHub API) | **A branch that edits the workflow.** Its commit holds a different file, so it gets no plan. |
| The token's check run is the `plan` job, in progress, on the runner id that prepare registered (`/run/platform-runner/runner-id`) | A token copied out of another job |
| The stack's class in `plan-stacks` allows the event | A pull request planning a stack whose state holds a secret |

A job cannot change any claim in the token: GitHub writes them from where
the job really runs. Setting `GITHUB_WORKFLOW_REF` or any other variable does
nothing, because the gate never reads the environment. `platform-tofu` itself
is the copy this role installs from merged `main`; a branch's copy of it is
never run as root.

`plan-stacks` comes from `platform_plan_stacks` in `defaults/main.yml`.
**This class is the real boundary.** The checks above make sure the plan
runs main's workflow, but a pull request's plan still runs that pull
request's OpenTofu code, with internet access, holding the stack's
passphrase, its state and its plan keys:

- `pull_request`: a pull request may plan it. Treat its passphrase, state and
  plan keys as public. Only for a stack whose state and plan keys hold
  nothing that harms us if it leaks. Today: `bootstrap` (its plan keys read
  its own state bucket only, and it plans without a Cloudflare key),
  `github`, and `tailscale` (read-only OAuth scopes; its state is the policy
  file and settings, which are in git).
- `main`: planned only by a run on `refs/heads/main`, so only reviewed code
  gets its passphrase and keys. Every stack whose state or plan keys hold a
  secret is `main`, for example `prod-arc-node` (#94: a tailnet join key)
  and `xforge-b2` (the restic data key's secret).
  `plan.yml` plans these stacks on each push to main (`PLAN_STACKS_MAIN`),
  never for a pull request (`PLAN_STACKS`).
- `{class: pull_request_data, data: <dir>}`: `main` for its code, but a pull
  request can still see a plan of its data. Today: `customers` (#117), whose
  state holds each customer's tailnet join key, tunnel token and R2 key. On
  main it plans the checkout. For a pull request, the gate prints
  `main-code <main commit> <pull request commit> <dir>`, and
  `platform-plan-source` builds the source as root from GitHub, never from
  the checkout:

  | The pull request changes | The plan |
  |---|---|
  | Only added or changed `<dir>/<name>.yaml` files | Main's tarball at the commit the gate checked, with those files put in. Each is read by the blob sha from the compare API, must be mode `100644` with that sha in the pull request's tree, hash to that sha, be at most 64 KiB and parse as one YAML mapping. |
  | No `<dir>/<name>.yaml` file | Nothing to plan; the step passes |
  | `<dir>/<name>.yaml` files and any other file | Refused: put the code change in its own pull request |
  | A renamed or removed data file, a symlink, another mode, or a name with `..` | Refused; a rename or a removal plans on main after its merge |

  `platform-plan-source` also checks each data file against its directory's
  schema (`SCHEMAS`): only the known keys, each value against a strict
  pattern, and no YAML anchors or aliases. A new data directory needs a
  schema there first. The data still meets the stack's passphrase and plan
  keys, so main's code for such a stack must use it only as plain values in
  resource arguments: never as a path (`file()`, `templatefile()`,
  `fileset()`), a URL, a provider setting, a module source, an `http` or
  `external` data source, a provisioner or `local-exec` command. Outputs may
  carry only values the schema limits to names, such as `name`.
  A reviewer of a change to that code checks this.

  For every other allowed plan the gate prints `checkout`. `platform-tofu`
  accepts only `checkout` or `main-code ...`, so any other line plans
  nothing. One pull request job can plan a `pull_request` stack with the
  pull request's own code and then this stack; each plan runs in its own
  throwaway unit, which systemd ends with all its processes before the next
  passphrase is decrypted.

  The data reaches only main's code, which checks it (`tofu/customers`). The
  stack goes in both `PLAN_STACKS` and `PLAN_STACKS_MAIN`, once the gateway
  has its state key and plan keys (#117); until then a listed stack would
  fail every plan.

A stack that is not listed is never planned from the runner. A pull request
that changes `plan.yml` fails `plan` until it merges.

A `main` plan is safe only while nothing a pull request ran is still alive
when it starts. That rests on the runner, not on the gate: it is ephemeral
and takes one job (prepare refuses a runner GitHub did not register as
ephemeral), systemd kills every process a job left (`KillMode=control-group`),
and the runner user may not use cron or at (`tasks/user.yml`). Keep all three.

The plan step prints the plan output between `::stop-commands::` and a
random token made after the plan ended, so the branch's code cannot write
workflow commands.

The gate's GitHub calls use an App token with `contents: read` and
`actions: read` on this repo only, minted for each plan and never given to
the job. `platform-plan-source` mints its own, `contents: read` only, and
follows the tarball redirect to `codeload.github.com` without it.

### HTTP validation refusals

The standard plan/apply gate names the failed HTTP check and status.
Checks include OIDC signing keys, the App token, main, workflow files and job identity.
Workflow errors distinguish the token commit from main.
Job errors distinguish the current job from the attempt job list.
The message contains no request URL, header or response body.
An HTTP failure still stops admission without another request or credential.
The existing job-status waits do not retry HTTP failures.

Deploy [#956](https://github.com/arcforgelabs/platform/issues/956) exposed the missing check name.
Its original 404 has no known request or cause.
These diagnostics do not recover that run or authorize production recovery.
The gateway owner must install reviewed source through the admitted role route.
A source merge alone does not change the installed gate.

## Credentials it reads

Names only. Each file is `root:root 0600` in `/etc/arcforge/secrets/platform/`.
The role makes the directories and never writes a value.

| File | Holds | Read by | Made by |
|---|---|---|---|
| `github-app.json` | `app_id`, `installation_id` (not secret) | prepare, `platform-github-token` | Samuel's App setup, below |
| `github-app.pem` | The App's private key | same | same |
| `plan/<stack>.env` | Read-only keys for one stack's plan | `platform-tofu plan` | The stack's README |
| `apply/<stack>.env` | Write keys for one stack | `platform-tofu apply` and `tofu`, root shell only | The stack's README |
| `/etc/arcforge/secrets/sops/platform.agekey` (outside this directory) | The gateway's SOPS key; decrypts the state passphrases | `platform-tofu`, `scripts/openbao/` | By hand, once (below) |

Allowed names in an `.env` file: `CLOUDFLARE_API_TOKEN`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `GITHUB_TOKEN`, `GITHUB_OWNER`,
`TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`,
`B2_APPLICATION_KEY_ID`, `B2_APPLICATION_KEY`, `TF_VAR_*`, and
`GITHUB_APP_PERMISSIONS` (for example `administration=read`), which mints a
token from the App for that run instead of storing one. The token covers this
repo only, unless the value names another repo of the owner first:
`docs:secrets=write` is a token for arcforgelabs/docs (tofu/docs-site). The
App must be installed on that repo. A plan file may also
hold `PLAN_REFRESH=false`: the plan then reads no provider, so its keys can be
the stack's own state bucket read key and nothing else. OpenTofu still
configures each provider, so `platform-tofu-sandbox` gives `VULTR_API_KEY`
and `TAILSCALE_API_KEY` a placeholder that is not a key when the file has
none. A stack with data sources still needs a real read key: a data source is
read even with `-refresh=false`.

## Tests

`tests/symlink-attack.sh` runs the attacks from the security reviews in a
throwaway container, and checks that each one fails:

- a job swaps `runner/` (or a directory inside it) for a symlink to
  `/opt/platform-tools/bin`, hoping root follows it and gives the tools to the
  runner user;
- `platform-tofu` runs with a tools path another user can write;
- the runner user asks sudo for anything but `platform-tofu plan tofu/<stack>`;
- a plan tries to make root read the checkout (a symlink to a root-only file,
  a directory only root could read) or to race a path check (no path is
  bound at all now);
- a job pre-creates an apply lock or plants a link in `/run/lock`.

`tests/plan-gate-attack.sh` runs the platform#56 attack against the real
`platform-tofu`, `platform-plan-gate` and sudo rule, with
`tests/fake-github.py` standing in for GitHub (it signs tokens with a
throwaway key). It runs the plan step from main's `plan.yml`, which must
plan, then a branch's edit of that step that dumps the job's environment,
mints its own token and runs `sudo platform-tofu plan tofu/bootstrap`, which
must be refused before root decrypts anything. It also tries forged, expired,
misdirected and copied tokens, a stack missing from the policy, and a `main`
stack from a pull request. It runs the same plan step for a push to main,
which plans a `main` stack, and checks that a workflow command in the plan
output is not obeyed. Section 8 runs main's apply step on a push to main,
which must apply a listed stack with its write keys, and then tries a pull
request's token, a manual run, the plan job's token, an old commit on main,
an unlisted stack and a branch's workflow, which must all be refused before
anything is decrypted. It also checks that the sandbox applies only a saved
plan with changes, and fails when the plan after the apply is not empty.
Section 9 plans the `pull_request_data` stack `customers`: a pull request
that changes only customer files gets main's code with its files and none of
the branch's code; one that changes no customer file plans nothing. Refused
before anything is decrypted: customer files with code or a non-data name, a
rename, a removal, a symlink, mode 100755, a tree blob that differs from the
compared one, a `customers/../x.yaml` name, bad YAML, an extra key, a bad email, a name
that is not the file name, a YAML anchor, a redirect to another host or
another commit, and a tarball with an unsafe path. It also checks that the
gate prints `main-code` only for a `pull_request_data` stack on a pull
request and `checkout` otherwise, and that any other gate line plans
nothing.
Section 10 invokes the installed `platform-plan-gate --release-source` CLI
with its actual token helper, root-owned policy files, RS256 verification
and loopback HTTP transport. It accepts protected C=Q divergent from advancing
main with independent P and the exact tree; moved/unprotected release heads,
missing policy, writable/runner-owned/symlink policy files and a writable
policy directory fail closed. Success is exact inspection JSON, refusals have
empty stdout, and neither decrypts nor starts a sandbox unit. The existing
unexpected-output consumer cases also feed that actual success JSON to
`platform-tofu plan`, which must reject it before decryption.

The **Role tests** workflow runs both on every pull request as the required
check `role-test`.

The fixtures use Ubuntu HTTPS package sources. Mount the host public CA bundle
read-only (no credentials). Bounded setup exits with status 2 and a SETUP ERROR
diagnostic before attack assertions if prerequisites are unavailable.

```bash
docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" \
  --mount type=bind,src=/etc/ssl/certs/ca-certificates.crt,dst=/run/fixture-ca.pem,readonly \
  ubuntu@sha256:c4a8d5503dfb2a3eb8ab5f807da5bc69a85730fb49b5cfca2330194ebcc41c7b /role/tests/symlink-attack.sh
docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" -v "$PWD/.github/workflows:/workflows:ro" \
  --mount type=bind,src=/etc/ssl/certs/ca-certificates.crt,dst=/run/fixture-ca.pem,readonly \
  ubuntu@sha256:c4a8d5503dfb2a3eb8ab5f807da5bc69a85730fb49b5cfca2330194ebcc41c7b /role/tests/plan-gate-attack.sh
```

## The GitHub App

The runner registers itself with a GitHub App, so no person's token is on the
host. The App needs these permissions, on `arcforgelabs/platform` only:
**Administration: read and write** (registers the runner), and **Contents:
read** and **Actions: read** (`platform-plan-gate` compares the workflow file
with main's and finds the job on this runner), and **Issues: read and
write** (`tofu/github` manages this repo's labels, platform#250; added 27
October 2026, Deploy #302).

GitHub makes Apps only in the web console. This is a hand step and needs
Samuel's GitHub sign-in:

1. Create the App `arcforge-platform-runner` in the arcforgelabs organisation:
   no webhook, the three permissions above, installable on this
   organisation only. Install it on `arcforgelabs/platform` only. (An App
   made before platform#56 needs Contents read and Actions read added, and
   the organisation must accept the new permissions on the installation.)
2. Generate a private key. The browser saves it in the workstation's
   downloads. Move it to the gateway at once and delete the local copy:
   `ssh prod-forge-gateway 'install -m 0600 -o root -g root /dev/stdin /etc/arcforge/secrets/platform/github-app.pem' < key.pem && shred -u key.pem`.
3. Write `github-app.json` (`{"app_id": ..., "installation_id": ...}`) the same
   way. It holds ids only.

The key gives administration of this one repo, not a provider. It is still a
credential, so the local copy must not outlive step 2.

## Run it

On prod-forge-gateway, as root, from a copy of merged `main`, in `ansible/`
(the inventory runs the gateway with `ansible_connection: local`):

```bash
ansible-playbook playbooks/gateway-runner.yml --check --diff
ansible-playbook playbooks/gateway-runner.yml --diff
```

The runner starts only when the App key is on the host. Plans also need the
gateway's SOPS key (below). Every run on the live host gets a
deploy record issue (docs/tracking.md).

A merge does not update the files this role installs. The live
`platform-tofu`, the gate scripts and the stack lists are the ones from the
last role run, not from `main`. So after merging a change to this role, to
`versions.yaml` or to the stack lists, run the role again. On 25 October
2026 the installed `platform-tofu` was still older than #119 and refused the
Tailscale and B2 key names until the role ran (Deploy #141).

The copy of `main` must be owned by root and closed to others
(`chown -R root:root` and `chmod -R go-w`). `platform-tofu` refuses to run
as root from a file or folder that another account could change.

## The gateway's SOPS key

Make it once, after the first role run, with the role's `age-keygen`. Print
only its public recipient, for `.sops.yaml`:

```bash
umask 077
install -d -o root -g root -m 0700 /etc/arcforge/secrets/sops
/opt/platform-tools/bin/age-keygen -o /etc/arcforge/secrets/sops/platform.agekey 2>/dev/null
/opt/platform-tools/bin/age-keygen -y /etc/arcforge/secrets/sops/platform.agekey
```

Nothing else makes it. `scripts/openbao/gateway-bootstrap.sh` reuses it and
stops if it is missing or not root-owned `0600` in a `0700` folder
(`scripts/openbao/test-gateway-key.sh`). A new key would leave every file
encrypted to the old one unreadable here, so replacing it is a rotation: add
the new recipient, `sops updatekeys` every file, then remove the old one.

## Way back

```bash
systemctl disable --now platform-runner.service
rm -f /etc/systemd/system/platform-runner.service /etc/sudoers.d/platform-runner /usr/local/sbin/platform-tofu
rm -rf /usr/local/libexec/platform-runner /opt/platform-runner /opt/platform-tools /var/lib/platform-runner /var/lib/platform-tofu /etc/arcforge/platform
userdel platform-runner
```

Then remove the runner from the repo's Actions settings, and revoke the App
key in GitHub.


## Fixed team lifecycle

`platform-team-gateway` accepts keys, check, apply, layout, model-login,
sandbox-test and restore-test, followed by main or a main-ancestor SHA.
The existing `platform_mint_scripts` owner installs it root-owned and includes
it in the operator sudo rule. It accepts no target, customer ID or extra option.
It reuses platform-customer-gateway's locks, source resolution and
transient-secret owner. The certificate route admits only check, layout, apply,
sandbox-test and restore-test with a full lowercase main SHA, for Haven's
arc-operator and Aegis's distinct aegis-operator. It grants no keys/model-login
or provider/mint commands. Public application login conveys no private effect
authority; coordinator queue/Deploy/slot admission remains separate. Haven
performs maintenance under revised #848; the separate Aegis host stays off.

model-login uses only prod-arc-haven-02 and the distinct team-deploy key,
never customer manifests or deploy keys. It runs the existing stock OpenAI
device-code login without reading backup or edge secrets. sandbox-test and
restore-test apply playbooks/team-gateway.yml with their existing acceptance
flag; they preserve private /run delivery and remove transient credentials
after success or failure. These modes expose the existing gates; source tests
are not evidence that the live sandbox or isolated restore has passed.

The layout operation checks the root-owned bootstrap collector hash against
main's bytes and retains each observation under the controller's root-private
target evidence/SHA directory as a unique team-layout-*.json, mode 0600. Later
runs preserve prior observations. No caller path or host is accepted.
check/apply and the acceptance modes refuse missing shared-edge outputs in
tofu/work-gateway. work-gateway is main-only and not auto-applied; plan.yml
admission is separately protected and is unchanged here. No stopped-service
recovery behavior is added.

### Separate Aegis certificate operator (source only, #848)

operator-cert.yml admits only the literal Arc and Aegis account/principal pairs.
Aegis uses independent platform_aegis_operator_enabled/revoke/ca settings, all
off/empty by default, and never shares Arc's account or authorized-keys file.
Both use the unchanged fixed selector/sudo command set. Revoke removes only the
selected trust/sudo files; shared helpers remain inert without account admission.
See [source and gates](../../../docs/gateway-operator-route.md).

## Frozen release source inspection (inactive preparation)

    platform-plan-gate --release-source <stack>

This root-only read-only mode consumes the normal signed plan-job OIDC token,
retaining workflow-blob, runner, repository and per-stack class checks. No
existing caller invokes it. The role does not install its required root-owned
/etc/arcforge/platform/release-sources policy; absent policy fails closed.
No sudo permission, plan.yml, plan instruction or execution route is added.

The policy format is exactly {"version":1,"sources":{"<stack>":{...}}}.
Each source binding has exactly these fields:

- repository: this gateway's configured GitHub repository.
- releaseRef: the exact admitted refs/heads/release/YYYY.M.D branch.
- baseSha: the independently reviewed release-history starting commit.
- candidateSha (C), candidateTree: the frozen commit and Git tree.
- qualificationSha (Q): must equal C; no alternate harness is admitted here.
- toolingSha (P): the independently executing protected-main workflow commit.

All Git identities are lowercase full 40-character object IDs. Authenticated
GitHub reads check protected main and P's main history, the protected release
branch's exact head C, C's admitted base history, and C's exact tree. A plausible
branch name or caller checkout cannot establish source. C is **not** required
to be on main. Main may advance without replacing C; a release-branch head
change requires a newly bound candidate. A policy binding is reviewed source
selection, **not** authenticated qualification evidence.

Success emits one arcforge.release-source/v1 JSON object with the binding,
stack, and effectAuthorized:false. This is deliberately not checkout, main-code
or an apply commit. It cannot be used as a platform-tofu source instruction.
Refusal emits no stdout. The result claims neither qualification success,
artifact verification, target ordering nor permission to plan/apply.

### Dormant exact PR source builder (#787)

The internal `platform-plan-source.build_exact_pr_source` contract prepares
source for the selected future immutable-SHA P ruleset caller. It takes an
expected PR number and full head/base/merge/tree IDs, reads only the configured
repository through the existing App helper, and requires an open non-draft
same-repository PR into protected main. The live merge ref, commit tree and
ordered base/head parents must agree. It reauthenticates after writing the
immutable merge tar; any failure removes only its exclusively created output.
An existing output is never replaced. The future caller must use its private
root-owned output directory and wait for successful return before consumption.

This reuses the existing exact tarball redirect, size/path normalization and
sandbox archive format. It does not execute C, decrypt, admit a stack, report a
plan or authenticate P. The source tuple is not qualification/effect authority.
The candidate may normally supply Q=C; this builder does not certify Q success.
The trusted caller must select expected identities outside candidate code and
keep all helpers/reporting at installed protected owners or exact P.

**Inactive:** there is no new CLI, gate instruction, sudo permission, policy or
platform-tofu route. Unknown ruleset OIDC claims remain refused by the unchanged
gate. The independent caller/producer authentication must be qualified before
this function can meet any secret. Main-only stacks and validated-data overlays
keep their existing distinct paths. Missing `pull_requests:read` at App token
issuance or the PR API raises failure; there is no refresh, widened grant or
credential fallback. No App permission has been changed or proven installed.

Focused offline proof (synthetic API/archive inputs, real output composition):

    python3 -I ansible/roles/gateway-runner/tests/test-plan-source-exact-pr.py

Section 11 of the existing guarded disposable-container
`tests/plan-gate-attack.sh` now exercises the installed root source owner via
import, the real installed App helper with its existing throwaway signing key,
and the loopback API/tarball redirect/codeload boundary. It covers exact merge
bytes distinct from main, stale and moved-during-download identity, unsafe
archive and wrong redirect refusals, token-permission refusal, existing-output
preservation, no App token forwarding and no CLI/decrypt/unit activation.
This fixture has **not been run for this source revision**: container capacity
and execution are parent-allocated. Syntax and offline tests are not an
installed-flow pass. No production credentials or grant changes are needed.

This internal source foundation is not the real required PLAN or installed
sandbox acceptance. Protected-policy custody, observed pinned-job OIDC claims,
independent security review, exact-head CI and admitted installed-flow proof
remain gates. Existing test-environment and effect holds remain unchanged.

### Upstream comparison and reuse

Compared maintained openclaw/release-workflows at
a3c83188f344414c993f6a5e4b43f16317ffc6f0
(README and .github/workflows/release-source.yml protected target resolver),
and openclaw/openclaw at cbe182f49c4cac33f339c03a77b983f3d7a52ccc:

- scripts/release-tooling-identity.mjs: independent trusted P identity.
- scripts/release-qualification-admission.mjs: reviewed C=Q tuple,
  independent P producer/run authentication and immutable admission artifacts.
- scripts/lib/release-evidence-identity.mjs: producer/verifier identity
  independent of result projection.
- scripts/full-release-validation-state.mjs: immutable execution-plan restore,
  original request/attempt reconciliation and reauthentication on resume.

The shared source archetype requires default-branch ancestry for its target;
using it unchanged would exclude the selected divergent release-fix lines.
OpenClaw admission is coupled to openclaw/openclaw, its workflow paths,
qualification coverage and package policy; it is not a generic external
Platform admission API. No engine is copied or package waiver imported.
This tranche reuses the **existing Platform gate's** OIDC, live job, root-file
and App-token owners and adopts upstream C/Q/P separation at that boundary.
It does not claim to execute the upstream verifier.

The same shared revision also supplies required-check bootstrap prior art:
README Ruleset workflows and .github/workflows/crabbox-release-check.yml keep
the check source in the protected external owner while testing the exact target
PR merge commit without stored checkout credentials. Its Crabbox-only macOS
build is not a Platform planner. A Platform adoption must be designed and
reviewed at the protected ruleset/check owner; this tranche changes no ruleset,
check identity, freshness requirement or bootstrap policy.

Related: Platform #787 (existing deployment-speed owner; not a new tracker).

Before effect activation, protected owners still need independent security
review and a supported qualification/evidence bridge, immutable artifact binding,
an exact-source required-plan bootstrap and target-specific controllers. Those
controllers must validate approved predecessor/successor transitions under their
effect locks, persist intent before writes, reconcile uncertain original
requests and reject logical replays. This read-only schema deliberately has no
ancestry-based deployment ordering or effect-authority switch. Team, Wazuh,
OpenBao and provider acceptance/recovery remain separate. Existing test-environment,
spend and customer-enrollment holds remain unchanged.

Offline proof (real RS256 verification, synthetic GitHub/root-policy reads):

    python3 -I ansible/roles/gateway-runner/tests/test-plan-gate-release-source.py

This is source-entrypoint proof, not installed-gateway or live-plan acceptance.
The installed-command/root-filesystem/HTTP boundary belongs to section 10 of
the existing `tests/plan-gate-attack.sh` disposable-container fixture, already
run by the required Role tests check. Do not run that root fixture on a real
host. From the repository root, only on an approved disposable Docker host:

    docker run --rm -v "$PWD/ansible/roles/gateway-runner:/role:ro" \
      --mount type=bind,src=/etc/ssl/certs/ca-certificates.crt,dst=/run/fixture-ca.pem,readonly \
      -v "$PWD/.github/workflows:/workflows:ro" \
      ubuntu@sha256:c4a8d5503dfb2a3eb8ab5f807da5bc69a85730fb49b5cfca2330194ebcc41c7b \
      /role/tests/plan-gate-attack.sh

Expected evidence is section 10's acceptance JSON and named refusals, the
consumer's no-source refusal, and final `ALL PASS`. This extends the existing
root-security fixture rather than replaying the offline contract matrix:
mocked root reads cannot detect insecure filesystem ownership/modes, and
mocked API calls cannot prove the installed helper's HTTP integration. No
production hook is needed. Container startup/package installation and the
existing token-lag cases dominate its cost; record actual CI wall time rather
than claiming the fixture meets the five-second unit-test budget.

Local syntax/offline results do not establish that this container run passed.
Until an exact-head Role tests receipt is available, the installed-command
proof remains pending. This credential-free synthetic container evidence
does not require live activation; GitHub branch protection, installed-gateway
freshness, live qualification and provider acceptance remain unproved.
