# retire

Deletes by code, for hand builds with no known job (platform#199, rule 2:
"delete it, shred it"). A hand build comes into this stack only to be
destroyed. The state and the Deploy record then show what was deleted, when,
and from which commit.

Samuel chose "Delete both now" on 26 Oct 2026 14:33:

| Item | Vendor | How it is shredded |
|---|---|---|
| prod-golden | Linode | `tofu destroy`. Linode wipes the disks when an instance is deleted |
| prod-forge-postgres | Linode | `tofu destroy` of its target only, after Samuel's go on its own Deploy record (#215 step 3.4). Linode wipes the disks |
| login-test, operator-agent | Linode | No known purpose (first seen in the estate plan, 27 Oct 2026). Samuel chose "Delete both" on 27 Oct 2026 05:15. `tofu destroy -target='linode_instance.unknown["<id>"]'` for each, after its Deploy record |
| prod-forge-gateway (old) | Linode | Swap step 7 (#150): replaced by prod-forge-gateway-next. `destroy-target` on `linode_instance.unknown["<id>"]` after Deploy record #292 and Samuel's go |
| prod-forge-work | Vultr | Deleted 2 Nov 2026 (#511, Deploy #513). Its Vultr code is removed from this stack |
| prod-monitoring and its 100 GB volume | Linode | Old Prometheus, Alertmanager, Grafana and RustDesk relay (#155). Grafana Cloud carries its alerts and checks (Deploy #436). Samuel chose to finish the clean-up on 3 Nov 2026. The box id is a default in `main.tf`; `destroy-target` on `linode_instance.monitoring["93464052"]` after its Deploy record (#654) and Samuel's go. The volume stays, detached, until a token can read and delete volumes: the Linode parent has no Volumes scope. Then its id goes in `monitoring_volume_id` and it is deleted the same way. No data is kept |
| Old hub backups bucket | Backblaze B2 | A lifecycle rule makes B2 hide and then delete every file (about two days), then `tofu destroy` deletes the empty bucket |

Not here: prod-golden's DNS records and Access app (Cloudflare, thread "Plan
Cloudflare edge for accounts system", #191), and any Linode image or snapshot
of it (step 1 lists them; each needs its own line here).

## Steps (each live step has a Deploy record)

From a root shell on prod-forge-gateway, in a checkout of main:

| # | Step |
|---|---|
| 1 | Find the ids, read only: the Linode id of `prod-golden`, its images and snapshots, and the B2 bucket id and name of the hub backups |
| 2 | `apply/retire.env` (root 0600): R2 state keys (mint-token), `TF_VAR_linode_retire_token` (a short-lived child: `sudo -n linode-mint-token mint platform-retire-apply-<date> --parent openbao --scope linodes:read_write --expiry 1d --env-file /etc/arcforge/secrets/platform/apply/retire.env --name TF_VAR_linode_retire_token`; the old `TF_VAR_linode_token` line holds a dead token and is ignored), `B2_APPLICATION_KEY_ID`/`B2_APPLICATION_KEY` (that bucket's account, write buckets), `TF_VAR_golden_linode_id`, `TF_VAR_postgres_linode_id`, `TF_VAR_login_test_linode_id`, `TF_VAR_operator_agent_linode_id`, `TF_VAR_old_gateway_linode_id`, `TF_VAR_hub_bucket_id`, `TF_VAR_hub_bucket_name`. Nothing here is printed |
| 3 | `platform-tofu apply tofu/retire`. The plan must show one import per id set, the B2 lifecycle rule as the only change, and no add or destroy |
| 4 | `sudo platform-tofu destroy-target tofu/retire 'linode_instance.golden["<id>"]'` (an operator may run it; it stops unless the plan is exactly that one delete). prod-golden is gone. prod-forge-postgres the same way, with `linode_instance.postgres["<id>"]`, after its own go |
| 5 | When `b2 ls` shows the bucket empty (about two days): `platform-tofu tofu tofu/retire destroy`. Then remove the ids from `apply/retire.env` and the entries from `tofu/estate/register.yaml` in one pull request |

The `ignore_changes` settings make sure an import never turns into an
update or a replacement of the item being deleted.
