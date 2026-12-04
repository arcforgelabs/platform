# Fixed c0test saved-plan native evidence component (U1)

SOURCE ONLY; unused, uninstalled, not admitted. No operator command or production
state acquisition is added. Stock OpenTofu stays the official pinned executable.
This helper is a separate command compiled inside the exact upstream module,
using its native saved-plan, typed-value, mark, state and encryption APIs.

## Fixed private API v1

No args, paths, stdin, provider schema, callback or caller verdict. Owner launches
one fresh, pinned helper per acquired host artifact, with an empty environment,
stdin/stdout/stderr at /dev/null and inherited FDs:

- **3**: sealed regular memfd containing the SAME retained encrypted host plan
  that stock Core shows and the admitted owner eventually applies.
- **4**: sealed regular memfd containing strict JSON OwnerFrame v1:
  version=1, passphrase (customers key from platform-tofu's EXISTING stack-key
  owner), old_id (owner-acquired decimal ID), cipher_sha256 (PRIVATE binding to
  FD3; never logged), members (exact non-tfplan archive names to base64 bytes).
- **5**: private write-only result pipe. At most one of two exact ASCII records:
  {"version":1,"effective_paths":true,"code":"EFFECTIVE_PATHS_ONLY"}
  or {"version":1,"effective_paths":false,"code":"REFUSED"}, each newline-ended.

All four memfd seals WRITE/GROW/SHRINK/SEAL are required. OwnerFrame is not a
registration interface. Only the retained-artifact acquisition owner may create
it, from independently checked whole reviewed source/input/state bindings; never
operator JSON and never a verdict or an extraction of the artifact being tested
as its own oracle. The test generator does extract synthetic expected members
solely to exercise byte correspondence. That is not an implementation of U0/U2.

No secret, private value, filename, metadata, state hash or key hash is emitted.
The ciphertext digest is private FD4 correspondence only, never a public receipt.
No plaintext plan fallback. No credential reader or key export is introduced.
The key goes directly from the already admitted customers stack-key owner to FD4;
the helper does not SOPS-decrypt, read environment credentials or open key files.

An exact fixed success record is *evidence*, not an admission bool or transferable
ticket. U2 must keep a nonserializable result bound to this invocation, retained
FD3 identity/bytes, owner frame, both snapshots, selected artifact handle and
opaque custody bundle. Empty/extra/malformed result, wrong exit, crash, timeout,
closed pipe or denial is refusal. Recheck acquisition/installed identity at use.
Keep original 63 checks, strict normal/postapply guard and hardware/private human
review authoritative. R3's nonempty-disk refusal is intentionally unchanged here.

## What this parser proves (and does not)

- Native enforced PBKDF2 state + plan / AES-GCM, registry limited to exactly those
  implementations. Source-pinned encryption.hcl is extracted from the complete
  pinned customers-versions.tf asset, using the same default 600000 iterations,
  SHA-512, 32-byte salt/key and v0 envelope. Only the single passphrase reference
  is replaced with HCL-generated escaped literal tokens; there is no caller HCL,
  free evaluator or fallback. Runtime envelope work parameters must match.
- Saved-plan archive: exact one-to-one full member binding, CRC/read/expansion
  bounds, strict known member forms, safe paths, native config manifest, HCL/JSON
  syntax, native lockfile, strict protobuf wire fields/types/duplicates and optional native
  tfschemas decoding. Exact v4/1.13.1 structural state fields are required. The
  native lock must select Linode4.7.0 with nonempty package hashes, and its complete
  bytes remain independently owner-bound. Full instance
  schema semantic flags must match the pinned schema when embedded.
- The unique fixed c0test host has the exact provider/address/no-alias and
  delete-then-create action, old ID and no deposed/importing instance.
- Before disk is known with 0..64 known elements; after disk is EXACT native typed
  wholly unknown list, never null/empty/partial. Raw stored before/after paths are
  validated BEFORE typed reattachment, with no missing/extra/duplicate/ancestor
  paths. Both entire embedded snapshots match independent owner member bytes;
  host effective paths and old ID are checked in BOTH. Refreshed host equals
  before. Previous host values and serial may differ, but must be owner-bound.
- Extra resources, root variables, outputs, dependencies, drift and shared-state
  outputs remain present: no projection/rewrite into a one-resource plan. U2 still
  proves ALL their actions, types, sensitivity, roots, shared lineage and distinct
  generation relation. Native success does not approve non-target changes.
- No claim about schema mark *origin*: same effective path can have dynamic
  origin. This parser neither declassifies values nor invents origin evidence.

Bounds: ciphertext/frame 32 MiB each, plain/archive expanded 16 MiB, member 4 MiB,
513 members, 128 modules, 128 source files/module, 4096 changes/state instances,
1024 output changes, 512 root variables, 64 disks, 256 raw mark paths, JSON depth
48 / 160000 tokens, typed depth20 / 10000 nodes. Main has CPU12s, wall15s, stack4MiB,
address2GiB, no core files, NOFILE64, soft Go memory384MiB. Parent must additionally
bound RSS/result/time and retain locks. These are conservative refusal limits,
not inferred live sizes and not permission to automatically enlarge them.

