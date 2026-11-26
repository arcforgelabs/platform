# How work and deploys are tracked

Every piece of build-out work and every deploy is a GitHub issue in this repo. Pull requests carry the change and its evidence. Nothing about the state of the build lives only in a chat or a transcript.

## Work cards

Each piece of agent work also has a card in [Work Card v1](work-cards.md) format, so any agent system can pick it up. The card says what is next and who has it. The issue stays the source of truth.

## Tracks

The order of all build work is the master build order: phases 0 to 5, one owner per step, and one clean-up list. Each step is one issue, made from the **Build step** form, and is named in #215. A thread claims a step with a comment there.

The first tracks (milestones Security rollout, GitOps framework and Secrets, issues #3 to #28) closed on 4 Nov 2026, most as not planned: #215 replaced them. Their designs stay in the Keys and Trust and GitOps Plan pages (private).

A step is done when its gate passes and the evidence is in the issue. Close it then, not before.

## Labels

| Label | Use it when |
|---|---|
| `step` | The issue is one step of a track. |
| `in-progress` | An agent or person is working on it now. Say who in a comment. |
| `blocked` | It cannot move. The first comment says what blocks it. |
| `needs-samuel` | Only Samuel can move it: an approval, a key touch, a supplier call, a secret only he holds. |
| `supplier-gate` | It waits on a `Supplier change:` issue in arcforgelabs/business. Link the issue. |
| `deploy` | A deploy record (see below). |
| `break-glass` | A manual change to production is about to happen. Open it first. |
| `drift` | Git and the real system differ. |

## Progress

Comment on the step issue when something real changes: started, a PR opened, a gate result, a blocker, done. One comment per change, with the PR or commit. Do not narrate.

## Status board

The Platform Build board (a private page) shows every step, its state and what waits on Samuel. It is a snapshot of these issues, not a second source of truth: closed is done, and the `in-progress` and `blocked` labels set the rest.

Each step shows a short why line, its "Why this matters" design link, and what it waits on. Details opens in place: the goal, the gate, who moves next, the latest comment, the pull requests and deploy records the issue names, and the design links. The Needs you box lists the live steps (started, or next in their track) that have the `needs-samuel` label.

"Blocked by" comes only from what is written: "Blocked by #N", "Depends on #N", "After #N" or "Waits for #N" (or a step name, such as "After Secrets 0") in the issue body, a `### Depends on` or `### Blocked by` section, GitHub's own Blocked by link, or, for a `blocked` step, the comment that says what blocks it. Write it there when a step waits on another.

After you change a step (label, comment with a result, close), refresh it:

1. Run `python3 scripts/status-board.py <file>.html` from this repo. It reads the issues and pull requests with `gh`. `--tracker owner/name` reads another tracker repo ([code and data contract](code-data-contract.md)).
2. Publish that file to the board's URL above with your Artifact tool, as an update to the existing artifact.

If you cannot publish, say so in the step issue. The board catches up at the next refresh.

## Deploys

Every change to a live host, provider or cluster gets a **Deploy record** issue with two fields: the release (the merged PR, commit or version) and its target. The rehearsal output, job ids and result go in comments from the runner receipts. Close it when the result is verified. Jobs that one go approves are also listed on a **Deploy queue** issue (`docs/gateway-access.md`, "One go for a queue"). No workflow creates or closes Deploy records. A Deploy record is the record of the work, not the permission for it: the permission is Samuel's order that names the target ([decision framework](decision-framework.md)).

Merge never deploys. Open a Deploy record before each explicit operator cut, naming the release (the reviewed main commit) and its target. Commands, expected changes and the undo route belong in the code and its runbook, not in the record. Use the existing [manual gateway route](gateway-access.md#manual-deployment-cuts), with its authority, queue, lock and admission gates. Comment the runner receipt (actual source, result, post-apply plan); close only after verification. Failed or uncertain effects stay open for reconciliation, not an automatic retry on the next merge.

A manual change outside a merged PR needs a `break-glass` issue first. Within 24 hours a PR writes the change into git, or the change is reverted.

## Samuel's part: one sign-in, no copy-paste

When a step needs Samuel, he authenticates once (a Bitwarden unlock, a Google sign-in with the key, a PR merge) or runs one command, and a script does the rest. Never ask him to copy a value, paste at a prompt, or click through account setup by hand. If a tool can only be set up by hand in a web console, say so in the step issue and treat it as a reason to choose a tool with an API. Approving a plan in the session is fine; typing a secret is not.

## Secrets

Never put a secret value in an issue, a PR, a commit or a log. Names, ids and fingerprints only. Privileged provider writes run from prod-forge-gateway, never from a workstation (infrastructure `SECURITY.md`, Deployment Assumptions).
