# Artifact Review: Haven migration handoff

Date: 9 December 2026. Owner: Arc, deployment session [529c7f8c](https://team.arcforge.au/chat/arc/dashboard/529c7f8c-c4a8-4e1b-b008-f2eda4408d21).

## Result

Source [PR 2113](https://github.com/arcforgelabs/platform/pull/2113) merged at `3c77d9f3aa29d8113b8e0dcd87d9884f2f053dbd`. Protected [release run 48181545744](https://github.com/arcforgelabs/platform/actions/runs/48181545744) succeeded after Samuel approved its GitHub environment. [ClawHub 0.1.0](https://clawhub.ai/arcforgelabs/plugins/openclaw-artifact-review) is public.

This folder preserves the exact approved tarball, public download ZIP, approval, publication receipt, registry metadata and scoped installation reports. All 11 package files match across the registry, public ZIP, approved tarball and Haven installation. `byte-verification.json` records the checks. `SHA256SUMS` records the saved evidence hashes. This is byte comparison, not signed build proof or a safety guarantee. No credentials or Gateway databases belong in this folder.

## Earlier skill work: already remote

The `deploy` skill source is merged in [agent-skills PR 11](https://github.com/arcforgelabs/agent-skills/pull/11), merge `d82ab5994ced5c3d34a661e7ca11a8a3d46ad182`. Source branch `docs/deploy-skill` still exists remotely at `49ae0219175f8532ce72b4a9808c27721737b5ed`. Its checkout `/home/deploy/repos/agent-skills-release-delivery` is clean. All five installed content files in `/home/deploy/.openclaw/workspace/skills/deploy` match that source. `deploy-skill-verification.json` records the hashes. The local install metadata is not needed to recover source. No new skill edit was made during this closeout.

## Installation: saved, activation failed

An isolated native install and CLI runtime inspection passed on OpenClaw `2026.12.6-beta.3`. Both `artifact_review_publish` and `artifact_review_read` loaded. Dependencies installed. The live native install saved the plugin but failed during activation:

```text
Plugin operation failed during activate: session-scoped gateway methods require operator.write and an authenticated profile: artifact-review.get
Gateway generation 3: replacement not applied.
```

The plugin registers `artifact-review.get` with `scope: operator.read`, `profileAccess: required` and `sessionAccess: { mode: write }`. Arc analysis: this registration conflicts with the current host rule. Fix it against the supported SDK while preserving session ownership and write checks. A CLI-only load does not prove that the running Gateway accepted the plugin. No successful live UI acceptance check exists. No Gateway restart or security bypass occurred.

## Source trust and scans

The saved registry result reports source-linked metadata and `hasProvenance: false`. AIG and LLM results were clean; Endor failed. A failed scan is not a clean result. The combined install audit allowed installation.

The host reports `provenance-invalid` for this community ClawHub package. Arc analysis of the installed trust resolver: accepted official trust requires an official catalog identity; the remaining community ClawHub record falls through to this reason. Matching package bytes does not grant official status. An allowlist does not verify source trust. Do not edit the ledger or suppress this warning. See [stock trust rules](https://docs.openclaw.ai/tools/plugin#plugin-runtime-trust-refused).

## Next task: not started

Fix activation, add signed build proof bound to the exact source and release, verify the downloaded and installed bytes, retry Endor through a supported route, then release a new version and check the live review interface. Keep required independent review, CI and release approval. No upstream contribution, customer deployment, broader permission grant or core patch is authorized by this handoff. Signed proof alone does not confer OpenClaw official-only trust.

Samuel requested a native task suggestion. This WebChat session did not expose `suggest_task`; no task or repair session was started. The original implementation session is archived. Arc retains the unfinished objective. Migration preservation is not a completed activation repair.

## Items still on Haven

- `/tmp/artifact-review-release-48181545744`: raw diagnostics, downloaded package and copied upstream files. Needed session evidence is preserved here. Broad plugin inventory and reconstructable upstream source copies were excluded.
- `/home/deploy/repos/platform-artifact-review-plugin`: original source checkout and this evidence branch. Original source commits are preserved on a separate archive branch. Do not treat it as the active Gateway install.
- `/home/deploy/.openclaw/extensions/arcforgelabs-artifact-review`: saved production install and dependencies. The exact package is in this folder; dependencies are reinstallable. Activation remains failed.
- `/home/deploy/.openclaw-artifact-review-release-48181545744`: disposable isolated profile, including local credentials, config, state and logs. No user review data was created by this session. Do not commit its credentials, keys or databases. It need not move to restore this release evidence.
- Main Gateway state, identity, config, Knowledge and conversation stores remain outside this evidence archive. The migration owner must preserve them through the approved private Gateway backup process. This handoff is not a whole-host backup.

No live review-note directory was found in this session’s scoped state check. No files were deleted. No background install, publisher or test command is left running by this session when its preservation report completes.
