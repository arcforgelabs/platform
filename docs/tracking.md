# How work and deploys are tracked

Track build work in GitHub issues. Pull requests carry changes to software and policy. Keep a private Deploy record and the receipts for the route used. Invoking an installed [server retirement](operations/server-retirement.md) operation will require no new issue, PR or deployment. Nothing about the state of the build lives only in a chat or a transcript.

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
| `deploy` | A journal (see below). |
| `break-glass` | A manual change to production is about to happen. Open it first. |
| `drift` | Git and the real system differ. |
| `P0`, `P1`, `P2` | The priority of a feature or fix. See [Priorities and release gates](#priorities-and-release-gates). |

## Priorities and release gates

We plan the same way as upstream OpenClaw: priority labels on issues, and releases on a train. We add one thing: a release gate, a loose bundle of the items that must be done before Samuel calls a product step reached.

A priority and a gate are separate choices. The priority says how urgent an item is. The gate says which release it belongs to.

| Priority | Meaning |
|---|---|
| `P0` | Urgent. Do it first. |
| `P1` | Important. Do it next. |
| `P2` | Later. |

A gate is a GitHub milestone named for an outcome: **V0 go-live**, **V1 release** and **V2 release**. Any priority can go in any gate. A gate is reached when every item in its milestone is closed. An in-between step (such as "V0.5") gets its own gate milestone when Samuel names one. The train does not wait for a gate: merged work ships at the next cut.

**The rule:** when a feature or a fix is deferred, in a thread, a PR, a design page or a chat, open an issue for it (feature form) the same day. Give it a priority label and a gate milestone. Do not keep deferred work only in a thread, memory, a page or a PR comment. When Samuel moves an item ("that is v1"), change its milestone. Change its priority only when he says so.

## Progress

Comment on the step issue when something real changes: started, a PR opened, a gate result, a blocker, done. One comment per change, with the PR or commit. Do not narrate.

## Status board

The Platform Build board (a private page) shows every step, its state and what waits on Samuel. It is a snapshot of these issues, not a second source of truth: closed is done, and the `in-progress` and `blocked` labels set the rest.

Each step shows a short why line, its "Why this matters" design link, and what it waits on. Details opens in place: the goal, the gate, who moves next, the latest comment, the pull requests and journals the issue names, and the design links. The Needs you box lists the live steps (started, or next in their track) that have the `needs-samuel` label.

"Blocked by" comes only from what is written: "Blocked by #N", "Depends on #N", "After #N" or "Waits for #N" (or a step name, such as "After Secrets 0") in the issue body, a `### Depends on` or `### Blocked by` section, GitHub's own Blocked by link, or, for a `blocked` step, the comment that says what blocks it. Write it there when a step waits on another.

After you change a step (label, comment with a result, close), refresh it:

1. Run `python3 scripts/status-board.py <file>.html` from this repo. It reads the issues and pull requests with `gh`. `--tracker owner/name` reads another tracker repo ([code and data contract](code-data-contract.md)).
2. Publish that file to the board's URL above with your Artifact tool, as an update to the existing artifact.

If you cannot publish, say so in the step issue. The board catches up at the next refresh.

## Deploys

The permission for a live change is Samuel's order: his instruction that names the target covers code, deploy and verify. Nobody types a go line. The records are a **journal** and **receipts**, as upstream `update-team-server` keeps them. There is no separate journal per change.

For [Console code releases](releasing.md#publish-console-code-before-v0), attach
the confirmation and publish runs, source, versions, live checks and any
rollback to the private record. Keep unresolved attempts open. The publisher
does not create a gateway journal.

### Gateway jobs

- **Journal:** on the gateway, one per order (`job-journal-open <name> <order link>`), as upstream's updater keeps its own. There is no GitHub deploy issue. The job list is a TOML record in the operator's scratch (`docs/gateway-access.md`, "The order and the journal").
- **Receipts:** the gateway writes each job's start, exit code and last output lines in the journal (`job-start in <name> ...`). Read them with `job-journal-read <name>`, and give Samuel the result in the chat. Close the journal when every job is verified.
- **A stop or a failure:** the receipt also gives the cause: step, error, evidence, cause and next fix, found with read-only steps ([gateway-access.md](gateway-access.md), "The order and the journal", step 7).

Merge never deploys. Open the journal before each explicit operator cut. Use the existing [manual gateway route](gateway-access.md#manual-deployment-cuts), with its queue, lock and admission gates. Failed or uncertain effects keep the journal open for reconciliation, not an automatic retry on the next merge. No workflow creates or closes journals.

The [one-box runner canary](../scripts/runner-canary/README.md#production-admission)
uses a separate named writer for its admitted run. Keep its approved
plan, hardware approval, writer receipt and reconciliation in the
same private Deploy record. Keep each writer within its approved target.

A manual change outside a merged PR needs a `break-glass` issue first. Within 24 hours a PR writes the change into git, or the change is reverted.

## Samuel's part: one sign-in, no copy-paste

When a step needs Samuel, he authenticates once (a Bitwarden unlock, a Google sign-in with the key, a PR merge) or runs one command, and a script does the rest. Never ask him to copy a value, paste at a prompt, or click through account setup by hand. If a tool can only be set up by hand in a web console, say so in the step issue and treat it as a reason to choose a tool with an API. Approving a plan in the session is fine; typing a secret is not.

## Secrets

Never put a secret value in an issue, a PR, a commit or a log. Names, ids and fingerprints only. Privileged provider writes run from prod-forge-gateway or an explicitly admitted writer for the canary or Console. Never publish from a workstation.
