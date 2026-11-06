# Workstation recovery and backups — Platform #699

## Decision and status

Reuse **restic with Cloudflare R2 Standard** for selected Linux files.
Start with configurations and package records.
Add reviewed data roots later, with the same versioned repository format.
Do not add Kopia or another backup service without a concrete need.

This is source preparation, not a deployed backup service.
Read-only checks on 6 November 2026 found no workstation backup unit on X Forge.
The local source test restored two synthetic file versions with native restic.
No cloud upload, bucket creation, credential placement or schedule activation occurred.

## Three separate recovery layers

1. **Managed baseline:** Platform autoinstall, hardware profiles and Ansible rebuild essential software from code.
2. **File history:** restic encrypts and deduplicates selected configurations and data, including earlier versions.
3. **System checkpoint:** a separately tested snapshot or offline image can preserve the current installed system before risky changes.

A configuration backup is not a full-system checkpoint.
It does not protect every application, running database, guest disk or unselected file.
It is not sufficient evidence before an encryption conversion or a destructive install.
Windows snapshots are not a priority and do not block this configuration stage.
Existing Windows disks and their boot files remain protected.

## Existing stack

- The canonical workstation role already used restic and R2, but selected home only.
- The workstation bucket and its key delivery remain undeployed in this work.
- Existing Perforce backups use the B2 stack; the R2 replacement has separate gates in #149.
- Historical Litestream records prove an R2 data-replica precedent, not current workstation recovery.
- Keep existing B2 data until its own replacement and restore gates pass.

Owners: [workstation role](../ansible/roles/workstation/tasks/backup-linux.yml),
[Perforce B2](../tofu/xforge-b2/README.md),
[Perforce R2](../tofu/xforge-p4-backup/README.md),
[workstation rebuild](workstation-rebuild.md).

## Configuration stage

The role defaults have **enabled: false** and **scope: configs**.
Both workstation playbooks pass that policy to the role.
The defaults select bounded system settings and user settings, not the complete home tree.
The job also records installed package versions and manually selected packages.
The backup key and cloud credentials remain separate, root-owned files with mode 0600.
The destination must use approved encrypted key custody outside the workstation.
No key value belongs in Git.

The role enables the timer only after explicit activation and both correctly owned secret files.
The rendered script also refuses execution while disabled.
Repository creation is a separate bootstrap action.
Network errors, wrong keys and a missing repository must not initialise a new repository.

The job records its scope beside the last-success timestamp.
A configuration success must not imply full data coverage or a successful restore.
The existing daily time and 7 daily / 5 weekly / 12 monthly retention stay unchanged.
Do not apply the new defaults to another device without reviewing its current backup policy.

Restore an explicit snapshot into a separate staging directory first.
Compare selected files and metadata before application.
Do not overwrite a fresh system with an unrestricted restore to /.
Do not restore old login sessions or identity state as ordinary configuration.

## Data stage

Set an explicit data-root list only after coverage, cost and consistency review.
The initial data-root list is empty and cannot run as a valid data scope.
Restic stores new content chunks and snapshot metadata after the initial backup.
It does not upload unchanged file content again merely to create a new snapshot.
All retained base data and referenced historical chunks still incur storage costs.

Review mounted data paths separately; home-only backup does not cover other disks.
Exclude reproducible caches, downloaded installers and disposable build output.
Use application-native exports or a consistent stopped/snapshot boundary for databases and virtual machines.
Never copy a live Perforce database as a backup method.

Before activation, record the cloud destination, approved roots, key recovery, expected retained size and operating cost.
Then prove one R2 backup, a repository check and a staged restore.
Check backup failures, freshness and retained bytes after activation.
A normal restic write key can delete repository objects; this is not immutable backup.
Do not add bucket retention locks or age-delete chunk objects without a compatible repository design.

## Ubuntu snapshots and full images

Ubuntu Backups / Déjà Dup targets personal files, not complete system rollback.
Its backend differs by Ubuntu release: Duplicity on 24.04, restic on 26.04.
Do not let its interface manage this repository without a compatibility test.

