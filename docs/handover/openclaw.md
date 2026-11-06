# OpenClaw handover: the remaining platform build

Status: 4 November 2026, 13:40 UTC. From this date OpenClaw does all remaining platform build work: code, queues, runs and merges. Arc is the main agent (Samuel, 6 November 2026): it takes the items and gives work to the other lanes. Claude keeps the schedule and the diagrams. A Claude review is optional: ask for one on a pull request when you are not sure about a change. No step waits for a Claude review. When Claude reviews, it also fixes what it finds, and asks OpenClaw to review a fix it is not sure of.

This file is the index. The full detail of each item is in its GitHub issue. The umbrella issue is [#785](https://github.com/arcforgelabs/platform/issues/785). OpenClaw picks its own way of working; this file gives the plan, what is done, the known problems, the technical limits and the design notes.

## 1. The plan

The master build order is [#215](https://github.com/arcforgelabs/platform/issues/215): 28 steps and a go-live audit. 23 steps are done. The steps left run in this chain:

```text
OpenBao nodes 2 and 3 (#742, #743) ─┐
3.7 staff Keycloak gates (#721) ────┼─> 5.2 customer Gateways (#780) ─> 5.3 tailnet lock (#782) ─> go-live audit (#231)
queue 775: Wazuh (#779, #781) ──────┘
5.4 golden workstation (#201, #699) runs on its own.
```

The projected finish is about 10 November 2026 (range 7 to 13 November). The gateway queue (one lock) is the main hold, not the speed of the code.

## 2. What is done

| Area | State | Record |
|---|---|---|
| New gateway prod-forge-gateway | Live, all keys made once | #215 phase 2 |
| Secrets in OpenBao | Done (4.3); Bitwarden Secrets Manager retired | #221 |
| OpenBao unseal box and transit seal | Live; main host unseals through transit (13:03 UTC 4 Nov: sealed false) | #680, #739 |
| Staff Keycloak | Rebuilt with YubiKey passkeys; restore drill, door, nightly R2 copy, email theme | #536, #599 |
| Customer sign-in (5.1) | Live at accounts.arcforge.au/realms/arcforge | #677 |
| Linode sign-in behind a YubiKey (3.6) | Done | #215 |
| wazuh-1 (3.1) | Box built; manager role and agents not yet applied | #728 |
| c0test golden test box | Built; sandbox checks 1, 2, 4, 6, 7 pass | #615 |
| Claude to Arc Agent2Agent door | Access app and peer token live; Haven channel off | #531 |
| Batch go for queues, one sign-in for many mints | Merged | #697, #693 |

## 3. The items

| Issue | Item |
|---|---|
| [#787](https://github.com/arcforgelabs/platform/issues/787) | Fast gateway work: a dry run before each live job, lanes per target box, one ansible-core version, cached local tests. Do this first; improve on it where you can |
| [#781](https://github.com/arcforgelabs/platform/issues/781) | Gateway queue role: queue 775, merge order, the operator route |
| [#778](https://github.com/arcforgelabs/platform/issues/778) | OpenBao after the transit seal move |
| [#779](https://github.com/arcforgelabs/platform/issues/779) | Wazuh after queue 775 |
| [#780](https://github.com/arcforgelabs/platform/issues/780) | Step 5.2 customer Gateways |
| [#782](https://github.com/arcforgelabs/platform/issues/782) | Step 5.3 tailnet lock and one tag per box |
| [#783](https://github.com/arcforgelabs/platform/issues/783) | Sign-in box follow-ups |
| [#784](https://github.com/arcforgelabs/platform/issues/784) | c0test golden box checks and hardening |
| [#231](https://github.com/arcforgelabs/platform/issues/231) | Go-live audit and clean-up (handover comment 6631908467) |
| #721, #722, #727, #742 to #748, #756, #758 | Already with OpenClaw |
| #723, #725, #531, #201, #699, #511, #608 | Take as they stand |
| [#848](https://github.com/arcforgelabs/platform/issues/848), [#846](https://github.com/arcforgelabs/platform/issues/846), [#792](https://github.com/arcforgelabs/platform/issues/792) | Team box (added 6 November 2026). Order: build the #848 maintenance gateway first; it then deploys the #846 bare metal team box (G1 to G5) as its proof. Only #846 G0 offline code runs in parallel. Then the #792 Haven cut-over. Plan: `docs/plans/team-gateway.md` (PR #847) |
| #804, #812, #813, #814 | Test boxes, hands-free customer builds, mint scope check, purchase to Gateway (added 5 November 2026) |
| #785 comment "Coverage check" | Every other open platform issue: on the build path, or backlog |

[#215](https://github.com/arcforgelabs/platform/issues/215) is superseded by #785; its top maps each open step to its new issue. The #215 gate still holds before go-live: `tofu/estate` output `gate = true` and a clean nightly drift run.

## 4. In flight

| What | State |
|---|---|
| Queue [#775](https://github.com/arcforgelabs/platform/issues/775) (Deploy #728) | NOT run. Nothing changed on the gateway. |
| Queue #754 / Deploy #751 | PR #749 merged (e33a340). The tailscale apply failed (#776); fix #770 merged (9d86a84). A green apply closes #751, #754, #776. |
| Open pull requests | See section 5. |
| Spent or stale Deploy queue records | #703, #708, #713, #716, #729, #740, #741, #765, #772: close each with its result. |

## 5. Known problems

Review findings, most severe first (full detail in each GitHub review):

| Where | Problem |
|---|---|
| [#771](https://github.com/arcforgelabs/platform/pull/771) (#756) | P1: `mint-token` `put_openbao` marks a refused write as "uncertain", so `cmd_mint` keeps an orphan live Cloudflare token (`test-staff.py:165` fails, role-test red). Do not install this head with a role run until it is fixed. P2: `docs/stack-keys.md` must say that only the script enforces the stack-write approval, or add `control_group`. |
| [#764](https://github.com/arcforgelabs/platform/pull/764) (#743) | Conflicts with main in `ansible/inventory/hosts.yml` (#766 removed the `migrate` comment). Rebase after #757 merges. `scripts/openbao/test-snapshot-alert.py` runs in no workflow, and CI has no promtool. |
| #752 and #760 | Conflict in `platform-customer-gateway` MODES, the playbook comment and the role README. Merge #752 first. #752 needs a code-owner approval. |
| #757, #759, #773 | Need fresh gateway plans after main was merged in at 13:21 UTC. |
| #767, #768 | Wait for the gateway-runner role install in queue 775. |
| tools#393 | Stale base #391 (158 commits behind). `sentryShadow` mapping bug; `routing()` throws for all apps. `sentry-clickup-deploy.yml` acts live on merge. |
| tools#444 | The link for #415 item 4 points the wrong way. |
| Stale drafts | tools#391, tools#383, platform#596, platform#582: rebase before review. |

Platform problems found in the work:

| Problem | Effect | Record |
|---|---|---|
| Three Ansible versions: 2.17.7, 2.21.5, and the unpinned apt package on the gateway | `ansible_managed` is undefined in `copy` content on the newer version; queue 741 failed on it | #741, #755, #787 |
| `platform-tofu ... output -json alloy_env` failed in queue 765 | Alloy on wazuh-1 has no token. Fix #774 merged (6371da4), not run yet | #765, #774 |
| No dry run before a live job | Each live failure cost about 30 minutes and a new run. Ansible check mode would have found both Wazuh errors | #787 |
| One process slot for the whole gateway, but the code already has a lock for each stack | Jobs on different boxes wait in one line | #787 |
| `devices.yaml` out of step with the tailnet | A device removed by hand fails the tailscale plan | #770 |
| `plan.yml` re-runs keep the old merge commit | A branch must merge main to pick up a fix on main | review thread |
| Transit seal token (orphan periodic, 24 hours) renewal not checked | The main host cannot unseal after a restart one day later if it does not renew | #778 |
| Restore drill assumes the static seal | A drill of the main host cannot unseal | #778 |
| Plan token has only Tunnel Read | `tofu/keycloak-host` plan gives 401 | #705 |
| `scripts/gateway/rotate-key` and `scripts/tailscale/place-oauth-client` read a gateway sudo password through bitwarden-guard | That password does not exist | #608 |
| `model-login` ended with EACCES while the Gateway held its plugin lease; `--tags restore-check` may skip untagged `set_facts` | Login and restore check can fail | #784 |
| A Claude session call to `team.arcforge.au/a2a/v1` got 403 at 13:20 UTC | The Network secret did not reach that session; the Haven channel is still off | #531 |
| `docs/work-cards.md` names ClickUp | ClickUp ends on 10 November 2026 | — |
| Haven runs OpenClaw 2026.10.9 | Some keys in the upstream main docs (for example `delegateToolsTo`) are not in that version | #127 |

## 6. Technical limits

- prod-forge-gateway has one update lock, so one gateway job runs at a time. A merge to platform `main` is a gateway job when it touches a stack that applies on merge (tofu/docs-site, tofu/tailscale, tofu/xforge-b2) or needs a role run. When main moves during a queue, jobs that name the old head stop.
- The gateway has no sudo password and no root shell. Operators run only `sudo -n platform-tofu plan|apply|destroy-target|new-state-key|list-outputs`, the mint scripts and the installed `platform-*` commands. Anything else goes in as code; a role run (`sudo -n platform-role-self main`) installs it from main.
- The gateway plans with the `.github/workflows/plan.yml` on main only (#56). The gateway plan takes about 8 minutes and must run on the gateway. The required GitHub tests take about 7 minutes for each push (measured on #774).
- An operator cannot read a stack's sensitive outputs; the root mint scripts can (#593).
- Today the commands reach the gateway over SSH from workstation-01, with the key in the Bitwarden desktop SSH agent (it works only while Bitwarden is unlocked). Haven reaches workstation-01 on SSH port 2222 (#598).
- Mints need Samuel's YubiKey sign-in. One sign-in covers up to 8 mints (`staff-approve.sh --count N`, #693). The staff Keycloak admin token needs his admin passkey, usually the second "samuel" entry.
- The staff Keycloak host is reachable only while its door is open (#599).
- Queue tool: `scripts/gateway/queue-check` (`preflight`; `go`; `job`, exit 0 run, 3 pause, 4 stop). Design: #696.
- If you want an optional Claude review, request it on the pull request: a review request or a pull request comment wakes the reviewing Claude thread. An issue comment does not.

## 7. Design notes

- One owner for each fact. Secrets live in OpenBao. Machines get OpenBao certificates. People sign in through the staff Keycloak with a YubiKey.
- One job for each box, built from code (`tofu/` and `ansible/`), on Ubuntu 26.04. Customer boxes are `prod-gw-<random id>-01`, built from one customer file (`customers/<id>.yaml`).
- OpenBao stays on plain boxes with Raft, not Kubernetes. The order is seal move first, then nodes 2 and 3.
- Customers see one sign-in (accounts.arcforge.au) and never the tailnet. Customer secrets are used by the agent but never read from disk.
- Object storage is R2. Tailscale SSH stays off; OpenSSH stays.
- Use stock upstream OpenClaw settings. Record any difference from upstream in `docs/github-alignment/register.toml`.
- A new long-lived key adds its row to `docs/secrets/register.toml` in the same change.
- Keep `docs/handover/state.md` current. When the file and an issue differ, the issue wins.

## 8. Claude threads and where their work is

Each Claude thread below has stopped build work. Its committed work is in the named pull requests and issues. Queue drafts that lived outside the repo are now in [queues/](queues/): `queue-775.toml` (not run), `queue-D-draft.toml` (5.2) and `queue-E-draft.toml` (audit deletes). The review findings index is [review-findings.md](review-findings.md).

| Thread | Worked on | Where the work is | Left (issue) |
|---|---|---|---|
| Design batch go-line approval for gateway queue | Gateway queue, batch go, queue-check | #696, PRs #693, #697, #737; finished queue records 716, 729, 740, 741, 754, 765 (results in their comments) | #781 |
| Remove the gateway queue bottleneck | Dry run, lanes, one Ansible version, local tests (design only, no code) | #787 | #787 |
| Build OpenBao unseal box and three-node cluster | Unseal box, transit seal move | #675 (final state: comment 6632004725), #680, #739, PRs #734, #753, #766, #769; open PR #773 (branch `claude/project-thread-2ypinn`, merge before queue 775's role run) | #778, #742, #743 |
| Finish Wazuh manager and first agents | wazuh-1 manager and wave 1 agents | #185, #728, PRs #733, #755, #774; final state on #779 (comment 6632007778) | #779 |
| Rebuild wazuh-1 for step 3.1 | wazuh-1 box (step 3.1 box done) | #185, #728 | #779 |
| Script customer gateway restore gate | Restore gate script | #747, PR #752 | #780 |
| Map golden box sandbox defaults | c0test build and sandbox checks | #615, #569, PRs #643, #647, #661, #663, #685, #706, #712, #715 | #784 |
| Deploy final customer sign-in | Step 5.1 customer Keycloak | #677, PRs #700, #702, #704 | #783 |
| Fix staff sign-in email stacking and design | Staff Keycloak restore drill, door, R2 copy, email theme | #599, Deploys #603, #619, #635, #656 | #783, #721 |
| Plan staff Keycloak sign-in page and OIDC | Branded staff sign-in page, staff OIDC (plan only) | #727 | #727 |
| Update platform docs and agent handover | Handover docs | PR #717, PR #777 | #785 docs list |
| Clean up the platform (delete list) | Delete list, tag:monitoring removal | PR #749, #751, #754, #776 | #231 |
| Review OpenClaw pull requests | Reviews of the OpenClaw pull requests | [review-findings.md](review-findings.md) | reviews only when asked |
| Hand more build work to OpenClaw (this file) | Handover | #785, this file | — |

Pages for Samuel (outside the repo): build progress https://claude.ai/artifact/6SYW9TY3qsWQAgiC4tGkd6, queue lanes plan https://claude.ai/artifact/QNpy5BdMxyvJeqGzhPZsYf, platform handover https://claude.ai/artifact/QnRPE7tUrtpCMzkMyLDeBT, staff sign-in plan https://claude.ai/artifact/BqBDswmpRFVfzu56yYd6nz.
