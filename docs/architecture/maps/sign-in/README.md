<!-- eraser-replica:begin -->

# Sign-in · Staff and customers

[Download interactive HTML](https://github.com/arcforgelabs/platform/raw/refs/heads/eraser-replica/sign-in-architecture/docs/architecture/maps/sign-in/index.html) and open it in a browser to play the saved flows. Click a diagram to open its live view on this computer with Eraser Replica running on port 4301.

[Editable Eraser Replica source](map.eraser-replica.json) · 14 views · 54 flows

## A · Private Staff

Play the migration to move through all three diagrams. Stack icons open detail.

[![Diagram 1](views/01.png)](http://127.0.0.1:4301/?player=identityAtlas&view=legacyNet)

- **Play migration · A → B → C** — Open Linode → Use private Staff → Require fresh touch → Sign the assertion → Open Cloud Manager
- **Privileged access** — Request one role → Use private Staff → Require fresh touch → Apply role policy
- **Staff application** — Open the application → Use public identity → Apply Access policy → Check named membership → Validate at origin
- **Customer box** — Sign in → Check account MFA → Resolve membership → Apply role and exclusions → Open the assigned box

## B · Linode switched

28 Dec · Linode switched. OpenBao pilot has no policy grants.

[![Diagram 2](views/02.png)](http://127.0.0.1:4301/?player=identityAtlas&view=liveNet)

- **Live → target** — Open Linode → Redirect to Access → Identify staff in Google → Check the key policy → Sign the assertion → Open Cloud Manager
- **Privileged access** — Request one role → Use private Staff → Require fresh touch → Apply role policy
- **Staff application** — Open the application → Use public identity → Apply Access policy → Check named membership → Validate at origin
- **Customer box** — Sign in → Check account MFA → Resolve membership → Apply role and exclusions → Open the assigned box

## C · Migration target

Design only · Privileged operations need independent proof. Customer identity stays separate.

[![Diagram 3](views/03.png)](http://127.0.0.1:4301/?player=identityAtlas&view=futureNet)

- **Target · Linode** — Open Linode → Redirect to Access → Identify staff in Google → Check the key policy → Sign the assertion → Open Cloud Manager
- **Privileged access** — Request one role → Map group membership → Independent verification → Approve exact scope → Apply role policy
- **Staff application** — Open the application → Use public identity → Apply Access policy → Check named membership → Validate at origin
- **Customer box** — Sign in → Check account MFA → Resolve membership → Apply role and exclusions → Open the assigned box

## 01 · Before the switch

Play the first flow to follow Linode through all three states. Open the stack icons for detail.

[![Diagram 4](views/04.png)](http://127.0.0.1:4301/?player=identityAtlas&view=prior)

- **Play migration · all three states** — Start at Linode → Redirect to private Staff → Verify the hardware key → Sign the email assertion → Enter Cloud Manager
- **Trace privileged access** — Request a role → Authenticate privately → Require a fresh touch → Issue limited proof → Apply the role
- **Follow the customer** — Start sign-in → Use the public issuer → Resolve membership → Check access → Enter the assigned box
- **Follow a staff app** — Open the staff app → Use application identity → Check policy → Match the roster → Check origin permissions

## 02 · Live and pilot

28 Dec 2026 · Linode switched. OpenBao access still uses its existing gate.

[![Diagram 5](views/05.png)](http://127.0.0.1:4301/?player=identityAtlas&view=current)

- **Continue to target** — Open Cloud Manager → Identify staff with Google → Check the Access assignment → Apply the key policy → Return signed SAML
- **Trace privileged access** — Identify the directory → Select the pilot → Read memberships → Compare permissions → Keep grants off
- **Follow the customer** — Start sign-in → Use the public issuer → Resolve membership → Check access → Enter the assigned box
- **Follow a staff app** — Open the staff app → Use application identity → Check policy → Match the roster → Check origin permissions

## 03 · Target architecture

Proposed end state · Retire private Staff only after every dependent client passes.

[![Diagram 6](views/06.png)](http://127.0.0.1:4301/?player=identityAtlas&view=target)

- **Inspect the target** — Open Cloud Manager → Identify staff with Google → Check the Access assignment → Apply the key policy → Return signed SAML
- **Trace privileged access** — Identify the operator → Map approved groups → Obtain independent proof → Evaluate the request → Release one scope
- **Follow the customer** — Start sign-in → Use the public issuer → Resolve membership → Check access → Enter the assigned box
- **Follow a staff app** — Open the staff app → Use application identity → Check policy → Match the roster → Check origin permissions

## 04 · Linode federation

The service provider stays put. The identity and policy checks move.

[![Diagram 7](views/07.png)](http://127.0.0.1:4301/?player=identityAtlas&view=linode)

- **Former sign-in** — Enter work email → Redirect the browser → Use the staff realm → Perform key verification → Accept signed SAML
- **Switched sign-in** — Start at Linode → Use the Access application → Confirm the assigned identity → Check policy and key → Accept signed response
- **Assertion checks** — Select primary email → Match the login identity → Sign response and assertion → Check recipient → Retain account permissions
- **Outage exercise** — Simulate an outage → Pause the affected route → Use independent recovery → Review the previous trust → Test allow and deny

## 05 · Hardware assurance

Isolated trial only. Neither sample establishes a maximum reuse period.

[![Diagram 8](views/08.png)](http://127.0.0.1:4301/?player=identityAtlas&view=keyTrial)

- **First check** — Identify staff → Require the key → Verify user presence → Observe the first check → Record initial success
- **Repeat observation** — Use the isolated trial → Key no longer present → Observe a new request → Repeat was accepted → Keep the follow-up open
- **Later observation** — Start from first check → Observe later sample → Ask Access again → Challenge reappeared → Limit the exception to Linode

## 06 · Customer sign-in

Public Keycloak · accounts.arcforge.au · realm arcforge. The account decides when MFA is required.

[![Diagram 9](views/09.png)](http://127.0.0.1:4301/?player=identityAtlas&view=customer)

- **Registration** — Open the Console → Choose registration → Pass the signup challenge → Create the public identity → Resolve the account
- **Returning user** — Open the account → Choose sign-in → Use an enrolled method → Apply the account rule → Return to the Console
- **Box access** — Request a box → Select Arc Forge login → Use code with PKCE → Check the effective role → Reach the assigned service
- **Recovery boundary** — Request recovery → Use the account channel → Verify the person → Restore an allowed method → Apply the same sign-in rule

## 07 · Customer permissions

Customer boxes inherit account membership. Arc Forge’s own boxes use explicit lists.

[![Diagram 10](views/10.png)](http://127.0.0.1:4301/?player=identityAtlas&view=roles)

- **Owner or admin** — Find organisation → Read account role → Assign administer → Check exclusions → Allow administration
- **Member** — Find organisation → Read membership → Grant operate → Check exclusions → Keep admin rights out
- **Excluded member** — Find account → Read membership → Compute default → Apply the box exclusion → Deny this box
- **Internal box** — Identify internal box → Read its own list → Check the person → No matching assignment → Do not inherit access

## 08 · Staff application policy

Application identity and privileged identity have separate grants. The routes show design boundaries.

[![Diagram 11](views/11.png)](http://127.0.0.1:4301/?player=identityAtlas&view=apps)

- **Staff admission** — Open the application → Verify the user → Use the selected connection → Check individual membership → Apply origin permissions
- **Customer denied** — Use customer identity → Sign-in succeeds → Evaluate staff policy → No individual grant → Deny internal access
- **Router separation** — Open the router → Verify identity → Check app scope → Keep staging separate → Match the signed holder

## 09 · OpenBao migration

Group sync is a pilot. Privileged release still requires independent verification.

[![Diagram 12](views/12.png)](http://127.0.0.1:4301/?player=identityAtlas&view=privilege)

- **Existing operator** — Request one role → Use the staff issuer → Verify the operator → Check subject and role → Apply limited policy
- **Directory pilot** — Use the pilot directory → Read direct membership → Observe group data → Check equivalent scope → Keep policies detached
- **Target release** — Identify operator → Map specific group → Review the operation → Require fresh proof → Issue only this grant
- **Departure** — Start offboarding → Block locally first → Suspend identity → End active rights → Check every client

## 10 · One approval per release

Target contract · independent approval for a specific deployment. No live operation is executed.

[![Diagram 13](views/13.png)](http://127.0.0.1:4301/?player=identityAtlas&view=deploy)

- **Review a change** — Start with reviewed source → Resolve exact revision → Check required results → Show scope to the operator → Confirm the operation
- **Release one grant** — Read approval → Check current device status → Consume approval once → Release one operation → Collect receipt and expire
- **Keep roles separate** — Classify the request → Identify repair scope → Keep authority narrow → Check deployment authority → Reject a mismatched purpose
- **Unknown outcome** — Observe an unknown result → Pause both writers → Inspect actual effects → Reconcile the ledger → Require a new decision

## 11 · Retirement gates

Proposed acceptance checks. Private Staff remains until every dependency has a tested replacement.

[![Diagram 14](views/14.png)](http://127.0.0.1:4301/?player=identityAtlas&view=cutover)

- **Inventory** — List both realms → Check administrator recovery → Inventory CLI and mint → Include support and runner → Record each owner
- **Client migration** — Record existing rights → Compare without granting → Move a single client → Prove access and denial → Revoke prior grants
- **Rollback** — Detect regression → Stop affected writes → Reconcile memberships → Restore approved trust → Verify allowed and denied cases
- **Final exit** — Check every dependency → Observe issuer traffic → Expire old access → Verify alternate recovery → Seek separate retirement approval

<!-- eraser-replica:end -->

## Review context

This snapshot follows the 28 December 2026 migration record. Linode switched to Workspace and Cloudflare Access. The OpenBao directory pilot has no attached grants in the phase-one record. The target views are proposals.

- [Key verification observations](https://github.com/arcforgelabs/platform/issues/2831)
- [OpenBao pilot](https://github.com/arcforgelabs/platform/issues/2847)
- [Staff application design](../../../plans/staff-application-sign-in.md)
