# Workstations as code

Decided by Samuel, 26 Oct 2026 (platform#173): adding a workstation is a pull request. On the merge, the forge server sets the device's Tailscale tags with OpenTofu. Then it applies the device's settings with Ansible over SSH.

## Parts

| Part | Owner | Runs |
|---|---|---|
| Device list: name, OS, tags, jobs | [`tofu/tailscale/devices.yaml`](../tofu/tailscale/devices.yaml) | |
| Golden fields per device: login, hardware, install disk, listeners, exceptions, push or local apply | [`workstations/devices.yaml`](../workstations/devices.yaml) (platform#201) | |
| Tags on each device | [`tofu/tailscale/devices.tf`](../tofu/tailscale/devices.tf) | On merge, from the forge server runner, with the other tailnet changes |
| SSH from the forge server, `tcp:22` only | `tag:gateway` to `tag:workstation` grant in [`policy.hujson`](../tofu/tailscale/policy.hujson) | On merge |
| Settings on each device | [`ansible/roles/workstation`](../ansible/roles/workstation), [`playbooks/workstation.yml`](../ansible/playbooks/workstation.yml), group `workstations` in the inventory | As root on the forge server, from a copy of a merged commit, like the other playbooks |
| Login on each device | `platform-deploy`: key only, from tailnet addresses only. Sudo on Linux, an administrator on Windows | Made once by the bootstrap |
| Checks | [`test-devices.py`](../tofu/tailscale/test-devices.py) and `.github/workflows/workstation-test.yml` | Each pull request |

Source-only proposal: [Bitwarden Agent Access](bitwarden-agent-access.md) adds an unselected Linux package job. No relay, vault or skill is enabled.

Jobs today: `remote-desktop`, the RustDesk baseline of [remote-desktop.md](remote-desktop.md). The golden workstation (platform#201) adds `baseline`, `toolchain`, `dotfiles` and `backup` on Linux, a read-only audit (`playbooks/workstation-audit.yml`), and the wipe and rebuild runbook: [workstation-rebuild.md](workstation-rebuild.md).

The risk that Samuel accepted: if the forge server is broken into, the workstations are too. In return, no agent holds Samuel's sudo password.

## Add a device

1. **Samuel, on the device:** install Tailscale and sign in once (`tailscale up --hostname=<name>`).
2. **Pull request:** add the device to `devices.yaml` with `joined: true`, and add it under its OS in `ansible/inventory/hosts.yml`. On merge, the device gets its tags.
3. **Samuel, on the device, once:** run the bootstrap from a checkout of `main`. On Linux, `sudo scripts/workstation/bootstrap-linux`. On Windows, `scripts\workstation\bootstrap-windows.ps1` in an Administrator PowerShell.
4. **Agent, on the forge server:** `sudo platform-workstation check <name> <commit on main>`, then `apply`. It runs `playbooks/workstation.yml` on that device only, as root with the deploy key. Name jobs after the commit to run only those, for example `remote-desktop`.
5. **Samuel:** turn on RustDesk two-factor (remote-desktop.md, Sign-in).

## One-time setup

- **Apply key:** the forge server's apply OAuth client holds `devices:core` (write) and the tag `tag:tailscale-apply` (placed 27 Oct 2026). A client can set only the tags its own tag owns, so `tag:workstation` and `tag:remote-desktop` list `tag:tailscale-apply` as an owner (tofu/tailscale/README.md).
- **One role tag (step 3.2, platform#194):** each managed workstation has `tag:workstation`, plus `tag:remote-desktop` as its one add-on. `samuel-laptop` has no tag and acts as Samuel, so it is a controlling device only and is not in the device list. Samuel drops its old tags with one sign-in (`sudo tailscale up --force-reauth --advertise-tags=`) before the step 3.2 merge.
- **Deploy key:** the gateway-runner role makes `/root/.ssh/workstation-deploy` (ed25519) on the forge server once (`platform_deploy_keys`), when an operator runs `sudo platform-role-self <main commit>` there. The run prints the public half; a pull request adds it as `ansible/roles/workstation/files/workstation-deploy.pub`. Both bootstraps refuse to run without it.

## Not tested yet

- The playbook against a real device. The Linux script passed against a stub of `rustdesk`. The Windows script is checked only for syntax.
- Ansible's `script` module over SSH to Windows, with ansible-core 2.16 and no Windows collection.
- Whether `rustdesk --option <key>` prints the value on RustDesk 1.4.4. The role depends on this. If it fails, the role reports every key as changed each time.