Explicit refused/unproved cases: ANY provider-private bytes in any plan change,
drift entry or embedded state object; any deposed/shared-state object without a
current object; flat legacy host state; unknown archive forms, .tofu config files,
missing locks, malformed HCL, duplicate manifests, nonfixed crypto/KDF parameters,
unknown Core compatibility and inputs beyond bounds. Actual provider-private
compatibility CANNOT be inferred from this offline source exercise. Do not strip
private fields or rewrite real plans to pass. Stop the dependent claim and take
an independently reviewed compatibility change if actual admitted evidence needs
one. Source snapshots contain config files, not all template/file() dependencies:
U0 must bind the ENTIRE retained reviewed source tree, initialized module/provider
resolution and effective roots independently. This parser does not evaluate file
expressions or access arbitrary source paths.

## Reproducible build / public artifact ownership

source-lock.json pins the exact official Core source archive, upstream go.mod and
go.sum, public Go toolchain archive/binary, linux/amd64 ABI and customers source.
source-files.sha256 binds all reviewed files here except itself. Build uses only
these archives and checksum-bearing cached modules with GOPROXY=off, readonly
module graph, no automatic toolchain, CGO=0, GOAMD64=v1, trimpath, no VCS injection,
empty build ID and fixed Core version setting. No stock tofu build or alteration.

Run secretless on a qualified unprivileged build worker, never prod-forge-gateway:

    python3 offline.py /usr/bin/python3 build.py \
      --core-archive <pinned-public-source.tar.gz> \
      --go-archive <pinned-public-toolchain.zip> \
      --module-cache <checksum-bearing-public-module-cache> \
      --build-cache <disposable-cache> --work <new-private-build-dir> --test

The offline guard requires libseccomp and denies IPv4/IPv6 socket creation before
build/test/fixture execution. It is not a complete sandbox or production policy.
No provider process, backend, network plan/apply, credentials or private input.
Dependencies are official Core's pinned graph, not a second floating module.
The build verifies complete contents of every helper/test-used module with the
official Go Hash1/HashDir algorithm against the pinned upstream go.sum, including
Core's exact pinned HCL replacement. Whole-graph go mod verify needs absent UNUSED
module metadata in the partial offline cache, so cannot select this package
closure; no download or unchecked dependency fallback is introduced.
Missing cached dependencies refuse offline; fetch only checksum-pinned public
modules on an admitted secretless preparation worker, never a privileged gateway.

Outputs: ELF helper; c0test-host-native.json; modules.txt (actual linked transitive
versions/sums); canonical manifest.json; SHA256SUMS; normalized deterministic tar.gz
and package.sha256. All digests are public-source/artifact digests, not plan data.
Run twice in different work directories and compare the tar bytes, binary bytes,
manifest and module-info before selecting a release artifact. The artifact
manifest binds source closure, upstream source/module/toolchain pins, exact build
flags, architecture, schema and all packaged file bytes. No synthetic executable
is reused. Fixtures are test-only and cannot be selected as the production command.

The historical provider schema asset is preserved unchanged (including old
owner/evaluator research hashes); those are capture provenance, NOT current U2
owner approval or installed identity. Provider 4.7.0 executable/source/archive and
full-schema capture pins remain in that asset. Tests use the complete reviewed
customers lockfile asset, not a synthetic empty lock. U2 must independently verify the
actual provider resolution and sidecar generation; a schema asset cannot do that.

## Installation / shelf integration proposal (not installation authority)

Use existing checksum-verified tools.yml archive convention with a newly reviewed
public immutable artifact URL and archive SHA. A concrete approved artifact
location is still REQUIRED before deployment: none is invented or published here.
Do not commit an unexplained ELF or build anything on the privileged gateway.

Install under the selected immutable root-owned shelf as:
libexec/c0test-native/{platform-c0test-inspect,c0test-host-native.json,modules.txt,
manifest.json,SHA256SUMS}. Helper0755, other files0644, root:root, no writable or
symlink parents, regular single-link files. artifact.py is the unused identity
primitive: acquire the fixed shelf plus source-selected reviewed manifest SHA,
retain all descriptors, recheck bytes + namespace + ownership at acquisition/use,
and execute only helper_fd from that retained handle. It never uses tools/current.
The source-selection SHA is the owner constant, NEVER a route argument.

Existing name-shelf.yml hashes text with Ansible lookup; do not pass ELF through
it. Extend its inventory with the public artifact manifest *binary byte* digests,
then let shelf.yml provision/verify those declared bytes; review that owning
integration separately. Add helper/schema/manifest/modules to U0 fixed OWNERS and
custody closure, retaining the exact selected per-job shelf (no running-job
retarget). This source-only patch does not silently widen either fixed owner list.

## Proposed CI seam

See CI-PROPOSAL.md. Test this bounded component on a secretless native linux/amd64
worker, using CI's exact-head source and independently prepared pinned caches.
No new paid service, supplier, external upstream contribution or deployment.

