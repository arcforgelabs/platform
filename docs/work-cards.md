# Work cards

Schema: Work Card v1. Issue: #124.

One card is one piece of agent-sized work. The card must make sense to any agent system: Claude projects, Cursor projects, ChatGPT spaces, or OpenClaw native agents. No field depends on one tool.

GitHub (`arcforgelabs/platform`) owns issues, gates, evidence and Deploy records. Workboard owns the execution queue. The card says what to do next and who has it.

## Where cards live

| Use | Board | How to reach it |
|---|---|---|
| Current execution queue | **Platform** on prod-arc-haven, board `board-9708894f-9f89-4120-952b-c4545d80a939` | [Platform Workboard](https://team.arcforge.au/workboard/board-9708894f-9f89-4120-952b-c4545d80a939), Workboard agent tools, CLI or Gateway `workboard.*` methods |
| Retained legacy cards | ClickUp list **Platform migration (work cards)**, space Information Tech | ClickUp connector or API |

The Platform index card is `56fae343-f155-43f5-9985-28b859591011`. Its attachment holds the full plan manifest. A parent-index reference is a non-blocking association. Add actual execution dependencies separately with `workboard.cards.linkDependency` (upstream `parentId`, downstream `childId`).

A GitHub source link provides context. It does not sync issue status, gates or evidence to Workboard. No automatic dispatch or recurring sync is enabled by this guide. Access from another agent system needs a verified connector. A tool-neutral card does not provide that connector.

## Decisions

These are the current decisions under #124. Samuel's selection of the existing Platform board supersedes the 21 Oct 2026 interim-board and fresh-Gateway decisions. Source: [Samuel's decision thread](https://team.arcforge.au/chat/arc/dashboard/1a253996-2641-42fd-a91d-166f7337b61d). Do not change a decision without his approval in an issue.

| # | Decision | Why |
|---|---|---|
| 1 | Cards are tool-neutral. Claude projects, Cursor projects, ChatGPT spaces and OpenClaw agents must all be able to pick up a card. | At cutover, any agent system can do the work. |
| 2 | The current board is OpenClaw Workboard. | We do not depend on a board that we do not control. |
| 3 | ClickUp is retained as legacy context. Do not archive its list as part of this cutover. | The board selection does not authorise legacy cleanup. |
| 4 | Use the existing **Platform** board on prod-arc-haven. A fresh business Gateway is not a prerequisite. | This is the board Samuel selected. |
| 5 | GitHub owns issues, gates, evidence and Deploy records. Workboard owns the execution queue. | Evidence must survive a change of board. |
| 6 | Card status values are the Workboard status names. | Cards need no status mapping. |
| 7 | In ClickUp, never change the task status. Every card stays in `to do`. The card status goes in the **Card status** dropdown field. | Task statuses roll up into space and global views and make them a mess. |
| 8 | In ClickUp, create custom fields on the work cards list only. Do not add space or workspace fields, statuses or views for cards. | Other lists and global views stay clean. |
| 9 | Tags are only `gh:platform#N`, `track:<name>` and `owner:samuel`. No `status:` tags. | The native status field holds status. One place per fact. |
| 10 | Two agents never work on one card. On Workboard, `workboard_claim` decides. Legacy ClickUp cards use comment order (see Rules). | A card that two agents think is free must still go to one agent. |

## The card block

Put this fenced block first in the card description (ClickUp) or the card notes (Workboard). Keep keys in this order. Keys with no value can be left out, except the required ones.

```card
card: v1
id: wc-plat-117                # required. Stable. wc-plat-<issue> when a platform issue exists, else wc-<short-slug>
title: Customer Gateway as code # required. Same as the card title
track: gitops-framework         # required. security-rollout | gitops-framework | secrets | customer-gateway | golden-box | ops
status: ready                   # required. triage | backlog | todo | ready | running | review | blocked | done
priority: high                  # required. low | normal | high | urgent
owner: agent                    # required. agent | samuel. Who moves it next
claimed_by:                     # agent system + session link while someone works on it; empty when free
source: https://github.com/arcforgelabs/platform/issues/117   # source of truth; required when an issue exists
done_when: One customer file builds a whole Gateway.          # required. The gate, copied from the issue
next: Finish PR #118 review.    # required. One action, written so a new agent can start
blocked_by: []                  # card ids or issue refs (wc-plat-16, platform#25)
needs_samuel:                   # empty, or the one decision/approval needed (it also gets a decision card)
links: []                       # PRs, pages, threads
updated: 2026-10-21             # date of the last real change
```

The status names are the OpenClaw Workboard status names, so the block moves to Workboard with no mapping.

## Rules for every agent

1. **Read first.** Read the card block, then the `source` issue and its latest comment. Read `AGENTS.md` and `docs/tracking.md` in arcforgelabs/platform.
2. **Claim.** On Workboard, use `workboard_claim`. Keep its claim token for guarded writes and release. A comment is not a native claim. If the claim is refused, do not override the guard.

   On a legacy ClickUp card, the board's own comment order decides who gets it:
   1. Post a comment `claim: v1 <agent system> <session link>`.
   2. Read the card's comments again.
   3. The oldest `claim: v1` comment that has no later `release: v1` or `handoff: v1` comment holds the card. The board's comment time decides, not your clock.
   4. If that claim is not yours, post `release: v1` and take another card.
   5. If it is yours, set `status: running` and `claimed_by`, then work.

   The 24-hour stale-comment rule applies only to legacy ClickUp claims. To take a stale ClickUp card, post `release: v1 stale` and then claim it. Do not use this rule to replace Workboard claim expiry or native recovery.
3. **Work through GitHub.** Changes go by pull request. Evidence goes in the issue and the pull request, not only on the card.
4. **Hand off.** Before you stop, add one `handoff: v1` comment: what you did, what is next, links. On Workboard, explicitly call `workboard_release` with the claim token and next status. Use `review` for a source-only PR that still needs review. A comment alone does not release a native claim. On ClickUp, the hand-off comment releases the legacy claim. Keep `claimed_by`, `status`, `next` and `updated` current in the block.
5. **Samuel.** Set `owner: samuel` and `status: blocked` only when a person must act. Write the one ask in `needs_samuel`.
6. **Done.** Set `status: done` only when the `done_when` gate passed and the issue is closed. A docs PR does not complete the implementation or its live gates.
7. **Never** put a secret value on a card.

## Hand-off comment format

```
handoff: v1
by: <agent system> <session link>
did: <one or two sentences>
next: <one action>
links: <PRs, commits>
```

## Mapping to each tool

| Card field | ClickUp (legacy) | OpenClaw Workboard (current) |
|---|---|---|
| title | task name | card title |
| card block | first block of the description | first block of the notes |
| status | dropdown custom field **Card status** (same names). Never change the ClickUp task status: every card stays in `to do`, because task statuses roll up into space and global views | `status` (same names) |
| priority | priority | `priority` (same names) |
| track | tag `track:<name>` | label `track:<name>` |
| owner | tag `owner:samuel` when Samuel | `agentId` empty; label `owner:samuel` |
| claimed_by | block field; the `claim: v1` comment order decides | `workboard_claim` (claim token; other agents are refused) |
| source | block field; tag `gh:platform#N` | GitHub source link; label `gh:platform#N`. No automatic status sync |
| blocked_by | block field | `workboard.cards.linkDependency` upstream → downstream. Not the parent-index association |
| hand-off | task comment | card comment (`workboard_comment`) |

On Workboard, native status and claim state win when the block disagrees. Update the block after a native state change. On legacy ClickUp cards, the block wins over conflicting custom fields. GitHub still owns issue gates and evidence.
