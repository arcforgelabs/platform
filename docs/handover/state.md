# Platform state, 4 Nov 2026

Status: **draft snapshot**, written 4 Nov 2026 at about 10:45 UTC, updated 13:30 UTC. It goes old fast. Each line links the issue that owns the fact; the issue wins when the two differ. Refresh this file in its own docs PR, not in a code PR.

Build order: [platform#215](https://github.com/arcforgelabs/platform/issues/215). Progress page (Samuel's view): [Platform build progress](https://claude.ai/artifact/6SYW9TY3qsWQAgiC4tGkd6).

## Who builds now

From 4 Nov 2026 13:22 UTC (Samuel): **OpenClaw agents do all platform build work.** Claude sessions review that work on GitHub and keep Samuel's progress page current. Claude threads hand their unfinished items to OpenClaw through the thread "Hand more build work to OpenClaw".

## Recent work

| Area | State | Owner issue |
|---|---|---|
| Customer sign-in (step 5.1) | **Live** since 4 Nov 06:57 UTC: `accounts.arcforge.au`, realm `arcforge`, on `prod-keycloak`. Its keys come from OpenBao. No customer accounts yet. The customer mail key is not made yet. | [#677](https://github.com/arcforgelabs/platform/issues/677), [#170](https://github.com/arcforgelabs/platform/issues/170) |
| Keycloak host plan | `tofu/keycloak-host` plan fails with 401: the plan token cannot read the tunnel token. | [#705](https://github.com/arcforgelabs/platform/issues/705) |
| wazuh-1 rebuild (step 3.1) | Box built 3 Nov (build `2026-10-28a`). `platform-wazuh finish` passed in queue 713: default passwords changed, all 4 units active. Delete lock on (#714). Sealed in queue 716. Left: a PR with the sealed file, then `shred` in a later queue. | [#399](https://github.com/arcforgelabs/platform/issues/399), [#185](https://github.com/arcforgelabs/platform/issues/185) |
| Cloudflare key rotation | **Done.** Queue 708 rotated 36 stack tokens with one sign-in. New names `<stack>-20261104`, expiry 2 Feb 2027. Register updated in #711. Two new Keycloak keys have no rotation-plan entry yet. | [#678](https://github.com/arcforgelabs/platform/issues/678), [#629](https://github.com/arcforgelabs/platform/issues/629) |
| OpenBao unseal box (#193 phase 3) | Box built (`prod-forge-openbao-unseal`). First start stopped on a false alarm (fixed #707), reset failed on a wait loop (fixed #710). Queue 716 initialised and unsealed it, and revoked its root token. Left: the recovery-kit PR. Raft nodes 2 and 3 come later. | [#680](https://github.com/arcforgelabs/platform/issues/680), [#675](https://github.com/arcforgelabs/platform/issues/675) |
| c0test sandbox checks | Queue 713: 53 checks pass, 1 fails. A new chat's shell cannot read the secrets file and has no network. The failed check was the Skill Workshop turn; #715 drops that turn from the CLI test. Channel checks need a test channel. | [#615](https://github.com/arcforgelabs/platform/issues/615), [#569](https://github.com/arcforgelabs/platform/issues/569) |
| Gateway go queue | **Live.** One typed go approves a listed queue of jobs (#697); one staff sign-in approves a batch of key reads (#693, #694). | [#696](https://github.com/arcforgelabs/platform/issues/696), [#690](https://github.com/arcforgelabs/platform/issues/690) |
| Stale issue clean-up | On 4 Nov the old track steps (Security 2 to 14, GitOps 1 to 9, Secrets 1 to 4) closed as not planned: #215 replaced them. Old failed Deploy records closed with a reason. | [#215](https://github.com/arcforgelabs/platform/issues/215) |
| Monitoring box | `prod-monitoring` deleted (Deploy #654). Monitoring is Grafana Cloud only. Host monitoring is dark since 4 Nov: no Wazuh or Alloy data reaches Grafana until the Wazuh deploy (#728) finishes. `tag:monitoring` is gone from `tofu/tailscale/policy.hujson`; confirm the live policy separately. Alert plan: [`tofu/grafana/README.md`](../../tofu/grafana/README.md). | [#155](https://github.com/arcforgelabs/platform/issues/155), [tag-exceptions.md](../tag-exceptions.md) |
| Secrets | Cloudflare master and Linode parent are in OpenBao (4.3 done). Bitwarden Secrets Manager is empty and retired. | [#221](https://github.com/arcforgelabs/platform/issues/221), [#30](https://github.com/arcforgelabs/platform/issues/30) |

## Gateway queues

| Queue | State |
|---|---|
| [#703](https://github.com/arcforgelabs/platform/issues/703) | Ended. Role run, c0test checks, wazuh-1 report. |
| [#708](https://github.com/arcforgelabs/platform/issues/708) | Ended 09:35 UTC. Cloudflare rotation passed; unseal reset and c0test rerun stopped (fixed since). |
| [#713](https://github.com/arcforgelabs/platform/issues/713) | Ended about 10:40 UTC. Role run and wazuh finish OK; unseal retry skipped; c0test 53 of 54. |
| [#716](https://github.com/arcforgelabs/platform/issues/716) | Ended about 11:00 UTC. Unseal box initialised and unsealed, root token revoked, snapshot upload OK. wazuh-1 passwords sealed (SOPS file goes in a PR). |

## Build order steps still open

22 of 28 steps are done (checked against the issues on 4 Nov 11:15 UTC).

| Step | What | Waits on |
|---|---|---|
| 3.1 | wazuh-1, agents, Grafana security alerts ([#185](https://github.com/arcforgelabs/platform/issues/185), [#399](https://github.com/arcforgelabs/platform/issues/399)) | The PR with the sealed password file, then a `shred` job in a queue |
| 3.7 | Staff Keycloak update path ([#599](https://github.com/arcforgelabs/platform/issues/599)) | Steps 1 to 4 live. A 26-hour no-upload alarm (#155) and a restore drill from R2 |
| 4.2 | Staff sign-in link and control groups ([#220](https://github.com/arcforgelabs/platform/issues/220)) | Live since 2 Nov. One real staff sign-in with Samuel's YubiKey (`staff-login.py`), and Arc's vault plugin on `/run/openbao-agent/token` |
| 5.2 | Customer Gateways from customer files ([#117](https://github.com/arcforgelabs/platform/issues/117)) | c0test passes 53 of 54 checks. A rerun with the #715 fix, then the Horizon and Embark rebuilds |
| 5.3 | Tailnet lock, flow logs, one tag per box ([#194](https://github.com/arcforgelabs/platform/issues/194)) | Not started. Waits on 5.2 |
| 5.4 | Recommended workstation; workstation-01 rebuild ([#201](https://github.com/arcforgelabs/platform/issues/201), [#699](https://github.com/arcforgelabs/platform/issues/699)) | The encrypted X Forge rebuild, which needs Samuel's separate wipe approval |

The 13-line clean-up list at the end of #215 is also open.

## Next known items

- Next queue: wazuh-1 `shred`, after the seal PR merges. Unseal recovery-kit PR ([#680](https://github.com/arcforgelabs/platform/issues/680)).
- First nightly R2 backup of `prod-keycloak` and its Wazuh agent check (5 Nov).
- Customer mail key for `prod-keycloak` (permission name fixed in #704), then the mail test after the unseal box and Raft.
- Staff Keycloak test email ([#656](https://github.com/arcforgelabs/platform/issues/656)): one admin sign-in, after the queue.
- Docs and scripts that still name a gateway sudo password ([#608](https://github.com/arcforgelabs/platform/issues/608)).
