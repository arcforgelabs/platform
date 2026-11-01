# Gateway audit and recovery gate

Related: #447, #450. This is source preparation only.
No password is saved or changed. No recovery path is selected or tested.

```mermaid
flowchart TD
  A[Source review] --> B[Separate installation approval]
  B --> C[Review full-role changes]
  C --> D[Install and verify]
  D --> E[Approve and run bounded audit]
  E --> F[Separate attended recovery test]
```

**Current stage: source review. No installation, reset or restart.**

<details>
<summary>Existing evidence and its limits</summary>


The [1 November checkpoint](https://github.com/arcforgelabs/platform/issues/447#issuecomment-6557294044)
proved normal operator SSH. The operator password is locked.
Named sudo helpers did not permit the root reads.
Root password status, effective SSH settings and host firewall rules remain unproved.
LISH opening proves console reachability, not console login or recovery.
Provider firewall screenshots do not establish host nftables rules or network exposure.

The stack omits `root_pass`.
Do not infer live root status from that omission.
The [pinned provider source](https://github.com/arcforgelabs/platform/issues/450#issuecomment-6557393420) does not support the recoverable-password assumption.
It hashes explicitly configured input for the password state field.
The API behaviour when no password is supplied remains unchecked. Do not dump state.
A sealed-kit rebuild is design intent, not proof of custody, completeness or recovery.

</details>

## 1. Review source, then approve installation

1. Review and merge the source PR. Merge does not install the role.
   Preserve the blocked recovery Workboard card and its dependencies.
2. Obtain Samuel's explicit installation go.
   Record the host, merged commit, exact command, window and rollback in a Deploy record.
   Review the full-role effects and current drift first.
3. The existing installation entry on prod-forge-gateway is:

   `sudo /usr/local/sbin/platform-role-self <reviewed-40-character-main-commit>`

   **Do not run this under source-preparation approval.**
   It runs the full role, not just the helper.
   It can change operator accounts, keys, SSH policy, deploy keys, runner and tools.
   Stop if those effects exceed approval. Do not hand-install files or bypass the wrapper.
4. The role installs `/usr/local/sbin/platform-gateway-audit` as root:root 0700.
   It adds one no-argument command to the existing operator sudo template.
   Ansible validates the root:root 0440 sudo file with visudo.
   The runner gains no permission. No direct passwd, sshd, nft or shell access is granted.
5. Verify ownership, mode and sudo policy.
   Verify that extra arguments are refused before accepting deployment.
   A failure means the installation is incomplete.

## 2. Approve and run the read-only audit

Obtain approval for this root read on the named host.
Use existing operator SSH and pinned host trust:

`sudo -n /usr/local/sbin/platform-gateway-audit`

The helper accepts no options, paths or commands.
Isolated Python uses fixed absolute commands, environment and working directory.

| Read | Output and limit |
|---|---|
| `/usr/bin/passwd -S root` | Only `root L`, `root P` or `root NP`. No hash or password. |
| `/usr/sbin/sshd -T` | Only permitrootlogin, port, listenaddress and passwordauthentication. |
| `/usr/sbin/sshd -T -C user=root,host=check,addr=100.64.0.1` | The same fields for the role's fixed root context. Not every Match context. |
| `/usr/sbin/nft list ruleset` | Host rules, not the provider firewall. Empty rulesets are labelled. |

Status alone does not prove console login.
Disk configuration does not establish the running daemon or socket state.
An empty ruleset is a successful read, not proof of the intended firewall policy.
Each command has a 15-second timeout.
Independent reads continue after failure. Any failed or incomplete read causes a nonzero exit.
Child errors are suppressed because they can contain unrelated configuration values.

Retain exit status and section results privately.
Post a reviewed, redacted summary to #447, #450 and security#10.
Rules can include internal addresses and comments. Do not publish raw output automatically.
Resolve unexpected results in a separate reviewed change.
Do not lock passwords, edit SSH/firewall rules or reboot as an audit side effect.

### Installation rollback

Stop audit use. Obtain approval for a focused source revert.
Remove only the helper copy task and its single sudo rule from source.
Deploy that reviewed revision through the existing role mechanism.
Review its full effects first. Do not restore an older role blindly.
The unreferenced root-only helper can remain inert.
Removing that named file needs separate live-delete approval.
Preserve all other operator rules.
Audit reads need no host-state rollback. Prevent further disclosure of captured output.

## 3. Choose and approve an attended recovery test

**This stage has not run. It is not authorised by the source PR.**

Before choosing either path, require:

- Samuel's explicit go for the named target and exact versioned steps.
- A Deploy record, attending operator, outage budget and abort/restore plan.
- Independent provider authentication and LISH/rescue access without the gateway or tailnet.
- A private inventory of encrypted state, decryption capability and required provider permissions.
- Verified source revisions, host trust and recovery material.
- Actual kit custody and safe private handling. Do not assume the kit exists.

```mermaid
flowchart TD
  A[Choose an attended test] --> B[Provider reset or rescue]
  A --> C[Isolated kit rebuild]
  B --> D[Restore normal access]
  C --> E[Keep production unchanged]
  D --> F[Record proof and remaining limits]
  E --> F
```

### Option A: attended provider reset or rescue

Verify the current provider-supported steps and their target-specific effects first.
Check reboot, disk-mount and temporary-password requirements.
A temporary credential needs separately approved private handling and disposal.
It is not a saved break-glass password.
Screenshots and untested instructions do not prove reset or rescue works.

After approval, establish console access independently of ordinary SSH.
Restore intended boot and access state.
Then prove normal operator access and repeat the bounded audit.
Record timings and restoration without credentials.

### Option B: isolated sealed-kit rebuild

Verify source, encrypted state and decryption/recovery material first.
Approve test resources, cost, isolation and the exact build procedure separately.
Keep the live runner and identities unchanged.
Do not register a second production runner or apply production stacks.
Prove independent access to the isolated build and its required recovery inputs.
A successful isolated build is not a live failover.
Cutover, identity changes and cleanup/deletion each need their own go.

### Stop and rollback

Stop if authentication, kit material, host identity or provider behaviour is unknown.
Stop if restoration viability or permissions are unknown.
Stop if observed changes exceed approval or threaten the original host.
Do not disable Tailscale, SSH, firewall rules or passwords to manufacture an outage.

For reset/rescue, use the previously approved target-specific restore/boot plan.
A password reset cannot be undone from a status line.
For rebuild, retain the original host and identities. Do not cut over.
If normal access is not restored, escalate the observed blocker to Samuel.
Do not improvise further writes.

The gate requires proof without the ordinary access dependency.
It also requires restored intended security/access and reviewed remaining limitations.
Until then, recovery remains **unproved**. Keep #447 and #450 open.
No root-password locking or rebuild is authorised here.
