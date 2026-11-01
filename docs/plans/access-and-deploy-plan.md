# Access and deploy plan

## Current continuation — 1 November 2026

**This dated plan is not proof of native Linux login or artifact feedback.**

Cloudflare Access + Keycloak → fresh Linux app login → authorised remote Haven → local artifact → annotation in chat.

Use the [current Claude Code handover](https://github.com/arcforgelabs/artifacts/blob/cursor/platform-upgrade-2026-10-30/artifacts/platform-upgrade-2026-10-30/next-steps.md).
It owns the seven acceptance checks and current source findings.
Keep the separate MFA workaround paused under [#498](https://github.com/arcforgelabs/platform/issues/498).
Keep Haven data and conversations. Do not apply an older “start from zero” instruction to this path.
Workstation provisioning, server desktop setup and SSH routing do not prove native-app authentication or annotation.
Existing review, merge, Deploy, recovery and live approval gates remain.
This documentation update authorises no implementation, installation or cutover.

The old gateway swap is complete. Do not repeat it from this older plan.
Current #503 prepares the bounded root audit; installation and recovery remain unproved.
The staff Keycloak host decision moved to Google Cloud. Merged work-host records are not a Haven cutover.


State on 25 October 2026, 23:35 UTC. Visual page: [access-and-deploy-plan.html](access-and-deploy-plan.html) (open it in a browser).
Tracking issue: see the issue that links this file.

Three goals, plus one design change:

1. Tailscale-only access: every admin connection goes over the tailnet, by tag, from rules in git. No public SSH. No WireGuard lanes.
2. Golden box on command: one command builds a clean customer OpenClaw server from code.
3. Safe users and recorded support access: customer staff sign in safely, and every shell session by our staff or agents on a customer box leaves a record the customer can check.
4. Fresh forge server: replace prod-forge-gateway with a new host built from code.

## Rules that shape this plan (Samuel, 25 Oct 2026)

- One job per box. Each job gets its own small Linode with its own tailnet tag, built by OpenTofu. No customer data on a box with another job. Example: the docs agent for docs.arcforge.au moves off the forge server to its own small box.
- Start from zero. Customer accounts and details are made new. No old data comes across.
- No Supabase. ClawRouter is the target model router; LiteLLM is retired (infrastructure#441).
- Commit work to GitHub often, so every agent system reads the same state.

## Goal 1: Tailscale-only access

| Part | State | Record |
|---|---|---|
| Tailnet policy in git, applied on merge from the forge server | Done; gate test passed | platform#100, #143, #18 |
| Old Terraform stacks and state files | Gone | infrastructure#411, platform#18 |
| Tailscale SSH | Off on every checked host; no `ssh` rule live (Tailworm) | security#11 |
| Customer boxes | Done in code: Linode firewall drops all inbound; sshd on 2222 only, root login and passwords off | `ansible/roles/openclaw-gateway`, `tofu/modules/customer-gateway` |
| Forge server: Linode firewall, Docker firewall rules, root login | Open, assigned to Samuel, not claimed | security#10 |
| Tailnet lock | Off | security#11 |
| B2 admin key | Not retired | platform#18 |
| WireGuard support lanes | Still used by some agents; no removal issue found | none |
| Agent host node `tag:agent-node` | On hold: it adds Tailscale SSH rules | platform#113 |

Next step: decide the fresh forge server (below). It closes security#10 by its build.

## Goal 2: Golden box on command

| Part | State | Record |
|---|---|---|
| Customer file, module, role | On main | platform#118, #119, #125 |
| Rebuild and timing scripts | On main | platform#123 |
| Test box `prod-goldtest` | Not built; waits on Samuel's pick A | platform#122 |
| Customers stack in the runner apply list | Not yet; add after the first test build passes | platform#117 |

Next step: Samuel picks option A on the open card in the "Golden box fast rebuild" thread. Then an agent builds `prod-goldtest` from the forge server and runs two timed rebuilds.

## Goal 3: Users and recorded support access

| Part | State |
|---|---|
| Customer staff sign-in: Cloudflare Access, staff group, email code, 24 h | Done in code (platform#118), never applied |
| Arc Forge support (web): one shared Access group, 8 h | Done in code |
| Customer accounts | Made new from the customer file; no old data |
| Shell access by our staff and agents | Today: direct to port 2222 over the tailnet, not recorded |
| Recorded shell sessions | No plan |
| Customer sign-up service and customer messages to us | No plan |

Recommended design for recorded sessions (decision card in the project thread):

- One support jump host on its own small Linode and tag. It is the only host that can reach customer port 2222.
- OpenBao signs a short SSH certificate per ticket. The certificate names the person and the ticket, and ends by itself. (OpenBao code is in this repo; its host is not built yet.)
- The jump host records each session (input and output) and logs each connection.
- Each record goes to a write-once bucket (B2 or R2 Object Lock; see platform#101). A customer can get a copy of their own records.

- Network layer: our tailnet is on Tailscale **Premium** (US$18 a month, 1 seat, billed on the 8th). Premium includes network flow logs (source, destination, port, protocol, bytes; 30 days; contents are not logged; denied attempts are not logged) and log streaming. Turn flow logs on by code (`tofu/tailscale`, `tailscale_tailnet_settings`; not managed there today) and stream them into the same write-once bucket. These logs need no Tailscale SSH.

Why not the other ways:

- Tailscale's own SSH session recording records only Tailscale SSH sessions, so it needs Tailscale SSH on (now off for Tailworm). Tailscale no longer offers it to new users (`tsrecorder` support ends August 2027) and points to its paid Privileged Access Management add-on ([docs](https://tailscale.com/kb/1246/tailscale-ssh-session-recording)).
- A record kept on the customer box proves less, because we hold root there.

## Fresh forge server

Keep (the reason the server exists): the plan and apply runner, stack keys and encrypted state, key minting for Cloudflare and B2, deploy records.

Drop (broken or retired): LiteLLM (`forge-llm-gateway`), the old console and its browser workers, `forge-gateway-postgres` (old console data), old Caddy routes and public names.

Own small box each, later: docs agent, customer sign-up, customer sign-in (Cloudflare Access now; customer's Google or Microsoft login later), support jump host, customer messages.

Recommended swap (decision card in the project thread):

1. Add an OpenTofu stack for the new forge server: Ubuntu 24.04 LTS (platform#148), Linode firewall drop-all inbound, one-use `tag:gateway` tailnet key, no Docker, root login off.
2. The old forge server applies that stack, so provider writes still come only from the forge server.
3. Run the `gateway-runner` role on the new server.
4. Make every key new: agents mint Cloudflare and B2 keys; Samuel makes two Tailscale clients and one GitHub App key in the consoles. Revoke the old keys.
5. Prove one plan and one apply on the new server.
6. Destroy the old server and its disk. This step cannot be undone, and it deletes the old console data.

## Gaps and one fix each

| Gap | Recommendation |
|---|---|
| Recorded support sessions | Jump host, OpenBao short certificates, write-once log store |
| Agent node on hold (platform#113) | Remove its Tailscale SSH rules; use plain sshd on 2222, like customer boxes |
| WireGuard lane removal | Open one removal issue with a list of lanes; remove each when its user has a tagged node |
| Forge server firewall (security#10) | Closed by the fresh forge server build |
| Customer sign-up and messages | Customer file pull request now; one small service on its own box later |
| Tailnet lock | Turn on after the agent nodes exist |
| Customers stack apply | Add after the first test build passes |

Not checked for this plan: the security and infrastructure repositories were read only through comments cited in project threads; no host was logged in to.
