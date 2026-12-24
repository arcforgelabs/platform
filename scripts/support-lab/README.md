# Platform Support Lab

For the [combined console](../../ui/README.md#combined-local-console), run
`sudo bash ui/preview` after installing both kits.
Use port 32886 for all console pages. Agent checks default to this port. Set `FULL_LAB=0` only for the standalone Agents preview.
The profile client runs through a private Unix socket restricted to the local
lab user. Only synthetic accounts belong here. Stop the combined setup with
`sudo bash scripts/support-lab/lab stop` and `sudo bash scripts/agent-lab/lab stop`.

For a standalone support kit without the agent gateway files, use `sudo bash scripts/support-lab/lab up`.

Run the support path on one x86-64 Linux machine or WSL2 with systemd.
Use fictional data. Any local user can select the preview's demo staff role.
The kit reuses the [image pins](../../tofu/chatwoot-host/variables.tf),
[database setup](../../ui/worker/pg/setup.ts) and [Worker pools](../../ui/worker/pg/hyperdrive.ts).

## First start

Use a regular Linux account with sudo, a writable home and access to the checkout.
Use LF line endings and run these commands at the repository root.
On Ubuntu install the local prerequisites.

```bash
sudo apt-get update
sudo apt-get install -y podman netavark socat netcat-openbsd bubblewrap python3 curl openssl util-linux xz-utils libatomic1
```

Start [Ollama](https://ollama.com/download/linux) locally on 127.0.0.1 port 11434.
Use a machine that can run the 19 GB model. Load it once, then start the kit.

```bash
ollama pull muse-glimmer-1.5:30b-q4_K
sudo bash scripts/support-lab/lab up
# Required for conversation continuity and visible sessions
sudo bash scripts/support-lab/gateway
sudo bash scripts/support-lab/lab check
sudo bash scripts/support-lab/lab open
```

For a root WSL shell set LAB_USER to an existing non-root Linux username and
omit sudo. The root launcher defaults to arcforge-local-pilot on the original
workstation. The user must be able to run Bubblewrap with unprivileged namespaces.
First start pulls images, downloads Node and pnpm, installs OpenClaw and Bun
from the npm lockfile and checks the local model digest. No cloud credentials
or existing OpenClaw agent are required.

## Run without Ollama

Use a fresh, single-user Linux host for the synthetic lab. The API launcher
leaves an existing Support Lab gateway alone. An API lab keeps its retained
data in API mode when it stops. Put the approved, capped test
key in a root-owned Linux file with mode `0600`. The file contains only the key.
Keep it outside the checkout and use a short-lived key.

```bash
sudo bash scripts/support-lab/lab up --api
sudo bash scripts/support-lab/gateway --api /etc/arc-support-lab/openai.key
sudo bash scripts/support-lab/lab check
sudo bash scripts/support-lab/lab multiplayer
sudo bash scripts/support-lab/lab stop
```

Chatwoot, the OpenClaw gateway and its tools stay in their local lab boundaries.
The gateway sends requests to a private loopback relay. The relay alone reads
the provider key and can connect only to the resolved OpenAI API addresses.
The relay uses GPT-6.2 Sol with low reasoning and sends only the
current turn's verified conversation evidence and published articles. Each relay
launch allows 24 attempts, reserves at most 240,000 input bytes including
request overhead, and limits each response to 640 completion tokens. The
relay journal reports duration and token counts without prompts or keys.
Check the provider's key limit as well, especially across relay restarts.

## Inspect the result

1. Open [Platform Support](http://127.0.0.1:32886/support). Choose New request.
   Try “How can I open a support request?” or “Who can see my private notes?”
   Use invented examples only. The automated check asks for the pairing code.
2. Paste the address printed by lab open directly into the browser address bar.
   The launcher signs in with the seeded account and redirects to Chatwoot.
   To open conversation 6 directly, run `sudo bash scripts/support-lab/lab open 6`.
   It accepts one direct navigation on loopback port 32903 for up to two minutes.
   The browser session continues after the launcher exits. Other local processes
   can claim that launch, so use only on a trusted single-user development machine.
   For manual login tests, sign out and use [Chatwoot](http://127.0.0.1:32900/app/login)
   with support@example.com and the password in /var/lib/arc-support-lab/login.
   Review the private note in the Platform API inbox. The customer sees only
   their question. Do not send a public reply. Edit published English articles
   under the lab Help Center to test different answers.
3. With the dashboard running, open [Support Lab](http://127.0.0.1:18941/chat/support-lab).
   Choose the Chatwoot conversation number in Sessions. The main
   session stays separate. Each verified conversation gets one gateway session.
   New turns show customer and staff names beside the message text. Model
   instructions and articles are supplied separately. Previous transcripts
   are unchanged. Follow-ups reuse customer questions and private drafts.
   New tickets start fresh, including for the same user. Legacy message
   sessions are never imported by label. The next turn starts a verified session.
   The bridge keeps opaque owner and thread keys in conversation-sessions.sqlite
   under the private gateway state directory. It refuses mismatched ownership,
   stale messages and unexpected transcript changes. Inspect these sessions
   without typing into them. Send follow-ups from Platform instead.
4. On a fresh host the optional gateway launcher runs a transient systemd unit.
   The first connection uses the generated gateway auth token in the private
   /var/lib/arc-support-lab-ui/.openclaw/openclaw.json profile. Keep credentials
   out of URLs, chat and issues. Run the launcher again after a reboot.
   Existing arc-support-lab-ui services are left alone. If starting an existing
   service after the preview, run lab preview to attach the bridge.
   The gateway remains independent of lab stop. To stop a kit-created
   transient gateway use sudo systemctl stop arc-support-lab-ui.
5. The check waits for the callback, reads back the private note, checks
   duplicate prevention, checks the article and confirms no public staff message.
   With the gateway attached it also tests recall and separate drafts for
   another user, another account and a fresh ticket by the original user.
   The preview simulates staff access. Use a trusted single-user machine.

## Test staff handover

Run `sudo bash scripts/support-lab/lab multiplayer` after lab up. This opt-in
test creates a new synthetic ticket, sends public replies through the local
Chatwoot API as Avery Lab and Morgan Lab, and adds a private decoy note.
It checks that the follow-up draft uses Morgan’s correction, that the two
staff messages are the only public replies and that separate tickets, users
and accounts do not receive these codes. Test staff credentials stay outside
the preview profile in a root-only file and go to the test driver via stdin.

The gateway launcher installs the [Chatwoot channel](../../extensions/chatwoot/README.md)
and restarts the dedicated Support Lab service and its preview. To test live
delivery, open the matching session first. Send a public staff reply in the
synthetic Chatwoot conversation. It should appear as a separate named message
before you ask a follow-up in Platform. The bridge checks the verified public
history again before each draft. Without the gateway, the disposable sandbox
receives the public snapshot at draft time only. Staff
messages alone do not run the model. Chatwoot private notes are excluded.
The model can still see its own earlier drafts in its session. Check the
draft against the actual replies before using it. If the history changes
during generation, exceeds 20,000 UTF-8 bytes or the 200-record session window, or cannot be verified, the
bridge withholds the draft for human handling.

## Commands

Use these arguments with `sudo bash scripts/support-lab/lab`.

| Command | Effect |
| --- | --- |
| open [conversation] | Prepare a one-use browser sign-in for the lab account. |
| status | Show containers and local HTTP status. The Chatwoot root redirects. |
| preview | Rebuild and restart only the kit preview after Worker changes. |
| stop | Stop kit services and remove the containers. Keep data and login. |
| up | Start the services, apply migrations, seed missing records and run the preview. |
| multiplayer | Exercise two synthetic staff identities and follow-up isolation. |
| check | Create a synthetic ticket and verify automatic private drafting. |

Loopback ports are 32886 for Platform, 32900 for Chatwoot and 32901 for account
PostgreSQL. The older previews stay separate. Podman volumes hold account data,
Chatwoot data, Redis and storage. Generated settings stay under /var/lib/arc-support-lab
and /run/arc-support-lab outside Git. The lab user has fixture admin access.
Keep logs private. Check platform-lab-preview in the systemd journal on failure.

## Boundaries

- Rails and Sidekiq share Redis's isolated loopback network with the Chatwoot
  database. The account database has its own network namespace. Host relays
  expose two local TCP ports. No external mail, SMS or social channels are set up.
- Platform uses PostgreSQL 16 with the real app and system roles. Direct local
  connections replace PlanetScale hosting and the Cloudflare Hyperdrive transport.
  The preview supplies test identities and memberships in place of Keycloak.
- The Worker verifies signed callbacks from Sidekiq through port 32902 inside
  the isolated network and a Unix socket. Only the isolated jobs container
  allows private callback destinations. No webhook port is opened on the host.
  Reconciliation uses the PostgreSQL queue. Automatic drafting runs in memory.
  A preview restart can interrupt a draft. Retry through the staff route after
  checking Chatwoot for an existing note.
- Only new incoming text messages linked to an eligible Platform ticket can
  trigger drafting. Contact, opener, current message and article revisions
  are checked before posting. A private note cannot start a new draft.
  Retrieval scores title and body words in up to six pages of published
  articles. Up to four candidates are supplied within a 16,000 character
  budget. Links show the articles provided. Staff must verify every answer.
- With the dashboard, sessions are logically separate on a shared local
  OpenClaw gateway. Tools and memory are disabled. The staff gateway can
  see all retained histories. Without the gateway at preview startup the
  kit uses disposable Bubblewrap runs without continuity or dashboard history.
  The disposable path uses Ollama. The dedicated gateway can also use the
  capped API relay. Neither proves production tenant isolation.
- The original simulator runs independently. No production connection is needed.

### Compare conversation details locally

After gateway setup, select **Panels → Support details** on a mirrored
OpenClaw session. In the same local preview browser, visit
http://127.0.0.1:32886/review-mode?staff then open the matching ticket in
Support and choose **Details**. Check the Chatwoot number and participant
roles. Return to /review-mode?team and reload the ticket for customer tests.
This switches the synthetic preview cookie across tabs on the same host.
The staff-only endpoint is GET /api/staff/tickets/{ticket}/support-details.
See extensions/chatwoot/README.md for data limits and refresh intervals.

### Human takeover in the local Ollama kit (#2684)

Run from the repository root with the Support Lab gateway and preview active.
The following test creates a new synthetic ticket, assigns Avery and then
Morgan, checks mention authority and separate Copilots, and unassigns it to
resume private drafting. It uses the two seeded staff identities. It sends
synthetic staff messages only inside the local API inbox.

```sh
sudo bash scripts/support-lab/lab takeover
```

For manual use assign the conversation to Avery Lab or Morgan Lab in
Chatwoot. As the assigned staff member, write a private note starting
with `@Support Lab` followed by your question. This note is team-visible.
For a personal Copilot use the local command below with the conversation
number from Chatwoot. Type the question at the prompt.

```sh
sudo bash scripts/support-lab/lab copilot Avery 67
sudo bash scripts/support-lab/lab copilot Morgan 67
```

Unassign the conversation in Chatwoot for handback. The next customer
message resumes automatic private drafts in the original session.
These commands are synthetic staff test controls. Local gateway operators
have administrator visibility across transcripts. See extensions/chatwoot/README.md.
