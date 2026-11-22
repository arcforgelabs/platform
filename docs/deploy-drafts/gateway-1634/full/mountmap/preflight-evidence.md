# Run 45019577180: why provision a converter, and what remains unknown

**The run stopped in `host.py admit`; the failed predicate is unknown.** The retained run summary places the refusal after the shell source guard and before keyring setup. The job did not read an image or emit a mount map. The original Python handler maps exceptions to one literal, `image mount map refused`. The converter is a demonstrated portability problem, not the diagnosed cause of this run.

## Runner inventory: release evidence, not a job measurement

The [original workflow](../../../../../.github/workflows/gateway-image-mount-map-1634-once.yml) requests `ubuntu-24.04`, not a release. The approved summary used here does not bind the job to an `ImageVersion` or an Included Software URL. A date or the current `main` README cannot supply that binding. No private raw log was retrieved.

For comparison, the public [Ubuntu 24 x64 release `ubuntu24/20261116.376`](https://github.com/actions/runner-images/releases/tag/ubuntu24%2F20261116.376) documents image **20261116.376.1**, Ubuntu 24.04.5 LTS. Its [README at the tag's resolved commit](https://github.com/actions/runner-images/blob/27322eb5268668e27e64007fdd1353ec7387dc0b/images/ubuntu/Ubuntu2404-Readme.md) (SHA-256 `ebc13ca7b4855f31f3d94fdb3b7a3c16ccbdb373e74545a3e83924f47aa3f5dc`) omits **all five** corresponding package names from its installed APT table. That table is not a complete inventory.

On 2026-11-22, checked that release's public SPDX asset `sbom.ubuntu-24.04.json.zip` (asset 773132628, 30,192,381 bytes) against the release API's SHA-256 `ed6bae0ca7a84989e005f6b765722b0b17c1e60c20b9f58898508236cb017e2a`. Compared exact package names and root-relative file names across all 47,861 package and 235,604 file records in `sbom.json`:

| Original required executable, in check order | Debian package in this SBOM | Exact path in this SBOM |
|---|---|---|
| `/usr/bin/qemu-img` | `qemu-utils` not listed | Not listed |
| `/usr/bin/gpgv` | `gpgv` 2.4.4-2ubuntu17.6 | Listed |
| `/usr/sbin/sfdisk` | `fdisk` 2.39.3-9ubuntu6.6 | Listed |
| `/usr/sbin/blkid` | `util-linux` 2.39.3-9ubuntu6.6 | Listed |
| `/usr/sbin/debugfs` | `e2fsprogs` 1.47.0-2.4~exp1ubuntu4.1 | Listed |

Absence **from the inventory** is stronger evidence than README omission, but is not a `stat` on the runner. Even a listed file does not prove regular-file status, executable access or working libraries in this job. The SBOM describes the host release, not the Canonical guest image.

## Historical preflight, in execution order

Source: `git show 954b905f:.github/workflows/gateway-image-mount-map-1634-once.yml` and `git show 954b905f:docs/deploy-drafts/gateway-1634/full/mountmap/host.py`, especially `creation`, `admission`, `main` and the final exception handler. All expectations below are from that revision, not a proposed replacement.

| Gate and required inputs | What reaching Python establishes, and what it does not |
|---|---|
| Workflow routing | The push branch filter was `proof/1634-image-mount-map-01`. GitHub's job condition passed: created, not deleted/forced, all-zero `before`, private repo, `arcforgelabs/platform`, repository ID `1409878220`, run number and attempt `1`. This is an evaluation of the workflow context, not a saved copy of the event file read by Python. |
| Checkout and shell guard | Checkout pinned to `3d3c42e5aac5ba805825da76410c181273ba90b1`, `ref: github.sha`, depth 2, no persisted credentials. With `set -euo pipefail`, reaching Python entails the shell comparisons passed: HEAD = `954b905f0c09ad6f79c1e659de838bcc63d336a0`, sole parent `05b02714ec487237d28700783889a70548f0fcb8`, exact six additions (workflow and five mount-map files), one modification (`stage/image.py`), all modes `100644`, empty porcelain status including ignored/untracked/submodule state. Parent, delta and modes also match the local Git objects. |
| Process and event-file read | `/usr/bin/python3 -IB .../host.py admit` sets umask `077`, requires `GITHUB_EVENT_NAME=push`, real UID = effective UID ≠ 0. `GITHUB_EVENT_PATH` must exist and be readable; read up to 1 MiB + 1, reject >1 MiB, parse JSON and access the required fields. No event bytes, size, read/parse result or UIDs are in the summary. |
| `creation` — environment | Requires `GITHUB_REF=refs/heads/proof/1634-image-mount-map-01`, push, attempt/number both literal `1`, `RUNNER_ENVIRONMENT=github-hosted`, `GITHUB_REPOSITORY=arcforgelabs/platform`, `GITHUB_REPOSITORY_ID=1409878220` (string), 40 lowercase hex `GITHUB_SHA`, `GITHUB_RUN_ID` matching `[1-9][0-9]{0,19}`. Known run ID and checked-out SHA satisfy the formats; the whole process environment was not captured. |
| `creation` — event | Exact JSON booleans: `created` true, `forced` and `deleted` false; `before` = 40 zeros; `after` = env SHA; `ref` = exact full ref; `repository.full_name`, numeric `repository.id` and literal `repository.private` as above. The source indexes required keys; a missing key is not a false value. In particular, the job gate does not prove Python read a `forced: false` key rather than a missing key, or that `after`, full name, types and file shape matched. No event discrepancy is confirmed. |
| Host platform | `platform.freedesktop_os_release()` must yield `ID=ubuntu`, `VERSION_ID=24.04`; `platform.machine()` must be `x86_64`. The label and comparison release are consistent; no per-job reading was retained. |
| Five native readers | For **each path in the table above**, `Path.is_file()` and `os.access(..., X_OK)` must both pass. No PATH lookup, version probe, install or fallback. A failure before or within this loop leaves later checks untested. No per-reader result was exported. |
| Scratch | `RUNNER_TEMP` set, absolute, unchanged by `Path.resolve()`, existing directory, and `shutil.disk_usage(root).free >= 10 * 2**30`. Neither a nominal runner disk size nor the previous audit's free-space check proves these values for this job. |

The subsequent protected-keyring step, repeat admission in `inspect`, signature/digest checks, conversion, GPT, filesystem and fstab readers are **not** alternative causes of this pre-keyring refusal: the job never reached them.

## Why the successful audit is not a native-reader baseline

The `05b02714` audit used a different branch and checkout. Compare `.github/workflows/gateway-audit-deps-1634-once.yml` and `full/audit/{intake.py,sandbox.sh,sandbox_probe.py,hosted_verify.py}` at that parent. It checked its own creating-push event (including `before`, `after`, ref, privacy and repository ID), hosted environment and attempt. It did **not** require the mount-map run number, `forced` key, repository `full_name` in the file, bounded 1 MiB event, or the mount-map exact-tree gate. Its shell checked non-root, x86_64 and ≥10 GiB free, reserved a 7.5 GiB scratch filesystem, rechecked a 2 GiB host floor and protected the keyrings. Those are observations for that audit only.

The audit explicitly fetched signed Noble packages including `qemu-utils`, `gpgv`, `fdisk` and `e2fsprogs` and extracted their payloads and dependencies into a **separate OCI root**. Its same-policy probe ran `qemu-img --version`, `gpgv`, `sfdisk` and `debugfs` checks there. The offline reader authenticated the image, converted it and extracted `/var/lib/dpkg/status` for the separate artifact audit; it did not test the five native mount-map paths as a set or resolve `/`, `/boot`, `/boot/efi`. A successful audit is evidence that **its provisioned converter** worked, not that the later host had `/usr/bin/qemu-img`. The staging path is different again: `full/stage/host-reader.sh` accepted the native converter or extracted signed `qemu-utils` into private scratch. The original mount-map workflow called neither provisioner and passed the fixed native path explicitly to `converted_raw`.

## Isolated local result and decision

Ran the **unchanged** `954b905f` `main(['admit'])` with `/usr/bin/python3 -IB` on local Ubuntu 24.04 x86_64. Used a synthetic in-memory creation event, the historical expected env strings, real UID/OS/architecture and the actual five fixed paths. For isolation only, supplied a scratch free-space result of exactly 10 GiB. No private event, package installation, reader execution or disk image was needed.

| Only changed condition relative to the admitted fixture | Internal result (not exported by the historical CLI) |
|---|---|
| Actual local converter instead of supplying its `is_file`/`X_OK` answers: `/usr/bin/qemu-img` is absent; other four are executable regular files | `missing host reader` |
| Supply those two converter answers only, valid event and scratch | admitted |
| Change only `event.after` to a different valid SHA; keep converter and scratch admitted | `route refused`, before any reader check |
| Use real local `/tmp` free bytes (<10 GiB) instead, with the admitted event and reader answers | `scratch refused` |

**Decision:** support the reviewed signed, private converter provisioning pattern for this one missing dependency. Keep all route, other reader, scratch, keyring and image checks; select and verify the converter before image intake. Do not weaken an event predicate to make the old run fit. The release inventory and the controlled local refusal justify that remedy independently. Neither identifies what failed first in run 45019577180, qualifies a mount binding, or authorizes another run.
