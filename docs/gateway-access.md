# Gateway access for agents

Read this before you plan any step on prod-forge-gateway, and before you ask
Samuel for anything there.

## The rule

There is no sudo password on the gateway, and there is no root shell.

- Each operator account (today only `samuel`, `ansible/inventory/hosts.yml`)
  has a locked password (`password: "!"`, `tasks/operators.yml`) and one SSH
  key.
- sudo lets an operator run a fixed list of commands, with `NOPASSWD`, and
  nothing else. The owner of that list is
  [`sudoers-operators.j2`](../ansible/roles/gateway-runner/templates/sudoers-operators.j2)
  with `platform_mint_scripts` in
  [`defaults/main.yml`](../ansible/roles/gateway-runner/defaults/main.yml).
  Read the list there; do not trust a copy.
- Any other command makes sudo ask for a password. **That password does not
  exist.** Samuel cannot type it, and Bitwarden does not hold it. Never ask him
  for it, and never write a step that needs it.

Use `sudo -n <command>` so that a command off the list fails at once instead
of waiting at a prompt.

## What an operator can run

At the time of writing (check the owner files above):

| Form | Use |
|---|---|
| `sudo -n platform-tofu plan tofu/<stack>` | Plan from any checkout |
| `sudo -n platform-tofu apply tofu/<stack>` | Apply a copy of merged `main`. It shows the plan and asks yes or no |
| `sudo -n platform-tofu destroy-target tofu/<stack> <address>` | Delete one resource; it stops unless the plan is exactly that one delete |
| `sudo -n platform-tofu new-state-key tofu/<stack>` | Print a new encrypted state passphrase file |
| `sudo -n platform-tofu list-outputs tofu/<stack>` | Read the stack's outputs (addresses, IDs). Each sensitive output shows as `<sensitive>` |
| `sudo -n <script> ...` for each `platform_mint_scripts` entry | Mint or place a key (`mint-token`, `b2-mint-key`, `linode-mint-token`, `place-key`, ...), run a role or job (`platform-role-self`, `platform-openbao`, `platform-wazuh`, `platform-workstation`, `platform-customer-gateway`, `platform-staff-keycloak`), staff Keycloak jobs |

These forms are root only, and **no operator can run them**:
`platform-tofu tofu ...` (any tofu command, for example `-var`, `-replace`,
`-refresh-only`, `state rm`, `init -migrate-state`), `platform-tofu output`
(`-json`, every value), a
shell (`sh -c`, `bash -c`), and a script by its path in a checkout.

## Customer Gateway root command

