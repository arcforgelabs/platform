# ClawHub releases

Follow the [release instructions](../../extensions/README.md#update-an-existing-clawhub-plugin).
Use only the existing package names. Keep approval records private.

Before handover, leave Platform publishing off. Check for pending submissions
and save each current trusted publisher rule. Preview all six packages on main.
Pause requests in Core before moving the rules. Verify each new repository ID,
workflow and environment in ClawHub before enabling Platform. Keep Core available
until the transfer has been verified.

To roll back, pause Platform requests and resolve any pending submission.
Restore each affected package's saved Core rule and read it back before
resuming in Core. A failed run can still have published a version.
Check ClawHub before retrying. Never resubmit a published version.

## Track publication outside GitHub Actions

Run one copy of the checker on an operator machine with Python 3.11 or later,
GitHub CLI and Octopool. Use the operator's own approved account. It needs
Actions log read access, deployment read and write access, and issue creation
access to Platform. The checker never receives the publish token.

Schedule this command every five minutes with a persistent private directory.
Set the first run ID to the oldest submission you want to track. Use a single
writer for the directory and keep it when upgrading.

```sh
python3 -B extensions/release/watch.py /var/lib/arcforge-clawhub-watch --first-run 53051048568
```

Each invocation checks recent main-branch releases, connects the upload
job to its GitHub deployment, and saves submission IDs locally. It also
checks unresolved submissions from previous runs. Stop the timer before
moving the records to another machine. Restart it after the move. Discovery
requires retained Actions logs and covers the most recent 100 runs.

- **Pending** means ClawHub is checking the exact attempt. The deployment
  shows the latest result after the next local check. GitHub's initial job
  result alone does not prove publication.
- **Success** requires the public version, SHA-256, source commit, repository,
  path, workflow and run to match the approved package.
- **Failure** requires a failed ClawHub attempt with the same ID. The checker
  opens one issue and marks the deployment failed. It never retries uploads.
- If a network request fails or an identity changes, inspect the checker
  log. The next pass retries reads. For an uncertain issue creation, check
  GitHub for the run number. The checker reuses the matching issue and
  refuses to submit another one while the outcome is uncertain.
