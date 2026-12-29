# Arc Forge Host for Windows

The unsigned Windows preview stages orders only. There is no signed consumer installer or live Host binding. Keep existing Gateways on their current provider.

## Create an agent

An owner signs in and selects Local in Create an agent. Cloud and Host share the name card, starting point and progress indicator. The approved computer list comes from a private service. For an enrolled machine the owner picks a size and reviews the price and the effect on their computer. No pairing command is needed for a second Gateway. An unavailable computer must never cause a Cloud purchase.

The first build supports the default OpenClaw agent in a new Hyper-V generation 2 Linux VM. Docker workloads belong inside a guest. A container on the Windows host is not an isolation option. Template imports and shared desktops are separate features.

| Size | vCPUs | Fixed RAM | System | Work disk |
| --- | ---: | ---: | ---: | ---: |
| Team | 2 | 8 GiB | 120 GB | 40 GB |
| Team Plus | 4 | 16 GiB | 240 GB | 40 GB |
| Team Max | 4 | 32 GiB | 240 GB | 40 GB |

Minimum available resources per guest are in the table. Allow additional space for Windows, the image, VM files, updates and backups. For two Team guests we recommend at least 32 GiB installed RAM, 8 logical processors and 400 GB free before setup. Check actual capacity at order and allocation time. Hyper-V schedules vCPUs on shared cores. Stopped auto-start guests count against available memory.

## Source and packaging

Run `Test-Contract.ps1` with PowerShell 7.4 or later to compare [sizes](../../ui/gateway-plans.json) against the Vultr catalogue. Run `tofu test` in [the module](../../tofu/modules/arc-forge-host) using the full repository. The module renders the Team cloud-init template and a typed machine record. It creates no cloud resources. Keep state and seed media private.

The internal packaging step `Install-HostDriver.ps1` copies the module and size file once per content version under Program Files. Use an isolated staging destination for package tests. It changes no Windows features, services, firewall rules or guests. File comparison detects copy errors. Release signing and publisher verification still belong to the installer. A trusted service must select a verified version by full path. Retain the previous version for rollback.

## Preview package and order delivery

On x64 Windows, run `Test-HostPackage.ps1 -BuildDirectory <new-folder>` from PowerShell 7.4 or later with the .NET 10 SDK and Windows SDK 10.0.26100.0 available. This builds a preview MSIX, checks its extracted payload against the manifest and runs the intake on synthetic files. No setup runs. `New-HostPackage.ps1 -OutputDirectory <new-folder>` builds just the package. The preview uses a placeholder publisher and has no signature. File hashes check the copy only. Do not install or trust this package.

`Get-HostSetup.ps1 -Storage <folder>` reads current capacity and shows which sizes fit after keeping 4 GiB RAM and 20 GB of disk available by default. Change the preview using `-KeepMemoryGiB` and `-KeepDiskGB`. This does not save owner consent or reserve resources. Disk checks assume the selected drive holds the guest files. The release must check the final storage path and capacity again before allocation.

The preview manifest describes one automatic LocalService process and requires the .NET 10 x64 runtime. The process checks for orders every ten seconds. It does not listen on a port, issue credentials, execute order content or start guests. It needs a protected exchange directory under ProgramData named `Arc Forge Host`. Provisioning permissions and signing are separate release steps.

1. [connectHost](../../ui/worker/gateways/host-delivery.ts) composes the existing Console orders, Billing and provisioning jobs with one serializable store. Bind only `orders` to Console. Supply `current` from the authoritative server records in the same transaction. Check membership, grant revision, enrollment, entitlement and the exact reservation each time. A test callback cannot be used in production.
2. An authenticated relay must call `device.poll` with its verified account, computer and generation. The same six-field OpenTofu order stays available until the relay acknowledges it. Publish it atomically as `inbox/<operation_id>.json`. Never trust a device ID from a request body. The relay and its sign-in flow are not shipped here.
3. The service reads the protected enrollment and publishes a matching receipt in `staged`. Replays preserve that file. The relay must compare it against the outstanding order before calling `device.staged`. A file is never authority to run a build. Retire the matching inbox file after confirmation and retain the receipt for recovery.
4. The trusted allocator must call `allocator.authorize` again for the exact order before applying. On a lost reply inspect the original operation and its receipt. Only the allocator may call `allocator.complete` with a verified result. Staging alone leaves the job in provisioning.

## Release requirements

