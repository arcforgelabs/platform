# customers

One file per customer OpenClaw Gateway, `<client id>.yaml`. A pull request
that adds a file is the whole request for a new Gateway (platform#117):
`tofu/customers` builds the Cloudflare, R2 and Linode side (no Tailscale: customer hosts are reached through their own tunnel, platform#986), and
`ansible/playbooks/openclaw-gateway.yml` sets up the host.

## Names (platform#514)

### Retired test box: c0test

Samuel retired `c0test` on 5 December 2026. Its customer file is removed.
Current source no longer declares its VPS, tunnel or access apps.
The empty backup bucket has its own protected resource in the shared state.
The ID stays reserved and must not be reused.
The `shared_state_boxes` entry records its old state location; it does not create a box without a customer file.

This source change does not delete live resources or edit retained state.
Samuel confirmed VPS deletion and showed the empty bucket on 5 December 2026.
Keep `c0test-gw-backups` itself.
Do not run an unattended shared-state apply for this removal.
The bucket move in `tofu/customers/retired-c0test.tf` preserves its protection.
Reconcile the remaining resources and state through a separate reviewed operation.
Old installed snapshots still contain the old definition. Do not use them to recreate this box.

#### Final retirement ledger (Deploy 1515)

Use only the installed operator route on `prod-forge-gateway`. Record the
job and source in Deploy `2026-12-05-c0test-final-retirement`.

| Scope | Decision and evidence |
|---|---|
| Customer network and access | Preview the 14 address/ID pairs from [inventory 1515](https://github.com/arcforgelabs/platform/issues/1515#issuecomment-7471237735). Hold all deletes until Samuel releases this exact list. |
| Local tunnel secret | Remove only `module.gateway["c0test"].random_bytes.tunnel_secret` from state with the retired tunnel. This has no remote object. Never print its value. Hold this removal with the remote deletes. |
| Linode 110786270 | Already absent. Do not recreate or issue a delete. Only its verified refresh removal may appear. |
| Backup bucket | Keep `c0test-gw-backups` with the same ID; move only its state address. No object or bucket operation. |
| Customer outputs | Remove only the c0test entries from `gateways` and `host_secrets`. Keep the shared build token unchanged. |
| Golden Test organization and memberships | **Held for Samuel's final yes and a gateway slot.** Follow [the two-step account removal](#golden-test-account-removal). Keep Samuel, `internal_account_owner`, `application_staff` and the Arc Forge organization. |
| Router tenants, policies, grants and issued client keys | **Blocked.** Snapshot job `20261207T034743Z-b2c303c4` counted 9 policies, 4 tenants and 11 grants. It did not prove ownership of issued keys. Require exact IDs, issuer and references from other tenants; keep all unknown or shared keys. |
| Bucket credentials | **Keep.** No exclusive ownership or absence of other users is proved. Do not revoke a key because the bucket is empty. |

1. Compare the **whole role** at installed source and the proposed full main SHA.
   Review unrelated changes with their owners before executing candidate code.
   Use the normal hardware-approved `role-check SHA`, inspect the actual diff,
   then `role-run SHA`. Require successful installation and snapshot verification.
   Do not use `tools-run` to probe the source floor. Installing old reset code
   does not request a reset.
2. Run `1515 c0test-retire-plan SHA`. This keeps Samuel in the shared support
   group and holds the installed WARP labels with `c0test_retirement=true`.
   It changes no shared record or permanent access policy. The owner sets this
   value for preview, saved-plan apply and completion. The strict guard still
   refuses any shared change. Normal WARP plans keep
   the desired labels; this route does not apply their separate update.
   Review the returned ID, all 14 records,
   the one local tunnel secret removal, both output changes and the same-bucket move.
   A refusal is not a clean plan.
3. **Stop.** Only after Samuel releases the exact list, use the native hardware
   sitting for `1515 c0test-retire-apply SHA PLANID`. Do not substitute a
   regenerated plan, manual delete, state forget or old reset command.
4. Record the result and remaining blocked rows. If apply stops, treat effects
   as unknown until reconciled. Do not replay it.

#### Golden Test account removal

Keycloak 26.8.1 [removes every member first](https://github.com/keycloak/keycloak/blob/26.8.1/model/jpa/src/main/java/org/keycloak/organization/jpa/JpaOrganizationProvider.java)
when it deletes an organization. A managed member loses their whole login.
An unmanaged member loses only this membership. So empty the organization
first, prove it is empty, then delete it.

Run each command as the hardware operator on `prod-forge-gateway`, from the
installed main commit, under Deploy 1515. Do not run a full realm apply.

1. In the signed-in Console browser, open `/api/staff/accounts/c235hc` and
   `/api/staff/accounts/c0test`. The Staff page does not show person IDs.
   Record Samuel's `uid` and `role` on `c235hc` privately. Every `c0test`
   member must be a person you expect. In the private Keycloak admin console,
   check that realm `arcforge` has one organization with alias `c0test`.
   Record its ID, and check that it has no linked identity provider.
2. `sudo -n platform-tofu destroy-target tofu/keycloak 'keycloak_organization_memberships.golden_test[0]' SHA`.
   Provider 5.10.0 [skips managed members here](https://github.com/keycloak/terraform-provider-keycloak/blob/v5.10.0/provider/resource_keycloak_organization_memberships.go),
   so this step cannot delete a login.
3. Open both addresses again. **Stop** unless `c0test` has empty `members`
   and `invitations`, and `c235hc` still lists Samuel with the same `uid`.
   Keycloak returns an empty list when the Console may not view people, so
   the second check proves the first. A person still there may be managed.
4. Straight after step 3, run
   `sudo -n platform-tofu destroy-target tofu/keycloak 'keycloak_organization.golden_test[0]' SHA`.
   Before you type yes, check that the plan shows alias `c0test` and the
   organization ID from step 1. Each command refuses a plan that is not
   exactly that one delete.
5. Check Samuel's sign-in, and the same `uid` and Owner role on `c235hc`.
   Check that the Staff page no longer finds `c0test`.

`cggeyr` (Runner Takeover Pilot) is not retired. The runner pilot (#2059)
is fixed to that account. Keep it until the pilot owner releases it.

### Client IDs

The file name is the client ID: `c` and five Crockford base 32 characters
(0-9 and a-z without i, l, o and u), random, for example `c7k2mq`. It says
nothing about the client. Make one with `scripts/customers/client-id new`, never by
hand, and never change it. Every name takes the ID, and only this file
holds the client's real names (`display_name` and `legal_name`):

| Thing | Name |
|---|---|
| Linode, OS host name | `prod-gw-<client id>-<instance>`, for example `prod-gw-c7k2mq-01` |
| Firewall | `prod-gw-<client id>-<instance>-fw` |
| Addresses | `<client id>.arcforge.space`, `<client id>-widgets.arcforge.space`, `<client id>-ssh.arcforge.space` (SSH through the tunnel, build service token only) |
| Access | group and policy `<client id> staff`, app `<client id> OpenClaw` |
| Tunnel | `<client id>-gw` |
| Backup bucket | `<client id>-gw-backups` |
| Linode tags | `customer`, `env:prod`, `role:gw`, `client:<client id>` |

`gw` is the role code for an OpenClaw Gateway, the only client role today.
The instance starts at `01`. A replacement is built as the next instance
beside the old one; the old one is deleted after the new one passes its
restore test (platform#486):
`sudo -n platform-customer-gateway restore-test <client id> main`.

Find a client from an ID, or an ID from a name, with
`scripts/customers/client-id whois <client id or part of a name>`. It searches
`display_name` and `legal_name`, not `agent_name`: name a client by its business name. In chat, write the
ID; add the display name only in private threads.

```yaml
# customers/c7k2mq.yaml
form: 1                        # the form of this file (docs/code-data-contract.md)
id: c7k2mq                     # the same as the file name
display_name: Acme Pty Ltd     # the name we use in chat; only here
legal_name: Acme Holdings Group Pty Ltd  # optional: the registered company name; only here
login: email_code              # email_code, or arcforge (Arc Forge sign-in, tofu/keycloak); google or microsoft later
staff:
  email_domain: acme.com.au    # or emails: [a@acme.com.au, b@acme.com.au]
support_email: support@example.com  # Arc Forge support: administrator in OpenClaw, 8 h in Access
agent_name: Acme
# instance: "02"               # only for a replacement; default 01
# backup_prefix: openclaw-2    # only to start backups clean; default openclaw
# support_access:              # only when the customer grants it (platform#986)
#   until: 2027-11-11          # last day of support access, UTC (ends 00:00 UTC the next day)
#   granted_by: Jo Admin       # the customer's admin who granted it
#   record: "#1234"            # the issue or Deploy record that holds their written OK
```

## Phone number (version 1 voice)

A `phone:` block asks for a Twilio voice number for the box
([plan](../docs/plans/customer-phone-numbers.md)). `phone: {}` makes the box's
Twilio sub-account and adds the `<box id>-voice.arcforge.space` host to its
tunnel (only paths under `/voice/` reach the box). With `number`, `bundle`
(the approved regulatory bundle) and `address`, `twilio-box apply` also buys
that number. Remove the block, then run `twilio-box release`, to release the
number and close the sub-account. In a version 2 file the block sits under
its box.

## Many boxes per account (version 2)

One account can hold many boxes (account model, design review Part 3). A
version 2 file lists them under `boxes`. A file without `boxes` is version 1:
one box named by its `id`, as above.

```yaml
# customers/c7k2mq.yaml  (version 2)
form: 1
id: c7k2mq                     # the account ID = the Keycloak Organization alias
login: arcforge                # Arc Forge sign-in: the account's members, no staff list
support_email: support@arcforge.au
boxes:
  c7k2mq:                      # the first box keeps the account ID: no name moves
    agent_name: Acme
  b4x9tz:                      # a new box: scripts/customers/client-id new --box
    agent_name: Sales
    # instance, backup_prefix, support_access: per box, same meaning as above
```

- Box ID: the account ID (the first box only) or `b` and five characters
  from the same alphabet. Make one with `scripts/customers/client-id new --box`.
  No box ID is used twice in this folder.
- Every name in the Names table takes the **box** ID: `<box id>.arcforge.space`,
  tunnel `<box id>-gw`, bucket `<box id>-gw-backups`, host
  `prod-gw-<box id>-<instance>`. Linode tags keep `client:<client id>` (the
  account) and add `box:<box id>` for a `b` box.
- `console_listed: false` excludes a staged box from the Console inventory
  and its dependent APIs. The default is `true`. Infrastructure, billing
  configuration and underlying access grants stay unchanged. This field needs
  a reviewed file; the order runner does not preserve it in canonical files.
  A reviewed change can include the box when its release is ready.
- `agent_name`, `instance`, `backup_prefix` and `support_access` go in each
  box, never at the top of a version 2 file. A grant opens one box only.
- With `login: arcforge` the file has **no** `staff` block, and
  `display_name` is optional (the name is in the Keycloak Organization). Access
  admits a person whose `organization` claim holds the account ID: one rule
  per account, the same for all its boxes. Who may use each box is OpenClaw's
  `allowUsers` on that box, from the box's user list in Keycloak (Organization
  groups `/boxes/<box id>/operate` and `/boxes/<box id>/administer`, less
  anyone on the box's no-access list `/boxes/<box id>/blocked`).

A box that the account Owner deleted in the console (platform#819) moves
from `boxes` to a top-level `removed` map, written by the order runner:

```yaml
boxes:
  b4x9tz:
    agent_name: Sales
removed:
  c7k2mq:                      # the deleted box: never built again, never reused
    order: "<the order that made it>"
    removal: "<the delete ask>"
```

No tool builds a box under `removed`; it stays as the record, so its ID is
never used again (its backup bucket `<box id>-gw-backups` still exists). A
file whose every box is deleted has `boxes: {}`.

Version 2 is being built in steps. `tofu/customers`, `tofu/estate`, the host
role and `platform-customer-gateway <mode> <box id>` read it now. An
`arcforge` box's user list comes from Keycloak at each run. The console and
the Keycloak account roles (Part 2) follow. Do not add a version 2 file or a
`login: arcforge` file until they are live.

| Field | Goes to |
|---|---|
| `form` | Nothing outside the checks. The form of the file: one top-level line. The code accepts the current form and the one before it; a file with no line is form 0 ([code and data contract](../docs/code-data-contract.md)). A tool refuses a file whose form its code does not accept |
| `id` | Every resource name and both host names (version 2: the account ID; names take the box ID) |
| `boxes` | Version 2 only: one Gateway per entry, keyed by box ID |
| `removed` | Version 2 only, written by the order runner: the boxes an Owner deleted, as the record. Nothing is built from it |
| `display_name` | Nothing outside this folder. The name we use for the client. Must be unique. Optional with `login: arcforge` |
| `legal_name` | Nothing outside this folder. Optional: the registered company name, when it differs |
| `instance` | The host name. Optional, two digits, default `01` |
| `login` | The only login method on the Access app. The Gateway role refuses `email_code` while the pinned OpenClaw cannot read Cloudflare's email-code identity (`openclaw_gateway_email_code_ready`) |
| `staff.email_domain` or `staff.emails` | `email_code` only. The `<client id> staff` Access group. `staff.emails` is also OpenClaw's `allowUsers`. Refused with `login: arcforge` |
| `support_email` | The shared `Arc Forge support (customers)` Access group (on the SSH app only while `support_access` is open), OpenClaw's `identityScopes` (admin), and the only certificate name sshd accepts as `arcforge` |
| `agent_name` | `openclaw onboard --agent-name` |
| `model_default` | Optional. `plan`: every role run sets the plan's routing default model (the router), even when the box already has its own default. For a test box only. No line, or `own`: a default model the box already has stays |
| `build` | Version 2 box only, written by the order runner from the catalogue: the box's build type. No line means `standard`. `team-server` is one bare metal host with the same names, edge and no tailnet (`tofu/modules/team-server`, platform#1097). Any other value is refused. A person never chooses it in an order |
| `plan` | Version 2 box only, written by the order runner, for a `team-cloud` box on a bigger size (catalogue `team-plus` or `team-max`, platform#814): the box's Vultr plan. No line means the build's first plan (`vx1-g-2c-8g-120s` since 27 November 2026). A box built on the old first plan carries `plan: "vx1-m-2c-16g-120s"`, so the new default never resizes or replaces it. Only a bigger plan of the build's list is accepted; Vultr resizes up only |
| `desktop` | Optional, per box. No line or `true`: the box gets the agent desktop (TigerVNC and XFCE on loopback only) that the Control UI Desktop panel shows, and the agent's browser opens headed on it. `false`: no desktop ([role README](../ansible/roles/openclaw-gateway/README.md)) |
| `wallpaper` | Optional, per box, with the desktop. One of `water`, `forest`, `pines`, `mountain`: the desktop's first background. No line: `forest`. The box owner can change it later ([photos](../ansible/roles/openclaw-gateway/files/desktop/wallpapers/SOURCES.md)) |
| `google_ipv4` | Optional, per box. No line or `true`: the box reaches Google over IPv4 only (an nftables rule refuses IPv6 to Google's published ranges), because Google refuses work account sign-ins from our hosting IPv6 ranges. `false`: the rule is removed ([role README](../ansible/roles/openclaw-gateway/README.md)) |
| `meeting_capture` | Optional, per box. `true`: the role installs Google Chrome (headed on the box desktop; headless only with `desktop: false`) and the stock Zoom, Microsoft Teams and Google Meet meeting plugins in transcribe mode (captions only, no audio leaves the box). The agent joins a meeting when someone gives it a link; notes go to the stock transcript library. No line: off ([role README](../ansible/roles/openclaw-gateway/README.md)) |
| `deploy_lane` | Optional, per box, internal only. `true`: the box joins the tailnet with the one tag `tag:deploy-lane`, which reaches only the OpenBao voters (8200) and the gateway's operator SSH (2222); nothing reaches the box. The first apply prints a Tailscale sign-in link for an Owner. A dated exception in [tag exceptions](../docs/tag-exceptions.md) (Samuel, 26 Nov 2026: RoboForge is the deploy lane until a separate agent owns deploys). Remove the line to leave: the next apply logs the box out and removes Tailscale |
| `box_status` | Optional, per box. On by default (Samuel's step 10 yes for every managed box, 23 November 2026, status only): the box runs Grafana Alloy with `status.alloy` only and sends two series to our Grafana stack (`up` and `probe_success` of the Gateway's `/healthz`, label `box`), for the console's online light. No logs, no host metrics, no customer content; about US$0.013 a month ([box telemetry](../docs/handover/box-telemetry.md)). `false`: the box sends nothing, and the console shows its status as unknown |
| `box_stats` | Optional, per box, with `box_status`. On by default (Samuel, 25 November 2026: stats on every box, for support and our own product work): the stock OpenClaw `diagnostics-otel` plugin sends metrics only to Alloy on the box, and Alloy sends a closed list of at most 31 series (host load, memory and root disk; model call counts by ok or error, Gateway memory, queue wait, stuck sessions, event loop delay, token counts by type and cost) to our Grafana stack, label `box`. Traces, logs and content capture stay off; no prompt, answer, model name, tool name or file path leaves the box. About US$0.21 a month ([box telemetry](../docs/handover/box-telemetry.md)). `false`: status only |
| `hubspot` | Optional, per box. `true`: the role builds HubSpot by Arc Forge from this commit's reviewed source (`extensions/hubspot`), installs the packed archive with the stock installer, and turns it on with its token as the protected store secret `HUBSPOT_TOKEN`. The box admin types the token (a HubSpot private app) into a masked prompt; Arc Forge never reads it. No line: off ([role README](../ansible/roles/openclaw-gateway/README.md)) |
| `bitwarden` | Optional, per box. `true`: the role builds Bitwarden Autofill by Arc Forge from this commit's reviewed source (`extensions/bitwarden`), installs it and the pinned Bitwarden CLI, and turns it on in member mode with the OpenClaw Approve card. The claw member's keys are protected store secrets (`BW_CLIENTID`, `BW_CLIENTSECRET`, `BW_PASSWORD`) that the box admin types into a masked prompt; Arc Forge never reads them. No line: off |
| `hooks_host` | Optional, per box. Every box has the `<box id>-hooks` host for signed supplier webhooks; the name alone has no route to the box (the tunnel answers 404). `hubspot: true` adds the one path `/hubspot/webhook`. `false` only on a box built before the host, until its rollout pull request removes the line. Any other value means on |
| `access` | Optional, Arc Forge sign-in boxes only. `limited`: Limited Access. Agent chats run on the host so Knowledge can collect facts; members and observers stay in a sandbox (role `sandbox: "required"`); administrators work on the host and can read box files. No line: every chat sandboxed ([role README](../ansible/roles/openclaw-gateway/README.md)) |
| `order` | Version 2 box only, written by the order runner (not live, `platform-order-runner`): the paid order that made the box. Nothing reads it but the runner, so a replayed order never makes a second box. A runner-written file starts with its marker line; the runner never edits a file without it |
| `backup_prefix` | Optional. The backup folder in `<client id>-gw-backups`, default `openclaw`. Set a new one only when the old backups cannot be read (their passphrase is lost), so the host can start clean. The old objects stay in the bucket |
| `support_access` | Optional. The customer's grant, SSH only: the customer's sign-in page never gets the support policy. Access admits the support group to the SSH app and signs a short-lived certificate for each session while the grant is open. `until` is the last day, inclusive, in UTC. Two locks close it: the next plan after the end drops the support policy, and the host itself refuses support certificates after the end (OpenSSH `expiry-time`, set by the host run), with no plan or run needed. To end a grant early, remove `support_access`, then plan and apply this stack: Access then blocks support at once, and the next host run empties the principals file. No grant: Arc Forge support has no access. Later the console writes this field when a customer admin presses the grant button (platform#986) |

No secret goes in this folder. Staff addresses are personal information:
list only the people the customer named.

What stays manual after merge: approving the model OAuth sign-in
(`platform-customer-gateway model-login`), the customer's
OpenAI embeddings key, and each person's first sign-in and role
(`users.setRole`). The backup passphrase needs no step: Arc Forge keeps it in
OpenBao, and the first apply makes it
([role README](../ansible/roles/openclaw-gateway/README.md#backup-passphrase)).
