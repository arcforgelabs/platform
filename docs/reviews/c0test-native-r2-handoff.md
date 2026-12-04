# c0test native inspector — manual review handoff

## Current review: CI harness only

Daybreak approved R3 source at db2fc418e5a269b33ad75aeaecc552793373c663.
All 32 native source files remain unchanged from that head.
The new CI harness is UNREVIEWED. Native source approval does not cover it.

Review the delta from db2fc418 to this PR head.
Only ci.yml and two new CI scripts add behavior.
They prepare pinned public inputs on an existing GitHub-hosted runner.
They run two serial offline builds and native tests, then compare complete artifacts.
The lane has read-only permissions and no shared cache or deployment action.

Author local proof: 19 owner tests and 36 existing scope tests passed.
Actual network preparation, CI, native builds and reproducibility remain UNRUN.
Workflow Sanity also remains unrun locally.
No artifact pins, build success or live authority are inferred from these source tests.

Return approve or request_changes for this exact CI delta.
Check preparation pins, environment, hosted selection, offline execution, proof checks and required-gate wiring.
Do not merge, install, run providers or access private plans.
Keep the source approval and all unrun native proof separate.

The R3 section below retains the prior source review context.

## Current candidate: R3

R3 replaces R2 source after Daybreak requested four more changes.

- Check input seals before size; read the complete sealed extent.
- Extract Core and Go archives from the exact verified bytes.
- Reject unsupported check-result kinds and statuses before native parsing.
- Require an explicit manifest Key; allow the explicit empty root Key.

All 32 source hashes match the author delivery.
Full source patch SHA256: 5def3e66a12d3c3045e240c4bcf887de161caaf9552e6e618486ddc9a20ba948.

The Python archive-boundary suite passed 4/4. Frozen R2 failed the three attack cases.
Native Go tests and the build remain UNRUN. The pinned offline cache lacks x/sys v0.47.0.
No new ELF, package, manifest or artifact identity exists. Do not reuse R2 artifact pins for R3.

Next: independently review this changed head and the four repairs. Report native test and build gaps.
No automatic repeat review, installation or live operation is authorized by this handoff.

The R2 details below remain historical evidence, not current R3 build proof.


## State

Review only. Do not merge, install or run a reset.

The provider refused the repeat review with category `cyber`. Arc stopped that method. This handoff does not claim review acceptance.

The source candidate is U1 R2. Its exact base is `0b02648d7b22899d150bdf2542ea1baaf8101f68`.
The original 27-file patch SHA256 is `221d9537a4b11416f2f10592fc9628fb5330d01e8c3a16709fdcde348806df2a`.
This PR contains those source files and this handoff note. It contains no ELF, private plan, state or credentials.

[Deploy #1515](https://github.com/arcforgelabs/platform/issues/1515) remains open. [PR #2026](https://github.com/arcforgelabs/platform/pull/2026) merged an unused custody helper. Neither action authorizes a live reset.

## Prior review

The first independent review requested changes:

- High: case-insensitive JSON aliases could hide provider-private bytes or extra sensitivity paths.
- Medium: raw state paths could contain unknown fields before native mark attachment.
- Medium: native normalization could discard conflicting `attributes_flat`.

R2 adds exact field checks, strict raw path checks before mark attachment, and rejection of flat representations. These are author repairs. Independent repeat review is incomplete.

## Author proof

- Broad replay: 44 original cases and 70 new process cases passed.
- Final binary: 41 process cases, eight unit cases and ten identity cases passed.
- Two final packages had equal bytes.
- The broad replay preceded two stricter schema decode calls. The delivery states this proof reuse limit.

The package SHA256 is `8d69778f6ae3687ee0b47f079bc81d8012165282f50bb76560e4df1292d0e161`.
The helper SHA256 is `7daa7b59122b0b59dff09493222a1770bcca8fe1070ff6988f844386e1be0058`.
No binary is published here. These source-build results do not prove installed ownership or real plan compatibility.

## Copy prompt

Review the native saved-plan inspector in this draft PR for arcforgelabs/platform.

Read the repository rules and this handoff. Verify the current PR head and base. Review the full U1 R2 source, not just the earlier findings.

Focus on exact JSON keys, all serialized state instances, raw path syntax, and checks before native mark attachment. Confirm that private bytes and conflicting representations cannot disappear during parsing. Check the source, build and artifact identity rules. Distinguish source facts from author test claims.

The fixed helper uses sealed input descriptors and a private result pipe. It proves effective paths only. It does not approve a plan or prove mark origin. Its owner integration is absent. Unsupported provider-private bytes must refuse. Do not weaken these limits or treat extracted plan members as their own expected source.

Use source inspection and supplied evidence. If this browser cannot run tests, state that limit. Do not invent test results. Do not request private plans, states, credentials or live access.

Return approve or request_changes for the exact head. Give each finding a severity, file, line, cause and bounded test. Report any remaining uncertainty. Do not push, merge, post comments, install, call providers or run a reset. Do not treat this review as hardware or actual-plan approval.

## Separate work

The U0 route and U2 owner changes are not part of this review. Their current source is not approved. U2 still refuses because complete source/input and state-member correspondence is absent. No release asset or installation is approved.

## Verified package retention

The native lane retains the tested package and proof after both builds pass.
The pinned upload action matches the existing Platform artifact owner.
The artifact name includes the tested GitHub SHA.
The retention period is seven days.
Only the package and proof file enter the artifact.
No plans, state, credentials, caches or broad work directories enter it.
A failed build cannot upload this success artifact.
A missing file or failed upload fails the lane.
This CI artifact is not a release or deployment approval.
The install owner must select immutable source, package and manifest identities.
