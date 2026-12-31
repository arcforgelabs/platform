# Optional gateway token placement (source only)

> Historical record only. Platform publishing has been retired. Do not run
> these steps or move private credentials into Core.

Manual placement through the [GitHub UI](clawhub-release.md) is the selected
setup route. It does not require this tool or gateway activation. Do not run
this writer alongside manual setup. Keep every existing intent and receipt.
This source change neither installs the tool nor places a token.

This change prepares source. It installs nothing, retrieves no Bitwarden item,
places no credential, grants no App permission and publishes no package.
Samuel accepted an account-wide ClawHub token and reports saving it in Bitwarden
under **Arc Forge publishing**. That label proves neither scope nor expiry.
The credential must never enter an agent/tool transcript, argv, environment
variable, temporary file, journal, CI or model input.

## Fixed boundary

The installed interfaces take only a full reviewed main commit:

- `platform-fergus-release-token place <SHA>`
- `platform-fergus-release-token reconcile <SHA>`

Only numeric repository **1409878220**, `arcforgelabs/platform`, private with
default branch `main`, environment `clawhub-release`, and secret
`CLAWHUB_RELEASE_TOKEN` are admitted. No file, URL, destination, force,
replacement, rotation or reset input exists. The existing public-guard deny-key
owner and its destination are unchanged. The gateway runner App key stays in
root custody; repository-restricted short-lived installation tokens are used
in-process, never exported to CI or supplied to package code.

The activated source snapshot and successful-install receipt must validate.
The running helper, native admission, role and App helper bytes must exactly
match the selected snapshot; the shared protection validator is imported only
from that verified immutable snapshot. The existing main-ancestry resolver
rejects unmerged source. The target lock precedes the shared gateway-role lock.
No caller checkout or new main tarball becomes executable authority.

Writes require the existing ordinary hardware SSH/native admission: actual
Python invocation, classic sudo lineage, kernel audit identity, root-published
all-primary-and-backup verify-required key policy, SSH monitor/listener/socket
and authentication floor. Ambient root, a copied SUDO_USER, eligible name,
agent certificate or shell/TTY alone is insufficient. Admission is rechecked
immediately before the durable intent. This is a hardware-authenticated
session, not a new touch per command. No certificate dispatcher wire is added.
The dedicated sudo argument regex is hardware-only, outside the generic mint
menu. Its command-scoped no-I/O-recording policy preserves command audit.

## Private input and live checks

Use only the existing **attended private ordinary SSH stdin** transport
(the place-key/clipboard pattern), on a fresh hardware-authenticated connection
with no connection sharing or forwarding and no SSH PTY. A trusted human-local
clipboard pipe must preserve bytes, send EOF, and contain no tracing,
input/output recorder, shell substitution into argv/env, or intermediate file.
Do not send the value through an OpenClaw terminal, exec input, job-start
input capture, CI, chat or an agent-operated Bitwarden reader. The wrapper
accepts only pipe/socket stdin, 16–4096 printable non-space ASCII bytes, with
EOF within 30 seconds. It rejects rather than trims CR/LF, controls, spaces,
DEL, Unicode, oversized or incomplete transport, TTYs and regular files.
If the actual SSH/sudo combination does not preserve that private pipe, stop;
there is no TTY/root/agent fallback. Qualify this route with fabricated
sentinels before any actual credential. No real value was used in source proof.

Before accepting input, live authenticated GitHub reads require the exact
main-only branch inventory, no tag policy, a valid nonempty list of configured
User or Team reviewers, an explicit self-review policy, no admin bypass, no unknown
or duplicate rules and no positive wait timer. Only an explicit null or
integer-zero wait-timer rule is normalized; false, missing or other values
are not. The separate custom deployment protection inventory must be complete
and empty. Inventories and the environment are reread unchanged. Any denied,
404, incomplete or ambiguous read refuses; 404 never proves absence. Secret
inventory is bounded to 100 entries; excess refuses rather than truncates.

