# Cloudflare token helper activation

Related: platform#420, #482.

Restricted mints fail closed unless each requested single-host address appears in
/etc/arcforge/platform/cloudflare-egress. This fixed-path policy is plain text:
one IPv4/IPv6 host (or /32 or /128) per line; blank lines and comments are allowed.
The file and all ancestor directories must be root-owned, not symlinks, and not
group/other writable. No CLI flag or environment variable selects another policy.
The explicit bucket-item-only --any-ip exception does not read this policy.

**No policy or addresses are installed by this PR.** Existing deny-list addresses
are not an approved provider-egress inventory. Before installation Samuel must
approve current gateway egress values, code-owned provisioning and a Deploy
record. Missing policy prevents restricted mints rather than selecting an address
or falling back to caller trust. No new live address was chosen here.

Mint adds a non-secret comment receipt to the existing env file: provider token id,
credential field names and SHA-256 fingerprints. platform-tofu already ignores
comment lines. Revoke with --env-file checks the receipt and exact current field
values before any provider DELETE. It atomically removes only matching credential
lines and their receipt; unrelated keys, comments and custom --set values remain
intact. An otherwise empty file is removed.

Legacy files without a receipt, changed credential values, missing files and
mismatched token ids fail closed before provider deletion. Do not invent receipts
from guesses. Provider-only revoke (without --env-file) remains available; its use
and subsequent local reconciliation need the normal specific live go. A source
test is not approval to revoke or remint a credential.

Source proof: python3 -I scripts/cloudflare/test-mint-token, synthetic values and
fake provider transport. Provider enforcement, policy installation, live mint/revoke
and consumer activation remain unproven and held.
