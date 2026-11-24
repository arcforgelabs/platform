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

1. Grant record and rules: `ui/worker/grants.ts`. (This change.)
2. Console: console view role (an allowlist, not "every GET"), customer
   grant dialog with level and scope, standing switches.
3. Keycloak and edge: `/support-access/<box>/<level>` groups for the
   console client; `/breakglass/<box>/<level>` groups for a new
   gateway-only client; one support rule per box web door that requires a
   hardware-key sign-in.
4. Gateway: the `users` job reads grants; a gateway timer closes them,
   revokes the Access session and removes device pairing; `breakglass` and
   `self` modes behind the YubiKey approval route.
5. Grafana: the alarm rules above.

Open proof: whether a Keycloak 26.8.1 group permission on a parent group
covers its child groups; whether Cloudflare Access matches one value in the
`group_paths` array claim. A read-only box mirror needs the OpenClaw
observer role set with `users.setRole`, so it comes after `box.user`.

Known gap: `support@arcforge.au` has `operator.admin` on every box today.
The design removes it from customer boxes.
