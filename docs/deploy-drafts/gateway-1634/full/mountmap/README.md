# Gateway 1634: unbooted image mount map

Question: which signed-image GPT partitions does **the image's own fstab** designate for `/`, `/boot` and `/boot/efi`? This is a host-only candidate on the published staging parent `05b02714ec487237d28700783889a70548f0fcb8`. It neither changes the driver admission contract nor proves a running guest's mount namespace. No guest payload is executed, no conditional guest follow-up is scheduled, and the image is never mounted or attached to a block or loop device.

**Chain of evidence.** The shared stage reader checks protected keyring bytes and detached signed sums for the fixed release and signer; the image digest must match the source pin before QCOW2 header/conversion. No backing file, external data file, snapshot or alternate image. All filesystem readers consume a private, singly linked, read-only regular raw conversion. No edits, replay, boot, artifact upload or raw metadata export.

1. Validate primary and backup GPT headers/CRCs, matching bounded entry arrays and usable ranges. Check protective MBR and corroborate each occupied binary GPT slot against `sfdisk --json`, including unique nonzero partition GUID, type, geometry and original slot number even when slots are sparse. Sector size is exactly 512. Support two Linux partitions (generic data or x86-64 root), one ESP, optionally one BIOS boot slot. The optional BIOS region must give a definitive no-signature result from libblkid. Unsupported layouts refuse.
2. Probe each filesystem using bounded `blkid -p` on its exact extent. Require the expected ext4/FAT signatures and contained filesystem sizes; ext4 must be clean without pending journal replay. Read `/etc/fstab` only from the uniquely labeled `cloudimg-rootfs` ext4. With ordinary read-only `debugfs` verify `/etc` is a directory and `fstab` is a bounded regular inode; read that inode by number. Never copy the directory tree or run image software. This is not an fsck or an attestation about an untrusted kernel.
3. Join each explicit fstab source independently by literal `UUID=`, `LABEL=` or `PARTUUID=` to a single matching partition with the expected filesystem and GPT type. Confirm `/` resolves back to the filesystem supplying the fstab. Require all three distinct targets and partitions; refuse extra/missing/duplicate entries, unrecognized source forms, options or metadata, ambiguous identifiers, bind/loop substitutes, corrupt tables, and out-of-bounds filesystems. Never choose a leftover partition or guess a number from a Linux device name. Only ASCII, conventional fields and the explicit option subset in `resolve` are supported. An unsupported genuine image will refuse, not be adapted online.

**Output.** The bounded receipt is evidence about this image, not a new allowlist: it contains the disk GUID and geometry, ordered occupied slots, a SHA-256 over the normalized geometry/identity table (not a hash of the entire raw GPT area), and exactly three target bindings. It does not include the fstab, labels, filesystem payload, child stdout/stderr or arbitrary guest strings. Independently verify source/image/run identity and review the complete table before considering a separately reviewed admission change. No evidence here determines whether the guest rewrites an identity, resizes a partition or actually mounts anything. A host refusal is not permission to boot or loosen admission.

**Local proof.** Run offline `/usr/bin/python3 -B -m unittest discover -s docs/deploy-drafts/gateway-1634/full/mountmap` from the repo. Tests use synthetic disposable regular files and installed host tools; no real image intake. Revision 03 runs once on the creation of `proof/1634-image-mount-map-03`. Its sole parent is `e90454b4487fc560b1d652dcc3d57b80c782b994`. Both earlier branches remain consumed. The dispatch owner must separately approve the exact candidate, verify routing/ref/run availability and cost/capacity. The time ceiling is not a billing cap. No push, reservation or run follows from preparing this source.

**Revision 02.** The original route is consumed. See [preflight comparison](preflight-evidence.md). The first creation push of the new, separately reviewed route must have sole parent `954b905f0c09ad6f79c1e659de838bcc63d336a0`. After unchanged route/host/resource gates and protected keyring setup, validate a usable converter (native or private signed extraction) before image intake. Refusals from program-controlled stages emit only `MOUNT_MAP_REFUSED` and a closed code; they exit nonzero with no mount receipt. Checkout/platform cancellation, job termination or a process kill can still leave no code. No change to admission, image pin, guest isolation, success export or job ceiling.

### Pinned image layout

[Run 45020388761](https://github.com/arcforgelabs/platform/actions/runs/45020388761)
stopped at `gpt-layout`. A local read of the same image reproduced the refusal.
The image matched the pinned SHA-256 and Canonical's signed checksum list.

The reader now accepts XBOOTLDR for `/boot`, not for `/`. With the change,
the read-only check resolved `/` to GPT slot 1 (ext4), `/boot` to slot 13
(ext4), and `/boot/efi` to slot 15 (vfat). Slot 14 is the BIOS boot partition.
The GPT digest is
`ac8e08d74acf61fc7b66d1645645dca72c07cb3df9f19374fe180b3cdc4bde90`.
This is local evidence, not a hosted receipt. Do not rerun either used branch.
