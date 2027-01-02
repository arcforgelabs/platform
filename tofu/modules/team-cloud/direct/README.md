# Attended administrator SSH on one Vultr instance

This is an unactivated source change. It grants no production authority.
Use only a company-owned server with an existing named staff grant.
Group enrollment, special replacement hosts, ambiguous inventories and other
support models must stop. Keep the independent repair console open.

## Find the server

Use an admitted read outside the deployment gateway. Never export full state.
Feed a fresh private JSON projection on stdin to `python3 resolve.py` with
`--account <account-id> --agent <exact-label>` or
`--link 'https://platform.arcforge.au/customize?account=c00001&agent=a1'`.
Use the account ID and Customize link from Console. A display name alone is
insufficient. See the synthetic example in [test_resolve.py](test_resolve.py).

The reader must supply the following from authenticated sources.

* Supply `readAt` in Unix seconds and the unexpired Console `picker` from
  the account agents endpoint with the Customize view. Pass only the
  `gateways` output of the current customers workspace.
* Join the independent company asset register (`ownership`) and active Vultr
  instance (`vultr`) with the running tunnel and the provider's complete
  matching target list (`access`) and unique route (`route`). Include stale
  and duplicate matches. An empty list with a null route means setup only.
* Use `recovery` from a working independent OS admin login. Verify the
  hostname, Vultr instance and ED25519 host fingerprint there. Compare with
  the previously enrolled key. A console window alone proves nothing.

This compares records. It cannot authenticate files or approve changes.
Never construct evidence by hand. Stop if no authorized reader, current grant,
verified login, recovery path, named Deploy record or admitted writer exists.
Re-read all sources before each write. Compare the full result with the
approved target and check the exact operator, expiry and change separately.
Keep identities, fingerprints, inputs, plans and addresses private.

## Prepare the connection

1. Verify Cloudflare One Client enrollment, Google sign-in, MFA, device rules,
   the default virtual network and the existing outbound tunnel. Verify the
   public inbound deny rules and the host firewall. Confirm traffic to the
   single IPv4 goes through the client. Confirm the account already blocks
   all other private traffic to this destination, including other ports.
   Stop on overlapping routes, targets, policies or a shared connector.
2. Use the existing **SSH with Access for Infrastructure** public CA from
   Cloudflare. Check its fingerprint independently. Do not use the per-app
   Access CA. Supply only the key type and base64 field. Verify the signed
   key ID is the exact approved staff email and the principal is `arcforge`
   before activation. If Cloudflare emits a different format, stop.
3. For a new approved instance only, set the customers input
   `direct_admin_boot` to its exact generation label (`host`) and public
   key (`ca`). The module uses the recorded support email and expiry.
   Check that the normal firewall, host keys and tunnel are healthy. No
   deployment gateway connection is needed. Do not create a trial instance.
4. For an existing server, keep user data and the original connection intact.
   Verify the single global IPv4 and named grant. From an admitted independent
   admin session run the reviewed installer as root with
   `bash install.sh retrofit "$host" "$expiry" "$localpart" "$ca"`.
   The expiry is the 14-digit UTC value in the inventory. Check the backup
   in `/etc/ssh/arcforge-direct/before.tar` and the effective sshd settings.
   Never use boot mode to restore a grant.
5. Use this directory as a module in a reviewed, encrypted single-host
   deployment. Supply the resolver's `target`, Cloudflare account ID,
   verified Google IdP ID and existing staff email as `operator`.
   Compare the email with the grant. Import existing resources under their
   owner or stop. Review the plan for only missing resources. No replacements.
   Confirm the provider supports target creation before routing. If it
   requires an existing route, stop and review the ordering with the owner.
   Confirm the exact live application, target, /32 and connector after apply.

## Acceptance and rollback

Show the operator the exact host, action and rollback in private before approval.
Check a denied identity in the [policy tester](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/policy-management/).
It checks email addresses. Require a separately approved negative
test with the allowed identity and a disallowed test username. Confirm Access
denied the request and no origin session opened. A failed connection alone
does not prove policy denial. Stop if the test is unavailable or inconclusive.
Start an attended session on port 2222 as arcforge. Check the trusted proxy host key
separately from the origin fingerprint. Never accept an unverified key.
Confirm identity in Access and the origin logs, the hostname and sudo rights.
Create a unique root-owned temporary directory under /run, remove only that
empty directory and verify absence. Compare service health and application
data checks with the baseline. Exit and confirm the session ended on the host.
Start another session with enough grant time left and observe disconnect at
15 minutes on both ends. Test withdrawal and refusal to reconnect separately.
A new-login denial does not prove the existing shell ended.

On failure, withdraw only the added route, end the trial session, then remove
only the added target and application through the same owner. From independent
recovery remove the new 19-arcforge-direct.conf drop-in. Run `sshd -t`,
reload ssh.service, compare with the backup and verify the original login.
Remove only the new direct directory after verification. Preserve the prior
grant, CA, tunnel and firewall. Check service health again. Record redacted
results and any missing proof.

## Local checks

Use OpenTofu 1.13.1. Run `tofu init -backend=false`, `tofu validate` and
`tofu test` here and in the parent directory. Run
`python3 -B -m unittest test_resolve` and `bash test-install.sh` here.
The latter uses bubblewrap, disposable SSH keys and the real OpenSSH parser.
It simulates systemd and interface output. It does not open a listener.
