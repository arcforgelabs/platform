# Console notification and connection audit

## Delivery

The local OpenClaw reference was ui/src/lib/toast.ts, styles/sidebar-issues.css, app/sidebar-attention-store.ts and i18n/locales/en-sidebar-attention.ts. The preview uses the existing Sonner and Radix components to deliver the same interaction patterns.

| Situation | Delivery | Lifetime |
| --- | --- | --- |
| Success or information from an action | Top centre | 6 seconds |
| Warning | Amber icon | 8 seconds |
| Failed action | Red icon and alert announcement | 10 seconds |
| Progress | Loading notification | Until the caller replaces or dismisses it |
| Background connection changes | Top right with Details where available | Replaces the previous notification for that source |
| Active problem | Inbox → System and status at the affected control | Until resolved. Dismissal hides the Inbox occurrence for the tab session. |
| Validation, retryable page failure or payment error | At the field, dialog or page that can fix it | Until corrected or the view closes |

The Inbox count tracks visible issues. The All and System filters show the current connection incidents. Approvals and Mentions are empty until authorised feeds exist. Settings → Notifications manages email preferences separately. The Inbox does not collect form contents, raw error objects or success messages.

## Scope review

| Surface | Behaviour |
| --- | --- |
| Home and Agents | Preserve navigation and direct OpenClaw access for recovery. Gate rename and avatar changes on the affected card. |
| Plugins and Skills | Dim and block catalogue, installed rows, search, filters, edits and Advanced, including the dialog rendered outside the page. Recovery and the agent picker stay available. |
| Agent settings and Skill workshop | Lock per agent, close detached menus and guard draft changes. |
| Create agent and Templates | New gateways and local template preparation remain available. Disable unhealthy existing gateways and recheck at submission. |
| Systems | Keep Device details and recovery accessible. A gateway outage or browser disconnection blocks desktop access. The desktop is a separate integration from the plugin. A plugin failure alone does not imply that the host is down. |
| People and Activity | Organisation permissions stay independent of an agent outage. Retain inline member validation and success feedback. Activity is illustrative history. |
| Support | Local request creation, resolution and reopening use action feedback. Keep support reachable through the console. |
| Usage and Billing | Account access and historical reports stay available. Keep payment errors close to the action and identify simulated purchases. |
| General, Account, Security, Appearance and Notifications | Keep account, session and browser preferences independent of gateway state. Save and copy failures use the shared notification path where available. |

## Test and production boundary

Run `node previews/console/connection-check.cjs` against the local preview after building. The check uses a disposable browser context. In Systems → Device details → Preview connection states, change Puddle while Barnacle is open in another tab. Then change their gateway. Only the latter should lock both.

Browser connectivity, reported box status and latest checks are inputs. Agent and gateway update simulations and connector health are preview fixtures. Never treat a missed heartbeat as proof of uninstall. Browser connectivity alone cannot prove a live gateway connection. Live scoped events, timestamps, authorisation, server-side write rejection and verified recovery are still required. See [RFC #2385](https://github.com/arcforgelabs/platform/issues/2385). The preview locks are UI behaviour only.