The exact received bytes authenticate a single fixed-origin GET to
`https://clawhub.ai/api/v1/whoami`; user.handle must be exactly
`IAMSamuelRodda`. There is no discovery/config URL, proxy, redirect or retry.
The maintained ClawHub CLI uses this route and identity field:
[auth owner](https://github.com/openclaw/clawhub/blob/main/packages/clawhub/src/cli/commands/auth.ts),
[routes](https://github.com/openclaw/clawhub/blob/main/packages/clawhub/src/schema/routes.ts),
[default origin](https://github.com/openclaw/clawhub/blob/main/packages/clawhub/src/cli/registry.ts).
Source inspection is not live identity acceptance. Whoami proves account
identity only, not scope or expiry. No invented Fergus-only check is made.
It does not test publication by writing.

The environment public key and secret endpoints use the fixed numeric
repository API. System libsodium crypto_box_seal runs in-process; the exact
bytes are sealed, not hex-encoded or transformed. The only remote credential
write is one encrypted secret PUT. No raw value, hash or ciphertext is saved
to disk. Core dumps and same-UID ptrace are disabled. Python, TLS and ctypes
may retain memory copies; this does not promise zeroization, mlock/no-swap,
or protection from privileged host administrators or a compromised sender.
Those trusted-host/private-channel prerequisites must be qualified at rollout.

## Permanent intent and uncertainty

Before the SINGLE PUT, a global metadata-only O_EXCL intent is created under
root-only `/var/lib/platform-fergus-release-token/`, mode 0400, flushed and
fsynced along with its containing directory and parent. It records source,
fixed repository/environment ids and secret name, never credential material.
No code updates, removes or replaces it. Even a partial/crashed reservation or
unexpected entry latches observation-only behavior. It is not keyed by SHA.

**Once any intent exists, every subsequent invocation is observation-only**:
place as well as reconcile, after timeout, process crash, remote secret
deletion, another selected main SHA, or an unknown effect. It does not request
input or invoke write admission again. Reconcile does not clear the latch,
update a completion receipt, rotate, repair or replay. The state directory
and retained source/receipts must survive host migration/recovery; restoring
an older backup or deleting the latch is unsafe and never a recovery step.
Root can destroy local state: filesystem permissions are not WORM protection
against root. Loss of custody/history must stop operations, not initialize
a second attempt.

GitHub secret PUT is **upsert, not compare-and-set**. The local serialization
lock and repeated absent inventories detect some races, not another writer
after the last read. **Managed writer exclusion is a required live prerequisite**:
no concurrent console, other host, script, App or workflow may write this slot
or change the environment during placement. Inventory the managed writers and
exclude them operationally; this patch cannot supply remote CAS. A synthetic
late-writer test deliberately demonstrates the unresolved provider limitation.

Metadata only yields present/value-and-attribution-unverified or
absent/effect-uncertain. Neither timestamps, HTTP success nor the local intent
proves plaintext equality or who wrote it. Never turn a lost response into a
second PUT. Publication and any actual token-consumption proof are separate
authorized operations, not a reconciliation mechanism here.

## Remaining runtime prerequisites

1. Independent source review, required CI and merge. No commit/publication was
   made in this preparation task.
2. The shared f02 coordinator owns attended installation at the reviewed full
   main SHA. A full gateway role cut is required for the sudo policy and shelf,
   followed by verified activation. Agent no-stop role-run/tools-run is not
   an installation route. This patch neither starts nor authorizes that cut.
3. Qualify the actual ordinary native hardware/SSH/sudo private-input route
   with fabricated sentinel leak fixtures. Inspect effective recording policy,
   private sender and host memory/swap/crash-dump posture. No real token enters
   agent tools; inability to qualify is a hard blocker.
4. Prove live repository/environment/custom-protection/secret inventories with
   the gateway App and exclude competing writers. The source environment in
   tofu/github/clawhub-release.tf is not proof it exists live. The last 404 is
   ambiguous absence/permissions. Fix missing protection only through its
   separately reviewed admitted owner, never inside placement.
5. Retain durable latch custody/recovery history. A genuine attended placement
   is a separate live operation; source tests do not admit it.
6. Release CI needs Barnacle Environments:read on the App and installation.
   Complete this setup within the authorized release task, without another
   chat approval. GitHub acceptance still applies. The root runner App key
   must never be exported to solve it. Existing exact-version/artifact approval,
   leak-key proof and release holds remain. A merge/place does not publish or
   install Fergus.

## Focused synthetic proof

```sh
python3 -I ansible/roles/gateway-runner/tests/test-platform-fergus-release-token.py
python3 -I ansible/roles/gateway-runner/tests/test-native-operator-policy.py
python3 -I ansible/roles/gateway-runner/tests/test-approved-source.py
python3 -I scripts/plugin-release/test-release.py
python3 -I ansible/roles/gateway-runner/tests/test-platform-public-guard.py
git diff --check
```

Synthetic guards, race/ambiguity/replay fixtures and real libsodium roundtrip
prove local behavior only, not GitHub acceptance, actual App grants, native
hardware admission, private transport on the gateway, or token identity.
