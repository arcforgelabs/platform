# Handover: box defaults and box access

State on 18 November 2026, 00:10 UTC. For the Arc session that takes over this topic.

## Top priority (Samuel, 18 Nov 00:19 UTC)

Build the support access grant (#1534) first, before every other item here.
It must work on our own team server (c235hc, build `team-server`) as well as
on customer boxes. Reason: Arc Forge support must reach the team server
reliably, so that we can support it and start to move this work onto the
team server (Arc runs it there, not cloud sessions).

## Goal

A new customer box works well with no hand step: Knowledge and Lossless on,
skill installers that work (Homebrew), a usable default access mode, and a
reliable, recorded way for Arc Forge support to reach a box when its admin
allows it.

## Rules

- Stock OpenClaw first: stock config keys and stock `openclaw plugins` /
  installer commands in the `openclaw-gateway` role. No hand-built boxes.
- Every pull request stays a draft until Samuel types `Merge N` in the owning
  thread. Then mark it ready, wait for the full run, and merge.
- Live changes (plan/apply, role runs on a box) need a Deploy record and
  Samuel's go line, through the gateway lane only.
- Existing boxes: Samuel said (17 Nov) an admin agent changes them by hand; no
  role-run rollout for these defaults.
- Write to Samuel in ASD-STE100 simple English, one recommendation, and a
  decision card for each choice.

## Decisions Samuel made

| When (UTC) | Decision |
| --- | --- |
| 17 Nov 23:26 | Knowledge must be on by default on new boxes; a V1 item. |
| 17 Nov 23:27 | Same for Lossless (`@martian-engineering/lossless-claw`). |
| 17 Nov 23:48 | Use the most robust upstream path; if skills need brew, install brew by default on new boxes. |
| 17 Nov 23:53 | Offer two modes at install: Limited Access (sandbox, with a minimum usable default: internet, summarize, Knowledge working) and Full Access (guardrails off). Not yet built; see "Open". |
| 18 Nov 00:08 | Default access mode for new boxes: Limited Access (admin chats on the host; member chats sandboxed with internet). Full Access is an install option. |
| 18 Nov 00:10 | The mode is an account setting (toggle in platform settings). The first box creation asks for it with two big cards (Limited left, selected first; Full right; a simple graphic, almost no words), then Next or Finish. The pick becomes the account default. Issue #1542. |
| 18 Nov 00:19 | Support access grants are the top priority, so we can support the team server and start to move this work onto it. The team server (c235hc) is in scope for #1534. |
| 17 Nov 23:58 to 18 Nov 00:00 | A support lane that opens the support grant from a simple console UI is V0 and first priority: Samuel must help other people's boxes and his own. |

## Done

- #1531 MERGED (2225bff): every box (customer and internal) gets Lossless
  (stock `openclaw plugins install`, pinned 1.2.0), stock slots
  `memory: knowledge` and `contextEngine: lossless-claw`, memory-core off,
  notes-only memory search. Router embedding memory search removed (the memory
  slot is exclusive).
- Cause found for Knowledge being off on c235hc: the role gave these plugins
  only to internal profiles.

## In flight

- #1533 (draft): Homebrew on every new box (`tasks/brew.yml`): official
  installer pinned to Homebrew/install `e5b3c58` + sha256, run as `openclaw`
  with no sudo at `/home/linuxbrew/.linuxbrew`; analytics off. Tested in a
  container: installer and `brew install steipete/tap/summarize` work.
  Waits for `Merge 1533`.
- #1534 (issue): V0 support grant lane. Proposal: support policy always on the
  SSH app; the box principals file (with `expiry-time`) is the gate; grant
  stored with the box users in Keycloak; new short runner mode `support`;
  console "Allow support until / End now"; grant, end and SSH session events
  in one per-box record (Wazuh). Not started.

## Findings to keep

- Knowledge refuses every sandboxed session
  (`vendor/openclaw/extensions/knowledge/src/access.ts:184`). With our sandbox
  mode `all`, scribes fail and chats get no recall. Upstream has no setting
  to change this.
- Brew programs live on the host, so a sandboxed chat cannot run them; the
  sandbox also has no network (`docker.network: none`). Web search and web fetch
  still work (Gateway-side tools).
- Any command on the host as `openclaw` can read `~/.arcforge/secrets.json`
  (router key, backup key and passphrase, Twilio token) and every chat file.
  `openclaw` is in the docker group, so a host chat can become root on its box.
- Support paths today: Control UI = box users only (support refused on
  customer boxes, `tofu/modules/gateway-edge/access.tf`); support SSH = only
  with `support_access` in the customer file (c235hc has none); gateway runner
  = always on, fixed jobs only. Access sign-ins are not sent to Wazuh
  (Cloudflare refused the `access_requests` Logpush job, error 1004); SSH
  session start and end stay in the box sshd log.
- Thread "team server changeable from the console" holds draft #1532 (keep a
  box's own sandbox; relax checks). It waits for the access-mode rule from
  this topic. The role resets the sandbox block on every config job, and
  `checks.yml` asserts mode `all`.

## Open, in order

1. TOP PRIORITY: V0 support grant lane (#1534). The team server (c235hc) is
   the first box to prove it on. Done means: Samuel opens a grant for the
   team server from the console, support reaches it, the grant ends on time
   or on "End now", and the record shows each step. Interim for c235hc: add `support_access:
   {until, granted_by, record}` to `customers/c235hc.yaml`, plan and apply
   `tofu/customers`, then a role run.
2. Merge #1533 when Samuel types `Merge 1533`.
3. Access modes: Samuel chose Limited Access as the default (18 Nov 00:08). Build it:
   Limited Access = agent sandbox `off`, member role `sandbox: required`
   with Docker `bridge` network, administrators on the host (Knowledge,
   scribes, brew work for them; members get internet but not Knowledge).
   Full Access = sandbox off for every chat. The pick is a customer-file field
   the role writes and `checks.yml` follows; then tell the #1532 thread the rule.
   Draft page source: project files `box-access/box-access.source.html`
   (passes every check except phone-width reflow).
4. Read the failed scribe conversation on c235hc (Samuel, Control UI >
   Knowledge > Scribes > Open conversation) to confirm the sandbox cause.
5. V1: per-box "who accessed, when, how long" report (Access sign-ins + box
   sshd and job logs into Wazuh).
