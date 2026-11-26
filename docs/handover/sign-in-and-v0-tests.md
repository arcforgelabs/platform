# Handover: sign-in and the V0 tests on c0test

Status: written 18 Nov 2026 at about 00:15 UTC, for the Arc session that takes this work over. It goes old fast. The journals win when they differ from this page: [#1515](https://github.com/arcforgelabs/platform/issues/1515) (shell isolation and restore) and [#1520](https://github.com/arcforgelabs/platform/issues/1520) (account security).

Samuel's focus on 18 Nov: essential tests for isolation and account security before customers go live.

## 1. Sign-in today

| Part | State |
|---|---|
| Customer sign-in | Keycloak at `accounts.arcforge.au`, realm `arcforge`, on `prod-keycloak` (Deploy #677). |
| Console | `platform.arcforge.au`. Self sign-up is live behind a Cloudflare challenge. |
| Golden Test box | `c0test` (`prod-gw-c0test-01`), account `c0test` = Keycloak Organization `c0test`. It uses `login: arcforge`. Golden Test passed (Deploy #1439, role run at 787e2a0). |
| Box users | From Keycloak Organization groups `/boxes/<box id>/operate` and `/administer`. Every member of a customer account is on every box by default (Samuel, 24 Nov 2026; Arc Forge's own boxes keep explicit lists): Owner and Admin get administer; Member gets operate (#1483). The groups add people; `/boxes/<box id>/blocked` takes them off. The Team page no longer shows these controls. |
| Second step (MFA) | The person's choice, unless the account's sign-in rule asks for it. Local Keycloak tests prove sign-in, second step, recovery, passkey and the rules. The live second step is not proved yet (test 3 below). |
| Customer SSO (an Organization's own identity provider) | V1, after #821. Not built. |

## 2. Shell isolation and restore tests: Deploy #1515

Box c0test only. One gateway job at a time. Stop at the first failure. No retry.

| Run | Result |
|---|---|
| 787e2a0, sandbox test | Stopped: "No route-compatible authentication source is configured for openai". The OpenAI device sign-in from 4 Nov was gone. Isolation was **not** measured. |
| Fix #1517 (9f67409) | Samuel chose "ClawRouter, like paying boxes". New wire `1287 clawrouter-ensure-box-c0test` (YubiKey) runs `platform-clawrouter ensure-box c0test c0test personal`: a router key with the personal allowance (at most A$20 a month). `customers/c0test.yaml` has `model_default: plan`, so the role sets the plan's default model. |
| 9f67409, step 1 role run | Passed (197 ok, 3 changed, 0 failed). A Wazuh rule 100314 page followed: the sudoers line for the new wire. Expected. |
| 9f67409, step 2 router key | Samuel touched his YubiKey. The job then stopped: "no checkout of main (PLATFORM_CHECKOUT)". sudo passes no environment. |
| Fix #1526 (946c49e) | With no checkout, `ensure-box` takes a fresh tree of main under the `clawrouter-admin` lock and the shared role lock. The order runner still passes its own checkout. Merged 18 Nov after the full CI run. |

**Next order** (historical text from 18 Nov; today Samuel's instruction is the order and nobody types a go line):

```
Go #1515 at 946c49e: role-run, then sitting - - | 1287 clawrouter-ensure-box-c0test, then customer-sandbox-test c0test, then customer-restore-test c0test, one at a time, stop at first failure
```

- Role run: no-stop. It installs the fixed `platform-clawrouter`. Expect a Wazuh page only if sudoers changes.
- Router key: YubiKey. A real YubiKey approval link appears. Post it in the project chat with notify.
- Sandbox test: no-stop. It writes the router key and the default model, then runs the sandbox chat checks (#569): a new chat's shell cannot read the secrets file or reach the network.
- Restore test: no-stop. A fresh offsite backup answers as a throwaway Gateway, which the job then removes. If one is left behind, record it on #1515. Do not remove it by hand.
- If the apply plans an OpenClaw version change on c0test (#1514 is in main), record it on #1515.

Still open outside #1515 (#784): check 3 needs a test channel bound to c0test; check 5 (Skill Workshop) needs a person signed in through Access.

## 3. Account security V0: Deploy #1520

Test person: the existing `dev@` Google group on the company domain, Keycloak person `ea992a5d-93d4-4578-97f4-702e682604b0`, made by self sign-up. Browser: seat 1, `arc-work` profile.

| Test | Result |
|---|---|
| 1. Account walls | Partial. The person has no account. Signed-in reads of `/api/accounts/c0test/team` and `/orders` gave 404 with no data. Full cross-account proof needs test 2's membership. |
| 2. Roles | Waiting. Samuel allowed c0test for this test (22:48 UTC 17 Nov): add only the dev@ person, as Member, then as Admin; check Member gets operate only; remove the person and check access ends. It stopped at a sign-in gate: seat 1 has no console session for the c0test Owner. Samuel must sign in there as the c0test Owner and hand control back. |
| 3. Live second step | Blocked. For this person, `/settings/security` shows the first-purchase form, not the second-step set-up. Find out whether that is a console bug (a person with no account cannot reach their own security page). If it is, open an issue. |
| 4. Sign-out | Passed. Sign-out ends the console view. A fresh visit asks for the password again. |
| 5. Lockout | Passed. Five wrong passwords on the test person only gave "Account is temporarily disabled". The correct password worked again after 65 seconds. |

**Clean-up (still needed):** remove only Keycloak person `ea992a5d-93d4-4578-97f4-702e682604b0`, and its c0test membership if test 2 added one. Never remove the `dev@` group or change any other person. The private Keycloak admin address was refused by browser policy. Do not bypass it. The supported route is code (a reviewed job), or Samuel's own click in the admin console.

## 4. Safety rules for this work

- Never open Samuel's Gmail and never use his own Chrome profile. Read test mail only on the dev@ group page in Google Groups.
- The relay never passes on one-time sign-in codes. Samuel types a code into the named Arc session himself.
- Never print or record a password, code, key or approval link in an issue, a PR or a log.
- Lockout and failed sign-ins target the test person only.
- No purchase and no payment session. No change to any account's sign-in rule.
- Follow the [Platform review and proof policy](../../AGENTS.md#review-and-proof) for PRs. A live step needs a journal and his go (a plain yes to the open ask).
- Say "YubiKey approval link". Do not assume a YubiKey step: say so only when a real prompt shows.
- One gateway job at a time; stop at the first failure; no retry without a new go.
