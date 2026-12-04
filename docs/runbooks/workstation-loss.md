# Operate after workstation loss

Framework, X Forge, and workstation-01 are optional clients, not recovery requirements.
Use the existing route for the admitted identity.
Keep the physical YubiKey step separate from the machine that executes a job.
Related: [#1622](https://github.com/arcforgelabs/platform/issues/1622) and [#1623](https://github.com/arcforgelabs/platform/issues/1623).

```text
Admitted Haven identity ── fixed certificate job ──► prod-forge-gateway
                                                        │
Trusted personal client ── YubiKey approval ──────────────┘

Replacement personal client ── enrolled resident key ──► same operator account
```

The client location grants no authority.
A YubiKey does not approve an unknown host, a new target, or an arbitrary command.
Provider writes still execute only on `prod-forge-gateway`.
Keep the order, journal, exact source, target, review, CI, locks, and secret custody.

## Select the existing route

| Need | Existing route | Boundary |
|---|---|---|
| Diagnose or reconcile | Haven `arc-operator`, through the installed client | Only admitted fixed reads; no shell, PTY, forwarding, or caller path. |
| Run an approved fixed job | Same certificate route | Existing source, target, journal, and runtime gates still apply. |
| Approve a protected job | Selected human-run helper and staff sign-in | Samuel uses his enrolled YubiKey on a trusted client; the job stays on the gateway. |
| Recover a personal SSH client | Stock OpenSSH resident-key download below | Existing `samuel` account and enrolled key; no new server grant. |
| Replace Haven itself | Existing host and OpenBao identity owners | Reviewed enrollment and independent trust proof; no copied machine token. |

The certificate route cannot replace the personal hardware SSH route for first adoption.
The [two-stage rollout](../gateway-access.md#first-rollout-from-a-pre-snapshot-role-owner) still applies.
A missing approved snapshot is an activation gap, not a reason to reconnect a named laptop.
Private approval delivery has its own owner and acceptance checks.
Send approval content only to the owner-installed private audience.
Keep links and codes out of agent input, history, logs, and tool results.
The stock Telegram text route retains content and does not meet this boundary.
The selected `arc-operator-deliver` helper needs Samuel’s independent trusted terminal.
An agent must not execute it through a shell or node connection.
The helper’s offline checks do not prove terminal access or real delivery.
Do not start a second job or key window to repair a lost approval message.

## Recover a personal client without the old machine

Use a trusted, admitted personal computer with supported OpenSSH FIDO support and direct access to gateway TCP 2222.
Use the existing network policy and enrollment process.
Stop if those prerequisites are absent; a key touch cannot replace host admission.
Do not recover personal handles on a shared agent host.

1. Obtain the current reviewed `samuel` public keys from `ansible/inventory/hosts.yml`.
   Include its enrolled backup keys.
   Verify source through authenticated repository access.
   Do not create a new key or run `yubikey-setup.sh key` to replace a lost handle.
2. Obtain the gateway pin from the authenticated [custodian record](https://github.com/arcforgelabs/platform/issues/984#issuecomment-6785940509).
   Confirm that the record still applies to the target.
   A rotation needs a new authenticated custodian or provider-console record.
   Do not trust `ssh-keyscan`, `accept-new`, or the failed machine as the authority.
3. Create a new private directory on the replacement client:

   ```sh
   umask 077
   recovery_dir=$(mktemp -d "$HOME/arc-gateway-recovery.XXXXXX")
   cd "$recovery_dir"
   ssh-keygen -K
   ```

   Connect only the enrolled key for this recovery.
   Enter its PIN and touch locally when OpenSSH requests them.
   Stock `ssh-keygen -K` downloads resident handles into the current directory.
   It does not create a new hardware private key.
   Compare each recovered public fingerprint with the reviewed inventory keys:

   ```sh
   for public_key in ./*.pub; do
       ssh-keygen -E sha256 -lf "$public_key"
   done
   ```

   Select only an exact enrolled match.
   Keep its handle in this private directory.
   Do not print, upload, forward, or commit a handle, PIN, or private key.
4. Write only the custodian record's applicable host-key line to `gateway.known_hosts` in that directory.
   Write `gateway.conf` there with the following settings.
   Replace the two path markers with absolute paths in this directory.
   Use the current approved endpoint if the custodian record names a replacement.

   ```sshconfig
   Host gateway-recovery
       HostName prod-forge-gateway.tail652898.ts.net
       Port 2222
       User samuel
       HostKeyAlgorithms ssh-ed25519
       StrictHostKeyChecking yes
       UserKnownHostsFile /ABSOLUTE/RECOVERY/DIRECTORY/gateway.known_hosts
       GlobalKnownHostsFile /dev/null
       KnownHostsCommand none
       UpdateHostKeys no
       IdentityFile /ABSOLUTE/RECOVERY/DIRECTORY/MATCHING_HANDLE
       IdentitiesOnly yes
       IdentityAgent none
       PreferredAuthentications publickey
       PasswordAuthentication no
       KbdInteractiveAuthentication no
       ForwardAgent no
       ClearAllForwardings yes
       PermitLocalCommand no
       ProxyCommand none
       ProxyJump none
       ControlMaster no
       ControlPath none
       ControlPersist no
   ```

5. Inspect the effective settings before authentication:

   ```sh
   ssh -G -F "$recovery_dir/gateway.conf" gateway-recovery
   ```

   Confirm the account, endpoint, pin file, selected handle, and disabled connection sharing.
   Keep the terminal under Samuel's control.
   Another local process could misuse an active privileged session.
6. Verify identity without a privileged job:

   ```sh
   ssh -T -F "$recovery_dir/gateway.conf" gateway-recovery 'whoami; hostname'
   ```

   Require the enrolled key's actual PIN and touch.
   Confirm `samuel` and the approved gateway identity.
   A successful login does not prove a privileged operation.
7. Select one existing check through the [gateway guide](../gateway-access.md).
   Bind it to the approved target, full reviewed main SHA, and existing journal.
   Follow its hardware sitting requirements even when its name includes `check`.
   Record its exit status and sanitized recap.
   Do not apply as a recovery test.

If resident download fails, use another supported, trusted client with the same enrolled key.
No old workstation is required for this path.
The [Windows observations](access-team-rename.md#windows-observations-and-key-handles) describe known failures, not permission to weaken authentication.
If every enrolled key is lost, stop at the existing credential-recovery owner.
Do not enroll a replacement key through an unproved session.

## Reconcile after a machine or connection fails

Read the existing job and journal before another mutation.
Detached jobs can survive the client connection.
Keep their IDs and original source binding.
A failed read, lost terminal, or missing approval receipt does not prove that a job stopped.
The recovery coordinator retains one live execution owner until reconciliation ends.

## Proof and limits

On 4 December 2026, the installed Haven client completed a real gateway `job-list` read.
The test used a new empty `HOME` and removed `SSH_AUTH_SOCK`.
It created no `.ssh` directory and contacted no workstation node.
It used Haven's existing owner-installed configuration, token sink, and strict gateway pin.
This proves direct diagnostic access without workstation files.
It does not prove a fresh host enrollment, private approval delivery, physical key recovery, or a privileged effect.

The offline [transport tests](../../scripts/gateway/test-workstation-independent.py) use real ephemeral OpenSSH key generation.
They replace only the issuer and remote SSH boundaries.
They test isolated client settings, fixed signing identity, strict host checking, and cleanup after success or refusal.
No offline fixture proves physical approval or live host identity.

Keep [#1622](https://github.com/arcforgelabs/platform/issues/1622) open for its remaining ordinary-agent check.
Keep [#1623](https://github.com/arcforgelabs/platform/issues/1623) open until a clean replacement client passes the physical recovery check.
A previously tested Framework is evidence of one client, not a permanent dependency.
