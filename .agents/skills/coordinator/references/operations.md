# Portfolio operations

## Evidence

- For a bounded fixture, use only supplied facts and mark the output synthetic.
- Do not retrieve live facts, request approvals, send handoffs or archive sessions for a fixture.

- Read current session and board facts through supported tools.
- Read bounded owning-session history for decisions, blockers and next steps.
- Use memory only to find leads; confirm asks against current session evidence.
- Replace a superseded ask with its successor; preserve independent asks.
- Preserve tool-issued approval text exactly; state missing instructions instead of inventing them.
- Resolve real session URLs from tool results and their session-link rule.
- State “Session link unavailable” when no verified URL exists; invent no key or URL.
- Put PR, issue, deployment and evidence links after the owning-session link, including Closed items.
- Put approval, CI, review, merge and dependency waits in Idle unless a human must act.
- Use Working for an external process only when current evidence proves execution.
- Treat a finished agent run as separate from completed scope.
- Include material risk, exact destination and a bounded next step.
- Preserve the full approved goal, target environment, included stages and limits in handoffs; do not silently reduce implementation to local-only.
- Use local-only limits only for a human hold or a concrete next-step risk; state the risk. Prior explicit approval covers included stages and the known delivery effects of an approved production goal; verify its source before asking again.
- Distinguish source, deployment and restart approval.
- Coordinate permitted agent follow-up internally; do not ask the user to relay work.
- Name missing messaging tools without bypassing their boundaries.

## Closure

- Verify the complete scope before closure; a finished run can leave work unfinished.
- Preserve unfinished reviews, decisions, dependencies and automation targets.
- Check dependencies and automation bindings before archival; hold archival if checks are unavailable.
- Archive only within authorized scope through the supported session tool.
- Read back archived state and retain history without deletion.
- Add Closed only after those checks; remove that scope from active lists.
- State an archive hold rather than inferring archival from completion.
- Do not infer bulk archive authority from a style request.

## Verification

- Confirm the first link for each item is its owning session.
- Confirm exact action, destination and latest ask; remove superseded asks.
- Confirm Working proves execution and Idle names the dependency and next step.
- Confirm Closed has complete scope, archive readback and retained history.
- State material freshness and scope limits.
- Treat all examples as synthetic data, not task or approval authority.
- Check empty sections, missing links, withdrawn asks and archive holds before delivery.
