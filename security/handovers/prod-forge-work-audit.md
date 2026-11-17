# Handover: prod-forge-work security audit

- Host: `prod-forge-work`, Vultr Sydney, public IPv4 `149.28.164.4`, tailnet `100.100.93.112`.
- Purpose: Samuel's internal OpenClaw work Gateway. It holds no customer data.
- Audit: 2026-10-25, read-only. Rechecked: 2026-10-29. Nothing was changed on the host.
- Tracking issue: https://github.com/arcforgelabs/security/issues/25
- Full findings page: https://claude.ai/artifact/3UuiQ5cm9pHh9uGwCsvbqj (private to Samuel).
- Host design: `environments/prod-forge-work/access-policy.md` and
  `servers/prod-forge-work/golden-drift.md` on branch `feat/prod-forge-work-host` in
  arcforgelabs/infrastructure.

## Result

The host is safe from the internet. No critical finding.

| Area | Result | Proof |
|---|---|---|
| Public ports | Closed | From workstation-01, TCP 22, 2222, 80, 443, 18789, 41641 timed out. No public IPv6 address. |
| Vultr firewall | Drops all | Group `prod-forge-work` (`e7d9a918-64bd-4110-826a-04af096f99fb`) has 0 rules. |
| UFW | Tight | Default deny incoming and routed. Only `2222/tcp on tailscale0` (IPv4 and IPv6). |
| SSH | Key only | `sshd -T`: `permitrootlogin no`, `passwordauthentication no`. One key for `arcforge`. |
| Tailnet | Tight | Tailscale SSH off. `tag:customer` reaches nothing. Only `tag:gateway` and operators reach 2222. |
| Control UI | Guarded | `work.arcforge.space` redirects to Cloudflare Access. Gateway binds loopback, trusted-proxy, one allowed user. |
| Docker | No ports | No containers, no published ports. The Docker gap from #10 does not apply. |
| Secrets on disk | Locked | `/etc/cloudflared/token` 600 root. `openclaw.json` and `secrets.json` 600 openclaw. |
| 24 Oct Cloudflare leak | Not affected (inferred) | Tunnel and R2 token were made on 25 Oct, after the leak. |

## Open fixes (none applied, Samuel's yes needed)

State on 2026-10-29: all six are still open.

| # | Level | Finding | Fix |
|---|---|---|---|
| 1 | Medium | `/root/.ssh/authorized_keys` holds the workstation key. Root has the Vultr-made password, shown in the Vultr dashboard. | Remove the root key. Set a new root password and store it in Bitwarden (break-glass for the Vultr console). |
| 2 | Medium | Vultr user `linuxuser` exists, in `sudo`, `adm`, `lxd`. Password locked, empty `authorized_keys`. | Delete the user. |
| 3 | Low | `/etc/ssh/sshd_config.d/50-cloud-init.conf` says `PasswordAuthentication yes`. `10-arcforge.conf` loads first and wins today. | Delete the file. Set `ssh_pwauth: false` for cloud-init. |
| 4 | Low | sshd allows X11 and agent forwarding, `MaxAuthTries 6`, no `AllowUsers`. | Add `AllowUsers arcforge`, `X11Forwarding no`, `AllowAgentForwarding no`, `MaxAuthTries 3`. |
| 5 | Low | 26 package updates wait (was 16), including systemd and cloud-init. No reboot since build. | `apt full-upgrade`, then reboot. |
| 6 | Low | Restore test copy `/home/openclaw/restore-check-20261025` (3.1 MB) may hold a copy of `secrets.json`. | Delete it. |

## Accepted risks (no action)

- `openclaw` is in the `docker` group because the agent sandbox uses Docker. A sandbox escape gives root. This is the upstream design.
- `work-widgets.arcforge.space` is outside Access, as upstream requires. It returned 502 because nothing listened on 18790.
- sshd listens on all addresses. UFW and the Vultr firewall both block it. A tailnet-only bind can lock the host out at boot if Tailscale starts late.

## Where to pick up

1. Get Samuel's yes for the six fixes. He has not answered yet.
2. Reach the host: `ssh prod-forge-work` from workstation-01 (goes through `prod-forge-gateway` with `ProxyCommand ... nc`). User `arcforge` has passwordless sudo.
3. Run the commands below. Keep the first SSH session open until a new session works.
4. Recheck with the commands in "Verify". Then close the tracking issue.
5. The host is a hand build. Put these settings into the infrastructure code for the host so a rebuild keeps them.

## Commands

```bash
# 1 and 2
sudo rm /root/.ssh/authorized_keys
sudo passwd root          # new password, store in Bitwarden
sudo deluser --remove-home linuxuser

# 3 and 4
sudo rm /etc/ssh/sshd_config.d/50-cloud-init.conf
echo 'ssh_pwauth: false' | sudo tee /etc/cloud/cloud.cfg.d/99-arcforge-ssh.cfg
sudo tee -a /etc/ssh/sshd_config.d/10-arcforge.conf <<'CONF'
AllowUsers arcforge
X11Forwarding no
AllowAgentForwarding no
MaxAuthTries 3
CONF
sudo sshd -t && sudo systemctl reload ssh
ssh prod-forge-work true  # from a second terminal, before you close the first

# 6 and 5
sudo rm -rf /home/openclaw/restore-check-20261025
sudo apt update && sudo apt full-upgrade -y
sudo reboot
```

## Verify

```bash
ssh prod-forge-work 'sudo -n bash -c "ls /root/.ssh/authorized_keys; id linuxuser; ls /etc/ssh/sshd_config.d/; sshd -T | grep -E \"^(allowusers|x11forwarding|allowagentforwarding|maxauthtries|permitrootlogin|passwordauthentication) \"; ls -d /home/openclaw/restore-check-20261025; apt list --upgradable 2>/dev/null | tail -n +2 | wc -l; ufw status"'
for p in 22 2222 80 443 18789; do nc -zvw3 149.28.164.4 $p; done   # all must time out
curl -s -o /dev/null -w '%{http_code}\n' https://work.arcforge.space   # must be 302 to Access
```
