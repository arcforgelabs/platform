# Proposed exact-head CI integration (not installed or enabled)

Owner: existing .github/workflows/ci.yml checks-roles base lane adjacent to the
pinned stock OpenTofu reset proof. Keep the official stock Core install and all
existing owner/reset/63-check tests unchanged. Do not execute provider/backends.

1. On the existing secretless linux/amd64 worker, prepare the public archives
   named in source-lock.json; verify SHA-256 before extraction. Use existing
   checksum-pinned download convention, HTTPS and bounded curl timeouts. No latest
   tag, new supplier, credentials, mutable release URL or privileged gateway.
2. Prepare checksum-pinned Go module cache from the exact official Core graph
   (go.mod/go.sum inside the already verified archive); do not change either.
   Online preparation is separate from all fixture/build execution. Verify actual
   cached module contents before consuming them: build.py verifies every file of
   every helper/test dependency against official go.sum with Go Hash1/HashDir.
   Whole-graph go mod verify cannot run on this partial offline cache because
   unused module metadata is absent; no missing dependency is silently accepted.
3. Run build.py via offline.py with --test in a NEW directory. CI must fail if the
   real helper process tests are skipped; the build owner supplies the just-built
   helper in C0TEST_TEST_HELPER, not a sentinel/mocked native command.
4. Repeat in a different directory with exactly the same source, independent
   extracted toolchain/source and verified caches. Compare binary, manifest,
   module info and complete normalized package bytes. Failing reproducibility
   refuses selection. Preserve logs/provenance under existing CI artifact policy;
   no new upload permission or package publication is granted by this proposal.
5. Run python3 -I test-artifact.py, syntax/format checks, git diff --check and the
   invalidated parent U0/U2 focused tests. Native parser source success does not
   discharge installed owner, operational real-owner invocation, actual provider
   generation, full private-state relation, or human actual-plan/hardware gates.
6. After exact-head required CI and independent source/build/integration review,
   the existing release/install owner must select a concrete immutable artifact
   location and checked package+manifest pins, extend binary-safe shelf inventory,
   fixed custody OWNERS and reviewed install tasks together. No auto-deploy.

This proposal intentionally does not edit workflow authorization or production
installer configuration. U1 exposes a build/package owner and private identity
primitive; parent-owned U0/U2 integration remains separately reviewable.

R2 adds mandatory exact-reviewer and sibling raw-state PROCESS regressions, not
only preconstructed cty path units. Run all native, command and c0testjson tests
against the just-built helper. Exact-key/shape checks must precede native struct
normalization and mark attachment. Never normalize/strip unsupported data to make
a fixture pass. Re-review the exact repaired source/artifact closure. A reused
public toolchain is acceptable only through build.py full pinned-archive entry
verification; this is not a cold-cache claim or installed-owner approval.

R3 qualified lane: run python3 -I test-build-inputs.py (synthetic builder only),
then actual fresh-helper TestReviewR3CheckEnumsProcess,
TestReviewR3ExplicitManifestKeysProcess, TestSealedInputCompleteExtent and the
statefile TestC0TestRawCheckEnums leaf. Keep the existing regressions. Bounded
source fragments and static call-order assertions are not full native proof.
No heavy/full build on the Gateway. No automatic review retry: next review
requires manual Daybreak at the exact resulting source/artifact closure.
