# Tag exceptions

Each box has one role tag. `tag:remote-desktop` is the only add-on: a
capability, not a role (Samuel, 26 October 2026, platform#194). The tag plan
is on platform#194 (27 October 2026); each change runs at its step in the
master build order, platform#215.

`tofu/tailscale/test-policy.py` fails a pull request when:

- a cloud-init template under `tofu/` joins a box with more than one tag,
- a device in `tofu/tailscale/devices.yaml` has more than one role tag,
- a tag in `tagOwners` has no box in code (a `tags = [...]` list in a `.tf`
  file, a scalar module join tag, an `--advertise-tags` line, or `devices.yaml`), or
- an exception below has passed its end date.

A tag or a device in the table below is an exception. Each exception has a
reason, an end date and a record. Remove its row in the pull request that
ends it.

## Exceptions

| Item | Why it is an exception | Fix | Ends | Record |
|---|---|---|---|---|
| `tag:database-client` | prod-arc-haven (hand-built) still holds it. It has no grant since prod-forge-postgres was deleted (Deploy record #327). | Remove the tag from prod-arc-haven, then its tag owner. | 2026-11-30 | #194, #215 |
| `tag:openclaw-gateway` | prod-arc-haven is hand-built. The Cloud claws project owns it. | Move Haven to a customer file with `tag:customer`. | 2026-12-31 | #117, #194 |
| `tag:customer` | Customer Gateways no longer join the tailnet (platform#986), so no code joins with it. Hosts built before that change still hold it until their next role run, which logs them out and removes Tailscale. | After every customer host has left (role run over the tunnel), remove the tag, its grants and its SSH rules from `tofu/tailscale/policy.hujson`. | 2026-12-31 | #986, #782 |
| `tag:keycloak` | The customer Keycloak box code is in pull request #171, not merged. | Merge #171. | 2026-11-30 | #171 |
