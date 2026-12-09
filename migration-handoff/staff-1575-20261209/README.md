# Staff #1575 — migration handover

This branch saves this session’s work before Haven moves.
It is a recovery branch, not a deployment request.
Do not merge the encrypted archive into main.

## Saved source

All delivered source is already on remote main.

- [Request intake repair #2055](https://github.com/arcforgelabs/platform/pull/2055): website source `05729bf1220179d7f5cbc37d402806f482d4619d`.
- [Release source adapter #2076](https://github.com/arcforgelabs/platform/pull/2076).
- [Provider response checks #2080](https://github.com/arcforgelabs/platform/pull/2080).
- [Empty tail refresh repair #2094](https://github.com/arcforgelabs/platform/pull/2094): merge `8bf747ce6456f980d12f41ac0607437167a60812`.

The task checkout had no uncommitted source changes before this archive.
PR #2094 passed independent review, 105 focused tests, and required CI.
The shared installation completed separately.
A source merge does not prove the website update or live request tests.

## Saved evidence

`staff-evidence.tar.gz.age` holds the private records in encrypted form.
`manifest.json` lists each original path, size, archive path, and SHA-256.
`archive-receipt.json` gives the encrypted file size and SHA-256.
The archive contains plans, job results, review records, proof, and the old local release cut.
It excludes Python caches and the downloaded OpenTofu binary and tarball.
The old release cut is historical source, not an installed release.

Encryption uses the existing `prod-forge-gateway` SOPS recipient from `.sops.yaml`.
That private key is not on Haven and is not in this branch.
A permitted key holder must decrypt the archive through the normal custody process.
No new private key or passphrase was created.
The encrypted copy can be checked without the private key.
Decryption was not tested on Haven.

After decryption, extract into a new private scratch directory.
Do not extract over a live host or rerun old approval links.
Compare extracted file hashes with `manifest.json` before use.
Historical orders do not grant new authority.
Use current runtime gates for any resumed job.

## Open work

[Issue #1575](https://github.com/arcforgelabs/platform/issues/1575) remains open.
The gateway journal is `staff-console-provisioning`.
Earlier D1 migration 0026, the December 3 website update, and Postgres setup completed.
Do not repeat those jobs.
The later website source is `05729bf1220179d7f5cbc37d402806f482d4619d`.
Its last earlier apply refused before writes on December 7.
A fresh plan on December 9 passed as job `20261209T022845Z-8e0f444b`.
It shows one Worker update, with no new or deleted resources.
Private binding equality and the empty tail refresh still require the installed guard.
The latest outcome appears in `OUTCOME.md`.

Live request, rejection, and retry tests remain separate from source checks.
Paid server creation remains held for current owner, grant, and spend checks.
This archive grants no paid build, key rotation, or new installation.

## Items retained on Haven

The original task folders remain in `/tmp/arc-staff-*`.
Their needed records are included in the encrypted archive.
The downloaded OpenTofu binary and tarball remain in `/tmp/arc-staff-scope-tools`.
They are replaceable downloads, not unique source.
The live checkout remains at `/home/deploy/.openclaw/worktrees/17438c27909dbfaf/grand-prawn`.
The PR checkout remains at `/home/deploy/.openclaw/projects/d9ce24bccc71a763/platform/.worktrees/pr-2094`.
Its needed review records are in the archive.
The task-local release cut remains under `.local/console-release-cut` in the live checkout.
No live checkout or original record was deleted.

This is a session archive, not a full Haven backup.
It does not copy Gateway databases, other agents, credentials, or runtime configuration.
The VPS migration owner must preserve the required runtime state separately.

[Original work session](https://team.arcforge.au/chat/arc/~key/dashboard/17459505-5a01-4e1e-8302-6b74a04ae845)
