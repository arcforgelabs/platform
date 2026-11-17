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
| Import a backup into another box | Not built |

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
Download. Restore is proven in the V0.5 support lane, not here.

## Build order

1. Prove what a backup holds: `backup create --dry-run --json` on c0test (paths only).
2. Keys file out of the state folder (this pull request).
3. Live routes for #1052.
4. Rebuild from backup: the switch is in the restore job. V0.5: Arc Forge
   support runs it for a customer through tested support lanes. V1:
   automatic restore in the console (Samuel, 17 November 2026).
5. V0 import: upload a stock backup file, or pick a backup of another box in the same account; then the import report. Size and OpenClaw version limits apply; no key scan in V0.
6. Move Arc to the team server with step 5 (#792). Twilio is a V1 addition, not on Arc now (Samuel, 17 November 2026).

Page: the Agent Backup and Import explainer in the project design library.
