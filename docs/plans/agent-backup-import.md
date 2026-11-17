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
| Console Backups page, Export button (`ui/src/lib/backups-api.ts`) | Demo only |
| Live routes (#1052) | Not built |
| Rebuild a box from its newest backup | Not built |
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
| An archive file from outside | Import | Target box name; typed keys found in clear files move into the stock secret store |

One gateway job does all three, reusing `restore-test.py`:

1. `backup verify` the archive.
2. Safety backup of the target box.
3. `backup restore` into a fresh folder.
4. Role writes our box settings on top (users, sandbox, network, plugin list) and the box keys from custody.
5. Throwaway check on a spare port: `gateway status --require-rpc`, same agent ids.
6. Switch: stop the Gateway, move the restored state into place, `openclaw doctor`, start, checks.

A move to another box stops the source box first and uses
`--claim-namespace`, so two copies never share a backup folder or channel sign-ins.

## Build order

1. Prove what a backup holds: `backup create --dry-run --json` on c0test (paths only).
2. Keys file out of the state folder (this pull request).
3. Live routes for #1052.
4. Rebuild from backup: add the switch to the restore job.
5. Import, both sources in the first release (Samuel, 17 November 2026): a backup of another box in the same account, and an uploaded outside archive. An upload gets extra checks first: size and OpenClaw version limits, a scan for keys in clear files (moved into the stock secret store), and the box sandbox from the first start.
6. Move Arc to the team server with step 5 (#792). Arc's Twilio key is typed into Arc (Samuel, 17 November 2026), so it travels in Arc's backup.

Page: the Agent Backup and Import explainer in the project design library.
