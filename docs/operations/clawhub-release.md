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

The private Arc Forge ClawHub Monitor App on Platform reads Actions and
writes deployment statuses and issues. It cannot upload packages. The
gateway checks GitHub every five minutes and contacts ClawHub for unresolved
submissions. No public listener, personal token or waiting runner is needed.

Install the full gateway role on prod-forge-gateway through the attended
route for #3219. Its platform-clawhub-monitor.timer skips runs until the
dedicated key exists. With no submissions in flight, pause the old timer
just before installing the key. Send the App PEM on private stdin through
the hardware SSH launcher to `sudo -n /usr/local/sbin/place-key clawhub-monitor.pem`.
Complete the existing staff approval. Keep the PEM out of command arguments,
logs and Git. Record the rotation date in the secret register.

The service runs as a dynamic user with one systemd credential. It revokes
the short-lived installation token at exit. The first pass verifies Xero
2026.12.11 again without resetting it to pending. Check deployment 8995049778
for a success from arc-forge-clawhub-monitor[bot] ending in (gateway) before
removing the workstation timer. Confirm subsequent passes leave it unchanged.
Keep /var/lib/platform-clawhub-monitor across upgrades. Discovery covers the
100 newest main release runs with retained Actions logs. Do not run two
writers. To roll back, set platform_clawhub_monitor_enabled to false in a
reviewed role cut or suspend the App installation, reconcile pending records
and reported issues, then resume the previous timer if needed.

- **Pending** means ClawHub is checking the exact attempt. The deployment
  shows the latest result after the next gateway check. GitHub's initial job
  result alone does not prove publication.
- **Success** requires the public version, SHA-256, source commit, repository,
  path, workflow and run to match the approved package.
- **Failure** requires a failed ClawHub attempt with the same ID. The checker
  opens one issue and marks the deployment failed. It never retries uploads.
- If a network request fails or an identity changes, inspect the checker
  log. The next pass retries reads. For an uncertain issue creation, check
  GitHub for the run number. The checker reuses the matching issue and
  refuses to submit another one while the outcome is uncertain.