1. Ship a signed installer with an outbound device client. Explain Hyper-V, any reboot, disk location, startup, permissions and uninstall before making changes. Enroll once via Console. Bind the computer, owner, account and enrollment generation. Revocation must stop new work and revoke access independently for each Gateway.
2. Provide the private HostOrders binding with a durable serializable store, scoped directory, entitlement checks and verified Billing. The [adapter](../../ui/worker/gateways/host-orders.ts) and provisioning jobs currently run against test services. Reconcile pending acceptance by order ID. Reserve a fresh box ID per job. Supply hostBuildOrder as the module order. Run approved operations only on their enrolled device.
3. The service must protect the fixed local root, enrollment, image, per-operation approval and seed from other users and guests. Provision a unique internal switch per VM with enforced outbound routing and blocked access to Windows, private networks, metadata and peers. A switch alone does not enforce this. Verify policy before approving and through boot. Only the trusted service can issue or withdraw approval. Never expose the driver as a command endpoint.
4. The driver checks the image, seed, order and capacity, claims a receipt, creates fixed disks, checks the allocation and boots. A receipt or partial VM requires inspection by operation and VM identity. Never retry by deleting disks. Remove seed media securely after verified first boot. Configure the blank work disk using the existing Gateway role. Publish to Agents only after SSO, management, storage and chat pass.
5. Before release, prove two live VMs cannot reach each other or host files. Check offline, reconnect, revoked access, power cycle and independent updates. Back up each guest to separate protected storage and restore to an isolated replacement before retiring the source. Check rollback of the driver and guest separately.

Arc/Haven b2ka0z has an existing identity and a larger work disk. This new-machine path must never be used to recreate it. Keep Vultr and its rollback route until migration is separately approved and verified.

### Device session preview (#1580)

The private Worker factory in `ui/worker/gateways/host-session.ts` uses the existing
account database, Console owner and billing flow. Only the orders interface goes
to Console. The separate relay verifies an Access service assertion on every POST.
The trusted directory must bind one active Host identity to one account and owner,
advance the generation on revocation, transfer or key replacement, and read grants
and entitlement in the same transaction. A browser session cannot mint a machine
credential. Confirm the five-minute code shown by Host in Create Agent to Local.

The Windows broker adapter in `service/HostRelay.cs` requires a pre-enrolled
computer and an authenticated HTTPS client with redirects disabled, the approved
Host origin and a bounded cancellation deadline. Run one exchange at a time.
Display a pending code only to the local user. Retry transient failures with
backoff. A poll never consumes an order. After a restart, an exact matching
flushed receipt can be acknowledged again. Staging grants no right to execute.

Run the `relay-tests/RelayTests.csproj` executable with the existing .NET 10 SDK
for offline protocol tests. No service startup hook, credential bootstrap,
production directory, relay route or Console binding is enabled by this preview.
A signed installer, protected broker, device approval and live verification are
still required before customer use.

## Console integration draft

The normal Create screen uses the signed-in account and the existing Host
catalog. The private service can supply two optional capabilities to
`persistentHost`. Both stay off unless the release provides them.

- `installer(user)` returns a download function for the approved Windows x64 MSIX, or null when unavailable. The owner downloads
  it from `GET /api/accounts/{account}/host-orders/installer`. No browser or
  computer can supply a download URL. Only advertise it when the matching
  release, device sign-in broker and order delivery are available. The unsigned
  development package is for extraction tests only. After download the page
  checks for a pending sign-in and keeps the owner's draft name.
- `registration.assignment(job)` reads the allocator's durable assignment for
  that exact account, order, owner, computer generation and reserved box. It
  returns null while creation is pending. Each allocation needs its own
  approved private route, enrollment UUID and pinned connector public key.
  Supply `routes()` from Console’s active `localRoutes(env)`. The card waits
  for its assigned route to be published.
  Return the original signed pairing response for the order name and UUID.
  The first write expires in at most five minutes. Keep the assignment stable
  across retries. If publication takes longer, `renew` must recheck the
  allocation and obtain fresh proof for the same UUID and key. The next
  advance reads that proof. Never renew a revoked enrollment.

The verification step adds a disconnected entry to the existing Agents list.
The release worker must keep advancing the order after the browser leaves
Create. The owner enables access from the card. Both the private route and the
Gateway must report fresh readiness before Open can launch OpenClaw chat.
No second owner sign-in, model credential or chat endpoint is added here.

### Platform 7 controls

Use the account's existing `local-gateways` query. Use the enrollment UUID as
the card ID and retain the box ID for provisioning. The profile URL is
`/agents?account={account}&local={id}`.

| Control | Contract |
| --- | --- |
| Open | Follow GET `local-gateways/{id}/open` only while canOpen and readyUntil are valid. The server rechecks ownership and freshness. |
| Connect or Reconnect | For an eligible owner, PUT `local-gateways/{id}/remote` with enabled true and the latest revision. Wait for fresh reports. |
| Disconnect | Use the same PUT with enabled false. Keep the local data. |
| Offline | Show lastSeen and connection details. An unavailable route is different from a deliberate pause. |
| Unpair | Confirm, then DELETE `local-gateways/{id}`. Never revive a revoked enrollment on a retry. |
| Updates, backups and restart | Keep disabled until each has an authorized Host operation. |

The worker tests use test identities, database records, signed proofs and
stand-in origins. They do not install Windows services, allocate private
routes or prove live customer chat.
