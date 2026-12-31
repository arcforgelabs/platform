# gateway-runner

The prod-forge-gateway role (GitOps 2). It installs the
toolchain, `platform-tofu` and the root job scripts, the operator accounts
and their sudo rule, and the deploy keys. Operators plan and apply OpenTofu
stacks by hand: `sudo -n platform-tofu plan tofu/<stack>` and
`sudo -n platform-tofu apply tofu/<stack> <main commit>`. A merge
deploys nothing; each deployment is an explicit operator cut.

The role name stays from the GitHub Actions runner it once installed. That
runner, its OIDC plan gate and `.github/workflows/plan.yml` are removed
(upstream openclaw/openclaw has no counterpart). `tasks/retire-runner.yml`
removes what earlier role runs installed.

## What it installs

| Item | Where | Owner |
|---|---|---|
| Every tool in `versions.yaml` `tools`, each checked against its SHA-256 before use | `/opt/platform-tools/<tool>-<version>/`, linked from `/opt/platform-tools/bin/` | root, `0755`, closed to others |
| The tool shelf (`tasks/shelf.yml`, `platform_shelf_tools` and `platform_mint_scripts`): every gateway script, in a folder named by a hash of the tools; then one link, `current`, moves to it | `/opt/platform-tools/releases/<id>/{sbin,libexec/platform-runner}/`, `/opt/platform-tools/current` | root, `0755` folders |
| `platform-tofu`, `platform-reviewed-plan` and the mint and job scripts, as links through `current` (`docs/gateway-access.md`, Locks and merges) | `/usr/local/sbin/` | root |
| `platform-github-token`, `platform-plan-source`, `platform-stack-keys`, `platform-tofu-source`, `platform-tofu-sandbox` and the root job scripts, as links through `current`. `platform-role-self`, `platform-github-token` and `platform-plan-source` are plain files instead, so a role run works when `current` is broken | `/usr/local/libexec/platform-runner/`, `/usr/local/sbin/platform-role-self` | root |
| `runner.json`: the code repo, the tracker repo and the customer-file repo (`tracker_repo`, `data_repo`; #1306 step 7a) and the credentials folder, for `platform-github-token`, `platform-role-self` and the job scripts | `/etc/arcforge/platform/runner.json` | root |
| One encrypted state passphrase per stack, from `secrets/tofu-state/<stack>.sops.yaml` | `/etc/arcforge/platform/tofu-state/` (`0700`) | root |
| The addresses no plan may reach (`platform_ip_deny` plus every address of the host, from facts) | `/etc/arcforge/platform/ip-deny` | root |
| Lock directory for every gateway job, `root:root 0700` | `/run/platform-tofu`, from `/etc/tmpfiles.d/platform-tofu.conf` | root |
| Operator accounts, their sudo rule and the key mint scripts | `tasks/operators.yml`, `/usr/local/sbin/` | root |
| The box user sync: a root timer that runs `platform-customer-gateway users <box id> <commit>` when a Platform console change moves a box's Keycloak user list. In no sudo rule. Pinned to this role run's commit (`/etc/arcforge/platform/box-users-sync.ref`); a box the order runner built after that run is synced at its own build commit (the order's `gateway_sha`), so a new box needs no role run; `platform_box_users_sync_enabled: false` stops it | `/usr/local/libexec/platform-runner/platform-box-users-sync`, `platform-box-users-sync.timer` | root |
| The secret register reader (`docs/secrets/README.md`, Alerts): a daily timer that writes each register row's next date to `/var/lib/arcforge/metrics/secret_register.prom` for Grafana. It runs as a dynamic user in the group `alloy`, with no capability and no network, and it cannot see `/etc/arcforge/secrets` or the tofu state keys. The script (`scripts/secrets/expiry-watch`) and the register copy are this role run's commit, so a register change reaches Grafana only after a role run. In no sudo rule. It skips while the Alloy folder is missing; `platform_secret_register_enabled: false` stops it | `/usr/local/libexec/platform-runner/platform-secret-register`, `/etc/arcforge/platform/secret-register.toml`, `platform-secret-register.timer` | root; the service runs as a dynamic user |
| The batch run (piece E): `platform-batch` (plan, run, status, timer on RECORD, timer off) deploys every change merged since the last good run, in one run (docs/gateway-access.md, The batch run). The batch timer runs every 6 hours only while `/var/lib/platform-batch/timer-on` exists; the role never makes it. `timer on` names the journal that holds the go; each timer run names it in its receipt. An hourly status timer reports only | `/usr/local/sbin/platform-batch`, `/var/lib/platform-batch/`, `platform-batch.timer`, `platform-batch-status.timer` | root |
| No SSH login as root (`PermitRootLogin no`), and no `/root/.ssh/authorized_keys`: the first boot's `gateway-next-deploy` key is removed. The role runs on the host with `sudo platform-role-self` | `/etc/ssh/sshd_config.d/05-no-root-login.conf` | root |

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

## How a plan runs

1. An operator runs `sudo -n platform-tofu plan tofu/<stack>` from a
   checkout. The operator sudo rule allows `plan`, `apply`, `destroy-target`,
   `new-state-key` and `list-outputs` of `tofu/*`, and the mint scripts, and
   nothing else (`templates/sudoers-operators.j2`). Only an account whose
   every key is a verify-required security key (a YubiKey: PIN and touch at
   each sign-in) gets the writes; any other account gets `plan` and
   `list-outputs` only.
2. `platform-tofu` reads the stack's read-only keys and decrypts the state
   passphrase as root, then starts OpenTofu in a throwaway systemd unit as a
   dynamic user. The checkout goes to the unit as a tar stream on stdin, so
   no path is checked and then bound; a symlink stays a link. The unit cannot
   see `/etc/arcforge` and gets the two values as systemd credentials, which
   exist only while it runs. A plan gets only its own stack's passphrase and
   keys. A plan runs the checkout's code with those keys, so plan only code
   you have reviewed.
3. Before it runs anything as root, `platform-tofu` checks that each
   directory on its `PATH`, each tool it calls and every directory above
   them is root-owned and closed to others, and runs `sops` from `/`.
4. A plan unit cannot connect to loopback (except the DNS stub
   `127.0.0.53`), link-local, private, Docker, WireGuard or tailnet
   addresses, or any address of the gateway, IPv4 or IPv6. Internet egress
   stays open: the registry and provider APIs have no fixed address list. It
   may open IPv4, IPv6 and Unix sockets only, and gets no host socket at all:
   its `/run` (and so `/var/run`) is an empty read-only tmpfs. Only its two
   credentials and `/run/systemd/resolve/stub-resolv.conf` (where
   `/etc/resolv.conf` points, for DNS through `127.0.0.53`) are bound in;
   systemd also adds its own `/run/systemd/incoming`, which the unit cannot
   open. It needs Unix sockets only because OpenTofu talks to each provider
   over one in the unit's private `/tmp`. The checkout, `HOME` and the
   providers are in that private `/tmp`, which systemd deletes when the unit
   ends; the host's `/run` is mounted `noexec`, and a provider is a program.
   **Remaining risk:** abstract Unix sockets are not files, so an empty `/run`
   does not hide them; they belong to the network namespace, which a plan
   unit shares with the host because it needs the internet. On 2026-10-15
   one host process listened on one: `systemd` (`@ISCSIADM_ABSTRACT_NAMESPACE`,
   the iSCSI admin socket). Check again with `ss -xlp | grep '@'` when
   services change. `tests/plan-unit-live.sh` proves the rest on the host.
5. `apply` and `tofu` lock each stack in `/run/platform-tofu/` (`root:root
   0700`, from tmpfiles.d) and refuse to run if that directory is anything
   else.
   `apply` and `destroy-target` take a full 40-character commit on main as
   their last argument and never run the caller's checkout (#1306 step 1b).
   With the locks held and before any credential is read,
   `platform-tofu-source` checks that the commit is on main (the same check
   as `platform-role-self`), and unpacks its tarball into a new `0700`
   folder under `/var/lib/platform-tofu-source` (`root:root 0700`;
   `platform-tofu` makes it and refuses to run if it is anything else).
   The tree is on disk, not in `/run`, because OpenTofu puts the providers
   in it and a provider is a program. Credentials and the saved plan stay in
   `/run`. OpenTofu runs in the tree, and the folder is removed when the run
   ends; the next run on the same state removes a tree that a killed run
   left. Each such run downloads the stack's providers again. The caller's
   `TF_CLI_ARGS*`, `TF_DATA_DIR`, `TF_CLI_CONFIG_FILE`, `TF_PLUGIN_CACHE_DIR`
   and `TF_WORKSPACE` are dropped, so nothing outside the commit is loaded.
   **Remaining risk:** any commit on main is accepted, also an old one. An
   old commit puts older settings back and can plan the delete of what main
   added since. The plan shows this and asks for `yes`. Give main's newest
   commit (the one given to `queue-check --head`) unless the journal names
   another. A floor in code (refuse a commit behind the last applied one)
   is not built yet.
6. `platform-role-self` holds `/run/platform-tofu/gateway-role.lock` alone,
   because a role run replaces the tools every job uses. `platform-tofu`,
   `platform-openbao`, `platform-wazuh`, `platform-workstation`,
   `platform-customer-gateway`, `platform-staff-keycloak` and
   `platform-testbox` hold it shared, plus a lock for their own target
   (stack, `openbao`, `wazuh`, `workstation-<device>`, `customer-<client id>`,
   `staff-keycloak`, `testbox`). Jobs on different targets run side by side; no
   job overlaps a role run. A job that meets a taken lock waits
   in line for up to an hour and prints `waiting: ...`, then runs; if the lock
   is still held after that, it stops with nothing done.
   `platform-customer-gateway check` only reads its box, so it takes the
   box lock shared, in its own temporary checkout: checks of one box run
   together. Every other mode takes the box lock alone. `users` and
   `backup-now` on a customer box run only their area of the playbook
   (`MODE_TAGS`); team and maintenance runs always run the whole playbook.

### Octopool-only source for the team server

No selector ships with the runner. Install and verify the reviewed runner
before selecting a source for the customer check. A separately reviewed main
commit can select Octopool with the single line `octopool-only` (ending in a
newline) in the pinned team host’s directory under `hosts/`, in the file `octopool-only`. Without that file,
ordinary check and apply still run the full playbook. The marked source is
not a full deployment source for the team server, including with an older runner.

At the exact selected SHA, check and apply use the same pinned transport,
verify the remote hostname and instance against the box's own state, and run
only the Octopool role tasks. Check adds `--check --diff` and shares the box
lock; apply takes it exclusively and requires its own authorization. Do not
use an unmarked SHA to request an Octopool-only check.

## Explicit deployment cuts

Use the existing [manual gateway routes](../../../docs/gateway-access.md#manual-deployment-cuts)
for a selected reviewed main commit, named target and journal. Gateway
role installation uses `sudo -n platform-role-self <full-main-SHA>` under
the exclusive role lock. Ordinary operator OpenTofu applies use
`sudo -n platform-tofu apply tofu/<stack> <full-main-SHA>` and require plan
confirmation. `apply` and `destroy-target` fetch that commit themselves and
never run the operator's checkout (#1306 step 1b; the idea is from PR #484).
Known hold: a file that is only in the checkout (a hand-made override file,
a local `.tfvars`) is not used, so the first apply of `tofu/bootstrap` with
a local backend no longer works through `apply` (its README, First run).

## Credentials it reads

Names only. Each file is `root:root 0600` in `/etc/arcforge/secrets/platform/`.
The role makes the directories and never writes a value.

| File | Holds | Read by | Made by |
|---|---|---|---|
| `github-app.json` | `app_id`, `installation_id` (not secret) | `platform-github-token` | Samuel's App setup, below |
| `github-app.pem` | The App's private key | same | same |
| `plan/<stack>.env` | Read-only keys for one stack's plan | `platform-tofu plan` | The stack's README |
| `apply/<stack>.env` | Write keys for one stack | `platform-tofu apply`, `destroy-target` and `tofu` | The stack's README |
| `/etc/arcforge/secrets/sops/platform.agekey` (outside this directory) | The gateway's SOPS key; decrypts the state passphrases | `platform-tofu`, `scripts/openbao/` | By hand, once (below) |

Allowed names in an `.env` file: `CLOUDFLARE_API_TOKEN`, `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `GITHUB_TOKEN`, `GITHUB_OWNER`,
`TAILSCALE_OAUTH_CLIENT_ID`, `TAILSCALE_OAUTH_CLIENT_SECRET`,
`TF_VAR_*`, and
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

- `platform-tofu` runs with a tools path another user can write;
- an operator asks sudo for anything outside the operator rule, or for the
  retired `apply-merged`;
- a plan tries to make root read a root-only file through a symlink in the
  checkout, or to race a path check (no path is bound at all);
- an operator pre-creates a lock or plants a link in `/run/lock`;
- a running apply unit of one stack blocks another stack (#527);
- `apply` or `destroy-target` is asked to run with no commit, `main`, a
  branch name, a short commit or a commit that is not on main, or from a
  hostile checkout with its own code and an override file (#1306 step 1b).
  An older commit on main runs, from the fetched tree only, and the source
  is fetched before any credential is read. A provider program in the tree
  starts (the container's `/run` is `noexec`), a tree left by a killed run
  is removed, and the caller's `TF_` names do not reach OpenTofu. `HOME` is
  `/root` and no `XDG_` name reaches OpenTofu. After an apply, a commit
  behind that state's last apply stops before any key, unless a root caller
  names it in `PLATFORM_TOFU_OLDER_COMMIT` (#1312);
- `list-outputs` runs no OpenTofu as root in the checkout (it goes to the
  plan's unit), and `output` refuses a tree that anyone but root can change
  (#1312).

`tests/test-platform-tofu-source.py` checks `platform-tofu-source` offline:
the commit shape, the main check, the floor (the last applied commit), the
repo, the new `0700` folder, a noexec source folder, a wrong tar, and that an
error prints no GitHub response.

`tests/test-tool-shelf.py` runs `tasks/shelf.yml` with Ansible into a
temporary folder, as root: each run fills its own shelf before it moves
`current`, an older shelf stays as it was, the same tools reuse their shelf,
the folders are root `0755` and the fixed paths are links (three plain
files). It also checks that every tool a script, a unit or a sudo rule calls
is on the shelf. In CI, `PLATFORM_TEST_NO_SKIP=1` makes a skip fail.

The `checks-roles` lane of `ci.yml` runs it, with the role's other tests
(`tests/test-*.py`), on every pull request that changes `ansible/**`.

The fixture uses Ubuntu HTTPS package sources. Mount the host public CA bundle
read-only (no credentials). Bounded setup exits with status 2 and a SETUP ERROR
diagnostic before attack assertions if prerequisites are unavailable.

```bash
docker run --rm --tmpfs /run:rw,noexec,nosuid,nodev \
  -v "$PWD/ansible/roles/gateway-runner:/role:ro" \
  --mount type=bind,src=/etc/ssl/certs/ca-certificates.crt,dst=/run/fixture-ca.pem,readonly \
  ubuntu@sha256:c4a8d5503dfb2a3eb8ab5f807da5bc69a85730fb49b5cfca2330194ebcc41c7b /role/tests/symlink-attack.sh
```

## The GitHub App

`platform-github-token` mints short tokens from the GitHub App
`arcforge-platform-runner`, so no person's token is on the host. The job
scripts use it to fetch main (Contents: read), and stacks use it through
`GITHUB_APP_PERMISSIONS` (for example `tofu/github`: Administration and
Issues). The App's name stays from the retired runner; it registers no
runner now. Its key is `github-app.pem` (Credentials, above). To replace the
key, generate a new one on the App page, move it to the gateway at once and
delete the local copy:
`ssh prod-forge-gateway 'install -m 0600 -o root -g root /dev/stdin /etc/arcforge/secrets/platform/github-app.pem' < key.pem && shred -u key.pem`.

## Run it

On prod-forge-gateway, as root, from a copy of merged `main`, in `ansible/`
(the inventory runs the gateway with `ansible_connection: local`):

```bash
ansible-playbook playbooks/gateway-runner.yml --check --diff
ansible-playbook playbooks/gateway-runner.yml --diff
```

Plans need the gateway's SOPS key (below). Every run on the live host gets a
journal on the gateway (docs/tracking.md).

A merge does not update the files this role installs. The live
`platform-tofu` and the job scripts are the ones from the last role run,
not from `main`. So after merging a change to this role or to
`versions.yaml`, run the role again. On 25 October
2026 the installed `platform-tofu` was still older than #119 and refused the
Tailscale and B2 key names until the role ran (Deploy #141).

When the change is only to gateway tools (the scripts in `files/`, the mint
scripts, `platform_shelf_tools`), `sudo -n platform-role-self tools <commit>`
installs them while other jobs run (`docs/gateway-access.md`, Tool shelves).
It refuses, with nothing done, when a check run of the rest of the role shows
any change; then run `sudo -n platform-role-self <commit>`.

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
rm -f /usr/local/sbin/platform-tofu
rm -rf /usr/local/libexec/platform-runner /opt/platform-tools /etc/arcforge/platform
```

Keep `/etc/arcforge/secrets` and `/var/lib/platform-tofu` (each stack's last
applied commit, from the retired runner): they are credentials and records.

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
authority; the journal and the code locks remain separate. Haven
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
tofu/work-gateway. work-gateway is planned and applied by an operator only,
never automatically. No stopped-service
recovery behavior is added.

### Separate Aegis certificate operator (source only, #848)

operator-cert.yml admits only the literal Arc and Aegis account/principal pairs.
Aegis uses independent platform_aegis_operator_enabled/revoke/ca settings, all
off/empty by default, and never shares Arc's account or authorized-keys file.
Both use the unchanged fixed selector/sudo command set. Revoke removes only the
selected trust/sudo files; shared helpers remain inert without account admission.
See [source and gates](../../../docs/gateway-operator-route.md).

### The prod-forge-gateway runner release for #1626

The `octopool-1626` release was the predecessor to `clawhub-allowlist` on
`prod-forge-gateway`. Both phases of a tools run and the full play read the
shelf list, fixed-path layout, and inputs from the
retained #1607 checkout (`/var/lib/platform-role/aba85749b4943efe44e22c89d4331be5f578fefd`),
not the ordinary shelf in the new checkout. The controller checks the #1607
manifest and applies `releases/octopool-1626/release.diff` only to a temporary
copy of the customer helper. The #1607 forced command and sudo template retain
their SHA-256 checks and ordinary copy/template validation. No Git repository
or second download is needed; a missing or different input stops the release.
Other inventory hosts keep the ordinary role. The full
feature source stays available for a separately reviewed selection.

For the exact reviewed cut on #1626, expect the shelf `16613ed291fabe040774b454d504f9cff45e87e3`
to become `4386f01ca91031c70b9b770cb719bdba5a3c588d`. Only the customer
helper changes among the 45 entries. Before creating the destination or moving
`current`, each installer phase uses its existing access to check the
three fixed plain files (SHA-256, regular file, mode and owner), all 42 fixed
link targets and owners, the installation directories and the active shelf's
contents. On the active shelf only, `sbin` and `libexec/platform-runner`
may contain root-owned `0700` or `0755` `__pycache__` directories. Each file must be a
safe, single-link regular file for a known imported tool and match the host
interpreter's unoptimized timestamp bytecode compiled from that verified tool.
Unknown or stale cache entries stop the run; nothing deletes, imports or copies
those entries. The installer does not reinstall the fixed files or links. An existing destination must contain
exactly the reviewed files and directories; a partial or changed shelf is a
refusal, not a repair. Old shelves remain untouched. The box user-sync
timer must keep the root-owned #1607 ref; missing or different bytes or
metadata stop the run. Never repair that pin as part of this release.
`tools-run <reviewed-main-SHA>` is an installation, **not a dry run**: it
creates a job record and a checkout, and sets the installed-commit floor
before testing the non-shelf role. Require a clean non-shelf check; never
substitute `role-run` after refusal. Verify the installed shelf, complete
helper digest and pin before any separately approved customer check. There
is no new operator command, grant, customer selector or timer activation.

The host selection stays in later checkouts until explicitly changed in
review. To undo the #1626 cut, prepare a **newer main commit** whose selected package
reproduces the verified #1607 bytes and shelf ID while keeping the timer
pin and operator rules. Rehearse it against the installed state and use the
same tools-only owner under a journal. Do not remove the selection
as an undo (that would choose the full features), install an old SHA, move
`current` by hand, or reset the floor. Retire the selection only with a
separate review of the complete replacement and the user-sync source.

The organization allowance helper keeps its historical
`platform-org-actions-pin clawhub FULL_SHA` entry point. Its reviewed source now adds
only `openclaw/clawhub/.github/workflows/package-publish.yml@*`, not a selected
commit. It preserves exact legacy entries, every other pattern, both allowances
and the base policy. It keeps the protected-stdin credential contract and no-op
repeat behavior. The role now maps the helper to its installed shelf. Only Samuel's ordinary
all-hardware SSH identity gets exact `clawhub|reconcile FULL_SHA` sudo forms.
The helper verifies activated source, installed byte equality and native
SSH/sudo lineage before private stdin. The certificate menu and generic mint
menu stay unchanged. Full-role installation needs its own hardware-approved
window; a tools-only install cannot add the sudo rule. The one-day organization
policy credential stays with the attended operator and is never stored here.
The repository apply guard permits only the matching named-workflow migration
or reviewed rollback. General reviewed apply stays restricted to release rulesets.
Follow [policy ownership and delivery](../../../tofu/github/README.md#private-platform-actions-allowlist)
for separate source, tool installation, policy application and live verification.
Rehearse against the actual installed shelf; historical selections below are
not an installation instruction or current authorization.

The `clawhub-allowlist` selection starts from the verified Octopool shelf
`4386f01ca91031c70b9b770cb719bdba5a3c588d`. It changes only `platform-tofu`
and selects shelf `9a68d104aa262c526dcb5e37db71aff693dbec54`. It keeps the
fixed paths, customer helper and box user-sync pin. Install with the tools-only
command. Deploy the GitHub allowlist separately after verifying the tool.

The `bubblewrap-audit-1628` selection starts from the verified ClawHub shelf
`9a68d104aa262c526dcb5e37db71aff693dbec54`. It changes only the customer
helper on the shelf and selects `63038a8c37e3e59c8bce2a93946ccd5e35e4f3ae`.
The fixed operator selector and sudo rule add only the team server audit route.
The tools-only command cannot install those two files. Rehearse the full role
against the installed state under Deploy #1628. Stop if the rehearsal shows
unrelated changes. Preserve the box user-sync pin and the ClawHub wrapper.
Installation does not run the audit. Run the audit separately with a named go.

The `roboforge-binding-repair-1585` release is staged, not selected. Its
only predecessor is the ClawHub shelf from Deploy #1643
(`9a68d104aa262c526dcb5e37db71aff693dbec54`). It changes only
`platform-reviewed-apply` on the shelf. The full role also installs the
matching selector and Arc-only sudo rule. The package includes neither
the Bubblewrap audit nor the OpenBao pilot.

Do not select this release while Deploy #1648 owns the next cut. If the
installed shelf changes, prepare a new release against the verified shelf.
Do not roll back to #1643 to install this package. Rehearse the full role
before selection for deployment. Installation does not run the repair,
enroll RoboForge, or enable the private route.

The `docs-site-openbao-combined` selection starts from the installed team server
shelf `4f3756885dd5bd32b006fc556fd146a20b93b61f` (queue #1674). It adds the
root-only `platform-stack-keys` reader and the reviewed `place-key` and
`mint-token` from the `docs-site-openbao-install` pilot, and selects
`5b266e5c5a298cdc675f89abe4ac564219d128db`. Nothing else on the shelf, the
fixed operator files, sudo rules or the box user-sync pin changes. The
OpenBao Agent and every stack switch stay off. It replaces the older pilot
selection, which starts from the ClawHub shelf and would roll the team server back.
Install it with `tools-run` under Deploy #1648 and queue #1649.

The `bubblewrap-probe-1628` patch is staged, not selected. It applies to the
customer helper of the installed team server shelf (`4f375688…`) and only changes
the audit worker: the worker runs the ordinary-user Codex read-only probe
before its journal read and adds `probe_exit` to the counts. Expected helper
SHA-256 after the patch: `b49504fd24b318acabca14e78e62b59fed3473846cc6fb8aecaa489e0ec7b720`.
Include it in the next combined release, after the team server patches.

### Independent recovery before Archive removal

The order runner requires a private target reservation before it stops a source.
A separate controller must bind the approved test server, source server, box,
account, archive namespace, installed commit, unique job and expiration. Only
that controller may record the actual server identity, exact restored point,
file digest, worktree extraction, isolation and private reply after recovery.
The stopped source still repeats its own comparison immediately before removal.
A local storage check alone cannot authorize the plan.

The controller is not provisioned by this change. Until it is available,
new archive captures stop before service shutdown. Existing storage-only
archives cannot authorize removal. Cancel pending work to resume an intact
original through the normal owner flow. Restoring an already archived box
remains available. Never manufacture either record to unblock a job.
