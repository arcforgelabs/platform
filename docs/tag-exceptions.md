# Tag exceptions

Each box has one role tag. `tag:remote-desktop` is the only add-on: a
capability, not a role (Samuel, 26 October 2026, platform#194). The tag plan
is on platform#194 (27 October 2026); each change runs at its step in the
master build order, platform#215.

`tofu/tailscale/test-policy.py` fails a pull request when:

- a cloud-init template under `tofu/` joins a box with more than one tag,
- a device in `tofu/tailscale/devices.yaml` has more than one role tag,
- a tag in `tagOwners` has no box in code (a `tags = [...]` list in a `.tf`
  file, an `--advertise-tags` line, or `devices.yaml`), or
- an exception below has passed its end date.

A tag or a device in the table below is an exception. Each exception has a
reason, an end date and a record. Remove its row in the pull request that
ends it.

## Exceptions

| Item | Why it is an exception | Fix | Ends | Record |
|---|---|---|---|---|
| `tag:monitoring` | prod-monitoring is hand-built. No box in code. | Delete prod-monitoring; Grafana Cloud replaces it. | 2026-11-30 | #155, #215 |
| `tag:server` | prod-forge-postgres is hand-built and has two tags. | Delete prod-forge-postgres (step 3.4). | 2026-11-30 | #199, #215 |
| `tag:database` | prod-forge-postgres, as above. | Delete prod-forge-postgres (step 3.4). | 2026-11-30 | #199, #215 |
| `tag:database-client` | prod-arc-haven (hand-built) still holds it. The workstations dropped it at step 3.2. | Remove with prod-forge-postgres (step 3.4). | 2026-11-30 | #194, #215 |
| `tag:operator-admin-target` | workstation-01-x-forge still holds it. The step 3.2 apply could not move the device tags (Deploy #267). No grant uses it. | Turn on `manage_tags` once the apply client holds `tag:tailscale-apply`. | 2026-11-30 | #194, #215 |
| `tag:openclaw-gateway` | prod-arc-haven is hand-built. The Cloud claws project owns it. | Move Haven to a customer file with `tag:customer`. | 2026-12-31 | #117, #194 |
| `tag:keycloak` | The customer Keycloak box code is in pull request #171, not merged. | Merge #171. | 2026-11-30 | #171 |