## R2 raw representation corrections (independent review F1–F3)

Strict JSON preflight now rejects case-folded/unknown schema-owned field names,
duplicate decoded keys, invalid Unicode, noncanonical byte/primitive forms and
trailing data BEFORE any typed struct normalization. This applies recursively
through all serialized resources/instances, outputs/checks, module manifest,
private frame and crypto metadata. User-data map keys retain their exact case;
there is no blanket lowercasing or artifact rewrite. The fixed embedded captured
schema also uses exact declared field names. HCL config is case-sensitive and
source-bound; this component does not invent a second HCL semantic evaluator.

Every raw instance in BOTH whole state snapshots is checked: ANY flat attributes
(including null/empty), absent/nonobject modern attributes, nonempty/null private
representations, duplicate resources/instance identities, fractional/lossy index
keys, competing resource/instance providers, provider legacy spellings, and
identity representations this component cannot prove all refuse. Legacy resource
each metadata also refuses rather than being silently dropped. No ignored
sibling may hide private bytes or a representation conflict. No fields are
stripped to pass; additional unsupported cases require independent review.

Every raw sensitivity selector must have exactly canonical type/value fields,
a supported get_attr or primitive index selector, exact dynamic type/value
shape, nonnegative integral in-range indices and real unmarked attribute targets.
Duplicates/ancestors, null/empty/deep paths, extra selectors and compound/set
index selectors refuse. Only then may native state preparation parse paths.
For the fixed host, unmarked cty JSON decoding and exact schema path-set checks
now run BEFORE obj.Decode attaches marks; afterwards the unmarked value must
remain identical. Sibling raw path syntax/existence is checked too, but their
schema-sensitive semantics are still U2 obligations, not an invented proof.

review_r2_test.go executes the ACTUAL newly built helper through sealed FD3/4
and private FD5. It preserves the exact four determining reviewer mutations,
separately in previous/refreshed/both snapshots and in host/unrelated siblings,
plus malformed raw selectors, instance/output aliases and nonstate envelopes.
All require exact silent refusal; a canonical full-state process control must
succeed. Pure unit tests also cover exact keys versus arbitrary user-data keys.

For disk-bounded secretless proof, build.py additionally accepts --verified-go-root
to reuse a prior public toolchain only AFTER comparing the complete nonsymlink
file inventory, every regular entry and mode to the SHA-pinned official ZIP. This is BUILD ONLY, never a route/helper
argument. Source is freshly extracted per build, unchanged Core/cache may be
reused, and source/ELF/package identities are regenerated, never hand-repinned.

Existing decoder fit: standard encoding/json unknown-field mode is case-folding
and does not descend into RawMessage. The alternate sigs.k8s.io/json decoder is
not in the authenticated consumed cache/closure; no new dependency is fetched.
The source-owned standard-library preflight is deliberately separate from native
parsing, and RawMessage fields require explicit domain guards rather than a
claim that a replacement generic decoder alone proves them. Native cty dynamic
JSON already uses exact type/value key switches; bounds reject duplicate keys
before those readers. No second semantic cty/HCL evaluator is introduced.

## R3 unreviewed source repairs — manual Daybreak findings

M1: sealed input requires WRITE/GROW/SHRINK/SEAL first, then obtains regular
file size/type, reads exactly that immutable bounded extent and checks EOF. Both
FD3 and FD4 use this same boundary; pre-seal stat can never select a prefix.

M2: Core and Go archive bytes are read once, pinned by SHA-256, and retained as
immutable bytes. Tar extraction, ZIP extraction and prepared-toolchain inventory/
bytes/mode comparison consume BytesIO over THOSE buffers, never reopen the input
path. A same-path replacement cannot change what was authenticated. Source-only
test-build-inputs.py stops before ANY native execution and deterministically
replaces Core/Go paths between read/hash and extraction, including prepared-root
comparison; it tests actual build.main with synthetic miniature archives.

M3: before typed/native state normalization in either snapshot, complete pinned
Core 1.13.1 check enums must be explicit: resource/output/check/var and
pass/fail/error/unknown for aggregate AND object status. Canonical unknown is
supported; future/empty/unknown-cased enums refuse rather than Core dropping
a kind or silently coercing status. Native encode/decode switches in version4.go
own this list. Empty/null check collections remain supported.

L4: every module manifest record requires an explicitly present non-null string
Key. The explicit empty-string root Key is supported; missing Key is not root.

These bytes are UNREVIEWED. No review provider/model is invoked or substituted.
Next review is manual Daybreak. No R3 full helper build, ELF/package, native
process result or source-to-final-artifact pin is claimed from source probes.
Qualified secretless CI/owner capacity must run the native regressions, build
the actual ELF/package and generate its real binary/manifest identities. Never
reuse R2 artifact pins for R3 or manually invent a new final artifact identity.
All existing U0/U2, count-zero, original checks, unsupported/private-byte and
hardware holds remain. No new live/provider/network/install/release authority.
