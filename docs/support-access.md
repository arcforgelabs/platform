# Staff support access

How Arc Forge staff get into a customer account or box. Samuel set the
direction on 24 November 2026. Picture page:
https://claude.ai/artifact/7EJH49BNXuxH9aHDe4avqW

## Today

- The web door of a customer box (Cloudflare Access) admits only members of
  the box's own account (`tofu/modules/gateway-edge/access.tf`). Staff have
  no standing access.
- Secure Shell support opens only while a box Owner or Admin grants it, for
  at most 7 days (#991, #1555, lane #1534). The box refuses support
  certificates after the end.
- Citadel staff can ask for access. Sign-in as a customer is out of scope.

## Reef channel diagnostics (off by default)

The first RPC check is separate from SSH, pairing and the online light.
The Console switch and the gateway timer are independent and start off.
Existing support levels must never stand in for it.

1. The Console must verify the current box owner or admin and record a
   timed customer grant for `support.channels.status`. Use a fresh grant
   UUID for every replacement. A support request names the verified Staff
   subject, current account, box ID, action, grant UUID and a fresh job UUID.
   Limit the job to 60 seconds and the remaining grant lifetime.
2. The runner [admission check](../ansible/roles/gateway-runner/files/reef_diagnostics.py)
   needs a durable Console claim that consumes the exact issued job once,
   even on timeout. Read current ownership, membership and authorization
   independently of the request. Record the named actor and outcome.
   Bind the destination independently through pinned deployment inventory.
   A closed grant blocks pickup and result retrieval. During the call the
   gateway polls for revocation and closes its SSH client on failure.
   A delivered result may remain visible until the next refresh.
3. Only after admission, the trusted runner can invoke the
   [local helper](../ansible/roles/openclaw-gateway/files/support-diagnostics.py)
   as the box service user with a role-controlled CLI and no job arguments.
   The helper follows the device job's loopback pattern. The password has
   full local power. Never expose it, the CLI environment or raw output.
   Allow no browser-provided method, inputs or target. Do not enable HTTP admin.
4. The helper reports a state and UTC milliseconds. Mixed or uncertain
   accounts report unknown. A late result, changed grant or unavailable
   roster must withhold the reply. Ending access cannot undo a call already sent.

Before activation, prove the installed client and disabled-probe response,
one-use claim under contention, time limits, cancellation, and refusal on
the wrong account or box. Use a separate test fixture. Leave Arc unchanged.

### Trial steps for #2128

1. Record the reviewed main commit and installed gateway source. Check the
   Console database in use. Apply [0042 on D1](gateway-access.md#reef-console-d1-update-0042) or 18 on PostgreSQL
   through the normal migration job. Confirm the three rpc tables before
   enabling the Worker. Install the reviewed bundle with diagnostics off.
2. Review the gateway role plan for that same source. Stop on unrelated
   permissions or changes to other boxes. Check the existing deployment
   host key for the approved Reef box, owner mapping, runner service identity, and that
   the installed gateway and tools both match the approved source.
3. Enable platform_reef_diagnostics_enabled for the gateway timer and
   reef_diagnostics for the Console through reviewed changes. Verify the
   timer can poll and that no job starts without a fresh permission.
4. In Reef settings choose **Allow for 15 minutes**. From the staff account
   page choose **Check channels**. Record the single claim, named staff
   subject, result state and time. Check denial for a non-member and after
   **End diagnostics**. Verify that a repeated claim fails. Never record
   message data or tokens. Leave existing SSH sessions and grants alone.
5. To stop, end the grant, turn both switches off, confirm the timer is
   stopped and no service is still running. Keep the audit rows.

## Rules

1. Each staff person uses their own Arc Forge sign-in. There is no shared
   support account. A grant goes to a support role, and the role goes to
   named people. Every log line, Activity row and box action names the
   staff person, never the customer.
2. Narrow by default. A grant names one level and one scope.
3. An agent never opens the deep lane or a breakglass. Only a human
   YubiKey touch approves those.

## Lanes and levels

| Lane   | Level           | Scope   | What it gives                                                    |
| ------ | --------------- | ------- | ---------------------------------------------------------------- |
| Mirror | `console.view`  | account | The account's console, read-only. No box door.                   |
| Mirror | `box.user`      | box     | The same permissions as a User of the box.                       |
| Mirror | `box.admin`     | box     | The same permissions as an Admin of the box.                     |
| Mirror | `account.admin` | account | Admin across the account. Never grant, owner or billing changes. |
| Mirror | `account.owner` | account | Owner across the account. Never grant, owner or billing changes. |
| Deep   | `box.shell`     | box     | Secure Shell as the support user.                                |
| Deep   | `box.root`      | box     | Root on the box. No customer role has it.                        |

## Keys (sources)

| Source       | Who starts it                                                 | Ends                     | Limits                                                         |
| ------------ | ------------------------------------------------------------- | ------------------------ | -------------------------------------------------------------- |
| `customer`   | Box Owner or Admin                                            | End date, at most 7 days | Never `box.root`                                               |
| `standing`   | Customer, or staff in Citadel with step-up and an Owner email | When turned off          | Mirror lane only; never `account.owner`                        |
| `self`       | Staff, deep lane only                                         | At most 8 hours          | Gateway job with a YubiKey approval for each session           |
| `breakglass` | Staff Admin, no customer grant                                | At most 4 hours          | Gateway job with a YubiKey approval; only the person who asked |

Standing access has one big switch for the whole account and an on or off
override per box.

A breakglass opens at once by default. An account can set a wait time for
extra security (0 to 1,440 minutes). The standard is no wait.

## Alarms

| Event                                                      | Alarm                          |
| ---------------------------------------------------------- | ------------------------------ |
| Breakglass, any level                                      | Critical page and Owner email  |
| `account.admin`, `account.owner` or `box.root`, any source | Critical page, even on purpose |
| A box door opens (`box.*`)                                 | Owner email and log            |
| `console.view`                                             | Log                            |

Pages come from the gateway's own journal line (`source="journal"`), a
Wazuh rule on breakglass group changes, and a 5-minute reconcile of group
members against grants. They use log lines only, so they add no metric
series.

## Build order

Nothing here is deployed. Each deploy needs its own journal and
Samuel's order.

1. Grant record and rules: `ui/worker/support-grants.ts` (#1763).
2. Console storage and routes: `ui/worker/routes/support-access.ts`. (This
   change.) A box Owner or Admin sets `box.user` or `box.admin` on one box;
   an Owner sets `console.view`, `account.admin` or `account.owner` on the
   account, and the big standing switch for every box. The UI dialog and
   the console view allowlist role come next.
3. Keycloak and edge: `/support-access/<box>/<level>` groups for the
   console client; `/breakglass/<box>/<level>` groups for a new
   gateway-only client; one support rule per box web door that requires a
   hardware-key sign-in.
4. Gateway: the `users` job reads grants; a gateway timer closes them,
   revokes the Access session and removes device pairing; `breakglass` and
   `self` modes behind the YubiKey approval route.
5. Grafana: the alarm rules above.

## Storage

The console writes grant lines only. It never changes a group membership.

- A box grant is a value of the `support_grants` attribute on the box's
  Organization group `boxes/<box>`. An account grant is a value of the same
  attribute on the Organization.
- One line per grant: `1|level|source|until|at|approver uid|reason`. The
  scope comes from where the line is stored. One line per level: a new
  grant for a level replaces the old line.
- Only `customer` and `standing` lines are stored there. The console can
  write these attributes, so the gateway ignores any other source in them.
  Self-grants and breakglass state live only on the gateway.
- The gateway `users` job is the one writer of support group memberships.

Proved on Keycloak 26.8.1 (local container, 24 November 2026):

- An attribute value holds at most 255 characters. Many values are allowed.
  So a reason is at most 100 characters.
- A fine-grained group permission on a parent group does not cover its
  child groups. Adding a member also needs a Users permission. This is why
  the gateway, not the console, writes memberships.

Open proof: whether Cloudflare Access matches one value in the
`group_paths` array claim. A read-only box mirror needs the OpenClaw
observer role set with `users.setRole`, so it comes after `box.user`.

Known gap: the shared support account has `operator.admin` on every box today.
The design removes it from customer boxes.

## One fixed team server Git repair (source only)

Replace `TEAM_ID` with the pinned team server ID from the private inventory in every command, route and client name below.

This action is not a support pilot or a `box.root` grant. It opens no shell.
Samuel remains the named holder through his existing private staff identity.
The managed machine certificate and build SSH key supply transport only.

The maintained holder is `keycloak_user.staff["samuel"].id` in
`tofu/staff-keycloak`. The dedicated device client is `openbao-git-repair`.
Its signed claims name that holder and only `TEAM_ID/git-repair`.
OpenBao validates the issuer, ES256 signature, audience and client on the
separate `jwt-git-repair/TEAM_ID-git-repair` route. The installed sign-in owner
compares the authenticated private subject with the signed configured holder.
No email, public identity, caller UUID or `staff-approve` policy supplies authority.
The short-lived authentication token has only self-revocation rights.
The owner revokes it before opening the existing one-use operation window.
The approval ID is the actual OpenBao login request ID, not a caller label.

### Installation and live proof

An operator must first deploy reviewed main source through the existing owners.
Source tests neither install these commands nor qualify a production identity.

1. Apply `tofu/staff-keycloak` through its existing attended private admin route.
   Review only the dedicated client, mapper and nonsecret entitlement output.
   Do not add `support-deep` or any generic root membership.
2. Run the existing OpenBao staff setup from that reviewed source.
   This configures only the separate authentication role and self-revocation policy.
   Keep its existing recovery ceremony and admission checks.
3. Install the full gateway role at the same reviewed main SHA.
   Keep the exact source-install YubiKey gate and activation receipt.
   A tool-shelf update alone cannot install the selector or sudo rules.
4. Refresh the installed operator client and private delivery helper through their
   existing host owner. Keep the existing machine identity and gateway host pin.
5. Qualify the live staff flow with Samuel's YubiKey and a non-holder refusal.
   Prove actual private link delivery, fresh passkey authentication and token revocation.
   Keep every existing runtime refusal. Source support does not override one.

No package command ran on the team server during source development.
The installed OS, Git version, archive candidate and wrapper remain unverified.
The read-only command below supplies those facts through the admitted route.
Missing stock `python3-apt`, official metadata, rollback package, managed service,
source activation or host identity causes a refusal, not a fallback installation.

### Exact wires

Use the installed `operator-client.request` library and its owner-installed JSON
configuration. These are wire strings, not shell commands.
Replace `SHA` with the full reviewed main commit. Replace `PLANID` with the
64-character `plan_id` from the check. `JOURNAL` names an existing open journal.

```text
support-git-check TEAM_ID SHA
job-start in JOURNAL sitting - PLANID | support-git-repair TEAM_ID SHA PLANID
job-start in JOURNAL support-git-repair TEAM_ID SHA PLANID
```

Deliver the sitting's approval privately through the installed helper:

```text
arc-operator-deliver --job SITTING_JOB_ID --path TEAM_ID/git-repair
```

Compare the code and the client name, `TEAM_ID fixed Git repair - Samuel only`.
The page does not independently prove the source or job: check the private
message's exact wire and plan digest too. The agent controls that message.
No new trusted display or approval service is introduced here.
A Git repair must have its own sitting. Mixed key or operation lists are refused.
The sitting closes as soon as its one turn is consumed.
The action grant closes with the detached operation's terminal receipt.

The check reads installed code and the trusted Ubuntu package cache for rollback.
It also reads signed metadata from the fixed `git-core/ppa` authority approved by Samuel.
This is the PPA listed on [Git's Linux install page](https://git-scm.com/install/linux).
Only Ubuntu noble, amd64 Git and architecture-independent Git manuals qualify.
The check writes only automatically removed private temporary metadata files.
It does not download packages, change apt configuration or update system package lists.
Its receipt binds candidate and rollback versions, filenames, sizes and SHA-256 hashes.
The digest also binds the source, pinned instance, OS, apt configuration,
normal managed Git wrapper bytes and service PATH hash.
No global PPA entry, trusted key, pin or apt package list is installed.
The plan expires after 30 minutes. Another check refreshes only an unconsumed plan.

The repair rechecks these choices before spending its exact one-use turn.
It retains verified rollback packages before installing anything.
It downloads only the approved `git` and `git-man` files from fixed HTTPS endpoints.
Rollback bytes come from `archive.ubuntu.com/ubuntu/` using trusted Ubuntu filenames and hashes.
The configured mirror hostname does not select the download host.
Candidates come only from `ppa.launchpadcontent.net/git-core/ppa/ubuntu/`.
It tests the extracted candidate with `--no-lazy-fetch --version` first.
The apt simulation must upgrade and configure exactly those two local files, with no removal.
Any missing action, different version or additional package causes a refusal.
The install uses those same verified local files, `--only-upgrade`, `--no-download` and `--no-remove`.
A stock apt `Pre-Install-Pkgs` version 3 hook checks the actual transaction under apt locks.
It requires exactly two unpack actions and two configure actions before any dpkg effect.
The hook checks package names, architectures, old and new versions, archive paths and hashes.
A pending unrelated configure or removal causes refusal, including changes after simulation.
Pending configure and trigger sweeps are disabled for this invocation only.
`DPkg::Selection::Remove::Approved=false` retains the checked explicit configure list instead of a pending sweep.
Every dpkg call receives `--no-triggers`, so unrelated trigger scripts cannot run implicitly.
Trigger activations can remain pending for the normal package owner; this action never drains them.
These options neither disable apt locks nor change global configuration.
It never upgrades the full OS, adds a repository or restarts unrelated services.

The [stock apt protocol](https://github.com/Debian/apt/blob/6d98bc854e5e6d2f5d288bed4f6800146d446153/doc/apt.conf.5.xml)
defines the version 3 fields and aborts apt when a hook fails.
The [apt execution source](https://github.com/Debian/apt/blob/6d98bc854e5e6d2f5d288bed4f6800146d446153/apt-pkg/deb/dpkgpm.cc)
expands pending package actions before the hook, but omits package-less sweeps from its protocol.
This is why the repair disables those sweeps as well as checking the hook.
Stock `dpkg(1)` defines `--no-triggers`: it records activations without running implicit trigger scripts.

The final check runs `git --no-lazy-fetch --version` as the actual `openclaw`
service account, through the normal wrapper selected by the live service PATH.
It does not restart OpenClaw or alter customer files.

Both ends retain a durable, action-wide consumed intent before effects.
A timeout, disconnect, partial result, new plan or different source cannot reset it.
Retain the original job ID and inspect its journal. Never automatically retry,
clear the intent, downgrade packages or restore a previous credential state.
Rollback packages are recovery material, not approval for an automatic rollback.

### Evidence after a consumed repair

Use the same exact wire, `support-git-check TEAM_ID SHA`, after a failed or uncertain repair.
There is no new selector, operation argument or caller path.
The controller derives the operation from its consumed action intent and original retained plan.
It checks custody, the plan digest, the original source and the pinned instance binding.
It also checks any retained controller result against that operation's receipt.
The target checks both consumed intents before it inspects operation artifacts.
An expired plan can supply evidence only. The check never renews a consumed plan.
The diagnostic is outside the snapshot and plan digest.
The original plan, intents and results stay unchanged, including across a new source.
Replay remains blocked. No diagnostic result claims a new approval.

The diagnostic reports only fixed labels and the three named package versions.
It reports installed status and hold state for Git, Git manuals and libcurl3t64-gnutls.
Unrelated pending configure and trigger states appear as counts, never package names.
Artifact labels distinguish missing, unsafe or different, hash-verified and control-verified files.
The extraction label proves directory presence only, not a passed feature test.
At most four retained archives qualify, each no larger than 32 MiB.
Archive reads use no-follow opens, custody checks and bounded hashing.
The diagnostic never invokes apt or a package simulation; `simulation` always reports `not-run`.
Even an apt simulation can execute inherited installation hooks.
An exact candidate control requirement can show whether installed libcurl meets its minimum version.
Other dependency grammar reports no requirement comparison.

The diagnostic does not fetch metadata or packages, extract files, run extracted code, or call ldd.
It creates no lock or file and changes no package, hold, configuration, intent or result.
It collects command output within byte and time limits and discards stderr.
Retained evidence is collected before the ordinary observation fetches signed metadata.
If observation fails, the response includes an allowlisted `observation_failure` label and retained evidence.
It includes no snapshot or plan ID and sets `eligible` to false.
A consumed operation is never eligible, even when observation succeeds.
The ordinary unconsumed check keeps its existing response and behavior.
Source fixtures do not identify the cause of a production failure.

### Fixed public key custody

The reviewed worker embeds its public keyring, so the remote payload is self-contained.
There is no runtime key download or authority from a customer-supplied URL.
The [Launchpad API](https://api.launchpad.net/1.0/~git-core/+archive/ubuntu/ppa)
reported current signing fingerprint `F911AB184317630C59970973E363C90F8F1B6217` on 8 December 2026.
The matching public key came from the [Ubuntu keyserver](https://keyserver.ubuntu.com/pks/lookup?op=get&search=0xF911AB184317630C59970973E363C90F8F1B6217).
Launchpad also signs with legacy same-PPA fingerprint `E1DD270288B4E6030699E45FA1715D88E1DF1F24`.
Its [public key](https://keyserver.ubuntu.com/pks/lookup?op=get&search=0xE1DD270288B4E6030699E45FA1715D88E1DF1F24)
is bundled only to verify that second signature; the current signature remains mandatory.
Stock `gpgv` verifies InRelease before stock `apt_pkg` parses it.
The signed release binds the compressed Packages index by SHA-256 and size.
That index binds each selected package by SHA-256, size, filename, version and architecture.
Downloads refuse redirects and proxies and use fixed hosts with TLS verification.
Metadata has 20-second transfer limits, a 128 KiB release limit and a 1 MiB compressed index limit.
Decompressed metadata is limited to 4 MiB; each package is limited to 32 MiB and 90 seconds.
The release date must be within 90 days, with at most ten minutes of clock skew.
An earlier Valid-Until expiry also causes refusal.
Key rotation requires a reviewed worker change and the exact-source installation gate.
The host must already have stock Python apt bindings, `gpgv`, apt and dpkg tools.

Each terminal receipt records the authenticated staff subject, holder, real
approval ID, exact wire hash, source, plan and closed grant.
It explicitly reports `critical_alarm: delivery-not-verified` and
`owner_notice: delivery-not-verified`. These are delivery failure receipts,
not claims that a page or email was sent. The operator must deliver the
critical page and Owner notice through the existing support process and
record its evidence in the same journal. Do not close operational delivery
as complete while those notices or the host result remain unverified.
