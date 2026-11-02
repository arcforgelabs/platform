# Bitwarden Agent Access: source preparation

Related: [tools#433](https://github.com/arcforgelabs/tools/issues/433), [platform#589](https://github.com/arcforgelabs/platform/issues/589).
Handover: artifacts PR21 at 091c15f9b4534c474fff8e3252a7e797b9911ec7.

**Draft source only. Nothing is installed, paired or enabled. Real use remains blocked.**

## Owners and access

| Part | Source owner | This proposal |
| --- | --- | --- |
| Haven binary packages | [openclaw-host-operations](https://github.com/arcforgelabs/openclaw-host-operations) | RoboForgeBot has Read, not Write. Package publication waits for source access. |
| Golden Linux workstation | This repository, ansible/roles/workstation | Adds an unselected agent-access job for Linux x86_64. |
| Haven config and workspace target | This repository, hosts/prod-arc-haven; platform#127 | Proposals below only. Promotion must use supported OpenClaw operator tools. |
| Upstream executable and skill | bitwarden/agent-access | Unchanged upstream bytes. No fork, wrapper, plugin or skill edit. |

The host-operations README explicitly owns Haven's lifecycle. A historical business repo map says it moved into infrastructure.
The current infrastructure tree has no openclaw/haven-host-ops directory. Do not publish a second owner there.
RoboForgeBot has Write and Maintain on platform, infrastructure, artifacts and tools, without Admin.
No grant is requested for a vault, credential, provider or live host.
A [reviewable Haven patch](proposals/bitwarden-haven/README.md) is available without remote Write. Its delivery does not authorize application or publication.
Only a later bounded decision can permit source branch push and a draft PR in openclaw-host-operations.
No broader permission, account switch, borrowed credential or fork is requested.

## Selected source pins

The package task owns the executable URLs and archive checksums in ansible/roles/workstation/defaults/main.yml.
The archives were downloaded as inert evidence, hashed and listed. Neither binary was extracted or executed.

| Part | Exact upstream revision | SHA-256 |
| --- | --- | --- |
| aac Linux x86_64 archive | [v0.11.0](https://github.com/bitwarden/agent-access/releases/tag/v0.11.0), commit 3b000d15af71be5ddcf8893b099f3a66d386be9d | a05b35bcc2cb9c87bc32c2ffaf83a1e8f29ac32590e609621f92e8b94d86e368 |
| bw Linux x86_64 archive | [cli-v2026.10.1](https://github.com/bitwarden/clients/releases/tag/cli-v2026.10.1), commit 91214c3b978edb5496a32a946451960fe7d44531 | eb09c3715291c21cf744819b873a255c1247b1b8b45bae138621a644ec7ad8f5 |
| Stock skill, examples/skills/agent-access/SKILL.md | [3b000d15af71be5ddcf8893b099f3a66d386be9d](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/examples/skills/agent-access/SKILL.md) | 2b00cc825e0953b238a3ccfe9bfd81c959243201d642a517bfc9eeff38888a25 |

GitHub release asset digests matched both locally calculated archive hashes.
These are reproducibility pins, not a claim of a security audit or compatibility with bw 2026.10.1.
The skill is not vendored or installed by this proposal.
Its JSON-output guidance conflicts with our run-only rule. A later operator change must establish the execution boundary first.

The original read-only safety study used upstream commit 512756278c41d19314b462ca978c40d29c51bd36.
The release pin is older. Its source was checked separately for run, one-shot approval, PSK mode and ephemeral connection support.
In v0.11.0, the transport option is --proxy-url, not --relay-url.
The release has no protocol-v0.md; do not attribute the later protocol draft to the release.

## Unselected package job

No device or inventory selects agent-access. Existing jobs do not change.
The new task downloads checksum-pinned archives and installs root-owned binaries in version folders under /opt/bitwarden-agent-access.
It creates /usr/local/bin links without replacing existing regular files. An existing regular file is an operator conflict, not permission to overwrite it.
No listener service, relay endpoint, token, vault session, skill or Gateway setting is configured.
Windows and ARM are not supported by this task. The X Forge Linux device is its only intended workstation target.
An initial Ansible check run skips extraction, chmod and symlinks because the new files do not exist yet.
It is not a complete install or idempotence proof.
Activation needs a separate reviewed device-job change, Samuel's approval and a Deploy record.

## Per-request approval: corrected finding

Stock Y approves one request. Stock A enables timed automatic approval. Pairing alone does not populate the approval cache.
Use Y for every request. Never choose A in this trial.
This is an attended procedure, not administrator-enforced removal of A.
The handover does not require that removal. The earlier implementation stop was too broad.

Release sources: [Y/A/N controls](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/crates/ap-cli/src/command/tui.rs#L407-L435),
[decision and cache](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/crates/ap-cli/src/command/listen.rs#L424-L450),
[request paths](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/crates/ap-cli/src/command/listen.rs#L553-L627).
Restarting listen creates a fresh approval cache. It does not erase saved pairing identity or sessions.

## Supported pairing proposal, not setup instructions

Prefer the provider's single-use PSK mode, not reusable PSK mode or rendezvous pairing.
Prefer run with --ephemeral-connection, explicit --proxy-url and only the needed --env field mappings.
Do not use --env-all by default.
The v0.11.0 run command supports AAC_TOKEN from its environment. Never put the token in command arguments, model context, chat or files.
Private token delivery through a supported protected environment consumer remains unproved. Do not request a token before that path is verified.
Only Samuel's private provider display may show the token. Agent tool output, transcripts and screenshots must not capture it.

**The child inherits AAC_TOKEN when it is present in the parent environment.**
Upstream [run.rs195–211](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/crates/ap-cli/src/command/run.rs#L195-L211) adds credential variables without clearing inherited variables.
Private delivery is not token isolation. Single-use PSK mode does not prove that the child cannot read or disclose the token.
The future synthetic proof must cover token creation, private delivery, use, expiry or consumption, cleanup and redaction.
It must also check the child's inherited environment and inherited variables passed to later descendants.
Keep the synthetic token outside model context. Report only Boolean results, not token values.
No token-isolation claim or live token request is permitted before that evidence exists.

[Run arguments](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/crates/ap-cli/src/command/run.rs#L27-L91)
and [ephemeral connection handling](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/crates/ap-cli/src/command/connect.rs#L710-L725)
are source evidence, not successful pairing tests.
The [provider PSK path](https://github.com/bitwarden/agent-access/blob/3b000d15af71be5ddcf8893b099f3a66d386be9d/crates/ap-cli/src/command/listen.rs#L722-L799) supports ephemeral and reusable tokens separately.

Ephemeral connection mode uses an in-memory remote session store but still persists remote_client.key under ~/.access-protocol.
The provider also keeps identity/session state. Pairing material is not the requested vault password.
Pairing needs restricted permissions and verified protected storage, or Samuel's explicit exception for the named risk. No storage change is made here.
No promise of zero pairing secrets on disk is possible with this stock mode.

**X Forge's current storage protection is unverified. Pairing is blocked.**
[devices.yaml](../workstations/devices.yaml#L34-L38) records zero of five drives encrypted at the 26 October 2026 audit.
That dated exception is not approval to store pairing keys on an unprotected drive.
Before pairing, verify a protected storage location through supported upstream settings, or obtain Samuel's explicit exception for the named risk.
Do not infer current encryption from the golden target or from the dormant package job.
No disk audit, encryption change or storage relocation occurred in this source lane.

## Exec approval proposal: review the entire child command

Documentation checked against installed OpenClaw 2026.10.9, commit 8b18b5578f66eab1501cba4cef2310d88bfb9a41.
The installed docs/tools/exec-approvals.md SHA-256 is 0516b56ef0685206f2d88a24e741d14447673088a5b9f53e9b8349f5568f13f5.
It exactly matched the same upstream commit's file.

[Argument rules](https://github.com/openclaw/openclaw/blob/8b18b5578f66eab1501cba4cef2310d88bfb9a41/docs/tools/exec-approvals.md#restricting-arguments-with-argpattern)
can match parsed arguments, not only the binary. A run-prefix rule alone cannot make the child command safe.
A child can print its environment, write a credential file or send a secret elsewhere.
Therefore, do not grant automatic execution to aac run or to the stock skill's binary requirement.

Proposed settings, pending operator schema validation and authority:

- Set the agent's tools.exec.mode to ask, not full.
- In the host approvals agent scope, require ask: always, askFallback: deny and autoAllowSkills: false.
- Preserve unrelated entries. Do not add path-only aac trust or a broad run-prefix auto-allow rule.
- Keep elevated-full and full-session bypass paths unavailable to the trial session.
- Approve each exact command once, including every child argument. Reject connect and direct JSON-output forms.
- Reject environment printing, secret output, shell evaluation and unreviewed scripts or consumers.
- Do not assume the inner executable after aac run is bound by OpenClaw's outer executable check.

The [approval docs](https://github.com/openclaw/openclaw/blob/8b18b5578f66eab1501cba4cef2310d88bfb9a41/docs/tools/exec-approvals.md)
warn that full-session and qualifying elevated-full paths can bypass host approvals.
Host-local ask: always otherwise remains stricter than config and durable grants.
Approvals are not a per-user boundary or protection against a hostile shell on the same host.
Stock settings and workspace instructions must be merged and validated through supported operator tools, never copied into live files.
No config fragment or live workspace edit forms part of this PR.

Proposed workspace rule for later operator promotion:

> Use Bitwarden Agent Access only through aac run. Never return credential JSON to the model.
> Obtain exact full-command approval for each call. Reject commands that print, log or save the secret.
> Use only the approved consumer and selected credential fields. Keep pairing tokens out of model context and files.

## Relay and live gates

The default ap.lesspassword.dev operator remains unknown. No relay is selected or contacted by this source.
A repository default is not proof of Bitwarden ownership. Earlier tools#155 calls it third-party, but current ownership remains unverified.
The later protocol draft documents rendezvous MITM limits; ephemeral PSK is the preferred proposal, not proof of the release's complete threat model.

Recommended decision: keep all real use blocked until supplier ownership and supported deployment are established.
If the endpoint is non-Bitwarden, Samuel must approve that supplier or request an approved self-hosted route as a separate change.
No relay deployment, supplier account or new credential is authorized here.

Before install or live testing: Arc reviews this source; Samuel authorizes the named action; a Deploy record identifies the reviewed commit.
Before pairing: verify protected key storage or Samuel's explicit exception, plus private token delivery and the complete token lifecycle.
Before real use: verify redaction, child token inheritance, effective approval enforcement and an approved consumer with no secret output or persistence.
Then run T1–T5 with synthetic data in the authorized environment. Every test remains NOT RUN in this proposal.
Do not search a transcript for a real password by supplying that password to the model.
Any later leakage check must retain the value outside model context and report only a Boolean result.

## Current evidence and omissions

- PASS: both downloaded archive hashes match upstream GitHub asset digests.
- PASS: archive listings contain aac and bw respectively; no binary execution.
- PASS: installed approval documentation matches the pinned upstream file byte for byte.
- Source validation and hosted check results belong in the PR Evidence section, keyed by commit.
- NOT RUN: install, idempotence, live check-mode, provider approval/denial, pairing, revocation, T1–T5 and consumer execution.
- NOT RUN: stock skill install, operator schema validation and effective final-session policy verification.
- Arc's review of 01c8145 accepts dormant source only, not activation. Pin provenance and attended Y-only approval were accepted.
- This revision adds the requested token-inheritance and X Forge storage gates. Independent confirmation of the new head remains pending.
- Historical checks at 01c8145: 10 successful runs across nine distinct names; two skipped apply/record runs. Context ran twice.
- No runtime T1–T5, installation or idempotence proof exists. The unchanged stock skill stays uninstalled until effective controls are proved.
- This does not complete tools#433.
