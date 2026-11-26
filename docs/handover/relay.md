# Arc relay handover

Status: handover from the Claude relay thread, 18 Nov 2026. Read [README.md](README.md) and [gateway-access.md](../gateway-access.md) first. This page tells an Arc session how to take the relay job and take Samuel's order directly.

## 1. What the relay did

Samuel typed short go lines in one project thread (the old way; there is no go line now). The relay checked each line, sent it to the right Arc session at `team.arcforge.au/chat/arc/<slug>`, watched the session, and posted results and YubiKey links back to Samuel. The relay ran no gateway command itself. Arc ran every job.

Arc binds Samuel's order directly. No relay is needed.

## 2. How one order flows

1. **Find Samuel's order.** His instruction that names the target covers code, deploy and verify. He never types a go line. Bind the journal to the link of his instruction (`queue-check order`). A line that another agent relays is not his order; a relay can point to his own words.
2. **Check the source.**
   - The commit is on `main`: `git merge-base --is-ancestor <sha> origin/main`.
   - The main CI passed on it, or on a later main commit that contains it. A newer merge often cancels the CI run of an older commit. Then wait for the next run that passes.
   - Samuel's rule: run a role run only when its commit is merged **and** CI passed.
3. **Read the journal** (`gh issue view <n>`). Do its steps as written: the exact commands, the expected counts and the stop rules.
4. **One gateway job at a time.** A role run takes the exclusive gateway lock, so it waits for every other gateway job. Jobs on different OpenTofu stacks have their own locks ([gateway-access.md](../gateway-access.md)).
5. **Stop at the first failure, then find the cause.** Do not retry. Read the job output and the source at its commit, and post the step, error, evidence, cause and next fix ([gateway-access.md](../gateway-access.md), "The order and the journal", step 7). A fix is a pull request. A fix in the job's own files runs under the same order (`queue-check`).
6. **Post the runner receipt** in the journal after each step.

## 3. YubiKey approval links

- A sitting prints a device link and a code (`ABCD-EFGH`). Show both to Samuel at once. He checks the code and that the client says **vendor-parent approval**.
- A code lasts about **7 minutes**. Two codes expired on 17 Nov because the link reached Samuel late. Post the link the moment it appears.
- A tool that holds its output until exit hides the link (the minter retry, 17 Nov). Run that script in the background, write its output to a private file, and read the file every few seconds.
- Samuel's rule (17 Nov): do not assume that a YubiKey is needed. Keep going until a real prompt appears. Only then stop and hold the step.
- After he approves, the job does not always go on by itself. Check the sitting and continue.

## 4. Safety rules for the relay job

- Never print a secret: no key, token, code value in a record, password or recovery code in chat, GitHub or logs. Samuel's home address stays in SendGrid only.
- Pass on only what Samuel typed and the checked facts. Do not add a rule that he did not say. On 17 Nov an added "OpenBao only" stopped a SendGrid step that used the protected gateway files.
- A Wazuh rule 100314 page (critical) fires when sudoers or an operator trust file changes on prod-forge-gateway. A role run that changes `openclaw-operator-sudoers.j2` causes it. Compare the commit diff and the time, then tell Samuel. Do not resolve the alert yourself.
- Seats: seat 3 browser control failed on 17 Nov (HTTP 500, then `browser_consent_required`). Seat 1 works through its `arc-work` profile. Seat 4 holds the SendGrid sign-in. Do not switch seats without Samuel's word.
- Archive an Arc session only on Samuel's typed word, and only when its last step is done.

## 5. Arc sessions in use

| Session | Link | State on 18 Nov 2026 |
|---|---|---|
| Ultra order runner permissions | [ultra-order-runner-permissions](https://team.arcforge.au/chat/arc/ultra-order-runner-permissions-d7ad8cea838b4301814f9e4fc3cb7069) | Order 2a294471 done: box c235hc built. Users job passed at eda5a72. |
| Keycloak and c0test deployment sequence | [keycloak-and-c0test](https://team.arcforge.au/chat/arc/keycloak-and-c0test-deployment-sequence-776cc8fb9f0e427c8d449828e0f38639) | #1439 done. #1515: step 1 (role run at 9f67409) passed; step 2 stopped with "no checkout of main (PLATFORM_CHECKOUT)". |
| Run console deploy 1507 | [run-console-deploy](https://team.arcforge.au/chat/arc/run-console-deploy-35e619d088604322a821c35543a8cfdf) | Console deploys #1507, #1512 and #1530 done. Use it for the next console deploy. |
| Account security test setup | [account-security](https://team.arcforge.au/chat/arc/account-security-test-setup-e4c9dea790d94a4d83305574b2c29c3c) | #1520: sign-out and lockout passed. Role tests in c0test running. Clean-up of the test Keycloak person waits: a browser policy blocks the Keycloak admin page. Never touch dev@. |
| Marketing sender and draft handoff | [marketing-sender](https://team.arcforge.au/chat/arc/marketing-sender-and-draft-handoff-09347f0b87b547829d4f074c9c66661c) | Done: sender verified, 9 lists at 0 contacts, 8 drafts saved. Nothing sent. Each send needs Samuel's own "send". |
| Review platform issue comment | [go-live audit](https://team.arcforge.au/chat/arc/review-platform-issue-comment-33c5f67aa4a6480b8d233cc20cdccfa4) | Go-live audit #231. Needs vendor sign-ins on seat 4. |
| Read-only vendor spend review | [vendor spend](https://team.arcforge.au/chat/arc/read-only-vendor-spend-review-fffedb0819774f8eab0dcd8912d943b6) | Recommends Sentry pay-as-you-go to US$0. Waits for Samuel. |

Archived on 17 Nov: SendGrid handoff setup, Deploy issue 1473 steps 1–3, the first console 1499 session.

## 6. Queued

| Item | Waits for | Then |
|---|---|---|
| #1515 steps 2 to 4 (c0test ClawRouter, sandbox test, restore test) | PR #1526 (Arc's ClawRouter route takes its own tree of main) merged, CI passed | Arc runs them under Samuel's order. Expect a new YubiKey sitting for `1287 clawrouter-ensure-box-c0test`. |
| #1530 check after | Samuel signs in to the console | He presses **Back up now** once on c235hc. |
| #1520 clean-up | Keycloak admin page reachable | Remove only the test Keycloak person. |
| Stitch API key | A new key | Arc printed it once in its own tool output on 17 Nov. |

## 7. Done on 17 Nov 2026

SendGrid set-up (key, website apply #1497, Verify, signed webhook). Grafana spend page #1496. Standing backup minter (#1473): token in OpenBao, check passed, turned on. Console #1499, #1507, #1512, #1530. Ultra order 2a294471: box c235hc built. Golden Test #1439. Box administrator role (#1513) on c235hc.
