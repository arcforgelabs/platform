# Managed plugin updates

A maintenance apply keeps the OpenClaw version already on the box.
An explicit OpenClaw update runs the native updater first. Its channel and
customer settings still control the runtime. Official plugins follow OpenClaw.
HubSpot and Bitwarden still come from the reviewed Platform source.

## One list for the fleet

[The catalog](files/managed-plugins.json) maps each independent plugin release
to the oldest OpenClaw release it supports. The role chooses the highest
reviewed stable version that fits each host. The native installer checks
the plugin API and package integrity. A beta before the minimum stable release
does not qualify. A newer trusted version stays installed.

The daily OpenClaw stable workflow checks ClawHub and opens a draft PR when
there is a new stable release. Review the exact publisher, source, API
range, capabilities and release notes. Keep older entries for older hosts.
A change in the publisher or a complex API range needs manual review.
The bot cannot deploy. A new catalog reaches boxes through their next
approved maintenance apply or OpenClaw update on an installed Platform release.
This does not schedule restarts or change maintenance agreements.

## What changes on the box

The role checks the installed package records before replacing anything.
It refuses duplicate IDs, unknown sources and inconsistent versions.
Backup, restore, import, and sandbox tests do not upgrade these plugins.
A check predicts the selection without installing. Initial installation
uses the reviewed capabilities. Replacements preserve enablement and
cannot accept additional permissions automatically.

The old npm Lossless 1.2.0 package moves to Martian Engineering's ClawHub
1.3.0 only when its recorded capability hash matches the reviewed pair.
OpenClaw requires consent for this change of registry. Both packages had the
same capability hash in the OpenClaw 2026.12.17 migration test. The role
checks the hash again after migration. If a later release is available,
the following maintenance job can advance from 1.3.0.

The role rechecks the installed record. A config write already restarts
the Gateway. For a plugin-only change the role requests one restart.
It checks service readiness and reads the native update history. An active
update, unavailable history or outstanding plugin work needs attention.
The history check is separate from a live use of each plugin.

## Recovery

Before rollout, keep the previous catalog, package versions and a verified
backup of plugin settings and data. If a release fails, pause wider rollout.
Review the affected box's package records and the last update report.
Use the approved service account for repair. Never run a command copied
from a report. Use the named plugin reload for a confirmed activation issue
or the native update repair workflow when needed. Recheck service health,
plugin activation and outstanding steps before resuming.

Reverting the catalog stops selection of a bad version. It does not
downgrade an installed package. Restore a compatible package and its data
together through an approved recovery job if a rollback is needed.

## Agent maintenance on isolated customer installations

The initial configuration loads agent-maintenance from a root-owned directory.
The agent can call agent_maintenance with action status, install or repair. Install and repair take a plugin ID. For example, request
`{"action":"repair","plugin":"parallel"}`. A repair reinstalls the pinned package through the running gateway.
A standalone offline registry rebuild and general doctor remain operator tasks. An offline gateway still requires operator recovery.

The approved set is the stock Parallel package matching core 2026.12.17 or
2026.12.20 and the managed Lossless Claw 1.3.0 release. Update the exact
integrity pins with reviewed releases. Unsupported cores and foreign records
stop package work. The isolated host browser is excluded. The tool checks
release metadata, passes the expected plugin ID and integrity to the native installer without enabling a disabled plugin,
then compares the installed receipt. A first install or missing-file repair of the pinned
Lossless release can acknowledge only its preapproved capability hash. A repair cannot approve a
capability change. Native policy blocks and consent checks remain in force.

A package receipt does not prove live activation. Verify the relevant tool or
context engine. If a call fails, inspect status before retrying. A write can
have succeeded before verification failed. Disable agent-maintenance in
plugins.entries to withdraw this tool. Repeat role runs on configured boxes
do not opt them in.

## Review installed plugin updates in chat

On a gateway with agent-maintenance enabled, ask for plugin updates. The
agent calls `agent_maintenance` with action `check_updates`. It cannot approve
an update. Gateway administrators and authenticated channel owners can also
run `/pluginupdates` directly. Send the following as separate chat messages.

1. Run `/pluginupdates review <installed-id>` to check one installed package.
2. Read the source, publisher, version change, pin, integrity and permission
   notes. The update will pin the selected release. An incomplete permission
   preview never grants additional capabilities.
3. Send the displayed `/pluginupdates approve <plan-id>` or
   `/pluginupdates cancel <plan-id>` from the same account and conversation.
   A new review replaces the prior plan. Plans expire after five minutes,
   a gateway reload or one use. Recheck after a change or an interrupted call.

Approval returns before the installer finishes so OpenClaw can reload the
active plugin registry. Wait for the follow-up result in the same chat.
If it does not arrive, check the installed version before trying again.
The gateway logs the outcome and any failure to deliver it.

The gateway uses the installed registry and native dry run for npm and
ClawHub packages. A pinned community ClawHub package may report current
even when a newer stable release exists. In that case the review checks the
publisher's release tag for an explicit pin replacement. The native installer
still enforces plugin identity, integrity, API compatibility, install policy and
capability consent. Bundled plugins follow core. Ambiguous owners, unknown
registries and local paths require operator review. The managed fleet catalog
and the older install and repair pins do not select chat updates.

The role refreshes code at the existing managed path on isolated customer
gateways. It preserves removed paths and disabled entries. No terminal,
elevated execution, sandbox exception or additional mount is required.
Check the gateway log for approval and outcome. Follow the recovery steps
above for an unverified write or pending activation.

### Public Maintenance release

On OpenClaw 2026.12.22 and newer, isolated gateways with the managed load
path use the Maintenance 1.1.0 ClawPack. The role verifies the approved SHA-256
and unpacks the public plugin and skill under the existing root-owned path.
A private entry point adds the pinned operations to the same tool and uses
the same lock as chat approvals. Earlier cores retain the compatibility entry
point. This rollout does not upgrade OpenClaw or opt a removed path back in.

When the package changes, the role activates it during the config restart or
restarts the gateway once if config is unchanged. Check the activation report
for the icon, skill eligibility and read-only update check. A restricted tool
policy can hide the tool. Preserve the restriction and use the authenticated
chat command. No chat approval or third-party update runs during verification.
To roll back, restore the preceding reviewed role and restart the gateway to
reload the original managed entry point.
