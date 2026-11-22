# Gateway 1634: one dependency staging job

[Approval](https://github.com/arcforgelabs/platform/issues/1634#issuecomment-7077064168). The one-use proof branch stages files on a private GitHub-hosted Ubuntu 24.04 x64 runner. Never retry, delete or recreate the branch. Use a create-only ref push after review of the exact commit and a check for previous runs.

The job checks for 10 GiB of free disk before work. It reserves a 7.5 GiB scratch filesystem on the runner. Only **new, empty local scratch** is mounted. The job never mounts the downloaded image or boots a VM. The image reader comes from the runner or signed Noble host packages. It does not execute the rehearsal inputs. It checks Canonical's signature and the approved image digest before reading the package database. The package selection uses signed Resolute snapshot metadata and the image status. The 15 release files must match their pinned hashes.

The job uploads one allowlisted ZIP without a second wrapper. It excludes the source tree, image, host tools, keys, seeds and raw logs. GitHub retains the artifact for one day. The job has a 30-minute limit. At US$0.006 per minute, compute costs at most US$0.18 before credits. Paid storage for up to 2 GiB is approved. No retry, separate job, billing change, or production access is authorized. Independent lock review remains mandatory before accepting the artifact. A failed job produces no accepted bundle.

## Offline repair after the single attempt

The approved run stopped before the image download. Use a new reviewed branch for each budgeted attempt. Never rerun an old job. The runner image sets `/usr/share` to mode `0777`. Do not use its keyring files as trust anchors. Compare their bytes with the exact Noble package digests instead. Put only matching bytes in a new root-owned directory under `/run`. Verify that directory, its parents, both files and their hashes before APT or `gpgv` uses them. Keep the signer and snapshot checks unchanged.