`sudo -n platform-customer-gateway check|apply <client id> <merged commit>`
is the one customer orchestration command (platform#744). The existing
`platform_mint_scripts` entry installs it root-owned and grants it through
`sudoers-operators.j2`; no new sudo entry, deploy key or parallel wrapper is
needed. `customers/<client id>.yaml` must exist at that merged commit.

It reads the tunnel token from `tofu/customers` `host_secrets` as root and
the R2 key pair from the host-only
`/etc/arcforge/secrets/customers/<client id>-backup.env` (#620). It writes
`<client id>.json` (0600) under its private per-customer checkout, invokes
`ansible/playbooks/openclaw-gateway.yml` for that customer with the existing
`customers-deploy` key, and removes the JSON after success or failure. No
secret enters argv, an operator-readable file, logs or diffs. A failed input
read emits only a redacted diagnostic; check file presence/permissions and
the approved mint result, never print a value to debug it.

`check` uses `--check --diff` but still reads secrets and contacts the live
host/front door; it needs a Deploy record, Samuel's typed go and the gateway
queue slot. Offline unit/synthetic checks are not that live proof. The other
existing modes are `model-login` (attended device sign-in) and `sandbox-test`
(real model turns, not check mode). #747 alone owns the new `restore-test`
mode and acceptance gate; do not replace it with manual restore steps.

The shared resolver from #737 takes `main` or a full merged commit and
pins it once before reading any secret. #744 preserves that resolver and
adds no second owner. Install the merged command through `platform-role-self`
only as a separately authorised live job. Platform stack plan/apply keys are
owned by #756 (OpenBao, read by `platform-tofu` at runtime); per-stack
Tailscale clients/federation are owned by #758. The customer host-only backup
file and stack-generated tunnel token above are distinct from those stack
keys and are not migrated or manually provisioned by this command.

## When a step needs something off the list

Put the change in code. Do not ask for a password.

1. **A one-off or a drill:** a variable default, a `count` switch or a new
   resource in the stack, merged by a pull request, then a plain
   `platform-tofu apply`. Switch it back with a second pull request and a
   second plain apply, so `main` always says what is live.
2. **A new kind of root job:** a new `platform_mint_scripts` entry or a new
   `platform-tofu` form in the gateway-runner role, merged, then installed with
   `sudo -n platform-role-self main` (a live change: Deploy record and
   Samuel's go).
3. **An output value:** `sudo -n platform-tofu list-outputs tofu/<stack>`
   for a value that is not sensitive. A sensitive value (a key) never comes to
   an operator: a mint script reads it with `platform-tofu output` as root.

If a README or script tells you to run a root-only form or to send a sudo
password, it is stale. Do not run it; follow the routes above and fix the
README in your pull request. Open work: platform#608.

## What Samuel does by hand

Samuel only approves. Ask for these steps, all in one message, with a direct
link and the click steps:

| Step | When |
|---|---|
| A typed go line: `go queue <n>` (or `go window <n> for <h>h` when the queue record says `mode = "window"`), naming each delete | Every live change, with its Deploy record (`docs/tracking.md`), listed on a Deploy queue issue (platform#696). One job alone may still take a go that names its step and commit |
| identity@ Google sign-in with his YubiKey on workstation-01 | A one-hour Google token for a GCP stack (`scripts/gcp/place-token`) |
| Bitwarden unlock on workstation-01 | A key read by `bitwarden-guard` that is not in OpenBao yet |
| YubiKey sign-in and a typed `yes` in the window that `scripts/openbao/staff-approve.sh` opens | One batch of `mint-token` and `linode-mint-token` runs, at most 8: each run reads the Cloudflare master or the Linode parent from OpenBao once (platform#221, #690) |
| A provider console click (for example **Copy** on a new Tailscale OAuth client) | Only where the provider has no API; `scripts/gateway/place-copied` then moves it with no paste |

### One go for a queue

One typed go approves every job on a Deploy queue issue (platform#696). The
go names no commit; each job checks itself at its slot. Steps:

1. Open a **Deploy queue** issue (`.github/ISSUE_TEMPLATE/deploy_queue.yml`).
   Its TOML lists each job: Deploy record, commands, own files, expected
   plan counts, deletes (one word each), resources, key scopes, sign-ins and
   hand steps.
2. Run `scripts/gateway/queue-check preflight <record>` and each job's own
   preflight (`--preflight` on a mint, a plan, a check run). Fix every
   failure first. Paste the output in the issue. The preflight refuses a key
   that misses a scope its resources need, for example `events:read_only`
   for a Linode box delete.
3. Ask Samuel for one line, with the sign-in total from the preflight:
   `go queue <n> with deletes <name> ...`. The line must name every delete on
   the record, and no other.
4. Run `queue-check go <record> "<his line>" --main <main now>` and post its
   JSON on the issue. It holds the base commit and a fingerprint of each job.
5. At each job's slot (the coordinator still gives the slot, one job at a
   time), run `queue-check job <record> <id> --approval <json> --head <newest main>`,
   with `--plan ADD,CHANGE,DESTROY` for a plan job. Exit 0: run the job at
   that main. Exit 3: the job's files or its table changed; ask a new go for
   that job only. Exit 4: stop; nothing runs.
   Give each gateway script `main`, not the commit (`sudo -n platform-wazuh
   manager main`). The script reads main's newest commit once, runs only that
   commit, and prints its first 12 characters; check that they match the
   `--head` you checked. So the workstation's saved allow rule for a command
   stays the same when main moves. Accepted edge case: a merge between the
   check and the run makes the script run the newer commit. Merges wait for
   the queue to end, and the printed commit shows any such run.
6. For a job's key reads, give `staff-approve.sh` the reads from the record:
   `queue-check reads <record> <id> ... --approval <json> > reads.txt`, then
   `scripts/openbao/staff-approve.sh --expect reads.txt --count <N>`. Samuel
   signs in with his YubiKey; his queue go stands for the typed `yes`. The
   script approves only when the waiting reads are exactly those reads.
   List each job's OpenBao paths as `key_reads` on the record.

**Window mode** is the switch for a faster queue: `mode = "window"` on the
record, and the line `go window <n> for <hours>h with deletes ...` (1 to 12
hours). A job then runs at any main until the window ends, with no files
check. Deletes are still named, and a plan may not destroy more than its job
names. Samuel picks the mode; an agent never changes it after his go.

### Locks and merges

The lock is in code. `platform-role-self` holds
`/run/platform-tofu/gateway-role.lock` alone, because a role run changes the
tools every other job uses. Every other job (`platform-tofu`,
`platform-openbao`, `platform-wazuh`, `platform-workstation`) holds it shared,
plus a lock for its own stack or target (platform#527). A taken lock refuses
the run at once; nothing waits.

The process rule is wider. The coordinator gives the slot to one gateway job at
a time. A short API-only read that takes no lock and installs nothing may run
beside it.

While a queue is open, merge to platform `main` only what the queue owner
allows. A merge that changes a path in a job's `files` makes
`queue-check job` stop that job (exit 3), and then Samuel must give a new go.
A merge that touches a stack in `APPLY_STACKS` starts an apply on the gateway
runner, which is a gateway job. Other merges are safe. Open pull requests at
any time; ask the queue owner before a merge, and merge in queue order.

### One sign-in for a batch of mints

Plan every mint of a step together, so that Samuel signs in once (platform#690):

1. List each mint command in the Deploy record. One typed go names the list and the commit.
2. Run each command with `--preflight` on the gateway. It checks every input
   that needs no API call and reads no key. Fix every failure before step 3.
3. On workstation-01, start `scripts/openbao/staff-approve.sh --count <N>`.
   Samuel signs in with his YubiKey.
4. Start the N mint commands on the gateway together. Paste each waiting
   accessor into the waiting script: `cat /run/arcforge-mint/*.accessor` on
   the gateway lists them (one file per job, #694).
5. The script shows each path. Samuel types `yes` once. Each job reads its key
   once; the staff token is revoked.

Never approve a read outside this script, and never more reads than the list holds.

Without `--expect`, ask for the `yes`, or relay a device code, only when the window shows it: the
script has printed every path and waits at `Approve these N reads? Type yes:`,
or the job has printed its code. A `yes` typed before that goes to the wrong
prompt and does not count, and a device code expires while it waits. Post such
an ask at once, as a live-timer ask, with the time it expires.
