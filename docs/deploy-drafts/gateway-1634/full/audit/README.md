# Independent offline candidate audit — #1634

`verify.py` reads an **already held**, single stored staging ZIP and emits a JSON review receipt on success. It does not fetch, sign a lock, use the producer's Python code, install packages, execute artifact contents, boot a guest, or publish anything. A receipt is evidence for a reviewer, not full-role acceptance or permission for a run.

## Trust inputs (outside the candidate)

- Use a reviewed checkout with `../deps/inputs.py` and all three original Git objects it names. The verifier regenerates the 15 release pins, installer, direct names and image digest from that verifier's historical sources, and checks the serialized plan against `aa0b40f2cafa8edcc13344f22a472bb1bed0053a7b8f67d6ce56dbc878893798`. The lock verifier does not read `stage/plan.json` or import the stage resolver. The hosted image reader separately reuses the reviewed raw-file extraction and protected-keyring checks.
- Obtain the expected SHA-256 of the **inner staging ZIP itself** from the identified one-use run, verified separately from the file. Do not unpack a nested/wrapped artifact. Use an immutable local regular file and private, single-writer directories. Run only on an admitted, unprivileged, offline, non-production Ubuntu amd64 reader with a trusted Python 3.11+ (system `apt_pkg` and PyYAML), Git, gpgv, xz, dpkg-deb, and apt-get with local `--with-source` support. Tests additionally need gpg, gpg-agent and gpgconf. No installation step here.
- The reader uses its **own** distro cloud-image and archive keyrings, not keys from the ZIP. It verifies Canonical's detached signature, expected cloud signer, image filename and source digest. The archive ring plus three exact dated InRelease hashes in `signed.py` bind the snapshot to `20261109T000000Z`. Review those pins against an independent record for the timestamp: a signature or a plausible Release `Date` alone does not prove which publication was served at the snapshot instant.
- **Independent image-status digest is mandatory.** Use evidence for `/var/lib/dpkg/status` read from the original, unmodified, digest-verified image by a separately trusted extraction. Neither a signed image digest nor matching the candidate lock/status proves the status came from that image. The ZIP excludes the image. `candidate.json`, the producer's extraction fields, the staged status, a cloud manifest and the reader's host status are **not** sources for this external digest. Without that evidence, stop before accepting a lock. The manual commands below do not acquire that evidence. The separately gated hosted path obtains it fresh.

## One-use hosted review path

The proposed [workflow](../../../../../.github/workflows/gateway-audit-deps-1634-once.yml) is **not** a dispatch or retry. The operator must review the exact commit, verify availability of the fixed artifact, confirm included compute/no new spend, and establish that neither the branch nor any prior run for it exists before an authorized create-only push. Never reuse, delete/recreate or rerun the ref `proof/1634-audit-deps-once`. A runner cannot enforce an account's remaining included minutes; no budget or billing change is part of this job. Maximum one private `ubuntu-24.04` job, 30 minutes; no cache, upload, OIDC, guest workload or production access. The only review output is a small JSON receipt in the private job log. No success receipt means no accepted lock.

- The online intake verifies staging run `45008767975`, head `1d9cf7cd37bab274d97f2932a2bc34e18fe7f3a5`, artifact `14748842853`, 587,941,352 bytes, SHA-256 `729b3568b9849772be8cabb2f239270747639b308a6073bc91cc7d961b3f7142`. The step-scoped read token is used only on the GitHub API. The storage request is separate, without authorization or redirect forwarding. Signed URLs are not logged. Neither the artifact nor the image is opened by a package/image parser during intake.
- A distinct credential-free request obtains the dated Canonical image and signed checksums. The offline reader verifies the Noble keyrings protected by the `d0316378` repair, Canonical signature, expected signer and image hash. It re-extracts the **raw dpkg status** with the reviewed unprivileged `qemu-img`, GPT and read-only `debugfs` path from the separately acquired image **before opening the candidate**. This is an independent read of the source bytes, not a second implementation of the filesystem parser. No candidate-provided geometry, digest or file supplies the expected status. The raw image copy is removed before bundle verification.
- Original Git proofs supply the exact historical objects without exposing the checkout's Git config, remotes, hooks, object store or credentials. Refer to `source.py` and its tests. The loader regenerates the historical plan before the ZIP is opened. Only `cloudflared_2026.8.2_amd64.deb` at the exact Cloudflare GitHub release URL from `1d9cf7cd` can substitute for its pinned download origin; its 64-character historical digest must still match. No wildcard mirrors or version-only acceptance.
- `sandbox.sh` assembles a separate reader userland from the signed Noble archives without installing packages or running maintainer scripts. The OCI process is non-root, read-only except for capped `/work`, and receives only the four input files, reviewed `/src`, and protected keys. No host root, home, runtime sockets, device tree or credentials are mounted. Private network/PID/mount namespaces and a seccomp policy deny socket creation; a same-policy preflight checks the actual restrictions, tools and source proof before parsing either input. The rootless reader uses the runner UID so no cross-UID Git exception is needed. A hosted `runc` with these kernel features and successful preflight is required; no fallback.
- Hosted scratch: at least 10 GiB initially free; reserve one 7.5 GiB scratch filesystem (not a guest mount) and preserve 2 GiB on the host. The fixed inputs occupy about 1.4 GiB together. The largest additional file is the temporary 3.5 GiB raw disk; bundle proof runs only after its deletion. Stop on a space or time limit; no alternate target.

