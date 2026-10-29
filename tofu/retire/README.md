# retire

Deletes by code, for hand builds with no known job (platform#199, rule 2:
"delete it, shred it"). A hand build comes into this stack only to be
destroyed. The state and the Deploy record then show what was deleted, when,
and from which commit.

## Completed host deletions

These deletions completed on 27 October 2026. Do not import these ids again.

| Item | Linode id | Deploy record |
|---|---|---|
| prod-golden | `108467671` | [arcforgelabs/platform#291](https://github.com/arcforgelabs/platform/issues/291) |
| prod-forge-postgres | `105170134` | [arcforgelabs/platform#327](https://github.com/arcforgelabs/platform/issues/327) |
| login-test | `109029453` | [arcforgelabs/platform#325](https://github.com/arcforgelabs/platform/issues/325) |
| operator-agent | `107721836` | [arcforgelabs/platform#326](https://github.com/arcforgelabs/platform/issues/326) |
| prod-forge-gateway (old) | `95292482` | [arcforgelabs/platform#292](https://github.com/arcforgelabs/platform/issues/292#issuecomment-6438829459) |

The current `prod-forge-gateway` is the replacement host. It is not a retirement target.

## Remaining bucket work

The old hub backups bucket uses Backblaze B2. Its retirement is not verified here.
Check [arcforgelabs/platform#149](https://github.com/arcforgelabs/platform/issues/149) and the current Deploy record before any change.
The lifecycle rule hides each file, then deletes it about two days after upload.
The empty bucket can then be deleted on Samuel's separate go.

Not here: prod-golden's DNS records and Access app (Cloudflare, thread "Plan
Cloudflare edge for accounts system", #191), and any Linode image or snapshot
of it (step 1 lists them; each needs its own line here).

## Steps (each live step has a Deploy record)

From a root shell on prod-forge-gateway, in a checkout of main:

| # | Step |
|---|---|
| 1 | Confirm the approved target and its current id, read only. For the hub bucket, confirm both its id and name. |
| 2 | Use `apply/retire.env` (root 0600) with the state keys, provider keys and ids for approved targets only. Remove completed host ids. An old id can make the next import fail (arcforgelabs/platform#325). Never print the file. |
| 3 | `platform-tofu apply tofu/retire`. The plan must show one import per id set, the B2 lifecycle rule as the only change, and no add or destroy |
| 4 | For a separately approved host deletion, use `sudo platform-tofu destroy-target tofu/retire '<resource address>'`. It refuses a plan that contains anything except that one delete. The completed hosts above need no further deletion. |
| 5 | Confirm the hub bucket is empty. On Samuel's go, run `platform-tofu destroy-target tofu/retire 'b2_bucket.hub["<bucket id>"]'`. Remove completed ids from `apply/retire.env`. Update `tofu/estate/register.yaml` through a pull request. |

The `ignore_changes` settings make sure an import never turns into an
update or a replacement of the item being deleted.
