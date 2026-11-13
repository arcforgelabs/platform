# Remote preservation verification

Arc performed these checks on 13 November 2026. No behavior tests or candidate repairs ran.

## Source

- The remote branch resolves to `54c034e228427877f0a5f1a1976d82c6b2a5a44f`.
- A new clone fetched from GitHub without local object sharing.
- It contains all 12 candidate commits above the stable base.
- All 40 changed files were recovered from GitHub.
- Every recovered file matches the original checkout by SHA-256.
- `git diff --check` passed for the candidate range.
- A bounded scan checked added lines across all candidate commits.
- It found no matching private keys, known token formats, credential URLs, or private host details.
- This scan is not a complete security audit.

## Private evidence

- GitHub supplied a fresh download of `evidence.tar.gz` and its checksum file.
- The archive SHA-256 matches `SHA256SUMS`.
- Extraction recovered 31 retained files.
- All applicable original manifest checksums pass.
- The unchanged extra test is present and its recorded SHA-256 matches.
- The original 176 MiB source bundle is absent by design. The remote Git branch preserves its candidate source.
- A bounded credential-pattern scan found no matches in the retained evidence.

The original local source, hold directory, bundle, and full archive remain unchanged.
Private review records stay in this private Platform branch.
No PR, merge, upstream submission, release, installation, restart, or deployment occurred.
The implementation remains on hold with both review defects unresolved.
This result does not prove complete Gateway or Knowledge migration.