## Manual offline run

From the repository root, with `ZIP`, `RUN_ZIP_SHA256`, `INDEPENDENT_STATUS_SHA256` and `PRIVATE_PARENT` supplied privately (the latter already exists on the admitted scratch filesystem; simple absolute path with no spaces):

```sh
set -eu
umask 077
full=docs/deploy-drafts/gateway-1634/full
/usr/bin/python3 -B "$full/deps/inputs.py" plan | sha256sum
/usr/bin/python3 -B "$full/audit/test_verify.py" -v       # synthetic, no bundle needed
scratch=$(mktemp -d "$PRIVATE_PARENT/audit-1634.XXXXXXXX")
/usr/bin/python3 -B "$full/audit/verify.py" "$ZIP" \
  --scratch "$scratch" --zip-sha256 "$RUN_ZIP_SHA256" \
  --image-status-sha256 "$INDEPENDENT_STATUS_SHA256"
rmdir "$scratch"
```

The script refuses to emit a receipt on failure. Record the successful stdout with the reviewer, reviewed source revision, original run/artifact identity and independent status-extraction evidence, separately from the ZIP. A receipt's `lock_sha256` is over exact bytes, not normalized JSON. Hand that digest to the [existing dependency verifier](../deps/README.md). Scratch payload is not retained.

## Checks and limits

1. Check the ZIP digest, bounded stored-only framing, regular files, inventory and member caps. Only known release/provenance paths and simple Ubuntu deb basenames are copied. Reject unlisted debs, duplicate names and duplicate JSON keys. No `extractall`.
2. Verify release bytes and archive members with `deps/inputs.py`; derive its runtime and receipt in private scratch. Cloudflared uses the historical release pin, **not** an Ubuntu index entry.
3. Authenticate the three InReleases, enforce suites/date/components/architecture and each signed SHA256 table. For the six compressed indices, check both packed and expanded length and digest. Match every locked Ubuntu basename, name, epoch-aware version, arch, digest, size and pool origin against authenticated rows; reject conflicting origins. Check actual deb control identities with `deps/inputs.py`.
4. Simulate against the independently bound status, six authenticated local index files, the pinned cloudflared deb and the source requirements **without offering the lock**. Require its exact installation/upgrade set to match the lock. Simulate again with only the local debs and empty lists; compare exact operations, reject held changes/removals/downgrades. The original Ubuntu verifier also checks offline satisfiability. Host package lists, source URLs, update and download are not part of the solve. Different APT behavior can cause a refusal; do not relax a discrepancy.
5. Cross-check producer index/deb origin records, image identity, release origin claims, plan and lock hashes. Producer tool versions, historical keyring bytes, partition geometry and inode claims are **not** attested by this receipt. A matching URL string does not prove transfer history. No maintainer script execution or runtime/role proof.

**Disk:** existing ZIP ≤2,047 MiB; extracted payload ≤2,044 MiB. Admission requires payload size + 640 MiB free on private scratch **after** the ZIP is present (at most 2,684 MiB required free). Only one expanded index (≤384 MiB) exists at once; release members stream and the shared cloudflared file is hard-linked. If receiving and reading on the same filesystem, budget up to 4,731 MiB for ZIP and audit admission, plus ordinary filesystem/host margin. This is a capacity estimate, not a reservation; use a dedicated filesystem and no concurrent writers. It excludes separately obtained status evidence or any image extraction. Do not move a whole artifact onto a constrained host to run this test.
