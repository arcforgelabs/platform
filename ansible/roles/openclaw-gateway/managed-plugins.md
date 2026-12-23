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
