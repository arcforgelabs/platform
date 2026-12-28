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
| `tag:database-client` | prod-arc-haven (hand-built) still holds it. It has no grant since prod-forge-postgres was deleted (Deploy record #327), so it opens nothing. The go-live audit (#231, 26 Nov 2026) moved the end from 30 Nov to the `tag:openclaw-gateway` date: the device tag change is a live step on Haven that has no admitted route yet. | Remove the tag from prod-arc-haven, then its tag owner. | 2026-12-31 | #194, #215, #231 |
| `tag:openclaw-gateway` | prod-arc-haven is hand-built. The Cloud claws project owns it. | Move Haven to a customer file with `tag:customer`. | 2026-12-31 | #117, #194 |
| `tag:customer` | Customer Gateways no longer join the tailnet (platform#986), so no code joins with it. Hosts built before that change still hold it until their next role run, which logs them out and removes Tailscale. | After every customer host has left (role run over the tunnel), remove the tag, its grants and its SSH rules from `tofu/tailscale/policy.hujson`. | 2026-12-31 | #986, #782 |
| `tag:deploy-lane` | Samuel, 26 Nov 2026: RoboForge on the internal team box is the deploy operator until a separate agent owns deploys, so that one box joins the tailnet (an exception to platform#986). The role joins it from `deploy_lane: true` in its customer file, by an Owner's sign-in link, not from tofu. It reaches only `tag:openbao:8200` and `tag:gateway:2222`; nothing reaches it. | Move deploys to their own agent, remove `deploy_lane` from the customer file (the next apply leaves the tailnet), then remove the tag and its grants. | 2027-02-28 | #1585, #1876 |
| `tag:recovery-2059-witness` | One temporary Google witness reads signed Staff proof on TCP 9446 and exchanges one signed order and result with each of five fixed main voters on TCP 9447. | Bind only the dedicated Google witness subject. Verify all five peer IDs and addresses, one Staff destination and one witness device before use. Stop the listeners, revoke the client, remove the device and withdraw both grants and the tag after the attempt. | 2027-01-31 | #2059 |
| `tag:writer-signers` | Five short-lived Sydney Cloud Run helpers for the writer. Only OpenBao on TCP 8200. | Bind each federation client to its exact service account. Remove clients, devices, grant and tag when the pilot ends. Review before any extension. | 2027-01-31 | #2059 |
| `tag:writer-proof` | The release and protected writer jobs check dispatch evidence on writer-restore TCP 9444 only. | Retire the proof client and remove this tag from the protected writer client, devices and policy when the pilot ends. | 2027-01-31 | #2059 |
| `tag:console-delivery-2059` | One protected Console release needs a temporary GitHub device to reach the OpenBao API on TCP 8200. | Retire the client and device, then remove this grant, tag and row after the release or cancellation. Check that access has ended. | 2027-01-31 | #2059 |
| `tag:runner-canary-plan` | The pilot workflow joins as a short-lived GitHub Actions device. It can reach the OpenBao API on TCP 8200. | Remove the pilot federation client, tag and grant when the pilot closes. Record any permanent workload tag in its owning deployment source before extending access. | 2027-01-31 | #2309 |
