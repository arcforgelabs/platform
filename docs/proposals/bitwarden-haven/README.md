# Haven package patch: review artifact only

Related: [tools#433](https://github.com/arcforgelabs/tools/issues/433), [platform#596](https://github.com/arcforgelabs/platform/pull/596).

**Do not apply this artifact to a live host. No remote Write or live action is authorized.**

## Exact target

- Owner repository: arcforgelabs/openclaw-host-operations, default branch master.
- Target base: 602e8154ca28821bbf0e35fb05c33ef4a9d2de12.
- Local candidate commit: 895dacc21058ae1c6face930d0b6e1c5163618a4.
- Local checkout: /home/deploy/repos/bitwarden-haven-433, branch roboforge/bitwarden-package-433.
- Artifact: [0001-agent-access-package.patch](0001-agent-access-package.patch).
- Artifact SHA-256: 38b9a41beb753b708fac7e2fd2912aaec5576c584a610c231c5dd1d8f69fa3d9.

The candidate commit is local only. There is no remote commit or owner-repository PR link.
The mail patch omits the Git signature and strips trailing context whitespace. Its application check passed after normalization.
The patch is inert evidence in platform. It does not move package ownership here and has no automatic consumer.
RoboForgeBot has pull:true and push:false in the owner repository. No remote push, grant, account switch or fork was attempted.
Any later source-write decision must be limited to the named repository and source publication. It is not activation authority.

## Proposed owner change

The patch adds packages/agent-access/install.yml, docs/bitwarden-agent-access-package.md and a README link.
It uses native Ansible modules to download the unchanged aac v0.11.0 archive with the verified SHA-256.
It installs a root-owned version folder and a /usr/local/bin/aac link without replacing regular files.
The default invocation fails before package tasks. An explicit package flag and platform Deploy record reference are required.
Those inputs are accident guards, not verification of Samuel's approval.
No listener, relay, bw CLI, token, skill, updater, supervisor or OpenClaw configuration is changed.
No wrapper, plugin, fork or skill modification is added.
The standalone playbook needs an existing Ansible core installation. No dependency was installed in this lane.

## Offline evidence

All commands below completed with exit 0. No playbook task was executed.

- In the local candidate checkout: git diff --check before commit.
- Python 3 with PyYAML: yaml.safe_load of packages/agent-access/install.yml passed.
- Ansible core 2.17.7: ansible-playbook -i localhost, packages/agent-access/install.yml --syntax-check passed.
- In a clean detached worktree at the exact target base: git apply --check of the artifact passed.
- git apply --stat reported three files and 118 added lines. The target worktree remained clean.
- sha256sum of the artifact matched the value above.

The available Ansible executable was /tmp/platform-desktop-validation/bin/ansible-playbook.
The base-check worktree is /home/deploy/repos/bitwarden-haven-basecheck-433.
These are source checks, not installation, check-mode, permission, default-guard behaviour or idempotence proof.
The owner repository has no hosted run for this local-only commit. Platform's hosted checks do not execute this patch.

## Remaining gates

Arc must review this artifact before any owner-repository publication decision.
The unchanged stock skill stays uninstalled until effective controls are proved.
Private delivery does not isolate AAC_TOKEN: stock aac run lets the child inherit it.
Token lifecycle, redaction and child/descendant inheritance need synthetic proof outside model context.
X Forge's last recorded audit found zero of five drives encrypted. Current protection is unverified; pairing remains blocked.
Verify protected key storage through supported settings, or obtain Samuel's explicit exception for the named risk.
Relay ownership remains unknown. No relay connection, pairing, vault access or real-secret use is authorized.
T1–T5, installation, idempotence and effective-session approval enforcement remain NOT RUN.
