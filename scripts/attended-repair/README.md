# Attended repair of one company Vultr server

This is a proposed delivery route. It is **held**. Merging this procedure
does not approve its use. The [current deployment rules](../../docs/tracking.md#deploys)
still apply. The disposable runner and the Console publisher cannot authorize this job.

## Admission

The Platform owner must admit one named operator and a specific existing
company installation for this operation. Keep the order, operator role,
independent review, exact main commit, target, effects, expiry, hardware
approval, rollback and receipts in the private Deploy record.
Use only the existing approval owner. If it cannot issue and verify a
target-bound approval outside the deployment gateway, stop. Chat, a
provider sign-in, a digest or a PR alone cannot authorize the cut.

Require exclusive ownership and a verified pause on competing jobs. Check
for outstanding or uncertain work. Stop if that cannot be established.
Use only a previously verified backup decision. Do not access application
data or the separate work volume. No provider writes, account changes,
new grant, reboot, alternate boot, password change or new listener.

1. The SSH owner confirms an independent functioning administrator session
   and a tested way back in. Keep recovery open. The Vultr console needs
   an OS login. The [standard image](../../tofu/modules/team-server/cloud-init.yaml.tftpl)
   locks local passwords. If locked out, stop. The Platform owner must
   review a separate recovery procedure before any outage or host change.
2. Recheck authenticated inventory, unique Console selection, company ownership,
   Vultr ID, generation, tunnel, account and enrolled ED25519 fingerprint.
   Use the resolver from [#3259](https://github.com/arcforgelabs/platform/pull/3259)
   with fresh evidence. Do not substitute a label or a manually composed record.
   Confirm an existing matching named grant and its remaining lifetime on the host.
   Stop on a build-only grant, a group grant or a mismatch.
3. Confirm the existing Cloudflare target, single route, named policy, infrastructure
   CA, traffic restrictions and service baseline. This operation only covers a missing
   host configuration. If provider changes are necessary, stop for their own
   approved plan, single writer and state lock. Do not change infrastructure here.

## Deliver the reviewed bytes

Use a clean, trusted Linux checkout with a fresh origin/main. Verify both source
changes landed and the approved commit matches the checkout. In the repo root run
`python3 -I -B scripts/attended-repair/stage.py prepare "$revision"`.
Review the two public URLs and SHA-256 digests against the private order.
A changed installer needs another code review.

In the admitted admin console, use the existing trusted HTTPS client to save both
files to a fresh root-only temporary directory in /run. Use the two exact URLs.
Send no credentials. Reject redirects and failed downloads. Verify **both**
digests against the independent record before running any code. Never pipe
downloads into a shell. If the console cannot transfer verified files, stop.

In that directory run
`python3 -I -B stage.py receive "$host" "$fingerprint" < install.sh`.
Use the approved generation label and previously enrolled host fingerprint.
The helper checks both against the local system. It writes a read-only copy
under /run and prints only its path. This step does not run the installer.

## Apply and withdraw

Recheck all admission facts, expiry, installed state, source digests and target
immediately before the write. Require the new drop-in and direct directory to
be absent. Record baseline hashes of SSH configuration, grant and legacy CA.
Only the SSH owner may run the reviewed #3259 **retrofit** operation with the
verified path, approved host, existing expiry, staff identity and public CA.
Never use first boot. Keep the independent login open throughout.

Check the SSH parser, effective trust on both paths, unchanged legacy files,
tunnel and service health. Use the #3259 acceptance checks for intended access,
denial, timeout and disconnect. Test a denied identity in the policy tester.
Use a separately approved live denial check for the Unix username. The identity
tester cannot prove username enforcement. Save redacted receipts only.

On a failed or uncertain step stop and reconcile first. Inspect automatic
rollback. If the approved change remains, end its session and withdraw only
the new drop-in after confirming ownership and unchanged contents. Check
`sshd -t` before reloading SSH. Verify the original trust path, baseline hashes,
independent login and health. Remove only this job's added files after verification.
Keep evidence and the record open on any mismatch. Never retry automatically.

## Local proof

Run `python3 -B -m unittest -v test_stage` here on Linux. Test the paired
installer in its isolated test environment. Local checks cannot prove live
admin access, approval, production health or a working recovery console.
