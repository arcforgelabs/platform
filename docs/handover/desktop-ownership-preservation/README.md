# Desktop ownership: migration handoff

Status: **ON HOLD**. This is a source backup, not an accepted feature or a release.

Samuel requested remote preservation on 13 November 2026 before possible host retirement.
This request does not resume repairs, tests, installation, or upstream submission.
No host retirement or complete Gateway migration is authorized by this record.

## Source

- Repository: https://github.com/arcforgelabs/openclaw
- Branch: `arc/desktop-owner-stable-20261109`.
- Candidate: `54c034e228427877f0a5f1a1976d82c6b2a5a44f`.
- Stable base: `b556fdf457b026574bf0f1e7b4914b15f3f179ce` (`v2026.11.2`).
- Saved work: 12 commits above the base; 40 changed files.
- This is core source work, not a standalone extension plugin.
- The existing provider registry owns desktop execution. VNC remains the display transport.

The candidate adds ownership inspection, guarded recovery, admitted caller identity, and opt-in selection of dedicated agent seats.
A standalone plugin could not meet the full contract through the checked supported APIs.
Do not add another lock store, allocator, polling service, or VNC provider.
Unknown ownership does not mean free. Primary is not an automatic fallback.
Manual VNC input and cross-Gateway control remain outside this lock.

## Restore the source

Run these commands in a new development directory. Do not use a live Gateway installation.

```sh
git clone --single-branch --branch arc/desktop-owner-stable-20261109 https://github.com/arcforgelabs/openclaw.git desktop-ownership
cd desktop-ownership
git rev-parse HEAD
git diff --check b556fdf457b026574bf0f1e7b4914b15f3f179ce HEAD
```

Require the candidate hash above before further work.
Read the repository instructions and current upstream releases before any future port.

## Private evidence

`evidence.tar.gz` retains the original hold notes, reviews, proof file, policy references, and original checksums.
Its `SHA256SUMS` file also names the original local `source.bundle`.
That bundle is deliberately absent from this archive. GitHub stores the source as Git commits instead.
The original local bundle and full archive remain untouched.

Verify and extract the evidence in a new directory:

```sh
sha256sum -c SHA256SUMS
mkdir evidence-restored
tar -xzf evidence.tar.gz -C evidence-restored
cd evidence-restored/desktop-ownership-2026-11-11
grep -v " ./source.bundle$" SHA256SUMS | sha256sum -c -
```

The extra test was not in the candidate commit. The archive preserves it unchanged.
Destination: `src/gateway/server-methods/nodes.computer-ownership.test.ts`.
SHA-256: `3332aaedfb1c6de934efc435bf411781b4bce331a1e4d8f28cdda591b5f2bb32`.
Copy it into a future development checkout only when the repair work resumes.
Keep raw review logs private. Do not copy them to the public fork.

## Acceptance and blockers

The retained report records one in-process boundary test pass on X Forge on 10 November.
The test used two trusted clients. It did not prove authenticated WebSocket clients or real desktop cleanup.
The completed ClawSweeper review on 11 November returned `keep_open` and rated the patch incorrect.
Two source-checked defects remain:

1. Remote action results can fail validation after input runs. A retry can repeat that input.
2. A failed inner dispose can return success on retry without completing cleanup. Recovery can report a false release.

Full acceptance, type/build checks, and source-blind runtime proof remain incomplete.
No new behavior tests ran for this preservation task.
The original stale-lock cause remains unknown.

## Resume boundary

Wait for Samuel to request that repairs resume. Migration completion alone does not resume this work.
Then verify these saved hashes and check current upstream fixes before porting the candidate.
Repair both defects with focused failing-before and passing-after checks.
Complete independent review and the remaining acceptance contract.
Use disposable matched Gateway/node instances, not live seats or saved sign-ins.
Preserve the stock-only deployment policy. Managed installation requires an official supported release.
Upstream submission requires separate approval. No merge, release, installation, or deployment follows from this backup.

## Migration limit

This backup does not include the Knowledge vault, conversation database, credentials, browser profiles, or node identities.
Their migration and off-host verification remain with the existing migration owner.
Do not retire the old host on the strength of this source backup alone.
