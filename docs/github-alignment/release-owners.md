# Release owners — 7 November 2026

## Decision

Use openclaw/release-workflows for generic reusable release behavior.
Product repositories retain qualification, package interfaces, destinations, credentials and approval gates.
Do not create another generic release engine in Tools or .github.

## Current result

The source assessment covers 28 Arc Forge repositories and 335 current workflow files.
All retained workflow bytes match their Git blob identifiers and SHA-256 values.
No current workflow calls openclaw/release-workflows.
No existing caller has a verified, compatible direct replacement.
The existing product publishers remain active under their existing contracts.
This adoption does not dispatch a release or add a publication grant.

## Canonical sources

- [Provider main](https://github.com/openclaw/release-workflows/tree/a3c83188f344414c993f6a5e4b43f16317ffc6f0).
- [Observed v1](https://github.com/openclaw/release-workflows/tree/9d81ab3d2877f9900ef787e6dbcf4d9af96eb013).
- [Source example](https://github.com/openclaw/release-workflows/blob/9d81ab3d2877f9900ef787e6dbcf4d9af96eb013/examples/release-source-caller.yml).
- [npm example](https://github.com/openclaw/release-workflows/blob/9d81ab3d2877f9900ef787e6dbcf4d9af96eb013/examples/release-npm-package-caller.yml).

The source require-current-signer input exists on main, not at the observed v1 commit.
Do not assume that main features exist in the v1 contract.

## Product contracts to preserve

| Producer | Why direct substitution is unsafe |
| --- | --- |
| Website | Four-component CalVer and two compiled payloads differ from the generic source/npm interface. |
| Console | Sign-in qualification and four deployment assets have no verified matching adapter. |
| Dictate | Tauri, Python, npm shim and Store/MSI publication differ from the Electron/npm archetypes. |
| Field | Signed release preparation, migrations, container evidence and npm environment identity must remain bound to prepared bytes. |
| Flow | Database/package/image proof, migration manifests and npm environment identity must remain bound to prepared bytes. |
| Tools | ClawHub publication uses a reviewed public marketplace commit, helper/browser proof and exact-byte checks. |
| OpenClaw Enterprise fork | CLI, container and Helm publishers have separate source/run identities, grants and approval gates. |
| OpenClaw fork | Product release orchestration retains prepared bytes, protected tags, parent receipts and native/store child workflows. |
| Crabbox fork | Qualification and image/provider workflows have fork guards and trust contracts that this change does not replace. |

A compatible adapter must preserve those contracts before a caller changes.
A rehearsal can still sign, notarize or invoke providers.
Do not dispatch one as a substitute for missing trust evidence.

## Other responsibilities

- Releases records product evidence. It does not build product payloads.
- Docs mirrors product documentation. Artifacts owns its Pages audience.
- Marketplace stages public skill source. Tools owns the observed ClawHub publication.
- ClawSweeper and its state repository own maintained review and repair operations.
- Clownfish retirement belongs to [Platform #906](https://github.com/arcforgelabs/platform/issues/906). Its retained source is historical, not a release owner.
- ClawRouter owns its service deployment.
- Themes validates its catalog and preview.
- Platform and host repositories own infrastructure delivery, not package publishing.
- Business, Alerts, Security and Legal have no distribution publisher in the inspected workflow source.

No competing Arc Forge generic release engine was found in this bounded assessment.
Existing product, state and mirror owners are not obsolete merely because a file contains publish or release.
Live environment policy, registry trust and provider grants remain outside this source assessment.
Current source and recent successful runs do not certify readiness at the current head.
