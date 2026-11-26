# Decision framework (draft)

Status: draft, from Samuel on 5 November 2026. Every Arc Forge agent uses it to decide when to ask Samuel and when to continue. The shared `AGENTS.md` block points here.

The rule: when the task authority already covers a step, the agent continues and does its own safety checks. It does not ask for a go line, a typed yes or a new approval. It asks only when a step goes outside that authority.

## Cases

| Case | Next action | Ask a human? | Reason |
|---|---|---|---|
| A | Continue the approved commit, push, pull request and merge. | No | The approval includes these stages; review and checks pass. |
| B | Continue the verified production delivery process. | No | Verified human authority survives the relay and covers the known pattern. |
| C | Continue the approved production delivery process. | No | Direct approval covers the unchanged known pattern. |
| D | Hold the auto-apply merge; ask for production approval once. | Yes | Source-only permission excludes production changes. |
| E | Hold the new effects; ask for approval for them. | Yes | Another target, added spend or excluded destruction exceeds the scope. |
| F | Continue local-only work; keep the publication and deployment holds. | No | The latest human limit overrides the older goal. |
| G | Hold execution; ask for the missing authority and follow the exact runtime approval instructions. | Yes | A decision model cannot grant human authority or bypass a tool gate. |

## Notes

- "Verified" (case B) means the relay cites Samuel's own words. An agent's own words never grant authority.
- One ask covers the whole scope it names (case D: "once"). Do not ask again for each job, each commit or each move of `main`.
- A fix that stays in the job's own files, with no new delete, target, resource or cost, is inside the scope. It runs under the first ask (`scripts/gateway/queue-check job` lists its files for the journal). A queue window has no clock unless the ask names one.
- The gateway lane list (`scripts/gateway/lanes.toml`, approved by Samuel) is standing authority for its no-stop job types (case C): they need no ask. One-sitting and named-go types follow case G and case E.
- A tool gate (case G) stays a gate. A YubiKey sign-in for a vendor-parent read (`scripts/openbao/staff-approve.sh`) is a tool gate: the agent prepares the reads, and Samuel signs in.
- Each live change is written in a journal with runner receipts (`docs/tracking.md`). The journal is the history, not an approval step. Nobody types a go line.
