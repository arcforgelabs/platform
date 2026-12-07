# Finish the replacement gateway

Use this guide only for prod-forge-gateway-next. Keep the original gateway
as the only live admin writer. Record source, times and public receipts in
the named Deploy. Do not build before independent source review, required CI,
Windows kit checks, console access proof and existing Tailnet key issuer proof.

## 1. Check installed source and prepare the existing App key path

Use the authenticated console for the new numeric Linode ID to pin the host
key. On Samuel's private native Windows terminal, use a fresh connection.
Verify PIN and touch. Qualify Ubuntu 26.04 SSH, classic sudo and command audit.
The replacement sudo rules admit only setup and the role. They do not admit
the ordinary gateway provider commands.

```powershell
$SHA = 'FULL_REVIEWED_MAIN_SHA'
$Pin = 'C:\PRIVATE_LOCAL_APPROVAL_DIRECTORY\known_hosts'
$Handle = 'C:\Users\samue\.ssh\arc-keychain-yk'
$Ssh = 'C:\Windows\System32\OpenSSH\ssh.exe'
$Target = 'samuel@prod-forge-gateway-next'
$Opts = @('-T','-p','2222','-i',$Handle,'-o','IdentitiesOnly=yes','-o','ForwardAgent=no','-o','ControlMaster=no','-o','HostKeyAlgorithms=ssh-ed25519','-o','StrictHostKeyChecking=yes','-o',"UserKnownHostsFile=$Pin",'-o','GlobalKnownHostsFile=none','-o','ClearAllForwardings=yes')
& $Ssh @Opts $Target "sudo -n /usr/local/sbin/platform-role-self status $SHA"
```

Expect the exact source and verified activation. Expect no full-role success.
**Live hold.** Do not create or send a PEM from this candidate. The App path
is implemented, but it stops before accepting private bytes. The OpenBao
owner must admit a distinct requester for the staff-approved
`kv-admin/data/platform/stack-write` read. The current owner calls
`gateway_login()` for certificate role `prod-forge-gateway`; neither the
plain staff token nor the current mint device role can request that read.
Do not copy the old cert or key, change its role, or skip the sentinel.
Require independent source review, exact-head CI, installed source, and
native hardware qualification before any live placement.

### Temporary machine requester — purpose approved; live route unproved

Samuel approved a temporary approval-only machine identity on 6 December 2026.
It can request only the guarded `kv-admin/data/platform/stack-write` marker.
Samuel remains the sole human approver through the existing staff YubiKey flow.
This replaces the earlier human-requester proposal. Do not create that human login.

Samuel also approved a bounded OpenBao host recovery route independent of the
old gateway and sign-in service. Its scope is enrollment, CSR signing, reconciliation
and withdrawal of this requester, plus his independent approval of its one guarded
read. This replaces the missing-access-purpose hold, not native approval gates.
Keep the YubiKey, source review, required CI and exact-source physical approval.
No general shell, copied keys, provider access, R2 writes, spend or service transfer
is covered. Old gateway holds and existing machine roles stay unchanged.

The OpenBao security owner must establish the independent route in a separate Deploy.
No admitted bootstrap or issuer installation path exists yet. The current
[source preparation and native findings](../../../scripts/openbao/recovery2059/README.md)
do not install enrollment or approval. Direct certificate sign-in alone does not
satisfy the required token lifecycle. Do not treat source preparation as live access.

The intended requester has one data permission: read the exact stack-write marker.
The existing `staff-approve` control group must guard that read with one approval.
Keep its five-minute request limit. The proposed source contract uses individually
revocable service tokens with no renewal capability and a 300-second issue-time
hard cap. Native OpenBao 2.7.1 still reports renewable=true. This changes proposed
source wording, not installed policy or a runtime gate. Independent exact-code
review must examine the tradeoff before publication; see the linked source contract.
It does not solve repeated login, total enrollment lifetime or one-read enforcement.
The current placement owner still refuses private intake before this route exists.
A staff token, mint device role or copied gateway certificate cannot replace it.
Do not add approval rights, neighboring data or metadata access, list, write,
token mint, other machine-certificate roles or provider keys.

