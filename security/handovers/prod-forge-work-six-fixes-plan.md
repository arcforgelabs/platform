# prod-forge-work: six hardening fixes

## Scope

Plan only. No host change took place in this task.
All six fixes wait for Samuel's typed yes in
[arcforgelabs/security#25](https://github.com/arcforgelabs/security/issues/25).
Name each deletion in that approval. Include the package upgrade and reboot window.
Record the approved host change in a Deploy record before execution.

Source: [the audit](https://github.com/arcforgelabs/security/blob/main/handovers/prod-forge-work-audit.md),
sections **Open fixes**, **Commands**, and **Verify**.
The audit records a read-only check on 29 October 2026.
This task read that local file at security commit `e87fc9b`.
The follow-up confirmed arcforgelabs/security#25 still requires Samuel's yes.
Refresh the issue again before execution.

## Done (with proof)

- Read the audit and its six findings. No host connection took place.
- Prepared this sequence from the audit commands. The commands below did not run.
- Left [arcforgelabs/infrastructure#439](https://github.com/arcforgelabs/infrastructure/pull/439)
  and its branch `feat/prod-forge-work-host` unchanged. Another thread owns them.
- Kept Wazuh rebuild work separate. See
  [arcforgelabs/platform#185](https://github.com/arcforgelabs/platform/issues/185),
  [arcforgelabs/platform#399](https://github.com/arcforgelabs/platform/issues/399), and
  [arcforgelabs/platform#215](https://github.com/arcforgelabs/platform/issues/215).

## Open (with what each item needs)

| Fix | Intended state | Go needed | Completion check |
|---|---|---|---|
| 1. Root key and password | No `/root/.ssh/authorized_keys`. A new root password in Bitwarden replaces the Vultr-made password. | Samuel names the root key file removal and password change. Samuel enters and stores the password. | Check file absence and password status. Samuel tests the Vultr console without recording the password. |
| 2. `linuxuser` | No user, home, or unowned files from this account. | Samuel names `linuxuser` and its home deletion after an ownership check. | `getent passwd linuxuser` returns no entry. Check the recorded user identifier for remaining files. |
| 3. cloud-init | No `50-cloud-init.conf`. `ssh_pwauth: false` in `99-arcforge-ssh.cfg`. | Samuel approves both named configuration changes. | Check file absence, the cloud-init setting, and effective password authentication. |
| 4. Secure Shell service | Only `arcforge` can sign in. No X11 or agent forwarding. `MaxAuthTries 3`. | Samuel approves the configuration and reload. | Syntax passes. Effective settings match. A second session works. Root and password sign-in remain disabled. |
| 5. Packages | Full upgrade complete. Host reboots into the installed kernel. | Samuel approves the reviewed package changes and outage window. | Check the boot identifier, kernel, pending upgrades, failed units, and application health after reboot. |
| 6. Restore copy | No `/home/openclaw/restore-check-20261025`. | Samuel names this exact directory deletion. Confirm the retained backup and restore proof first. | Check path absence. Do not read or copy its secret files. |

## Where to start

### 1. Check approval and recovery

1. Refresh arcforgelabs/security#25 and the audit. Stop if the host or findings differ.
2. Record Samuel's typed yes for the six fixes and each named deletion.
3. Link the Deploy record to arcforgelabs/security#25.
4. Confirm the Vultr console recovery path with Samuel.
5. Confirm the current backup and successful restore proof. Do not create another plaintext restore copy.
6. Use the existing `ssh prod-forge-work` path through `prod-forge-gateway`.
7. Confirm the host name and `arcforge` sign-in. Confirm `sudo -n true` succeeds.
8. Keep that first Secure Shell session open until the second session check passes.
9. Record the current kernel, boot identifier, and failed units without secret values.
10. Check `linuxuser` processes, scheduled jobs, groups, home path, and owned files before deletion.

Do not read credential files. Check file metadata or absence only.
Agents do not hard-delete data files. A human operator performs the approved data deletions below.
All commands below are proposed for the approved window. None ran in this task.

### 2. Apply fixes 1 and 2

Samuel enters a new root password interactively with `sudo passwd root`.
Samuel stores it in Bitwarden and tests the Vultr console.
Do not put the password in commands, output, notes, or this repository.
The old Vultr dashboard password must no longer authenticate on the host.
Do not change unrelated provider account credentials or workstation keys.

After the recovery check and ownership review, the human operator runs the audit commands:

```bash
sudo rm -- /root/.ssh/authorized_keys
sudo deluser --remove-home linuxuser
```

Stop if account ownership or running work needs a decision.
Do not delete remaining files by user identifier without approval for those named paths.

### 3. Apply fixes 3 and 4

The audit removes `/etc/ssh/sshd_config.d/50-cloud-init.conf`.
It writes this file as root at `/etc/cloud/cloud.cfg.d/99-arcforge-ssh.cfg`:

```yaml
ssh_pwauth: false
```

Update the existing owner `/etc/ssh/sshd_config.d/10-arcforge.conf` once.
Do not append duplicate directives on repeated runs.
Keep the current port and other unrelated settings.
The intended directives are:

```text
PermitRootLogin no
PasswordAuthentication no
AllowUsers arcforge
X11Forwarding no
AllowAgentForwarding no
MaxAuthTries 3
```

Record the previous non-secret configuration for recovery before the approved edit.
Check effective settings, including any `Match` blocks for the actual operator connection.
If syntax or effective settings differ, stop before reload.

```bash
(
  set -euo pipefail
  sudo sshd -t
  settings=$(sudo sshd -T)
  for setting in \
    'permitrootlogin no' \
    'passwordauthentication no' \
    'allowusers arcforge' \
    'x11forwarding no' \
    'allowagentforwarding no' \
    'maxauthtries 3'; do
    grep -Fx -- "$setting" <<< "$settings"
  done
  sudo systemctl reload ssh
)
```

From a second workstation terminal, run the audit sign-in check:

```bash
ssh prod-forge-work true
```

Keep the first session open if this check fails.
Use it to restore the previous configuration and validate it before another reload.
Do not reboot while operator access is unproved.

### 4. Apply fix 6, then fix 5

Confirm that `/home/openclaw/restore-check-20261025` is the approved restore copy.
Do not follow a changed path or broaden the deletion.
After the backup and restore checks, the human operator runs:

```bash
sudo rm -rf -- /home/openclaw/restore-check-20261025
```

The audit upgrades packages before reboot. Refresh and review the proposed package changes first:

```bash
sudo apt update
sudo apt -s full-upgrade
sudo apt full-upgrade
sudo reboot
```

Stop before the upgrade if removals or service changes exceed the approved scope.
After reboot, open a fresh operator session through the normal path.

### 5. Verify and record

Use the audit's **Verify** checks as the starting point.
Run checks separately so an expected missing file cannot hide a later failure.
On the host, check:

```bash
sudo test ! -e /root/.ssh/authorized_keys
sudo passwd -S root
getent passwd linuxuser
sudo test ! -e /etc/ssh/sshd_config.d/50-cloud-init.conf
sudo grep -Fx 'ssh_pwauth: false' /etc/cloud/cloud.cfg.d/99-arcforge-ssh.cfg
sudo sshd -t
sudo sshd -T | grep -E '^(allowusers|x11forwarding|allowagentforwarding|maxauthtries|permitrootlogin|passwordauthentication) '
sudo test ! -e /home/openclaw/restore-check-20261025
uname -r
cat /proc/sys/kernel/random/boot_id
test ! -e /var/run/reboot-required
apt list --upgradable
systemctl --failed --no-pager
sudo ufw status
```

Expected: absence checks exit zero. `getent passwd linuxuser` exits nonzero with no account entry.
`passwd -S` reports a set password without its value. It does not prove password rotation.
Samuel confirms the new password works through the console.
The boot identifier changes. No reboot request remains.
Record held or phased packages instead of claiming zero upgrades without proof.
Compare the installed kernel with the running kernel.
Check the recorded `linuxuser` identifier for remaining owned files.

From the workstation, repeat the audit's public checks:

```bash
for p in 22 2222 80 443 18789; do nc -zvw3 149.28.164.4 "$p"; done
```

Every public port must remain unreachable.
Confirm the expected Cloudflare Access team hostname in the approved account before the next check.
The value below comes from the platform [team setting](https://github.com/arcforgelabs/platform/blob/main/tofu/console/variables.tf).
Stop if the approved account differs. Do not accept a redirect to another team.

```bash
(
  set -euo pipefail
  expected_access_host=steep-queen-0096.cloudflareaccess.com
  response=$(curl -sS -o /dev/null -w '%{http_code}\n%{redirect_url}' https://work.arcforge.space)
  status=${response%%$'\n'*}
  redirect=${response#*$'\n'}
  case "$status $redirect" in
    "302 https://$expected_access_host/cdn-cgi/access/login/"*)
      printf 'Cloudflare Access redirect: PASS\n' ;;
    *)
      printf 'Cloudflare Access redirect: FAIL\n' >&2
      exit 1 ;;
  esac
)
```

This check requires the expected team and sign-in path. It does not follow the redirect or print its query.
Confirm stock OpenClaw and its tunnel recover after reboot.
Check the protected control page through the normal sign-in path.
Use synthetic data only.

Record each result, command, source commit, and omitted check in arcforgelabs/security#25 and the Deploy record.
Keep arcforgelabs/security#25 open if a fix, recovery check, or durable setting remains unproved.

### 6. Preserve the settings for rebuilds

The host is a hand build. This plan does not make its settings durable.
The infrastructure owner must encode the intended state from the six-row table in the host's build owner.
Use an approved change separate from the branch owned by arcforgelabs/infrastructure#439.
Create no root workstation key, `linuxuser`, or plaintext restore copy during a rebuild.
Keep the cloud-init setting and Secure Shell directives in one owner each.
Keep root recovery password entry in the approved secret workflow.
Prove these settings after a rebuild before claiming the work complete.

## Do not

- Do not treat this plan as Samuel's go.
- Do not apply, rebuild, destroy, resize, mint, or change a host from this task.
- Do not make privileged provider writes from a workstation. Use `prod-forge-gateway` only after Samuel's go.
- Do not change arcforgelabs/infrastructure#439 or `feat/prod-forge-work-host`.
- Do not print or copy passwords, tokens, keys, or `secrets.json`.
- Do not change accepted risks from the audit without separate scope and approval.
- Do not close arcforgelabs/security#25 from a documentation-only result.
