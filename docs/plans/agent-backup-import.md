# Agent backup, restore, export and import

Status: proposal, not approved (17 November 2026). One design for the console
backup routes ([#1052](https://github.com/arcforgelabs/platform/issues/1052)) and
for import of an agent into an account. The backup-key minter stays in
[#812](https://github.com/arcforgelabs/platform/issues/812).

## The rule

An agent is two halves:

- **Agent data** travels in the stock `openclaw backup create` archive: state,
  settings (key names only), agent databases, credentials, sessions, workspace.
- **Box keys** never travel. They belong to the box name. The build job
  writes them to the box from our custody at each build: Gateway password,
  storage key pair, backup passphrase, ClawRouter key, Twilio sub-account token.

A key that we can make for a box is a box key, not a key typed into the agent.
A typed key is the owner's choice: it travels in the archive and in any download.

## What exists (main, 17 November 2026)

| Part | State |
| --- | --- |
| Backup every 6 hours to the box's storage folder (`tasks/backups.yml`) | Built |
| Backup passphrase in OpenBao `platform/customers/<box id>/backup-recovery` | Built |
| `platform-customer-gateway backup-now` | Built, proven on c0test |
| `platform-customer-gateway restore-test` (throwaway copy, then removed) | Built |
| Console Backups page, Export button (`ui/src/lib/backups-api.ts`) | Built, live routes |
| Live routes (#1052): on, off, back up now, export, download | Built, off until turned on (below) |
| Restore from the console | Not in V0: the console answers 501 and asks the customer to contact support |
| Restore by Arc Forge support (`platform-customer-gateway restore`, `restore-test.py --switch`) | Job built; the support lane is V0.5 |
| Delete one backup or all | Not in V0: stock OpenClaw has no delete; the console answers 501 |
| Import a stock backup file into its own box (V0) | Built, off until turned on (below) |
| Import a backup of another box in the same account | Not built |

## Weak spot fixed first

`~/.openclaw/secrets.json` held every box key, inside the state folder. The
stock archive takes the whole state folder (OpenClaw `docs/cli/backup.md`,
"What gets backed up"), and `restore-test.py` already mapped a restored
`secrets.json`. So every backup held the box keys. Storage copies are locked,
but #1052 Download and Export give a plain archive: it would carry our keys.

Change (this pull request): the file is now `~/.arcforge/secrets.json`. The
role copies an old file once and removes it after the new config is valid.
Archives made before the change still hold the old file, locked in storage.
None was downloaded, because Download and Export are not live.

## Archive and unarchive

Archive retains the agent in the account and removes its compute after a final
recovery point has passed verification. Keep the box ID, owners, build inputs,
Cloudflare edge, R2 objects and decryption custody so Unarchive can rebuild
the host and restore that same recovery point. The archive record needs the
exact object key and namespace. The normal backup schedule and retention must
never replace or prune that pinned copy while the agent is archived.

The first check is a read-only restore of a named offsite point with
`restore-test.py --inspect-only`. It checks the Knowledge registry and each
vault/database publication pair, then checks the Lossless database and files
it references. It reports counts and never starts a Gateway. A complete drill
also checks Knowledge search, evidence retrieval and access boundaries, plus
historical Lossless recall, on an isolated copy.

The first rollout is for paid Vultr bare-metal team servers. The console allowlist,
`box_archive_ids`, is empty by default. Apply the worker migration, advance
the trusted customer-file checker, and install and promote the reviewed worker
and gateway code before enabling a named box. In a production archive test,
confirm that the Platform action pins a verified recovery point, removes
only the named compute, and leaves the edge and the backup accessible.
Archive leaves subscription billing to the existing account flows.

An account Owner signs in with a passkey or a two-step code to request
Archive. On a new request, the agent stays up for 30 minutes. The
notification in Platform opens Cancel archive for that exact request.
Until the runner claims the request, cancellation takes effect at once.
Once the box is archived, the same link offers Unarchive.

For a named pilot test, an Arc Forge staff admin can start the backup early
after a fresh security-key sign-in. The staff API accepts
`POST /api/staff/high/accounts/<account>/claws/<box>/archives/<id>/fast-track`.
It records who skipped the wait for that request. The same backup checks
and the pilot's separate removal approval still apply.

The customer rollout also needs an email to the requester and the
responsible account owners, with the same authenticated undo link. It needs
a download of the verified archive that works even after the host is gone.
For routine customer requests, the approved service flow will start after the
wait and remove the server only after it verifies the exact recovery point.

For a named archive, the runner stops and disables the source Gateway, captures
without applying retention in a dedicated namespace, and inspects that same
object. It records the backup key and the source provider ID before planning
compute removal. A failed check leaves the host allocated. Nonempty worktrees on
the separate host filesystem require a verified additional backup before this
pilot can archive that server.

The operator apply prompt shows the one-host Archive plan. Approval records
its fingerprint. The runner builds a matching plan in its own provider job,
checks the source identity, and restores the pinned backup in scratch to
compare its contents with the stopped agent again. Provider removal requires
both the plan approval and that recovery check.

After the runner claims a request, Cancel archive closes any pending
customer-file change and verifies the original server before resuming it.
Cloudflare and the archive object stay available throughout.

Unarchive creates compute in the same box state and issues an IP-scoped storage
key for the new provider ID. It stages the pinned object and rechecks its
Knowledge and Lossless stores before starting OpenClaw. A failed restoration
keeps the archive and its original key available for retry. A restored generation
uses a separate SSH host pin. Machine operator enrollment and other host-local
credentials have their own recovery procedures.

## Import paths

| Source | Console button | Keys |
| --- | --- | --- |
| A backup of this box | Restore | Same box name, same keys |
| A backup of another box in the same account | Import | Target box name, its own keys |
| A stock OpenClaw backup file you upload | Import | Target box name; any key that does not come across is left behind and listed in the report |

One gateway job does all three, reusing `restore-test.py`:

1. `backup verify` the archive.
2. Safety backup of the target box.
3. `backup restore` into a fresh folder.
4. Role writes our box settings on top (users, sandbox, network, plugin list) and the box keys from custody.
5. Throwaway check on a spare port: `gateway status --require-rpc`, same agent ids.
6. Switch: stop the Gateway, move the restored state into place, `openclaw doctor`, start, checks.

A move to another box stops the source box first and uses
`--claim-namespace`, so two copies never share a backup folder or channel sign-ins.

## V0 import (Samuel, 17 November 2026)

The point: take a standard OpenClaw backup (stock `openclaw backup create`),
upload it, and see what is created. If secrets are left behind in V0, so be it.

1. Upload one `.tar.gz` made by stock `openclaw backup create`.
2. The import job verifies, restores into a fresh folder, writes our box
   settings and box keys on top, checks it on a spare port, then switches.
3. The console shows an import report, counts and names only, no values:
   agents, sessions, workspace files, skills, channels, plugins to install
   again, and what was left behind (for example keys whose values did not
   come across, or channel sign-ins that need a new pairing).

No key scan in V0. Plugin code is never in a backup; the report lists the
plugins to install again.

### How V0 import runs (built, off)

Samuel, 17 November 2026: the user asks their own OpenClaw agent to make
the file with stock tools, and the platform imports it as a new agent under
the Cloudflare sign-in. An imported agent lands in **its own box** (decision
card, 22:24 UTC): it fills a new or empty box. Stock OpenClaw restores whole
state only; merge into a box that already has an agent is gated upstream
(`docs/cli/migrate.md`, "Onboarding integration"), so that waits for V1.

```text
User's agent (stock CLI)        Console (Owner or Admin)         Worker (D1, R2)              Gateway                        Box
  agents list                     Import > copy the steps
  backup create --dry-run --json  choose the .tar.gz  --- parts (32 MiB) ---> imports/<box>/<ask>.tar.gz
  backup create --verify          Replace the agent   --- done ----------->  ask queued   <--- GET  platform-backup-runner
                                                                                         --- file --> imports/<box>  ---> import <box> main
                                  report (names only) <--- report -----------  done/failed <--- POST         restore-test.py --archive --switch
```

1. **The user's agent makes the file.** The Import dialog shows four steps
   to paste into the agent: `openclaw agents list` (one agent),
   `openclaw backup create --dry-run --json` (every part inside
   `~/.openclaw`), `openclaw backup create --verify --output
   ~/Backups/openclaw`, then the path and size. Stock commands only
   (`docs/cli/backup.md`, `docs/install/migrating.md`).
2. **Upload.** The browser sends the file to the export bucket in 32 MiB
   parts through the Worker (`/api/claws/<box>/import`), at most 5 GB. The
   ask is `uploading` until the parts are whole, then `queued`. One job at a
   time on a box; an upload left for a day frees the box.
3. **Runner.** `platform-backup-runner` takes the file to
   `/var/lib/platform-customer-gateway/imports/<box>` (root only) and runs
   `platform-customer-gateway import <box> main` (tags preflight,
   backup-jobs, config, backups, checks).
4. **Box.** The archive goes to `~/.arcforge-import`, outside the state
   folder. `restore-test.py --archive --switch`: safety backup offsite,
   stock `backup verify` and `backup restore` into a fresh folder, refuse
   unless exactly one agent and every part inside the state folder, move the
   other machine's paths (manifest `sourcePath`) to this box, keep the box's
   own `gateway` settings and widget port, throwaway check, then the switch
   (as restore, with roll back). The box takes the archive's agent id: stock
   OpenClaw cannot rename an agent. The id is kept in `~/.arcforge/agent-id`,
   and every later role run reads it. The config, backups and checks tags
   then write our settings, the box keys and our backup schedule on top.
5. **Report.** Counts and names only: the agent id, plugin names to install
   again (plugin code is never in a backup), channel names to check or pair
   again, or the reason it failed. The upload is deleted from the bucket and
   the gateway when the job ends; R2 deletes any left after 2 days.

Typed keys in the file (model keys, channel tokens) travel with it, as V0
accepts. No key scan in V0.

## V0 export (Samuel, 17 November 2026)

Export is the same mechanism in reverse: stock `openclaw backup create
--verify` on the box, then a short-lived download link to the plain archive.
Box keys are left behind (this pull request moves them out of the state
folder), and that is accepted in V0. The archive imports on any OpenClaw host
with stock `openclaw backup restore`, or back into the console with Import.

## How #1052 runs (built, off)

```text
Console (Owner or Admin)          Worker (D1, R2)                    Gateway                         Box
  Back up now / On / Off  ---> backup_requests row  <--- GET ---  platform-backup-runner ---> platform-customer-gateway
  Export                        (one open ask a box)    POST --->  (timer, every minute)        <mode> <box> main
  Download (one day)       <--- arcforge-box-exports <--- PUT parts (32 MiB) <--- export.tar.gz <--- backup create --output
```

- One ask at a time on a box. The Worker records it with an audit row; the
  gateway pulls it with the runner API token it already holds. No new key.
- Restore (Samuel, 17 November 2026): automatic restore is V1, not V0. In
  V0.5, Arc Forge support restores by hand for a customer, once the support
  lanes are built and tested. The console does not start a restore; the
  support lane will run this job: safety backup, `backup restore` of the named key into a fresh
  folder, throwaway check on a spare port, then the switch: `gateway stop`,
  the live folder to `~/.openclaw-before-restore`, the restored state in
  place, `doctor --fix --non-interactive`, `gateway start`, RPC check. A
  failure after the stop puts the old folder back. Then the role's config
  and checks tags write our box settings on top.
- Export: `backup create --verify --output` on the box, copied to the
  gateway, sent to `arcforge-box-exports` in parts, removed from the box and
  the gateway. R2 deletes it after 2 days; the link works for 1 day.

To turn on, one Deploy record, in order: apply `tofu/bootstrap` (the bucket
and its delete rule), then `tofu/console` with `box_exports = true`, then
`platform_backup_runner_enabled: true` for the gateway in a reviewed pull
request and its role run. Prove it on c0test: Back up now, Export and
Download, then Import of that export into an empty test box. Restore is
proven in the V0.5 support lane, not here.

## Build order

1. Prove what a backup holds: `backup create --dry-run --json` on c0test (paths only).
2. Keys file out of the state folder (this pull request).
3. Live routes for #1052.
4. Rebuild from backup: the switch is in the restore job. V0.5: Arc Forge
   support runs it for a customer through tested support lanes. V1:
   automatic restore in the console (Samuel, 17 November 2026).
5. V0 import: upload a stock backup file into its own box, then the import report (built, off). A backup of another box in the same account is next. 5 GB limit; no key scan in V0.
6. Move Arc to the team server with step 5 (#792). Twilio is a V1 addition, not on Arc now (Samuel, 17 November 2026).

Page: the Agent Backup and Import explainer in the project design library.
