# Work cards

Schema: Work Card v1. Issue: #124.

One card is one piece of agent-sized work. The card must make sense to any agent system: Claude projects, Cursor projects, ChatGPT spaces, or OpenClaw native agents. No field depends on one tool.

GitHub (`arcforgelabs/platform`) stays the source of truth for gates, evidence, deploy records and serious issues. The card says what to do next and who has it.

## Where cards live

| Phase | Board | How to reach it |
|---|---|---|
| Interim (now) | ClickUp list **Platform migration (work cards)**, space Information Tech | ClickUp connector or API |
| Target | OpenClaw Workboard on the business OpenClaw Gateway, board `platform-migration` | Workboard agent tools, `openclaw workboard` CLI, Gateway RPC `workboard.*`, or an MCP bridge |

The card block is the same in both. Moving a card from ClickUp to Workboard copies the block and the hand-off comments. Nothing else is needed.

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
2. **Claim.** Two agents can both see a card as free. The board's own comment order decides who gets it:
   1. Post a comment `claim: v1 <agent system> <session link>`.
   2. Read the card's comments again.
   3. The oldest `claim: v1` comment that has no later `release: v1` or `handoff: v1` comment holds the card. The board's comment time decides, not your clock.
   4. If that claim is not yours, post `release: v1` and take another card.
   5. If it is yours, set `status: running` and `claimed_by`, then work.

   A claim with no comment for 24 hours is stale. To take a stale card, post `release: v1 stale` and then claim it. On Workboard, use `workboard_claim` instead: it gives one claim token, and the card refuses changes from other agents until the claim is released.
3. **Work through GitHub.** Changes go by pull request. Evidence goes in the issue and the pull request, not only on the card.
4. **Hand off.** Before you stop, add one `handoff: v1` comment: what you did, what is next, links. It also releases your claim. Then set `claimed_by` empty, update `status`, `next` and `updated`.
5. **Samuel.** Set `owner: samuel` and `status: blocked` only when a person must act. Write the one ask in `needs_samuel`.
6. **Done.** Set `status: done` only when the `done_when` gate passed and the issue is closed.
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

| Card field | ClickUp (interim) | OpenClaw Workboard (target) |
|---|---|---|
| title | task name | card title |
| card block | first block of the description | first block of the notes |
| status | dropdown custom field **Card status** (same names). Never change the ClickUp task status: every card stays in `to do`, because task statuses roll up into space and global views | `status` (same names) |
| priority | priority | `priority` (same names) |
| track | tag `track:<name>` | label `track:<name>` |
| owner | tag `owner:samuel` when Samuel | `agentId` empty; label `owner:samuel` |
| claimed_by | block field; the `claim: v1` comment order decides | `workboard_claim` (claim token; other agents are refused) |
| source | block field; tag `gh:platform#N` | `sourceUrl` link; label `gh:platform#N` |
| blocked_by | block field | `workboard_link` parent → child |
| hand-off | task comment | card comment (`workboard_comment`) |

The block wins when a tool field and the block disagree.
