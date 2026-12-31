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