Keep the new machine private key on the replacement. Export only its public
certificate request. Keep signing material and temporary root custody on the
OpenBao host. Bind the request to the approved host, source, Deploy, CSR digest,
nonce, expiry and intended role. Use the existing issuer owner; do not add a
parallel controller. Save a durable pending record before any signing effect.
A lost signing response requires independent reconciliation of the same request
before reissue.

Before enrollment, name the independent client, trusted host pin, fixed issuer
action, staff approver and withdrawal owner. Prove source access, provider console,
tailnet, private transport and approval without the old gateway or our sign-in service.
If staff approval still needs the unavailable sign-in service, record the gap.
Do not replace the factor or broaden a host role to pass that check.
An offline fixture does not prove independent issuer access.

[OpenBao 2.7.1 compares entity IDs](https://github.com/openbao/openbao/blob/v2.7.1/internal/vault/control_group.go#L264-L290)
when it checks self-approval. Keep requester and approver identities distinct.
Do not enable self-authorization. Another alias for Samuel is not an independent
approver. Verify effective policies and inherited groups. Prove the machine
requester cannot approve and Samuel's existing staff identity supplies the approval.

Before private intake, prove the exact read returns only a wrapped request
until approval. Bind it to the live signed placement challenge. Prove one-read
enforcement before activation: the native fixture shows an approved control-group
wrapper can repeat its deferred read until explicit revocation. A client-side
unwrap/revoke sequence alone cannot exclude a second parallel read. Unwrap once,
verify the nonsecret marker, revoke wrapping and requester tokens, and prove
reuse fails. Test wrong identity, role and target, neighboring access, self-approval,
denial, expiry and lost replies. Keep request handles, URLs and tokens private.
Record only safe outcomes.

Record certificate identity, serial and expiry. Prove withdrawal, token revocation,
no pending temporary authority and unchanged old roles. An unknown outcome holds
placement and closure. Do not clear markers or replay the request.

No issuer route, enrollment, policy or certificate is installed by this guide.
Live placement and root closure remain blocked. Follow the independent inventory
and proof gates in [Recovery custody](recovery.md).

### App owner and placement contract

Use a fresh key on the existing **arcforge-platform-runner** App and its
existing organization installation. The GitHub owner must verify both
numeric IDs against authenticated App and installation metadata and record
them in the Deploy. Do not take IDs from a secret file or guess them.
Do not register an App, change grants, or revoke the old host's key.
The fresh private key has the **full existing App authority**, including
write grants where the App has them. Only the source token is read-only.
A successful source probe does not prove the key is new; the GitHub owner
records the new key's creation and custody separately.

After the hold is lifted, use a fresh native Windows SSH session to request
`sudo -n /usr/local/sbin/platform-replacement-setup challenge SHA APP_ID INSTALLATION_ID`.
Save the exact public response bytes without a BOM or line-ending conversion.
Compare the action, host, Deploy, exact source SHA, both IDs and both slots
against the Deploy. Sign those exact bytes with the existing native Windows
`ssh-keygen -Y sign`, enrolled handle, and namespace
`arcforge-replacement-app2059`. Require both PIN and touch. The approval
expires after five minutes.

The `place SHA` protocol uses a fresh native SSH connection and private
binary stdin. Send one ASCII JSON line with `body` and `signature` as
base64 of the exact public files. Wait for the program's private stderr
line `Placement claimed. Ready for private PEM bytes.` before sending the
PEM. Then close stdin. Do not use a shell pipeline that sends the PEM
before readiness. Qualify this handshake with a synthetic payload first.
Keep the real PEM out of argv, transcripts, logs, chat and temporary
plaintext files. Use only approved private custody and a direct stream.
Never send a key if the command refuses or readiness is uncertain.

The owner verifies native Samuel SSH, PIN-and-touch SSHSIG, and the exact
signed identity, then requires the stack-write sentinel. It records the
one-use claim before intake or mint. It never overwrites either root-only
slot. The GitHub probe checks the existing App, the installation and exact
repository, main ancestry and the required CI gate. It revokes its short-lived
token before it writes a placement receipt bound to the key and approval.
Only GitHub HTTP 204 confirms revocation. Another 2xx reply or a lost reply
stops placement and also blocks closure when it occurs during the role fetch.
Do not send another DELETE automatically.
If any step after the claim fails or goes quiet, preserve evidence and
reconcile under the same Deploy. Do not replay, clear markers, or edit sudo.

### Qualify the private transport before any PEM

Samuel and the security owner must qualify the exact native SSH client,
terminal and host path before any live approval or PEM intake. Use a
synthetic fixture on an approved isolated target with the same transport
and recording settings. Do not run a real device login or use a key in this
test. The local source test checks separate stdout and stderr pipes; it does
not qualify the native path.

1. Send a fictional approval URL to stderr and a distinct public mark to stdout.
2. Check the URL appears only in the attended private stderr view.
3. Run a fake placement handshake on that path. Confirm stdin sends no fake
   key marker before readiness, including on refusal or disconnect.
4. After readiness, send the fake marker. Check it does not echo or persist.
5. Check both markers against the intended sinks. Inspect client transcripts,
   screen capture, shell history, SSH wrappers, sudo I/O, auditing and log
   forwarding. The private marks must not appear in any recorded sink.
6. Record only pass or fail and the tested settings. Stop if any relevant sink
   cannot be checked.

Keep stderr separate. Do not merge it with stdout, pipe it to a recorder,
or use a shared terminal, agent runner, chat, or model. Keep live URLs in
the private terminal and the approver's trusted browser only. Sudo's
no-I/O-log settings do not prove end-to-end privacy.

### Close temporary root access

Once genuine placement succeeds, run
`sudo -n /usr/local/sbin/platform-replacement-setup approve SHA` in one
fresh native window. After the exact one-use role window opens, run
`sudo -n /usr/local/sbin/platform-role-self SHA` in a second fresh window.
Only the exact full-role run counts. The owner fetches main/CI source with a
new platform-only read token, revokes it, and checks the downloaded tree
against the immutable installed source before claiming. The normal full
role then validates SSH policy and removes the temporary bootstrap key.

### Verify root closure from Windows

Before closure, verify the initial install includes the transition owner
and new sudo routes. Qualify the Ubuntu package in an isolated fixture.
It must record the rejected root key fingerprint in the managed SSH journal.
The source tests use synthetic entries; they do not qualify the live package.

Check `platform-role-self status SHA` for success and verified activation.
Close all existing root sessions. Use the same Windows machine and Tailnet
path for both tests below. Use fresh pinned connections. Keep the temporary
root key until the proof passes.

1. Connect as root with only the temporary Ed25519 key. In the SSH options
   above, replace the hardware identity with that key. Set `IdentityAgent=none`,
   `CertificateFile=none`, `BatchMode=yes` and `PreferredAuthentications=publickey`.
   Use `-F NUL` to skip client configuration and `-v` for the local diagnostic. Pass `root@prod-forge-gateway-next`
   and the remote command `true`. Require exit 255, the expected host pin in
   the SSH diagnostic, and `Permission denied (publickey)`. A timeout,
   connection failure, or host-key error does not count.
2. Reconnect as Samuel with the enrolled key. Require PIN and touch.
   Run `sudo -n /usr/local/sbin/platform-replacement-setup closure-proof SHA`.
   Save the exact response bytes without a BOM or line-ending conversion.
   Compare the host key to the console pin. Compare the bootstrap fingerprint
   to the temporary key. Verify the host, Deploy, closure SHA and action.
3. Sign those bytes with native Windows `ssh-keygen -Y sign`. Use the enrolled
   handle and namespace `arcforge-replacement-closure2059`. Require PIN and
   touch. On a fresh Samuel connection, run
   `sudo -n /usr/local/sbin/platform-replacement-setup verify-closure SHA`.
   Send one ASCII JSON line with `body` and `signature` as base64 of the exact
   bytes. Close stdin. This command takes no key or confirmation flag.

The owner checks verified activation, absent root key file, and effective
`PermitRootLogin no`. It requires a kernel-observed Samuel hardware SSH
session started after activation. The host journal must show the exact
bootstrap key rejection from the same peer. The event must be from this
boot, after closure, and no more than five minutes old. The owner rechecks
it before saving the signed acceptance. A newer matching probe changes
the evidence; fetch and sign the new proof. If the host rebooted before
verification or denial cannot be proved, stop for reconciliation. Do not
rerun closure or clear its markers. Keep the proof and retire the client key.

### Run normal replacement-host maintenance

The permanent closure receipt permits the existing exact-source role route.
It does not reopen `challenge` or `place`, grant provider access, or enable
jobs or certificate accounts.

1. Choose the exact newer reviewed main SHA. Verify required CI.
2. Open a fresh native Windows SSH session as Samuel. Run
   `sudo -n /usr/local/sbin/platform-replacement-setup approve NEXT_SHA`.
   Keep its private stderr path and complete the hardware approval.
3. From a separate fresh native Samuel session, run
   `sudo -n /usr/local/sbin/platform-role-self NEXT_SHA` within five minutes.
   The installed owner rechecks the current verified snapshot and source
   floor. It verifies that the requested SHA is newer on main and passed CI.
   It fetches with the scoped App token and requires HTTP 204 on revoke
   before claiming the window. Only initial closure requires tree equality.
4. Read `platform-role-self status NEXT_SHA` after the run stops. Require the
   exact floor, full-role success, and verified activation. Also require
   `replacement_update.state` of `complete` with `source` equal to
   `NEXT_SHA`. Activation alone does not prove completion.
   `pending-reconcile` blocks every new update, even if activation passed.
   If the outcome is unknown, preserve the records and stop. Reconcile
   under the same Deploy. Do not delete records, reset the floor, or replay.
   Each update needs its own SHA and window.

This source does not prove any live closure or update.

## 2. Make only the new state durable

**Hold on bucket creation.** The bootstrap stack declares the dedicated
bucket. That declaration is not an admitted command or approval. The named
bootstrap jobs do not admit this bucket, the old gateway is on hold, and the
replacement sudo route grants no provider operation. The WIN11-BARE exception
covers only the two Linode creates. Do not use it for R2.

The bootstrap owner must show an existing admitted route and activation
receipt. If none exists, obtain separate authority for a one-bucket recovery
owner. Require its full refreshed plan to show only
`cloudflare_r2_bucket.state["prod-forge-gateway-next"]` as a create. Do not
target-filter, grant account keys to WIN11-BARE, use the old gateway under
the hold, or treat manual console creation as covered.

`bucket-plan-check.py` is a source-only plan contract. It does not
create a bucket or prove the caller generated a full refreshed plan.

Use a new, expiring Object Read/Write key for only that bucket. It needs
access to the state and native lock object. Give it to Samuel through
approved private custody, not chat. Do not export an account-wide token.
Use a fresh read-only Linode token for the plan. Revoke the Linode create
token after the post-build read. Keep the replacement passphrase in the
approved recovery kit, separate from both ciphertext copies.

From the original private WIN11-BARE WSL task, enter only the masked
state passphrase for preparation. No provider token or bucket key is needed
to read the encrypted local state.

```bash
python3 -I "$TASK/source/scripts/gateway/replacement-build-owner.py" state-prepare --task "$TASK"
```

Compare both IDs to the authenticated Linode view and the Deploy. The
signed account label is operator-attested, not verified by the plan. Copy only
state-approval.json to the private native Windows location. Sign with the
same enrolled handle:

```powershell
& 'C:\Windows\System32\OpenSSH\ssh-keygen.exe' -Y sign -f $Handle -n arcforge-replacement-state2059 'C:\PRIVATE_LOCAL_APPROVAL_DIRECTORY\state-approval.json'
if ($LASTEXITCODE -ne 0) { throw 'Signing failed. Stop.' }
```

Return only state-approval.json.sig with mode 0600. Run within five minutes.
Seed and read-back check the local copy before prompting for the Linode reader
and R2 key. Do not export those credentials into the shell.

```bash
python3 -I "$TASK/source/scripts/gateway/replacement-build-owner.py" state-seed --task "$TASK"
```

The owner writes only the ciphertext. A conditional create prevents an
overwrite even if another state object appeared. The new backend uses the
native .tflock. The owner reads back the bytes and runs an unchanged plan
with the same two IDs. It requires exit 0 and an OpenTofu 1.13.1 format 1.2 saved-plan projection.
A failed or unresolved check, move, or output change blocks the receipt.
It never runs a Linode apply. Keep the local copy.
Record the ciphertext hash and the two IDs in the Deploy.

If the result is unknown use **state-readback** with the same task. It can
read state and take the plan lock; it cannot seed or overwrite state. Stop if
the object is missing or different. Preserve the consumed receipt and audit
evidence. A missing object needs separate recovery authority, not a retry. Never reset consumption or force unlock.
For an expired, unconsumed approval, retain the old pair under other names
before preparing a new pair. Revoke the bucket key after read-back and its
last approved consumer. Revoke the Linode reader after its last plan.

Read-back takes a plan lock. It does not prove a competing writer was
refused or that a future operator uses this backend. Before a separate
writer handoff, name the final state owner and verify a plan from its
actual R2 route. Freeze the replacement local writer and verify the frozen
ciphertext against the read-back hash. Independently recover the passphrase
from the kit and prove it decrypts the retained copy. Only then retire the local inputs, after their last use.

| Task data | Last use and retention |
|---|---|
| `inputs.json` | Last local post-build plan. Retire after the verified recovery copy and credential revocation. |
| `owner-plan.private.json` | Last build verification or approved failure review. Keep must-retain evidence in approved private storage, then retire the working copy. |
| `owner-generate-*.private.log`, `owner-apply.private.log`, `post-plan.log` | Build or post-plan evidence review. Retain required evidence privately before retiring working copies. |
| `bootstrap` | Fresh Samuel login and confirmed temporary root key refusal. Close earlier root sessions before retiring the key. |
| Encrypted local state, its encrypted backup and saved plans | Retain for recovery. Keep the passphrase separate. Do not overwrite the original gateway state. |
| Reviewed source, public approval pairs and owner ledger | Retain for recovery and audit. Never remove a consumed marker. |
| Runtime and scratch directories, diagnostics, or other copies | Inspect separately. Retain required evidence before retiring plaintext. Do not copy the entire task into the recovery kit. |

Run this report after verified read-back. Run it again after approved cleanup:

```bash
python3 -I "$TASK/source/scripts/gateway/replacement-build-owner.py" state-cleanup-report --task "$TASK"
```

The report checks the local ciphertext hash and matching state receipts.
It records an observation in the ledger only if all listed paths are absent.
It never opens plaintext or deletes files. It does not prove secure erasure,
absence of other copies, recovery kit access, or credential revocation.
Record those checks and the writer handoff separately in the Deploy.
Leave the original gateway, its state and credentials alone.

See the [R2 conditional write contract](https://developers.cloudflare.com/r2/api/s3/api/#object-level-operations).
Source tests do not prove the account's token scope or native R2 lock behavior.

## 3. Keep OpenBao and live jobs off

**Deferred switch.** The new host has no OpenBao machine certificate. Do not
use the old total-loss enrollment script. It would overwrite the old gateway
certificate role. This setup does not grant that right.

Before live transfer, the security owner must review a separate identity and
its minimum paths, or approve a switch with rollback. For a switch, retain
the old public trust definition and keep its private key on the old host.
Stop the old writer for the named function. Verify the new route before
turning on its writer. If proof fails, stop the new writer, restore the old
trust and verify the old route before restarting the old writer. Do not run
both writers or share the old credential.

Follow [Recovery inventory and drill](recovery.md) for each admin function.
No live transfer belongs to this setup Deploy.
