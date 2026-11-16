# Deploy draft: five OpenBao voters and Raft timing

SOURCE DRAFT ONLY. The queue TOML for one go is `queue.toml` beside this
file. It becomes a Deploy record (docs/tracking.md) when the
gates below pass. One typed go from Samuel starts the queue; the gateway lane
runs one job at a time; a failed check stops the queue.

Why: the OpenBao docs recommend five voters (two can stop at once) and
`performance_multiplier = 1` for production. Three voters tolerate one.
Related: #1168, #1203, #1214.

## Gates before the go

1. Passed 14 Nov 2026 11:23 UTC: Deploy #1236 repaired #1168, and
   `raft-check` lists three voters at their tailnet names. The voters job
   runs `raft-check --addresses` first (#1240), so it refuses while any voter
   is at a loopback address.
2. #1214 (clients use any voter) is merged (df674ad) and its gateway parts
   are installed (Deploy #1215). Its Agent parts go in the first two jobs
   below, at the three voters, before any new box.
3. This source is merged inside the window only: `raft-check` then expects
   five voters, so a merge before the boxes exist makes it fail.
4. The Arc routes for `wazuh-agent-openbao-4` and `-5` exist (deploy gate
   thread owns the Arc route files).

## Spend

Two Linode 2GB boxes in Sydney, US$12 a month each (US$24 a month). No new
supplier. Samuel's go on the record is the spend approval.

## Jobs, in order

| Job | Commands | Hand steps |
|---|---|---|
| agent | Arc wires `openbao-agent-check <sha>` (dry run: picker, failover timer, loopback proxy 8100 on each `openbao_agents` machine), then `openbao-agent <sha>` only after that dry run exits 0. Source at or after the #1254 merge (dry-run fix for a machine with no failover timer yet). The wire is live since Deploy #1246; check each Agent's `/run/openbao-agent/addr.env` names a voter and its token works | none |
| plugin | Arc points the OpenClaw vault plugin on Haven at `http://127.0.0.1:8100` (the Agent's proxy), then one plugin secret read | none |
| tools | `sudo -n platform-role-self <sha>` | none |
| boxes | `sudo -n platform-tofu plan tofu/prod-forge-openbao` (expect 6 to add: 2 join keys, 2 boxes, 2 firewalls; 0 change; 0 destroy), then `apply`, then `list-outputs` | none |
| writers | `mint-token --master openbao mint openbao-{4,5}-{r2,audit}-writer` as in `docs/deploy-drafts/openbao-raft/queue.toml`, with the new boxes' addresses | one `staff-approve --count 4` YubiKey sign-in |
| seal inputs | `sudo -n platform-openbao bootstrap <sha>`; merge its pull request (four SOPS files) with the four register rows set live | none |
| voters | `sudo -n platform-openbao raft-playbook <sha>`: one voter at a time; joins 4 and 5, and restarts 1 to 3 once for the new peer list and `performance_multiplier = 1` | none |
| identities | `scripts/openbao/staff-ceremony.sh --raft <sha>` (snapshot certificates for 4 and 5), then `platform-openbao raft-check <sha>` (five voters at tailnet names, one leader) | recovery kit YubiKey PIN and touch |
| backups | `platform-openbao snapshot-check <sha>` | none |
| monitoring | Grafana apply (Alloy tokens for 4 and 5; the "OpenBao no active node" rule from #1240 covers voters 1 to 5), `wazuh-agent-openbao-4 <sha>`, `wazuh-agent-openbao-5 <sha>`, `wazuh-status` | none |
| failover proof | No extra job. The voters job restarts each voter once, the leader too, so the leader moves at least once. After it: `raft-check` (five voters, one leader), `snapshot-check`, and one plugin secret read on Haven through `127.0.0.1:8100`. All pass. There is no step-down job: #1216 showed a step-down can stop the vault, and #1240's guard is the safe path | none |

The inventory change `openbao_raft_performance_multiplier: 1` is in this
source, so the voters job applies it with the rolling restart.

## Stop and undo

Stop on any failed check. Keep all Raft data. A new box that fails to join is
removed only through a reviewed `destroy-target`, a Deploy record and
Samuel's named delete go. Never restore a snapshot over production.

## Not in this record

The transit-sealed restore drill (#778, PR #946) and an unseal box restore
drill. They prove recovery from backups; they do not add voters.
