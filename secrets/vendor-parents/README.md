# Vendor parent keys

A parent key is a vendor key that mints per-stack keys (platform#244). Only
a vendor console can make a parent, so it is one of the few items that stay
readable, and only behind a YubiKey tap (design amendment on #193).

`.sops.yaml` encrypts every file here to the three YubiKey recipients only.
The gateway has no recipient: it gets the plain value on SSH stdin for one
mint run, in memory, and keeps no copy. At #215 step 4.3 the parents move
into OpenBao, behind a control group.

| File | Key | Made by | Used by |
|---|---|---|---|
| `linode.sops.yaml` (made 27 Oct 2026, expires about 27 Apr 2027) | `linode_parent_token` | Samuel in the Linode console: Account read/write, Linodes read/write, Firewalls read/write, Events read only, 6 months. Stored with `scripts/linode/with-parent store` | `scripts/linode/with-parent run …` to `linode-mint-token` on the gateway |

Child keys are never stored here. Each one goes straight into its env file on
the gateway. To change a child, revoke it and mint it again.
