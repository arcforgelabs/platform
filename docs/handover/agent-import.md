# Handover: agent backup, export and import

Status: 18 November 2026. This file is for the Arc session that takes over the
"Import an agent from a backup" work. It replaces the project thread of the
same name. The design is in
[docs/plans/agent-backup-import.md](../plans/agent-backup-import.md). Read
that file first. This page gives the state and the next steps.

## What is merged

| PR | What it does | Commit |
| --- | --- | --- |
| #1452 | Box keys out of every backup: `~/.openclaw/secrets.json` moved to `~/.arcforge/secrets.json` | d8fd10d |
| #1482 | Console Backups: on, off, back up now, export and a one-day download. Runner `platform-backup-runner`. Bucket `arcforge-box-exports` | 16a3cee |
| #1518 | Update OpenClaw from the console, as a job of the same runner (another thread) | 1e9bd9a |
| #1519 | `platform_backup_runner_enabled: true` for the gateway (another thread) | 544772a |
| #1522 | Import of a stock backup file into its own box | 005c53f |

## Samuel's decisions (17 November 2026)

- **V0 export:** a stock `openclaw backup create` archive. Box keys stay on the box, and that is accepted.
- **V0 import:** upload a stock backup and see what is created. Keys that the user typed travel in the file, and that is accepted. There is no key scan in V0.
- **The imported agent goes into its own box** (decision card, 22:24 UTC). Import fills a new or empty box. A merge into a box that already has an agent is V1, because upstream gates merge imports.
- **Restore:** not in the console in V0. In V0.5, Arc Forge support restores by hand, through tested support lanes. In V1, the console restores automatically. The console answers 501 to a restore ask, and the runner fails a restore ask.
- **Twilio:** a V1 addition. It does not go on Arc now.
- **The user's flow:** the user asks their own OpenClaw agent to make the file with stock tools. Then the platform imports it as a new agent under the Cloudflare sign-in.

## How import works (#1522)

1. **Import dialog.** On the Backups page, the dialog shows four steps for the user's own agent:
   - `openclaw agents list` (an import brings exactly one agent);
   - `openclaw backup create --dry-run --json` (every part must be inside `~/.openclaw`);
   - `openclaw backup create --verify --output ~/Backups/openclaw`;
   - report the path and the size of the file.
2. **Upload.** The browser sends the file in 32 MiB parts to `arcforge-box-exports` at `imports/<box>/<ask>.tar.gz`. The limit is 5 GB. The ask is `uploading` until the file is whole, and then `queued`. An upload left for one day frees the box.
3. **Runner.** `platform-backup-runner` gets the file from `GET /api/runner/backups/<id>/import` and saves it in `/var/lib/platform-customer-gateway/imports/<box>` (root only). Then it runs `platform-customer-gateway import <box> main` with the tags preflight, backup-jobs, config, backups and checks.
4. **Box.** `restore-test.py --archive <file> --switch` does these steps:
   1. a safety backup offsite;
   2. stock `backup verify`, then `backup restore` into a fresh folder;
   3. a refusal unless the file has exactly one agent and every part is inside the state folder;
   4. the paths of the other machine (manifest `sourcePath`) move to this box;
   5. the box keeps its own `gateway` settings and widget port;
   6. a throwaway Gateway check on a spare port;
   7. the switch: `gateway stop`, swap the folders, `doctor --fix --non-interactive`, `gateway start`, RPC check. A failure rolls back.
5. **Agent id.** Stock OpenClaw cannot rename an agent, so the box takes the agent id from the file. The id is kept in `~/.arcforge/agent-id`, and `tasks/identity.yml` reads it on every later role run.
6. **Report.** The console shows counts and names only: the agent id, the plugin names to install again, the channel names to check or pair again, or the reason for a failure. The console deletes the upload when the job ends. R2 deletes any object after 2 days.

## Turn-on state, and what to check first

The runner is turned on in code (#1519), but import cannot run live yet.

- **Runner.** `platform_backup_runner_enabled: true` is in `ansible/inventory/hosts.yml` from #1519. Find the activation Deploy record of #1519, and confirm whether its role run happened, and at which commit. The gateway runs the tool shelf of that commit. Import needs a role run at or after 005c53f.
- **Migrations.** The console D1 needs migrations 0010, 0011 (#1518) and 0012 (#1522). Check which ones are applied with `scripts/console/migrate.py`, through the documented console route.
- **Bucket.** Export and import need the `arcforge-box-exports` bucket (`tofu/bootstrap`) and `box_exports = true` in `tofu/console`. Check whether the bootstrap apply has made the bucket.

## Next step: one Deploy record

The steps that are not done yet go in one Deploy record (`docs/tracking.md`). Run them only through the manual gateway route in `docs/gateway-access.md`, and only with Samuel's go.

1. Apply `tofu/bootstrap`. This makes the bucket and its 2-day delete rule.
2. Run migration 0012, if it is not applied, and the other migrations that are missing.
3. Apply `tofu/console` with `box_exports = true`.
4. Do a gateway role run at or after 005c53f, so the runner and `platform-customer-gateway` know the `import` mode.
5. Prove the steps on c0test:
   1. Back up now.
   2. Export, then Download.
   3. Import that downloaded file back into c0test. It is a stock archive with one agent.
   4. Make sure that the report shows the agent id, and that the box answers after the import.
   5. Then import a real stock archive from another machine (for example, Samuel's own OpenClaw) into an empty test box. This step proves the path move from `sourcePath`.
6. Record the result and close the Deploy record.

## Limits and known gaps

- An import must have one agent, and all of its parts must be in the state folder. A workspace or config outside `~/.openclaw` is refused in V0.
- Plugin code is never in a backup. The report lists the plugins to install again.
- Channels with ratchet state (WhatsApp) may need a new pairing. Stock restore is time travel.
- Only the fake CLI has tested the import. No real archive and no real box have been used yet.
- If the source machine had its own backup schedule or storage location in its config, that config comes along. The backups tag adds our schedule again with `backup enable`, which replaces the job.
- `test-internal-profile.py` and `test-internal-role-schema.py` fail on main in a cloud container because of the environment, not because of this work.

## Next after the turn-on

1. **V0.5 support restore lane.** Support runs `platform-customer-gateway restore <box> main <key>`. Write the runbook and test it on c0test.
2. **Import from another box in the same account.** Pick a backup of box A, and import it into an empty box B (`--claim-namespace`, and stop the source first). Plan doc, "Import paths".
3. **Explainer page.** The design library page "Agent Backup and Import" (artifact Ee3rNYmYohe5va6nG4zo7r; source `/mnt/project-files/agent-import/src/page.html`) is from 17 November 02:31. It does not show the restore change or the import flow.
4. **Move Arc to the team server (#792)** with the import. Twilio comes later, in V1.

## Rules that apply here

- Follow the [Platform review and proof policy](../../AGENTS.md#review-and-proof) for PRs.
- A live change needs a Deploy record and Samuel's go.
- Never print a secret.
- Keep a downloaded or uploaded archive off chat and logs: it holds the user's agent data and typed keys.
