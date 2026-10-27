# Remote desktop (RustDesk)

Decided by Samuel, 26 Oct 2026 (platform#155): RustDesk runs only over the tailnet, by direct IP access. There is no relay or ID server box and no public port. Each session needs a YubiKey touch and closes when idle.

What it costs: when Tailscale is down, RustDesk is down too. For servers the break-glass path is the Linode console (Lish).

## Layers

| Layer | Control | Owner |
|---|---|---|
| Network | Tailnet grant: only `group:operators` (Samuel's own devices, which carry no tag) reaches `tag:remote-desktop` on `tcp:21118`. Nothing else, no public port | `tofu/tailscale/policy.hujson`, applied on merge |
| Device | A device accepts sessions only when it has the second tag `tag:remote-desktop` | [`tofu/tailscale/devices.yaml`](../tofu/tailscale/devices.yaml) ([workstations.md](workstations.md)) |
| Sign-in | A long permanent password (Bitwarden) plus RustDesk two-factor. The two-factor secret is in Yubico Authenticator with "Require touch", so each session needs a YubiKey touch. Trusted devices are off | Each controlled device |
| Session | Closed after 10 idle minutes; the device locks when the session ends; the session is recorded on the controlled device | Each controlled device |
| Account | Samuel's Tailscale sign-in uses his YubiKey; Tailscale key expiry stays on for these devices | Tailscale |

## Settings baseline

Set on each controlled device (the device you connect into) by the `workstation` Ansible role, from the forge server ([workstations.md](workstations.md)). The list it applies is `workstation_rustdesk_options` in [`ansible/roles/workstation/defaults/main.yml`](../ansible/roles/workstation/defaults/main.yml); this table explains it. Two-factor is set by hand. Keys from RustDesk's advanced settings reference (rustdesk.com/docs, client configuration). Check them again after each RustDesk upgrade.

| Key | Value | Why |
|---|---|---|
| `direct-server` | `Y` | Direct IP access, the only way in |
| `direct-access-port` | `21118` | Matches the tailnet grant |
| `whitelist` | `100.64.0.0/10,fd7a:115c:a1e0::/48` | Tailnet addresses only, a second wall behind the grant |
| `custom-rendezvous-server`, `relay-server` | `127.0.0.1` | No outside ID or relay server. An empty value means RustDesk's public servers; the old `rustdesk.rodda.xyz` goes with `prod-monitoring` |
| `enable-lan-discovery` | `N` | Not visible on the local network |
| `enable-udp-punch`, `enable-ipv6-punch`, `enable-webrtc` | `N` | No NAT traversal paths; the tailnet is the only path |
| `approve-mode` | `password` | Works unattended |
| `verification-method` | `use-permanent-password` | No one-time passwords on screen |
| two-factor (Settings, Security) | on, secret in Yubico Authenticator with touch | One YubiKey touch for each session |
| `enable-trusted-devices` | `N` | A device never skips two-factor |
| `allow-auto-disconnect`, `auto-disconnect-timeout` | `Y`, `10` | Idle sessions close after 10 minutes |
| `lock-after-session-end` | `Y` (on the controlling device) | The remote screen locks when you leave |
| `allow-auto-record-incoming` | `Y` | A local recording of each session |
| `access-mode` | `custom` | Only the permissions below |
| `enable-keyboard`, `enable-clipboard` | `Y` | Needed to work |
| `enable-file-transfer` | `Y` | Needed to move files; turn off on a device that does not need it |
| `enable-terminal`, `enable-tunnel` | `N` | No shell or port tunnel through RustDesk; use SSH over the tailnet |
| `enable-camera`, `enable-audio`, `enable-remote-printer` | `N` | Not needed |
| `enable-remote-restart`, `enable-block-input`, `enable-privacy-mode` | `N` | A remote user cannot restart the device, block local input or hide the screen |
| `allow-remote-config-modification` | `N` | A session cannot change these settings |
| `allow-insecure-tls-fallback` | `N` | The default; never on |

## Not tested yet

- Whether direct IP access works with the ID server set to `127.0.0.1`.
- Whether `rustdesk --option <key>` prints the value on RustDesk 1.4 (the role's check depends on it).
- The exact settings file path on each device's install (user or service).
- The YubiKey touch flow on Samuel's devices.

## Devices before the rollout (read 26 Oct 2026)

The device list is now [`tofu/tailscale/devices.yaml`](../tofu/tailscale/devices.yaml). This table records what each device had before the role ran.

| Device | On the tailnet | Tags now | RustDesk now |
|---|---|---|---|
| `workstation-01-x-forge` (Linux) | yes | `tag:workstation`, `tag:operator-admin-target`, `tag:database-client` | 1.4.4 service; relay `rustdesk.rodda.xyz`; permanent password only; no direct access, whitelist or two-factor |
| `xforge-windows` (X Forge bare-metal Windows) | yes, offline | none (Samuel's user) | 1.4.9 service; relay `rustdesk.rodda.xyz` |
| `win11-gpu` (Windows VM on X Forge) | no | | relay `rustdesk.rodda.xyz` |
| `samuel-laptop` (`workstation-02-framework`; also a controlling device) | yes, offline | `tag:operator-workstation`, `tag:database-client` | relay `rustdesk.rodda.xyz` |

A device that is not on the tailnet has no RustDesk path once `prod-monitoring` is gone. Samuel chose (26 Oct) to join `win11-gpu`.

## Steps to set up a device

Follow [workstations.md](workstations.md), Add a device. Then, on an operator device, connect to the device's tailnet address and check three things: a YubiKey touch is needed, a non-tailnet address is refused, and the session closes after 10 idle minutes.