X Forge currently uses ext4 on LVM, not Btrfs.
Installing Snapper does not create Btrfs boot rollback on that layout.
LVM snapshots need real free volume-group or pool space, not just filesystem free bytes.
Snapshot exhaustion and boot metadata outside the logical volume need a tested recovery path.
Timeshift RSYNC is a maintained ext4-compatible system-checkpoint candidate.
A local snapshot does not survive loss of its own disk.
No snapshot tool is installed or enabled by this patch.

For a one-off offline Linux disk image, consider **Clonezilla** or its graphical frontend **Rescuezilla**.
Clonezilla supports ext4, LVM2, LUKS and UEFI.
Its source partitions must be unmounted.
It does not provide differential or incremental backup.
An offline Linux image can preserve the current setup without taking a Windows image.
The exact X Forge storage layout and a representative image restore still require proof.
Do not buy a disk or upload a full image under the configuration-stage authority.

## Cost map

Public prices checked on **6 November 2026**.
All figures are **USD before tax** and exclude API charges.
Sizes mean average retained repository storage, after deduplication and compression.
No compression ratio is assumed.
The free tier is shared by the account, not repeated for each device or bucket.

| Retained GB | R2 Standard: free available to free used | Existing B2: free available to free used |
|---:|---:|---:|
| 1 | 0.000–0.015 | 0.0000–0.0069 |
| 5 | 0.000–0.075 | 0.0000–0.0347 |
| 10 | 0.000–0.150 | 0.0000–0.0695 |
| 50 | 0.600–0.750 | 0.2780–0.3475 |
| 100 | 1.350–1.500 | 0.6255–0.6950 |
| 500 | 7.350–7.500 | 3.4055–3.4750 |
| 1,000 | 14.850–15.000 | 6.8805–6.9500 |
| 1,100 | 16.350–16.500 | 7.5755–7.6450 |

R2 Standard charges USD 0.015 per GB-month after the account's 10 GB-month free tier.
It includes 1 million Class A and 10 million Class B requests per month.
Further requests cost USD 4.50 and USD 0.36 per million respectively.
Cloudflare rounds billable usage to its published units.
If account allowances are exhausted, a small extra workload can cross a whole request billing unit.
Do not promise a fixed pennies-only bill from the storage table.
Direct R2 retrieval and egress are free; connected metered services can charge separately.
R2 Infrequent Access adds retrieval fees and a minimum storage period, so it is not the default.

B2's current dedicated price page quotes USD 6.95 per TB per 30 days.
Its first 10 GB is free, with free ordinary API calls and egress up to three times average stored data.
B2 is cheaper for bulk storage; this does not approve another migration or cancel #149.
No fresh account usage, spare free allowance, contract price or spend approval is established here.

At 1,100 GB actually transmitted, ideal upload times are 122, 49 and 24 hours at 20, 50 and 100 Mbps.
Real transfers take longer.
The root's used bytes do not establish selected backup size or future retained history.
Measure the configuration stage before setting a larger data budget.

## Sources

- [R2 prices, free tier and rounding](https://developers.cloudflare.com/r2/pricing/)
- [B2 current prices](https://www.backblaze.com/cloud-storage/pricing)
- [restic backup](https://restic.readthedocs.io/en/stable/040_backup.html)
- [restic retention](https://restic.readthedocs.io/en/stable/060_forget.html)
- [Ubuntu 24.04 Backups package](https://packages.ubuntu.com/noble/deja-dup)
- [Ubuntu 26.04 Backups package](https://packages.ubuntu.com/resolute/deja-dup)
- [Timeshift](https://github.com/linuxmint/timeshift)
- [Ubuntu Snapper manual](https://manpages.ubuntu.com/manpages/resolute/en/man8/snapper.8.html)
- [Clonezilla capabilities and limits](https://clonezilla.org/)
- [Rescuezilla](https://rescuezilla.com/)
