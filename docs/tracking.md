# How work and deploys are tracked

Every piece of build-out work and every deploy is a GitHub issue in this repo. Pull requests carry the change and its evidence. Nothing about the state of the build lives only in a chat or a transcript.

## Work cards

Each piece of agent work also has a card in [Work Card v1](work-cards.md) format. The existing **Platform** Workboard on prod-arc-haven owns the execution queue. GitHub owns issues, gates, evidence and Deploy records. A card source link is not automatic GitHub status sync.

## Tracks

Each track is a milestone. Each step in a track is one issue, made from the **Build step** form.

| Milestone | What it covers | Design |
|---|---|---|
| Security rollout | Operator agent environment, workstation cleanup, rotation, lock-down, enrolment drill (Keys and Trust steps 0 to 14) | [Keys and Trust](https://claude.ai/artifact/DLT5rsvJokyxqxnMkGzpmS#cleanup) (the end design is one of its views) |
| GitOps framework | This repo, the gateway runner, OpenTofu stacks, Flux, Ansible, drift jobs (GitOps Plan steps 1 to 9) | [GitOps Plan](https://claude.ai/artifact/TbXFgVhPSxYBDCHC6LiuRS#order) |
| Secrets | OpenBao on its own host, Secret drop, moving every secret in once, retiring Bitwarden SM | [Keys and Trust](https://claude.ai/artifact/DLT5rsvJokyxqxnMkGzpmS) (end design view), [GitOps Plan](https://claude.ai/artifact/TbXFgVhPSxYBDCHC6LiuRS#openbao) |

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

[Platform Build](https://claude.ai/artifact/Ga4Uv5TaerEHsNmi2JsCLE) shows every step, its state and what waits on Samuel. It is a snapshot of these issues, not a second source of truth: closed is done, and the `in-progress` and `blocked` labels set the rest.

Each step shows a short why line, its "Why this matters" design link, and what it waits on. Details opens in place: the goal, the gate, who moves next, the latest comment, the pull requests and deploy records the issue names, and the design links. The Platform manager's open cards from the [decisions inbox](https://claude.ai/artifact/R5vZZ9uGeg3uLNEnYHEVxM) show on their step (card id `plat-<issue>-...`) as answer pills that open the card. The Needs you box lists every card that waits on Samuel.

"Blocked by" comes only from what is written: "Blocked by #N", "Depends on #N", "After #N" or "Waits for #N" (or a step name, such as "After Secrets 0") in the issue body, a `### Depends on` or `### Blocked by` section, GitHub's own Blocked by link, or, for a `blocked` step, the comment that says what blocks it. Write it there when a step waits on another.

After you change a step (label, comment with a result, close), or a Platform manager card, refresh it:

1. Export the inbox cards with the ArtifactData tool: action `list`, url `https://claude.ai/artifact/R5vZZ9uGeg3uLNEnYHEVxM`, collection `items`, query limit 300, `out_dir` a scratch folder. Only read; never write to the inbox from here.
2. Run `python3 scripts/status-board.py --inbox <that folder> <file>.html` from this repo. It reads the issues and pull requests with `gh`. Without `--inbox`, the Needs you box lists the issues that need Samuel instead.
3. Publish that file to the board's URL above with your Artifact tool, as an update to the existing artifact.

If you cannot publish, say so in the step issue. The board catches up at the next refresh.

## Deploys

Until the gateway runner and the locked deploy log exist, every change to a live host, provider or cluster gets a **Deploy record** issue: what changed, where, the PR or commit, the command, the result, and how to undo it. Close it when the result is verified. When the runner and the R2 deploy log exist, they write these records instead, and this form retires.

A stack in `APPLY_STACKS` (`.github/workflows/plan.yml`) is applied by the gateway runner when its PR merges. The workflow's `record` job writes its Deploy record issue, and closes it when the plan after the apply showed no changes. A failed apply's record stays open. Every other live change still gets a record by hand.

A manual change outside a merged PR needs a `break-glass` issue first. Within 24 hours a PR writes the change into git, or the change is reverted.

## Samuel's part: one sign-in, no copy-paste

When a step needs Samuel, he authenticates once (a Bitwarden unlock, a Google sign-in with the key, a PR merge) or runs one command, and a script does the rest. Never ask him to copy a value, paste at a prompt, or click through account setup by hand. If a tool can only be set up by hand in a web console, say so in the step issue and treat it as a reason to choose a tool with an API. Approving a plan in the session is fine; typing a secret is not.

## Secrets

Never put a secret value in an issue, a PR, a commit or a log. Names, ids and fingerprints only. Privileged provider writes run from prod-forge-gateway, never from a workstation (infrastructure `SECURITY.md`, Deployment Assumptions).
