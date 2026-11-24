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

Nothing here is deployed. Each deploy needs its own Deploy record and
Samuel's go.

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

Known gap: `support@arcforge.au` has `operator.admin` on every box today.
The design removes it from customer boxes.
